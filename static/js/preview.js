const panelAwas = document.getElementById('panel-awas');
const panelBraille = document.getElementById('panel-braille');
const contentAwas = document.getElementById('content-awas');
const contentBraille = document.getElementById('content-braille');
const headerMeta = document.getElementById('headerMeta');
const backToJobLink = document.getElementById('backToJobLink');

let activePanel = null;

function getTaskIdFromPath() {
    const parts = window.location.pathname.replace(/\/+$/, '').split('/');
    return parts[parts.length - 1] || '';
}

function escapeHtml(unsafe) {
    return String(unsafe || ' ')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
}

function toggleHighlight(lineId, active) {
    if (!lineId) return;
    const elAwas = document.getElementById(`awas-${lineId}`);
    const elBraille = document.getElementById(`braille-${lineId}`);
    if (elAwas) elAwas.classList.toggle('highlight', active);
    if (elBraille) elBraille.classList.toggle('highlight', active);
}

panelAwas.addEventListener('mouseenter', () => { activePanel = 'awas'; });
panelBraille.addEventListener('mouseenter', () => { activePanel = 'braille'; });
panelAwas.addEventListener('scroll', () => {
    if (activePanel === 'awas') panelBraille.scrollTop = panelAwas.scrollTop;
});
panelBraille.addEventListener('scroll', () => {
    if (activePanel === 'braille') panelAwas.scrollTop = panelBraille.scrollTop;
});

[contentAwas, contentBraille].forEach(container => {
    container.addEventListener('mouseover', (e) => {
        const row = e.target.closest('.line');
        if (row) toggleHighlight(row.dataset.lineId, true);
    });
    container.addEventListener('mouseout', (e) => {
        const row = e.target.closest('.line');
        if (row) toggleHighlight(row.dataset.lineId, false);
    });
});

async function loadPreview() {
    const taskId = getTaskIdFromPath();
    if (!taskId) {
        contentBraille.innerHTML = '<div class="state-msg state-error">Task ID tidak valid.</div>';
        contentAwas.innerHTML = '';
        return;
    }

    backToJobLink.href = `/jobs/${encodeURIComponent(taskId)}`;
    document.title = `Preview ${taskId.slice(0, 8)} - Automasi Braille V2`;

    try {
        const response = await fetch(`/api/v1/preview/data/${encodeURIComponent(taskId)}`);
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.message || 'Gagal memuat data preview.');
        }

        headerMeta.textContent = `ID: ${taskId} | Grid ${data.cols}x${data.rows} | ${data.pages.length} halaman`;

        let awasHTML = '';
        let brailleHTML = '';

        data.pages.forEach(page => {
            page.lines.forEach(line => {
                const lineId = `line-${page.page_num}-${line.line_num}`;
                awasHTML += `<div class="line" id="awas-${lineId}" data-line-id="${lineId}">${escapeHtml(line.latin_clean)}</div>`;
                brailleHTML += `<div class="line" id="braille-${lineId}" data-line-id="${lineId}">${escapeHtml(line.braille_raw)}</div>`;
            });
            awasHTML += '<hr class="page-divider"/>';
            brailleHTML += '<hr class="page-divider"/>';
        });

        contentAwas.className = '';
        contentBraille.className = '';
        contentAwas.innerHTML = awasHTML;
        contentBraille.innerHTML = brailleHTML;
    } catch (err) {
        headerMeta.textContent = 'Error';
        const msg = `<div class="state-msg state-error">${escapeHtml(err.message)}</div>`;
        contentBraille.innerHTML = msg;
        contentAwas.innerHTML = msg;
    }
}

loadPreview();