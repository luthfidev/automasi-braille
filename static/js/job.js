const taskIdDisplay = document.getElementById('taskIdDisplay');
const navTaskLabel = document.getElementById('navTaskLabel');
const layoutConfigPills = document.getElementById('layoutConfigPills');
const statusBox = document.getElementById('statusBox');
const downloadSection = document.getElementById('downloadSection');
const metricsSection = document.getElementById('metricsSection');
const qcPanel = document.getElementById('qcPanel');
const previewBtn = document.getElementById('previewBtn');

let pollingTimer = null;

function getTaskIdFromPath() {
    const parts = window.location.pathname.replace(/\/+$/, '').split('/');
    return parts[parts.length - 1] || '';
}

function escapeHtml(str) {
    return String(str ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function setLink(elId, url) {
    const el = document.getElementById(elId);
    if (url) {
        el.href = url;
        el.classList.remove('hidden');
    } else {
        el.href = '#';
        el.classList.add('hidden');
    }
}

function renderLayoutConfig(cfg) {
    if (!cfg) return;
    const pills = [
        `Grid: ${cfg.cols}x${cfg.rows}`,
        `Margin: ${cfg.binding_margin} sel`,
        `Mode: ${cfg.duplex ? 'Duplex' : 'Simplex'}`,
        `Heading Kotak: ${cfg.heading_box ? 'Aktif' : 'Nonaktif'}`,
    ];
    layoutConfigPills.innerHTML = pills.map(p => `<span class="pill">${escapeHtml(p)}</span>`).join('');
    layoutConfigPills.classList.remove('hidden');
}

function renderQcReport(qc) {
    const statusEl = document.getElementById('qcStatusValue');
    const subEl = document.getElementById('qcMetaSub');
    const listEl = document.getElementById('qcChecklist');
    const issuesEl = document.getElementById('qcIssuesBox');
    const criticalEl = document.getElementById('qcCriticalPages');

    if (!qc || qc.status === 'ERROR') {
        statusEl.innerHTML = `<span style="color: var(--error);">ERROR AUDIT</span>`;
        subEl.textContent = qc?.error || 'Laporan QC tidak tersedia';
        qcPanel.classList.add('hidden');
        return;
    }

    const statusColor = {
        PASS: 'var(--success)',
        NEEDS_REVIEW: 'var(--warning)',
        FAIL: 'var(--error)',
    }[qc.status] || 'var(--text)';

    statusEl.innerHTML = `<span style="color: ${statusColor};">${escapeHtml(qc.status)}</span>`;

    const sum = qc.summary || {};
    subEl.textContent = `${sum.total_braille_pages ?? 0} hal | Grid ${sum.expected_grid ?? '-'} | Margin ${sum.binding_margin ?? '-'} sel`;

    listEl.innerHTML = (qc.checklist || []).map(item => `
        <li class="qc-item">
            <div>
                <div class="qc-label">${escapeHtml(item.label)}</div>
                <div class="qc-detail">${escapeHtml(item.detail)}</div>
            </div>
            <span class="badge badge-${escapeHtml(item.status)}">${escapeHtml(item.status)}</span>
        </li>
    `).join('');

    const issues = qc.issues || {};
    const findings = [];
    (issues.eight_dot_errors || []).forEach(e => {
        findings.push(`[7/8-Titik] Hal #${e.page} baris ${e.line}: ${e.latin_preview}`);
    });
    (issues.non_braille_errors || []).forEach(e => {
        findings.push(`[Non-Braille] Hal #${e.page} baris ${e.line}: "${e.chars}"`);
    });
    (issues.grid_col_errors || []).forEach(e => {
        findings.push(`[Lebar > ${e.limit}] Hal #${e.page} baris ${e.line}: ${e.cols} sel`);
    });
    (issues.grid_row_errors || []).forEach(e => {
        findings.push(`[Tinggi > ${e.limit}] Hal #${e.page}: ${e.rows} baris`);
    });
    (issues.broken_number_warnings || []).forEach(e => {
        findings.push(`[Angka Terputus] Hal #${e.page} baris ${e.line}: "${e.prev_latin}" -> "${e.curr_latin}"`);
    });
    (issues.page_number_warnings || []).forEach(e => {
        findings.push(`[No. Halaman] Hal #${e.page}: aktual "${e.actual}", harap "${e.expected}"`);
    });
    (issues.duplex_margin_warnings || []).forEach(e => {
        findings.push(`[Margin] Hal #${e.page} (${e.side}): ${e.detail}`);
    });

    if (findings.length > 0) {
        issuesEl.innerHTML = `<strong>Rincian Temuan untuk Tinjauan Manual (${findings.length}):</strong><ul>` +
            findings.map(f => `<li>${escapeHtml(f)}</li>`).join('') +
            `</ul>`;
        issuesEl.classList.remove('hidden');
    } else {
        issuesEl.classList.add('hidden');
        issuesEl.innerHTML = '';
    }

    const critPages = qc.critical_pages || [];
    criticalEl.textContent = critPages.length
        ? `Halaman kritis pada Dual-View Sampel: #${critPages.join(', #')}`
        : '';

    qcPanel.classList.remove('hidden');
}

async function pollStatus(taskId) {
    try {
        const response = await fetch(`/api/v1/status/${encodeURIComponent(taskId)}`);
        const data = await response.json();

        renderLayoutConfig(data.layout_config);
        statusBox.textContent = `Status: ${data.status}\nMessage: ${data.message}`;

        if (data.status === 'SUCCESS') {
            if (pollingTimer) clearInterval(pollingTimer);
            statusBox.className = 'status-box status-success';

            const artifacts = data.artifacts || {};
            const fallbackPefUrl = data.pef_file ? `/data/outputs/${data.pef_file}` : null;
            setLink('downloadPefBtn', artifacts.pef_url || fallbackPefUrl);
            setLink('downloadBrfBtn', artifacts.brf_url);
            setLink('dualViewSampleBtn', artifacts.dual_view_sample_url);
            setLink('dualViewFullBtn', artifacts.dual_view_full_url);
            setLink('qcJsonBtn', artifacts.qc_report_url);
            previewBtn.href = `/preview/${encodeURIComponent(taskId)}`;

            downloadSection.classList.remove('hidden');
            metricsSection.classList.remove('hidden');

            if (data.qa_metrics) {
                renderQcReport(data.qa_metrics.qc_report);

                const cerValue = document.getElementById('cerValue');
                const cerScore = data.qa_metrics.cer?.score || 'N/A';
                const cerColor = cerScore.includes('N/A') ? 'var(--warning)' : 'var(--primary)';
                cerValue.innerHTML = `<span style="color: ${cerColor};">${escapeHtml(cerScore)}</span>`;

                const durationValue = document.getElementById('durationValue');
                durationValue.innerHTML = `<span style="color: var(--muted);">${escapeHtml(data.qa_metrics.duration || 'N/A')}</span>`;
            }
        } else if (data.status === 'FAILURE') {
            if (pollingTimer) clearInterval(pollingTimer);
            statusBox.className = 'status-box status-error';
        }
    } catch (err) {
        console.error('Polling error:', err);
    }
}

const taskId = getTaskIdFromPath();
if (!taskId) {
    statusBox.className = 'status-box status-error';
    statusBox.textContent = 'Task ID tidak ditemukan pada URL.';
} else {
    taskIdDisplay.textContent = taskId;
    navTaskLabel.textContent = `Job #${taskId.slice(0, 8)}`;
    document.title = `Job ${taskId.slice(0, 8)} - Automasi Braille V2`;
    pollStatus(taskId);
    pollingTimer = setInterval(() => pollStatus(taskId), 3000);
}