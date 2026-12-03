import pytest
from app.qc.evaluator import calculate_cer, evaluate_brf_pair, normalize_brf_text

def test_normalize_brf_handles_form_feed_and_nabcc():
    raw = ",halo dunia\x0c#a,b\r\n"
    assert normalize_brf_text(raw) == "⠠⠓⠁⠇⠕ ⠙⠥⠝⠊⠁ ⠼⠁⠠⠃"

def test_evaluate_brf_pair_exact_and_errors(tmp_path):
    ref = tmp_path / "ref.brf"
    hyp_same = tmp_path / "same.brf"
    hyp_diff = tmp_path / "diff.brf"

    ref.write_text(",halo\x0cdunia baru\n", encoding="utf-8")
    hyp_same.write_text(",halo dunia baru", encoding="utf-8")
    hyp_diff.write_text(",halo dunia lama", encoding="utf-8")

    res_same = evaluate_brf_pair(str(ref), str(hyp_same))
    assert res_same["cer_score_percent"] == 0.0
    assert res_same["wer_score_percent"] == 0.0

    res_diff = evaluate_brf_pair(str(ref), str(hyp_diff))
    assert res_diff["cer_score_percent"] > 0.0
    assert res_diff["wer_score_percent"] == pytest.approx(33.33, abs=0.01)
    assert res_diff["word_metrics"]["substitutions"] == 1

    compat = calculate_cer(str(ref), str(hyp_diff))
    assert compat["wer_score_percent"] == res_diff["wer_score_percent"]
    assert compat["substitutions"] == res_diff["char_metrics"]["substitutions"]

def test_evaluate_brf_pair_rejects_empty_reference(tmp_path):
    ref = tmp_path / "empty.brf"
    hyp = tmp_path / "hyp.brf"
    ref.write_text("   \x0c\n", encoding="utf-8")
    hyp.write_text("halo", encoding="utf-8")

    with pytest.raises(ValueError):
        evaluate_brf_pair(str(ref), str(hyp))

def test_evaluate_brf_pair_multi_file_split_reference(tmp_path):
    front = tmp_path / "front.brf"
    main = tmp_path / "main.brf"
    hyp = tmp_path / "combined.brf"

    front.write_text(",kata pengantar\x0c", encoding="utf-8")
    main.write_text(",bab #a isi buku\n", encoding="utf-8")
    hyp.write_text(",kata pengantar ,bab #a isi buku", encoding="utf-8")

    res = evaluate_brf_pair([str(front), str(main)], str(hyp))
    assert res["cer_score_percent"] == 0.0
    assert res["wer_score_percent"] == 0.0