async function uploadPDF() {
    const fileInput = document.getElementById('pdfInput');
    const statusBox = document.getElementById('status-box');
    const button = document.querySelector('button');

    if (fileInput.files.length === 0) {
        alert("Pilih file PDF terlebih dahulu!");
        return;
    }

    const formData = new FormData();
    formData.append("file", fileInput.files[0]);

    button.innerText = "Mengunggah...";
    button.disabled = true;
    statusBox.style.display = "none";

    try {
        const response = await fetch('/api/v1/upload', {
            method: 'POST',
            body: formData
        });

        const result = await response.json();

        if (response.ok) {
            statusBox.className = "success";
            statusBox.innerHTML = `<strong>Antrean Diterima!</strong><br>Task ID: <code>${result.task_id}</code><br><span id="live-status">Memulai orkestrasi...</span>`;
            statusBox.style.display = "block";
            
            checkStatus(result.task_id);
        } else {
            throw new Error(result.detail || "Terjadi kesalahan pada server");
        }
    } catch (error) {
        statusBox.className = "error";
        statusBox.innerHTML = `<strong>Gagal:</strong> ${error.message}`;
        statusBox.style.display = "block";
    } finally {
        button.innerText = "Unggah & Proses";
        button.disabled = false;
    }
}

async function checkStatus(taskId) {
    const statusText = document.getElementById('live-status');
    const interval = setInterval(async () => {
        try {
            const res = await fetch(`/api/v1/status/${taskId}`);
            const data = await res.json();

            if (data.status === 'SUCCESS') {
                clearInterval(interval);
                statusText.innerHTML = `
                    <b>${data.message}</b><br><br>
                    <a href="/data/outputs/${taskId}/result/${data.pef_file}" class="download-btn" target="_blank" download>Download PEF</a>
                    <a href="/data/outputs/${taskId}/preview/${data.pef_file}.html" class="download-btn" style="background-color: #f39c12; margin-left: 10px;" target="_blank">Preview Braille</a>
                `;
            } else if (data.status === 'FAILURE') {
                clearInterval(interval);
                statusText.innerHTML = `<b style="color:red;">Gagal: ${data.message}</b>`;
            } else {
                statusText.innerHTML = `<i>Status: ${data.status}</i> - ${data.message}`;
            }
        } catch (e) {
            console.error("Gagal mengecek status", e);
        }
    }, 2000); 
}