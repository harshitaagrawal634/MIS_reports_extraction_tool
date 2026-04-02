/**
 * MIS Data Extractor - Frontend Application
 */

// API Base URL
const API_BASE = '';

// State
let currentFileId = null;
let currentStartupId = null;
let currentResults = null;
let currentModalField = null;
let currentSheets = null;  // Track sheets used in last extraction

// =============================================
// Initialization
// =============================================

document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    initUploadZone();
    initFilters();
    refreshStats();
    loadStartups();
    checkAiStatus();
});

function initNavigation() {
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            const view = item.dataset.view;
            switchView(view);

            // Update active state
            document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
            item.classList.add('active');
        });
    });
}

function switchView(viewName) {
    // Hide all views
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));

    // Show selected view
    const view = document.getElementById(`${viewName}-view`);
    if (view) {
        view.classList.add('active');
    }

    // Update page title
    const titles = {
        'upload': 'Upload MIS Report',
        'results': 'Extraction Results',
        'startups': 'Startup Mappings',
        'schema': 'Field Schema'
    };
    document.getElementById('page-title').textContent = titles[viewName] || 'Dashboard';

    // Load view-specific data
    if (viewName === 'startups') loadStartups();
    if (viewName === 'schema') loadSchema();
}

// =============================================
// File Upload
// =============================================

function initUploadZone() {
    const zone = document.getElementById('upload-zone');
    const input = document.getElementById('file-input');

    zone.addEventListener('click', () => input.click());

    zone.addEventListener('dragover', (e) => {
        e.preventDefault();
        zone.classList.add('dragover');
    });

    zone.addEventListener('dragleave', () => {
        zone.classList.remove('dragover');
    });

    zone.addEventListener('drop', (e) => {
        e.preventDefault();
        zone.classList.remove('dragover');

        const files = e.dataTransfer.files;
        if (files.length > 0) {
            uploadFile(files[0]);
        }
    });

    input.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            uploadFile(e.target.files[0]);
        }
    });
}

async function uploadFile(file) {
    const formData = new FormData();
    formData.append('file', file);

    const startupId = document.getElementById('startup-select').value;
    const newStartupName = document.getElementById('new-startup-name').value;

    if (startupId) {
        formData.append('startup_id', startupId);
    }
    if (newStartupName) {
        formData.append('startup_name', newStartupName);
    }

    try {
        showToast('Uploading file...', 'info');

        const response = await fetch(`${API_BASE}/api/upload`, {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Upload failed');
        }

        const data = await response.json();
        currentFileId = data.file_id;
        currentStartupId = data.startup_id;

        showToast('File uploaded successfully!', 'success');
        displayAnalysisResults(data);

    } catch (error) {
        showToast(`Error: ${error.message}`, 'error');
    }
}

function displayAnalysisResults(data) {
    document.getElementById('uploaded-filename').textContent = data.filename;
    document.getElementById('uploaded-file-id').textContent = `ID: ${data.file_id}`;

    const sheetsList = document.getElementById('sheets-list');
    sheetsList.innerHTML = '';

    data.sheets.forEach((sheet, index) => {
        const div = document.createElement('div');
        div.className = `sheet-item ${sheet.has_financial_data ? 'has-financial' : ''}`;

        let fieldTags = '';
        if (sheet.detected_fields && sheet.detected_fields.length > 0) {
            fieldTags = `<div class="detected-fields">
                ${sheet.detected_fields.slice(0, 3).map(f => `<span class="field-tag">${f}</span>`).join('')}
                ${sheet.detected_fields.length > 3 ? `<span class="field-tag">+${sheet.detected_fields.length - 3}</span>` : ''}
            </div>`;
        }

        div.innerHTML = `
            <label class="sheet-checkbox">
                <input type="checkbox" class="sheet-select" value="${sheet.name}" data-sheet-name="${sheet.name}">
                <span class="checkmark"></span>
            </label>
            <div class="sheet-info">
                <div class="sheet-name">${sheet.name}</div>
                <div class="sheet-meta">${sheet.rows} rows × ${sheet.columns} cols</div>
                ${fieldTags}
            </div>
        `;

        sheetsList.appendChild(div);
    });

    document.getElementById('analysis-results').classList.remove('hidden');
}

// =============================================
// Data Extraction
// =============================================

async function runExtraction() {
    if (!currentFileId) {
        showToast('No file uploaded', 'error');
        return;
    }

    try {
        showToast('Extracting data...', 'info');

        // Collect selected sheets (if any)
        const selectedSheets = [];
        document.querySelectorAll('.sheet-select:checked').forEach(cb => {
            selectedSheets.push(cb.dataset.sheetName);
        });

        // Build URL with parameters
        let url = `${API_BASE}/api/extract/${currentFileId}`;
        const params = new URLSearchParams();

        if (currentStartupId) {
            params.append('startup_id', currentStartupId);
        }

        // Only pass sheets parameter if user selected specific sheets
        if (selectedSheets.length > 0) {
            params.append('sheets', selectedSheets.join(','));
        }

        if (params.toString()) {
            url += '?' + params.toString();
        }

        const response = await fetch(url, { method: 'POST' });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Extraction failed');
        }

        currentResults = await response.json();
        currentSheets = currentResults.sheets_processed || null;

        const sheetMsg = selectedSheets.length > 0
            ? `from ${selectedSheets.length} selected sheet(s)`
            : `from ${currentResults.sheets_processed.length} sheets`;
        showToast(`Extracted ${currentResults.total_fields_extracted} fields ${sheetMsg}!`, 'success');
        displayResults(currentResults);
        switchView('results');

        // Update nav
        document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
        document.querySelector('[data-view="results"]').classList.add('active');

    } catch (error) {
        showToast(`Error: ${error.message}`, 'error');
    }
}

function displayResults(results) {
    document.getElementById('results-file').textContent = results.filename;
    document.getElementById('results-count').textContent =
        `${results.total_fields_extracted} fields extracted from ${results.sheets_processed.length} sheets`;

    const tbody = document.getElementById('results-tbody');
    tbody.innerHTML = '';

    results.fields.forEach(field => {
        const tr = document.createElement('tr');
        tr.dataset.category = field.category;
        tr.dataset.fieldName = field.field_name;

        const confidenceClass = field.confidence_level;
        const confidenceEmoji = field.confidence >= 0.9 ? '✅' : (field.confidence >= 0.6 ? '🔶' : '⚠️');

        const latestValue = field.latest_value !== null
            ? formatNumber(field.latest_value)
            : '-';

        tr.innerHTML = `
            <td>
                <div class="field-name">${field.field_name}</div>
                <span class="category-badge ${field.category}">${field.category}</span>
            </td>
            <td>${field.label_found}</td>
            <td class="location-cell">${field.location}</td>
            <td>
                <span class="confidence-badge ${confidenceClass} ${field.is_confirmed ? 'confirmed-badge' : ''}">
                    ${field.is_confirmed ? '✓ Confirmed' : `${confidenceEmoji} ${Math.round(field.confidence * 100)}%`}
                </span>
            </td>
            <td class="value-cell">${latestValue}</td>
            <td>
                <div class="action-btns">
                    <button class="action-btn view" onclick="viewFieldDetails('${field.field_name}')" title="View Details">👁️</button>
                    ${!field.is_confirmed ? `
                        <button class="action-btn confirm" onclick="quickConfirm('${field.field_name}')" title="Confirm">✓</button>
                        <button class="action-btn reject" onclick="openRejectModal('${field.field_name}')" title="Wrong">✗</button>
                    ` : `
                        <button class="action-btn reject" onclick="unconfirmField('${field.field_name}')" title="Undo Confirm">↩</button>
                    `}
                </div>
            </td>
        `;

        tbody.appendChild(tr);
    });

    // Also render month view
    displayMonthWiseResults(results);
}

// =============================================
// Month View Toggle & Display
// =============================================

function switchResultsView(mode) {
    // Update toggle buttons
    document.querySelectorAll('.toggle-btn').forEach(btn => {
        btn.classList.remove('active');
        if (btn.dataset.viewMode === mode) {
            btn.classList.add('active');
        }
    });

    // Toggle views
    const fieldView = document.getElementById('field-view-content');
    const monthView = document.getElementById('month-view-content');

    if (mode === 'month') {
        fieldView.classList.add('hidden');
        monthView.classList.remove('hidden');
    } else {
        fieldView.classList.remove('hidden');
        monthView.classList.add('hidden');
    }
}

function displayMonthWiseResults(results) {
    if (!results || !results.fields || results.fields.length === 0) return;

    // Collect all unique periods across all fields
    const allPeriods = new Set();
    results.fields.forEach(field => {
        if (field.values) {
            field.values.forEach(v => {
                if (v.period) allPeriods.add(v.period);
            });
        }
    });

    // Sort periods chronologically
    const periods = Array.from(allPeriods).sort((a, b) => {
        // Try to parse and sort chronologically
        return a.localeCompare(b);
    });

    if (periods.length === 0) {
        document.getElementById('month-table-body').innerHTML = `
            <tr><td colspan="2" style="text-align: center; padding: 40px; color: var(--text-muted);">
                No time series data found in the extracted fields.
            </td></tr>
        `;
        return;
    }

    // Build table header with fields as columns
    const thead = document.getElementById('month-table-head');
    thead.innerHTML = `
        <tr>
            <th>Month/Period</th>
            ${results.fields.map(f => `<th title="${f.field_name}">${f.field_name}</th>`).join('')}
        </tr>
    `;

    // Build table body with months as rows
    const tbody = document.getElementById('month-table-body');
    tbody.innerHTML = '';

    periods.forEach(period => {
        const tr = document.createElement('tr');

        // Period cell (first column - sticky)
        let rowHtml = `<td class="month-row">${period}</td>`;

        // Value cells for each field
        results.fields.forEach(field => {
            const valueObj = field.values ? field.values.find(v => v.period === period) : null;
            const value = valueObj ? valueObj.value : null;

            let cellClass = 'month-value';
            let displayValue = '-';

            if (value !== null && value !== undefined) {
                displayValue = formatNumber(value);
                if (value > 0) cellClass += ' positive';
                else if (value < 0) cellClass += ' negative';
            } else {
                cellClass += ' empty';
            }

            rowHtml += `<td class="${cellClass}">${displayValue}</td>`;
        });

        tr.innerHTML = rowHtml;
        tbody.appendChild(tr);
    });
}

// =============================================
// Field Details Modal
// =============================================

function viewFieldDetails(fieldName) {
    const field = currentResults.fields.find(f => f.field_name === fieldName);
    if (!field) return;

    currentModalField = field;

    document.getElementById('modal-field-name').textContent = field.field_name;
    document.getElementById('modal-label').textContent = field.label_found;
    document.getElementById('modal-location').textContent = field.location;

    const confText = field.is_confirmed
        ? '✓ Confirmed by user'
        : `${Math.round(field.confidence * 100)}% (${field.confidence_level})`;
    document.getElementById('modal-confidence').textContent = confText;

    // Render mini chart
    const chart = document.getElementById('values-chart');
    chart.innerHTML = '';

    if (field.values && field.values.length > 0) {
        const values = field.values.map(v => v.value || 0);
        const maxVal = Math.max(...values);

        values.forEach(val => {
            const bar = document.createElement('div');
            bar.className = 'chart-bar';
            bar.style.height = maxVal > 0 ? `${(val / maxVal) * 100}%` : '0%';
            chart.appendChild(bar);
        });
    }

    // Render values table
    const valuesTbody = document.getElementById('modal-values-tbody');
    valuesTbody.innerHTML = '';

    if (field.values) {
        field.values.forEach(v => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${v.period}</td>
                <td class="value-cell">${v.value !== null ? formatNumber(v.value) : '-'}</td>
                <td class="location-cell">${v.location || '-'}</td>
            `;
            valuesTbody.appendChild(tr);
        });
    }

    document.getElementById('field-detail-modal').classList.remove('hidden');
}

function closeModal() {
    document.getElementById('field-detail-modal').classList.add('hidden');
    currentModalField = null;
}

// =============================================
// Feedback (Confirm/Reject)
// =============================================

async function confirmField() {
    if (!currentModalField || !currentFileId) {
        showToast('No field selected or no file uploaded', 'error');
        return;
    }

    // Get or create startup ID
    let startupId = currentStartupId;
    if (!startupId) {
        // Auto-generate from the filename
        if (currentResults && currentResults.filename) {
            startupId = currentResults.filename
                .replace(/[_\-\s]?MIS[_\-\s]?/gi, '')
                .replace(/[_\-\s]?Example[_\-\s]?/gi, '')
                .replace(/\(\d+\)/g, '')
                .replace(/\.xlsx?$/i, '')
                .replace(/[^a-zA-Z0-9]/g, '_')
                .replace(/_+/g, '_')
                .replace(/^_|_$/g, '')
                .toLowerCase();
        }
        if (!startupId) {
            startupId = prompt('Enter a startup ID for this mapping (e.g., "startup_a", "startup_b"):');
        }
        if (!startupId) {
            showToast('Startup ID is required to save mappings', 'warning');
            return;
        }
        currentStartupId = startupId;
    }

    const field = currentModalField;
    const formData = new FormData();
    formData.append('file_id', currentFileId);
    formData.append('field_name', field.field_name);
    formData.append('startup_id', startupId);
    formData.append('sheet', field.sheet || '');
    formData.append('row', field.row || 0);
    formData.append('label_column', field.column || '');
    formData.append('label_text', field.label_found || '');

    // Extract value columns from values
    if (field.values && field.values.length > 0) {
        const valueCols = field.values
            .filter(v => v.location)
            .map(v => {
                const loc = v.location || '';
                const afterBang = loc.split('!')[1] || loc;
                return afterBang.replace(/\d+/g, '') || '';
            })
            .filter(c => c);
        formData.append('value_columns', [...new Set(valueCols)].join(','));
    }

    try {
        showToast(`Confirming "${field.field_name}"...`, 'info');

        const response = await fetch(`${API_BASE}/api/feedback/confirm`, {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            throw new Error(errData.detail || `Server error (${response.status})`);
        }

        showToast(`✅ Confirmed mapping for "${field.field_name}"`, 'success');

        // Update UI
        field.is_confirmed = true;
        displayResults(currentResults);
        closeModal();
        refreshStats();

    } catch (error) {
        console.error('Confirm failed:', error);
        showToast(`Failed to confirm: ${error.message}`, 'error');
    }
}

async function quickConfirm(fieldName) {
    const field = currentResults.fields.find(f => f.field_name === fieldName);
    if (!field) return;

    currentModalField = field;
    await confirmField();
}

function rejectField() {
    // Close the detail modal and open the cell selector
    const field = currentModalField;
    if (!field) {
        showToast('No field selected', 'error');
        return;
    }
    closeModal();
    openCellSelector(field);
}

// =============================================
// Interactive Cell Selector
// =============================================

let cellSelectorField = null;  // The field being corrected
let cellSelectorSheet = null;  // Current sheet being viewed
let selectedCell = null;       // {sheet, row, column, columnIndex, cellText}

function openCellSelector(field) {
    cellSelectorField = field;
    selectedCell = null;

    // Set title
    document.getElementById('cell-selector-title').textContent =
        `Select Correct Cell for: ${field.field_name}`;
    document.getElementById('cell-selector-subtitle').textContent =
        `Currently mapped to "${field.label_found}" at ${field.location}. Click the correct label cell below.`;

    // Reset selection UI
    document.getElementById('selection-status').textContent = 'No cell selected — click a cell in the spreadsheet';
    const submitBtn = document.getElementById('submit-cell-selection');
    submitBtn.disabled = true;
    submitBtn.textContent = 'Use This Cell';

    // Show modal
    document.getElementById('cell-selector-modal').classList.remove('hidden');

    // Load sheet data — default to the sheet where the field was found
    const defaultSheet = field.sheet || null;
    loadSheetData(defaultSheet);
}

function closeCellSelector() {
    document.getElementById('cell-selector-modal').classList.add('hidden');
    cellSelectorField = null;
    selectedCell = null;
}

async function loadSheetData(sheetName) {
    if (!currentFileId) return;

    const loading = document.getElementById('spreadsheet-loading');
    const table = document.getElementById('spreadsheet-table');
    loading.classList.add('visible');
    table.style.display = 'none';

    try {
        let url = `${API_BASE}/api/files/${currentFileId}/sheet-data`;
        if (sheetName) {
            url += `?sheet=${encodeURIComponent(sheetName)}`;
        }

        const response = await fetch(url);
        if (!response.ok) {
            throw new Error('Failed to load sheet data');
        }

        const data = await response.json();
        cellSelectorSheet = data.sheet;

        // Only show sheets that were selected for extraction
        let visibleSheets = data.sheets;
        if (currentSheets && currentSheets.length > 0) {
            visibleSheets = data.sheets.filter(s => currentSheets.includes(s));
            // If none match (shouldn't happen), fall back to all
            if (visibleSheets.length === 0) visibleSheets = data.sheets;
        }

        // Render sheet tabs
        renderSheetTabs(visibleSheets, data.sheet);

        // Render spreadsheet grid
        renderSpreadsheet(data);

        loading.classList.remove('visible');
        table.style.display = '';

    } catch (error) {
        console.error('Failed to load sheet data:', error);
        loading.textContent = `Error: ${error.message}`;
        loading.classList.add('visible');
    }
}

function renderSheetTabs(sheets, activeSheet) {
    const tabsContainer = document.getElementById('sheet-tabs');
    tabsContainer.innerHTML = '';

    sheets.forEach(name => {
        const btn = document.createElement('button');
        btn.className = `sheet-tab ${name === activeSheet ? 'active' : ''}`;
        btn.textContent = name;
        btn.onclick = () => loadSheetData(name);
        tabsContainer.appendChild(btn);
    });
}

function renderSpreadsheet(data) {
    const thead = document.getElementById('spreadsheet-thead');
    const tbody = document.getElementById('spreadsheet-tbody');

    // Determine the wrong cell location to highlight
    let wrongSheet = null, wrongRow = null, wrongCol = null;
    if (cellSelectorField) {
        wrongSheet = cellSelectorField.sheet;
        wrongRow = cellSelectorField.row;
        wrongCol = cellSelectorField.column;
    }

    // Header row: corner + column letters
    let headerHtml = '<tr><th class="corner-header"></th>';
    data.columns.forEach(col => {
        headerHtml += `<th>${col}</th>`;
    });
    headerHtml += '</tr>';
    thead.innerHTML = headerHtml;

    // Data rows
    tbody.innerHTML = '';
    data.rows.forEach((rowData, rowIdx) => {
        const rowNum = rowIdx + 1;
        const tr = document.createElement('tr');

        // Row number cell (sticky)
        let rowHtml = `<td class="row-num">${rowNum}</td>`;

        // Data cells
        rowData.forEach((cellVal, colIdx) => {
            const colLetter = data.columns[colIdx];
            const isWrong = data.sheet === wrongSheet &&
                rowNum === wrongRow &&
                colLetter === wrongCol;
            const isSelected = selectedCell &&
                selectedCell.sheet === data.sheet &&
                selectedCell.row === rowNum &&
                selectedCell.column === colLetter;

            const isEmpty = cellVal === '' || cellVal === null || cellVal === undefined;
            const isNumber = typeof cellVal === 'number';

            let classes = 'cell-data';
            if (isWrong) classes += ' cell-wrong';
            if (isSelected) classes += ' cell-selected';
            if (isEmpty) classes += ' cell-empty';
            if (isNumber) classes += ' cell-number';

            const displayVal = isEmpty ? '' :
                (isNumber ? formatCellNumber(cellVal) : escapeHtml(String(cellVal)));

            rowHtml += `<td class="${classes}" 
                data-sheet="${data.sheet}" 
                data-row="${rowNum}" 
                data-col="${colLetter}" 
                data-col-index="${colIdx + 1}"
                data-text="${escapeAttr(String(cellVal || ''))}"
                onclick="selectCell(this)"
                title="${colLetter}${rowNum}: ${escapeAttr(String(cellVal || '(empty)'))}"
            >${displayVal}</td>`;
        });

        tr.innerHTML = rowHtml;
        tbody.appendChild(tr);
    });
}

function selectCell(td) {
    // Remove previous selection
    document.querySelectorAll('.spreadsheet-table td.cell-selected').forEach(el => {
        el.classList.remove('cell-selected');
    });

    // Set new selection
    td.classList.add('cell-selected');

    selectedCell = {
        sheet: td.dataset.sheet,
        row: parseInt(td.dataset.row),
        column: td.dataset.col,
        columnIndex: parseInt(td.dataset.colIndex),
        cellText: td.dataset.text
    };

    // Update UI
    const ref = `${selectedCell.sheet}!${selectedCell.column}${selectedCell.row}`;
    const text = selectedCell.cellText || '(empty)';
    document.getElementById('selection-status').innerHTML =
        `Selected: <span class="selected-cell-ref">${ref}</span> — "${text}"`;
    document.getElementById('submit-cell-selection').disabled = false;
}

async function submitCellSelection() {
    console.log('submitCellSelection called', { selectedCell, cellSelectorField, currentFileId });

    if (!selectedCell || !cellSelectorField || !currentFileId) {
        console.error('Missing data:', { selectedCell, cellSelectorField, currentFileId });
        showToast('Missing selection data. Please select a cell first.', 'error');
        return;
    }

    // Save to local vars immediately (closeCellSelector nulls the globals)
    const fieldName = cellSelectorField.field_name;
    const cellRef = `${selectedCell.sheet}!${selectedCell.column}${selectedCell.row}`;
    const cellData = { ...selectedCell };

    // Disable button to prevent double-click
    const submitBtn = document.getElementById('submit-cell-selection');
    submitBtn.disabled = true;
    submitBtn.textContent = 'Submitting...';

    let startupId = currentStartupId;
    if (!startupId) {
        startupId = autoGenerateStartupId();
        if (!startupId) {
            showToast('Startup ID is required. Could not auto-detect from filename.', 'warning');
            submitBtn.disabled = false;
            submitBtn.textContent = 'Use This Cell';
            return;
        }
        currentStartupId = startupId;
    }

    try {
        const formData = new FormData();
        formData.append('file_id', currentFileId);
        formData.append('field_name', fieldName);
        formData.append('startup_id', startupId);
        formData.append('correct_sheet', cellData.sheet);
        formData.append('correct_row', String(cellData.row));
        formData.append('correct_label_column', cellData.column);
        formData.append('correct_label_text', cellData.cellText || '');

        const response = await fetch(`${API_BASE}/api/feedback/reject`, {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            const errText = await response.text();
            console.error('Server error:', errText);
            let detail = 'Unknown server error';
            try { detail = JSON.parse(errText).detail || detail; } catch (e) { }
            throw new Error(detail);
        }

        const data = await response.json();

        if (data.corrected) {
            showToast(`Corrected mapping for "${fieldName}" → ${cellRef}`, 'success');
        } else {
            showToast(`Rejected mapping for "${fieldName}"`, 'warning');
        }

        closeCellSelector();
        refreshStats();

        // Re-extract to update the results table with the corrected mapping
        if (data.corrected && currentFileId) {
            try {
                showToast('Re-extracting with corrected mapping...', 'info');
                let url = `${API_BASE}/api/extract/${currentFileId}`;
                const params = new URLSearchParams();
                if (currentStartupId) params.append('startup_id', currentStartupId);
                if (currentSheets && currentSheets.length > 0) params.append('sheets', currentSheets.join(','));
                if (params.toString()) url += '?' + params.toString();

                const reExtractResp = await fetch(url, { method: 'POST' });
                if (reExtractResp.ok) {
                    currentResults = await reExtractResp.json();
                    displayResults(currentResults);
                    showToast(`Updated! ${currentResults.total_fields_extracted} fields re-extracted.`, 'success');
                }
            } catch (reErr) {
                console.warn('Re-extraction failed:', reErr);
            }
        }

    } catch (error) {
        console.error('Correction failed:', error);
        showToast(`Failed: ${error.message}`, 'error');
        submitBtn.disabled = false;
        submitBtn.textContent = 'Use This Cell';
    }
}

function autoGenerateStartupId() {
    if (currentResults && currentResults.filename) {
        let id = currentResults.filename
            .replace(/[_\-\s]?MIS[_\-\s]?/gi, '')
            .replace(/[_\-\s]?Example[_\-\s]?/gi, '')
            .replace(/\(\d+\)/g, '')
            .replace(/\.xlsx?$/i, '')
            .replace(/[^a-zA-Z0-9]/g, '_')
            .replace(/_+/g, '_')
            .replace(/^_|_$/g, '')
            .toLowerCase();
        console.log('Auto-generated startup ID:', id, 'from filename:', currentResults.filename);
        if (id) return id;
    }
    // Fallback — try prompt but handle cancellation
    const id = prompt('Enter a startup ID for this mapping (e.g., "startup_a", "startup_b"):');
    return id ? id.trim().toLowerCase() : null;
}

function formatCellNumber(num) {
    // Format numbers with Indian comma notation to match Excel display
    if (Number.isInteger(num)) {
        return num.toLocaleString('en-IN');
    }
    // For decimals: if small, show as-is; if large, show with Indian commas
    if (Math.abs(num) >= 1000) {
        return num.toLocaleString('en-IN', { maximumFractionDigits: 2 });
    }
    // Small decimals — show up to 2 decimal places
    return parseFloat(num.toFixed(2)).toString();
}

function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

function escapeAttr(str) {
    return str.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function openRejectModal(fieldName) {
    const field = currentResults.fields.find(f => f.field_name === fieldName);
    if (!field) return;
    currentModalField = field;
    openCellSelector(field);
}

async function confirmAllHigh() {
    if (!currentResults || !currentResults.fields) return;

    const highConfFields = currentResults.fields.filter(
        f => f.confidence >= 0.9 && !f.is_confirmed
    );

    if (highConfFields.length === 0) {
        showToast('No high-confidence fields to confirm', 'info');
        return;
    }

    let startupId = currentStartupId;
    if (!startupId) {
        startupId = prompt('Enter a startup ID for these mappings:');
        if (!startupId) return;
        currentStartupId = startupId;
    }

    showToast(`Confirming ${highConfFields.length} fields...`, 'info');

    let confirmed = 0;
    for (const field of highConfFields) {
        currentModalField = field;
        try {
            await confirmFieldSilent(field, startupId);
            confirmed++;
            field.is_confirmed = true;
        } catch (e) {
            console.error(`Failed to confirm ${field.field_name}:`, e);
        }
    }

    displayResults(currentResults);
    refreshStats();
    showToast(`Confirmed ${confirmed} fields!`, 'success');
}

async function confirmFieldSilent(field, startupId) {
    const formData = new FormData();
    formData.append('file_id', currentFileId);
    formData.append('field_name', field.field_name);
    formData.append('startup_id', startupId);
    formData.append('sheet', field.sheet);
    formData.append('row', field.row);
    formData.append('label_column', field.column);
    formData.append('label_text', field.label_found);

    const response = await fetch(`${API_BASE}/api/feedback/confirm`, {
        method: 'POST',
        body: formData
    });

    if (!response.ok) throw new Error('Failed to confirm');
}

// =============================================
// Filters
// =============================================

function initFilters() {
    document.querySelectorAll('.filter-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            const filter = btn.dataset.filter;
            filterResults(filter);
        });
    });
}

function filterResults(category) {
    const rows = document.querySelectorAll('#results-tbody tr');

    rows.forEach(row => {
        if (category === 'all' || row.dataset.category === category) {
            row.style.display = '';
        } else {
            row.style.display = 'none';
        }
    });
}

// =============================================
// Export
// =============================================

async function exportData(format) {
    if (!currentFileId) {
        showToast('No extraction results to export', 'error');
        return;
    }

    try {
        const response = await fetch(
            `${API_BASE}/api/export/${currentFileId}?format=${format}`
        );

        if (!response.ok) throw new Error('Export failed');

        const data = await response.json();

        if (format === 'json') {
            // Download as JSON file
            const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
            downloadBlob(blob, `${currentFileId}_export.json`);
        } else if (format === 'csv') {
            // Download as CSV file
            const blob = new Blob([data.content], { type: 'text/csv' });
            downloadBlob(blob, data.filename);
        }

        showToast(`Exported as ${format.toUpperCase()}`, 'success');

    } catch (error) {
        showToast(`Export error: ${error.message}`, 'error');
    }
}

function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

// =============================================
// Startups View
// =============================================

async function loadStartups() {
    try {
        const response = await fetch(`${API_BASE}/api/startups`);
        if (!response.ok) return;

        const startups = await response.json();
        const grid = document.getElementById('startups-grid');
        const select = document.getElementById('startup-select');

        grid.innerHTML = '';

        // Update select dropdown
        select.innerHTML = '<option value="">-- Auto-detect or New --</option>';

        if (startups.length === 0) {
            grid.innerHTML = `
                <div class="startup-card">
                    <h4>No startups yet</h4>
                    <p style="color: var(--text-muted)">Upload an Excel file and confirm mappings to create your first startup profile.</p>
                </div>
            `;
            return;
        }

        startups.forEach(startup => {
            // Add to dropdown
            const option = document.createElement('option');
            option.value = startup.startup_id;
            option.textContent = startup.startup_name || startup.startup_id;
            select.appendChild(option);

            // Add card
            const card = document.createElement('div');
            card.className = 'startup-card';

            const accuracy = startup.accuracy ? `${Math.round(startup.accuracy * 100)}%` : '-';
            const fieldsList = startup.fields_mapped ?
                startup.fields_mapped.slice(0, 6).map(f => `<span class="field-tag">${f}</span>`).join('') : '';

            card.innerHTML = `
                <h4>${startup.startup_name || startup.startup_id}</h4>
                <div class="startup-stats">
                    <div class="startup-stat">
                        <div class="value">${startup.total_mappings || 0}</div>
                        <div class="label">Mappings</div>
                    </div>
                    <div class="startup-stat">
                        <div class="value">${startup.total_uses || 0}</div>
                        <div class="label">Uses</div>
                    </div>
                    <div class="startup-stat">
                        <div class="value">${accuracy}</div>
                        <div class="label">Accuracy</div>
                    </div>
                    <div class="startup-stat">
                        <div class="value">${startup.file_patterns ? startup.file_patterns.length : 0}</div>
                        <div class="label">Patterns</div>
                    </div>
                </div>
                <div class="startup-fields">${fieldsList}</div>
            `;

            grid.appendChild(card);
        });

    } catch (error) {
        console.error('Failed to load startups:', error);
    }
}

// =============================================
// Schema View
// =============================================

async function loadSchema() {
    try {
        const response = await fetch(`${API_BASE}/api/schema`);
        if (!response.ok) return;

        const schema = await response.json();
        const container = document.getElementById('schema-categories');
        container.innerHTML = '';

        const categoryEmojis = {
            'income': '💰',
            'profit': '📈',
            'expense': '💸',
            'cashflow': '💵',
            'asset': '🏦',
            'liability': '📋'
        };

        // Group fields by category
        const byCategory = {};
        schema.fields.forEach(field => {
            if (!byCategory[field.category]) {
                byCategory[field.category] = [];
            }
            byCategory[field.category].push(field);
        });

        Object.entries(byCategory).forEach(([category, fields]) => {
            const card = document.createElement('div');
            card.className = 'schema-category';

            const emoji = categoryEmojis[category] || '📊';

            card.innerHTML = `
                <h4>${emoji} ${category}</h4>
                <div class="schema-fields">
                    ${fields.map(f => `
                        <div class="schema-field">
                            <div class="name">${f.name}</div>
                            <div class="aliases">${f.aliases.slice(0, 4).join(', ')}${f.aliases.length > 4 ? '...' : ''}</div>
                        </div>
                    `).join('')}
                </div>
            `;

            container.appendChild(card);
        });

    } catch (error) {
        console.error('Failed to load schema:', error);
    }
}

// =============================================
// Stats
// =============================================

async function refreshStats() {
    try {
        const response = await fetch(`${API_BASE}/api/stats`);
        if (!response.ok) return;

        const stats = await response.json();

        document.getElementById('stat-startups').textContent = stats.total_startups || 0;
        document.getElementById('stat-mappings').textContent = stats.total_mappings || 0;
        document.getElementById('stat-accuracy').textContent =
            stats.global_accuracy ? `${Math.round(stats.global_accuracy * 100)}%` : '-';

    } catch (error) {
        console.error('Failed to load stats:', error);
    }
}

// =============================================
// Utilities
// =============================================

function formatNumber(num) {
    if (num === null || num === undefined) return '-';

    const absNum = Math.abs(num);

    // Format in Indian numbering for lakhs/crores
    if (absNum >= 10000000) {
        return `₹${(num / 10000000).toFixed(2)} Cr`;
    } else if (absNum >= 100000) {
        return `₹${(num / 100000).toFixed(2)} L`;
    } else if (absNum >= 1000) {
        return `₹${(num / 1000).toFixed(1)}K`;
    }

    return `₹${num.toLocaleString('en-IN')}`;
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;

    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '0';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

// Close modal on outside click
document.addEventListener('click', (e) => {
    const modal = document.getElementById('field-detail-modal');
    if (e.target === modal) {
        closeModal();
    }
    const cellModal = document.getElementById('cell-selector-modal');
    if (e.target === cellModal) {
        closeCellSelector();
    }
});

// Keyboard shortcuts
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        const cellModal = document.getElementById('cell-selector-modal');
        if (!cellModal.classList.contains('hidden')) {
            closeCellSelector();
        } else {
            closeModal();
        }
    }
});

// =============================================
// AI Integration
// =============================================

async function checkAiStatus() {
    try {
        const response = await fetch(`${API_BASE}/api/ai/status`);
        const data = await response.json();
        updateAiBadge(data.available);
    } catch (e) {
        console.warn('Could not check AI status:', e);
    }
}

function updateAiBadge(available) {
    const badge = document.getElementById('ai-status-badge');
    if (!badge) return;
    if (available) {
        badge.className = 'ai-badge ai-on';
        badge.textContent = 'AI Active';
    } else {
        badge.className = 'ai-badge ai-off';
        badge.textContent = 'AI Off';
    }
}

async function saveApiKey() {
    const input = document.getElementById('gemini-api-key');
    const key = input.value.trim();
    if (!key) {
        showToast('Please enter a Gemini API key', 'warning');
        return;
    }
    try {
        const formData = new FormData();
        formData.append('api_key', key);
        const response = await fetch(`${API_BASE}/api/ai/key`, {
            method: 'POST',
            body: formData
        });
        const data = await response.json();
        if (data.success) {
            showToast('API key saved! AI extraction is now active.', 'success');
            updateAiBadge(data.available);
            input.value = '';
        } else {
            showToast('Failed to save API key', 'error');
        }
    } catch (e) {
        showToast(`Error saving key: ${e.message}`, 'error');
    }
}

async function unconfirmField(fieldName) {
    if (!currentStartupId) {
        showToast('No startup associated — nothing to undo', 'warning');
        return;
    }

    try {
        const formData = new FormData();
        formData.append('field_name', fieldName);
        formData.append('startup_id', currentStartupId);

        const response = await fetch(`${API_BASE}/api/feedback/unconfirm`, {
            method: 'POST',
            body: formData
        });
        const data = await response.json();

        if (data.success) {
            showToast(`Removed saved mapping for "${fieldName}"`, 'success');
        } else {
            showToast(`Mapping already removed for "${fieldName}"`, 'info');
        }

        // Always re-extract to refresh the UI with current state
        if (currentFileId) {
            showToast('Re-extracting...', 'info');
            let reUrl = `${API_BASE}/api/extract/${currentFileId}`;
            const reParams = new URLSearchParams();
            if (currentStartupId) reParams.append('startup_id', currentStartupId);
            if (currentSheets && currentSheets.length > 0) reParams.append('sheets', currentSheets.join(','));
            if (reParams.toString()) reUrl += '?' + reParams.toString();
            const extractResp = await fetch(reUrl, { method: 'POST' });
            if (extractResp.ok) {
                const extractData = await extractResp.json();
                currentResults = extractData;
                displayResults(extractData);
                showToast('Results refreshed', 'success');
            }
        }
    } catch (e) {
        showToast(`Error: ${e.message}`, 'error');
    }
}
