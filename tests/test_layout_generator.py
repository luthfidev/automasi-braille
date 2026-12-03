import pytest
from app.core.layout_generator import LayoutConfig, render_layout_scss

def test_default_layout_scss_matches_standard_grid():
    scss = render_layout_scss(LayoutConfig())
    assert "size: 39 27;" in scss
    assert "margin-left: 4;" in scss
    assert 'content: counter(page, decimal) "    ";' in scss
    assert "border: ⠒ ⠸ ⠒ ⠇;" not in scss
    assert f'content: "{"⠒" * 23}";' in scss

def test_simplex_custom_grid_and_heading_box():
    cfg = LayoutConfig(cols=32, rows=25, binding_margin=2, duplex=False, heading_box=True)
    scss = render_layout_scss(cfg)
    assert "size: 32 25;" in scss
    assert "margin-left: 2;" in scss
    assert "@page mainmatter:left" not in scss
    assert "border: ⠒ ⠸ ⠒ ⠇;" in scss
    assert f'content: "{"⠒" * 20}";' in scss

def test_layout_config_validation():
    with pytest.raises(ValueError):
        LayoutConfig(cols=15)
    with pytest.raises(ValueError):
        LayoutConfig(rows=40)
    with pytest.raises(ValueError):
        LayoutConfig(binding_margin=10)