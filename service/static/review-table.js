import * as api from './api.js';
import { state, showToast, switchTab } from './app.js';
import { fetchAndRenderRules } from './rules.js';

// Helper to access nested objects using dotted path strings
function getNestedValue(obj, path) {
  if (!obj) return null;
  return path.split('.').reduce((acc, part) => (acc ? acc[part] : null), obj);
}

// Helper to set nested object properties using dotted path strings
function setNestedValue(obj, path, value) {
  const parts = path.split('.');
  let current = obj;
  for (let i = 0; i < parts.length - 1; i++) {
    if (!current[parts[i]]) {
      current[parts[i]] = {};
    }
    current = current[parts[i]];
  }
  current[parts[parts.length - 1]] = value;
}

// Check if a field value in current differs from original
function checkIsEdited(original, current, path) {
  const origVal = getNestedValue(original, path);
  const currVal = getNestedValue(current, path);
  
  if (path === 'candidate.keywords') {
    const origStr = Array.isArray(origVal) ? origVal.join(', ') : '';
    const currStr = Array.isArray(currVal) ? currVal.join(', ') : '';
    return origStr !== currStr;
  }
  
  const val1 = origVal === undefined ? null : origVal;
  const val2 = currVal === undefined ? null : currVal;
  return val1 !== val2;
}

// Check if the review session has any edits
function hasEdits() {
  if (!state.drafts || state.drafts.length === 0) return false;
  return state.drafts.some(draft => {
    // Compare candidates and resolutions
    return JSON.stringify(draft.original) !== JSON.stringify(draft.current);
  });
}

// Column definitions mapping column order to draft property paths
const COLUMNS = [
  { path: 'candidate.name', type: 'string' },
  { path: 'candidate.category_hint', type: 'string' },
  { path: 'candidate.keywords', type: 'keywords' },
  { path: 'candidate.user_comment', type: 'string' },
  { path: 'resolved_name', type: 'string' },
  { path: 'address', type: 'string' },
  { path: 'lat', type: 'number' },
  { path: 'lng', type: 'number' },
  { path: 'place_id', type: 'string' },
  { path: 'resolution_confidence', type: 'number' }
];

// Transient, non-persisted view state: reset on page reload and on
// clearReviewTableUI(). Never mutates state.drafts or its order.
let searchQuery = '';
let sortColumn = null;
let sortDirection = 'asc';

function columnDisplayValue(draft, col) {
  const rawVal = getNestedValue(draft.current, col.path);
  if (col.type === 'keywords' && Array.isArray(rawVal)) return rawVal.join(', ');
  return rawVal !== null && rawVal !== undefined ? String(rawVal) : '';
}

function draftMatchesSearch(draft, query) {
  if (!query) return true;
  const haystack = COLUMNS.map(col => columnDisplayValue(draft, col)).join(' ').toLowerCase();
  return haystack.includes(query.toLowerCase());
}

// Computes a filtered+sorted VIEW of state.drafts for rendering only.
// state.drafts itself is never reordered or filtered in place.
function getFilteredSortedDrafts() {
  let drafts = state.drafts.filter(draft => draftMatchesSearch(draft, searchQuery));

  if (sortColumn) {
    const col = COLUMNS.find(c => c.path === sortColumn);
    const direction = sortDirection === 'asc' ? 1 : -1;
    drafts = [...drafts].sort((a, b) => {
      const rawA = getNestedValue(a.current, sortColumn);
      const rawB = getNestedValue(b.current, sortColumn);
      let va, vb;
      if (col && col.type === 'number') {
        va = rawA === null || rawA === undefined || rawA === '' ? -Infinity : Number(rawA);
        vb = rawB === null || rawB === undefined || rawB === '' ? -Infinity : Number(rawB);
      } else {
        va = columnDisplayValue(a, col).toLowerCase();
        vb = columnDisplayValue(b, col).toLowerCase();
      }
      if (va < vb) return -1 * direction;
      if (va > vb) return 1 * direction;
      return 0;
    });
  }

  return drafts;
}

// Render drafts list into spreadsheet table
export function renderReviewTable() {
  const tbody = document.getElementById('review-table-body');
  const approveButton = document.getElementById('approve-button');
  const suggestRulesButton = document.getElementById('suggest-rules-button');

  // Update header session tags
  document.getElementById('info-job-id').textContent = state.jobId || 'None';
  document.getElementById('info-session-id').textContent = state.sessionId || 'None';
  document.getElementById('info-draft-count').textContent = state.drafts.length;

  tbody.innerHTML = '';

  if (state.drafts.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="12" class="table-placeholder">No active review session. Upload a file first.</td>
      </tr>
    `;
    approveButton.disabled = true;
    suggestRulesButton.disabled = true;
    updateBulkDeleteButtonState();
    return;
  }

  const visibleDrafts = getFilteredSortedDrafts();

  if (visibleDrafts.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="12" class="table-placeholder">No rows match your search.</td>
      </tr>
    `;
  }

  visibleDrafts.forEach(draft => {
    const tr = document.createElement('tr');
    const nameForLabel = getNestedValue(draft.current, 'candidate.name') || 'this place';

    const includeTd = document.createElement('td');
    const includeCheckbox = document.createElement('input');
    includeCheckbox.type = 'checkbox';
    includeCheckbox.checked = draft.included !== false;
    includeCheckbox.setAttribute('aria-label', `Include ${nameForLabel} in export`);
    includeCheckbox.addEventListener('change', () => handleIncludedToggle(draft, includeCheckbox));
    includeTd.appendChild(includeCheckbox);
    tr.appendChild(includeTd);

    COLUMNS.forEach(col => {
      const td = document.createElement('td');
      td.contentEditable = 'true';
      td.setAttribute('data-draft-id', draft.id);
      td.setAttribute('data-field', col.path);
      td.setAttribute('tabindex', '0');
      td.textContent = columnDisplayValue(draft, col);

      // Add visual diff style if it has changed from original candidate
      if (checkIsEdited(draft.original, draft.current, col.path)) {
        td.classList.add('edited-cell');
      }

      tr.appendChild(td);
    });

    const actionsTd = document.createElement('td');
    const deleteButton = document.createElement('button');
    deleteButton.type = 'button';
    deleteButton.className = 'btn-icon-delete';
    deleteButton.textContent = '🗑️';
    deleteButton.setAttribute('aria-label', `Delete row: ${nameForLabel}`);
    deleteButton.addEventListener('click', () => handleRowDelete(draft));
    actionsTd.appendChild(deleteButton);
    tr.appendChild(actionsTd);

    tbody.appendChild(tr);
  });

  // Enable/disable buttons based on active session and edits state
  approveButton.disabled = false;
  updateButtonsState();
  updateBulkDeleteButtonState();
}

function updateButtonsState() {
  const suggestRulesButton = document.getElementById('suggest-rules-button');
  suggestRulesButton.disabled = !hasEdits();
}

function updateBulkDeleteButtonState() {
  const bulkDeleteButton = document.getElementById('bulk-delete-button');
  if (!bulkDeleteButton) return;
  const anyChecked = state.drafts.some(draft => draft.included !== false);
  bulkDeleteButton.disabled = !anyChecked;
}

// Optimistic update with rollback, matching handleCellBlur's shape.
async function handleIncludedToggle(draft, checkbox) {
  const previous = draft.included !== false;
  const next = checkbox.checked;
  draft.included = next;
  updateBulkDeleteButtonState();
  try {
    await api.patchReviewIncluded(state.jobId, draft.id, next);
  } catch (err) {
    showToast(`Failed to update inclusion: ${err.message}`, 'danger');
    draft.included = previous;
    checkbox.checked = previous;
    updateBulkDeleteButtonState();
  }
}

async function handleRowDelete(draft) {
  const name = getNestedValue(draft.current, 'candidate.name') || 'this row';
  if (!window.confirm(`Delete "${name}"?`)) return;

  const index = state.drafts.findIndex(d => d.id === draft.id);
  if (index === -1) return;
  const [removed] = state.drafts.splice(index, 1);
  renderReviewTable();
  try {
    await api.deleteReviewDraft(state.jobId, draft.id);
    showToast('Row deleted.', 'success');
  } catch (err) {
    showToast(`Failed to delete row: ${err.message}`, 'danger');
    state.drafts.splice(index, 0, removed);
    renderReviewTable();
  }
}

async function handleBulkDelete() {
  const checkedDrafts = state.drafts.filter(draft => draft.included !== false);
  if (checkedDrafts.length === 0) return;
  if (!window.confirm(`Delete ${checkedDrafts.length} checked row(s)?`)) return;

  const checkedIds = checkedDrafts.map(draft => draft.id);
  const backup = state.drafts;
  state.drafts = state.drafts.filter(draft => !checkedIds.includes(draft.id));
  renderReviewTable();
  try {
    await api.bulkDeleteReviewDrafts(state.jobId, checkedIds);
    showToast(`${checkedIds.length} row(s) deleted.`, 'success');
  } catch (err) {
    showToast(`Bulk delete failed: ${err.message}`, 'danger');
    state.drafts = backup;
    renderReviewTable();
  }
}

// Inline spreadsheet blur event handler
async function handleCellBlur(e) {
  const td = e.target;
  if (!td || td.tagName !== 'TD' || !td.hasAttribute('data-field')) return;

  const draftId = td.getAttribute('data-draft-id');
  const field = td.getAttribute('data-field');
  const valueText = td.textContent.trim();

  // Find corresponding draft
  const draft = state.drafts.find(d => d.id === draftId);
  if (!draft) return;

  // Determine type and parse the input
  const isNumberField = ['lat', 'lng', 'resolution_confidence'].includes(field);
  const isKeywordsField = field === 'candidate.keywords';

  let parsedValue = null;
  if (valueText !== '') {
    if (isNumberField) {
      parsedValue = parseFloat(valueText);
      if (isNaN(parsedValue)) {
        showToast(`Invalid numeric format for field ${field}. Reverting.`, 'warning');
        // Revert cell text content immediately
        revertCellUI(td, draft, field);
        return;
      }
    } else if (isKeywordsField) {
      // Split on commas, trim, exclude empty values
      parsedValue = valueText
        .split(',')
        .map(k => k.trim())
        .filter(k => k !== '');
    } else {
      parsedValue = valueText;
    }
  } else {
    // If empty text, treat as null (except keywords which should be empty list)
    parsedValue = isKeywordsField ? [] : null;
  }

  // Compare with current loaded state to prevent redundant API calls
  const currentVal = getNestedValue(draft.current, field);
  const isEqual = isKeywordsField 
    ? (Array.isArray(currentVal) && currentVal.join(', ') === (Array.isArray(parsedValue) ? parsedValue.join(', ') : ''))
    : currentVal === parsedValue;

  if (isEqual) return;

  // Save backup for optimistic UI updates
  const originalBackupVal = getNestedValue(draft.current, field);

  // Optimistically update memory state and cell visual style
  setNestedValue(draft.current, field, parsedValue);
  
  if (checkIsEdited(draft.original, draft.current, field)) {
    td.classList.add('edited-cell');
  } else {
    td.classList.remove('edited-cell');
  }
  
  updateButtonsState();

  try {
    // Fire PATCH request
    await api.patchReview(state.jobId, draftId, field, parsedValue);
    showToast('Change saved', 'success');
  } catch (err) {
    showToast(`Failed to save edit: ${err.message}`, 'danger');
    
    // Rollback memory state and cell visual style
    setNestedValue(draft.current, field, originalBackupVal);
    revertCellUI(td, draft, field);
    updateButtonsState();
  }
}

// Revert cell UI presentation to current state
function revertCellUI(td, draft, field) {
  const val = getNestedValue(draft.current, field);
  if (field === 'candidate.keywords' && Array.isArray(val)) {
    td.textContent = val.join(', ');
  } else {
    td.textContent = val !== null && val !== undefined ? String(val) : '';
  }

  if (checkIsEdited(draft.original, draft.current, field)) {
    td.classList.add('edited-cell');
  } else {
    td.classList.remove('edited-cell');
  }
}

// Resets review state and table
export function clearReviewTableUI() {
  state.jobId = null;
  state.sessionId = null;
  state.drafts = [];

  localStorage.removeItem('place_extractor_job_id');
  localStorage.removeItem('place_extractor_session_id');

  searchQuery = '';
  sortColumn = null;
  sortDirection = 'asc';
  const searchInput = document.getElementById('review-search-input');
  if (searchInput) searchInput.value = '';
  document.querySelectorAll('#review-table th.sortable').forEach(th => {
    th.setAttribute('aria-sort', 'none');
    th.classList.remove('sort-asc', 'sort-desc');
  });

  renderReviewTable();

  // Hide warning notice if open
  document.getElementById('skipped-rules-notice').classList.add('hidden');
}

function initSearchInput() {
  const input = document.getElementById('review-search-input');
  input.addEventListener('input', () => {
    searchQuery = input.value.trim();
    renderReviewTable();
  });
}

function initSortableHeaders() {
  const headers = document.querySelectorAll('#review-table th.sortable');
  headers.forEach(th => {
    const key = th.getAttribute('data-sort-key');
    const activate = () => {
      sortDirection = sortColumn === key && sortDirection === 'asc' ? 'desc' : 'asc';
      sortColumn = key;
      headers.forEach(h => {
        h.setAttribute('aria-sort', 'none');
        h.classList.remove('sort-asc', 'sort-desc');
      });
      th.setAttribute('aria-sort', sortDirection === 'asc' ? 'ascending' : 'descending');
      th.classList.add(sortDirection === 'asc' ? 'sort-asc' : 'sort-desc');
      renderReviewTable();
    };
    th.addEventListener('click', activate);
    th.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        activate();
      }
    });
  });
}

export function initReview() {
  const tbody = document.getElementById('review-table-body');
  const approveButton = document.getElementById('approve-button');
  const suggestRulesButton = document.getElementById('suggest-rules-button');
  const bulkDeleteButton = document.getElementById('bulk-delete-button');

  // Wires capture focusout (blur doesn't bubble, but focusout does)
  tbody.addEventListener('focusout', handleCellBlur);

  initSearchInput();
  initSortableHeaders();
  bulkDeleteButton.addEventListener('click', handleBulkDelete);

  // Approve button event
  approveButton.addEventListener('click', async () => {
    if (!state.jobId) return;

    try {
      showToast('Approving session and preparing download...', 'info');
      const responseData = await api.approveJob(state.jobId);

      // Trigger download of finalized ExtractionResult JSON
      const blob = new Blob([JSON.stringify(responseData, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      
      const a = document.createElement('a');
      a.href = url;
      a.download = `extraction_result_${state.jobId}.json`;
      document.body.appendChild(a);
      a.click();
      
      document.body.removeChild(a);
      URL.revokeObjectURL(url);

      showToast('Approve successful! File downloaded.', 'success');
      
      // Clean up local states
      clearReviewTableUI();
      
      // Transition back to Ingest page
      switchTab('upload');
    } catch (err) {
      showToast(`Approval failed: ${err.message}`, 'danger');
    }
  });

  // Suggest Rules button event
  suggestRulesButton.addEventListener('click', async () => {
    if (!state.sessionId) return;

    try {
      showToast('Analyzing edits to propose rules...', 'info');
      const response = await api.suggestRules(state.sessionId);

      // Handle skipped count warning
      const skippedNotice = document.getElementById('skipped-rules-notice');
      if (response.skipped > 0) {
        skippedNotice.textContent = `${response.skipped} malformed LLM rule proposals were skipped.`;
        skippedNotice.classList.remove('hidden');
      } else {
        skippedNotice.classList.add('hidden');
      }

      showToast(`Rule suggestions loaded (${response.proposed.length} proposed).`, 'success');
      
      // Clear edits button since suggest is processed, refresh rules and swap tab
      switchTab('rules');
      await fetchAndRenderRules();
    } catch (err) {
      showToast(`Failed to suggest rules: ${err.message}`, 'danger');
    }
  });
}
