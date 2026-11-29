const form = document.getElementById('uploadForm');
const fileInput = document.getElementById('pdfFile');
const colsInput = document.getElementById('colsInput');
const rowsInput = document.getElementById('rowsInput');
const marginInput = document.getElementById('marginInput');
const duplexInput = document.getElementById('duplexInput');
const headingBoxInput = document.getElementById('headingBoxInput');
const submitBtn = document.getElementById('submitBtn');
const resetDefaultBtn = document.getElementById('resetDefaultBtn');
const errorBox = document.getElementById('errorBox');

function showError(msg) {
    errorBox.textContent = msg;
    errorBox.classList.remove('hidden');
}

function clearError() {
    errorBox.textContent = '';
    errorBox.classList.add('hidden');
}

resetDefaultBtn.addEventListener('click', () => {
    colsInput.value = 39;
    rowsInput.value = 27;
    marginInput.value = 4;
    duplexInput.checked = true;
    headingBoxInput.checked = false;
    clearError();
});

form.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearError();

    if (!fileInput.files.length) {
        showError('Pilih file PDF terlebih dahulu.');
        return;
    }

    const cols = parseInt(colsInput.value, 10);
    const rows = parseInt(rowsInput.value, 10);
    const bindingMargin = parseInt(marginInput.value, 10);

    if (cols - bindingMargin < 20) {
        showError('Lebar area konten (lebar baris - margin jilid) minimal 20 sel.');
        return;
    }

    const formData = new FormData();
    formData.append('file', fileInput.files[0]);
    formData.append('cols', String(cols));
    formData.append('rows', String(rows));
    formData.append('binding_margin', String(bindingMargin));
    formData.append('duplex', duplexInput.checked ? 'true' : 'false');
    formData.append('heading_box', headingBoxInput.checked ? 'true' : 'false');

    submitBtn.disabled = true;
    submitBtn.textContent = 'Mengunggah...';

    try {
        const response = await fetch('/api/v1/upload', {
            method: 'POST',
            body: formData,
        });
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.message || data.detail || 'Gagal mengunggah dokumen.');
        }

        window.location.href = data.job_url || `/jobs/${data.task_id}`;
    } catch (err) {
        showError(`Error: ${err.message}`);
        submitBtn.disabled = false;
        submitBtn.textContent = 'Mulai Pemrosesan';
    }
});