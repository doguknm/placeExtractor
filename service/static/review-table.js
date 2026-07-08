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
        <td colspan="10" class="table-placeholder">No active review session. Upload a file first.</td>
      </tr>
    `;
    approveButton.disabled = true;
    suggestRulesButton.disabled = true;
    return;
  }

  // Column definitions mapping column order to draft property paths
  const columns = [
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

  state.drafts.forEach(draft => {
    const tr = document.createElement('tr');
    
    columns.forEach(col => {
      const td = document.createElement('td');
      td.contentEditable = 'true';
      td.setAttribute('data-draft-id', draft.id);
      td.setAttribute('data-field', col.path);
      td.setAttribute('tabindex', '0');
      
      const rawVal = getNestedValue(draft.current, col.path);
      let displayVal = '';
      
      if (col.type === 'keywords' && Array.isArray(rawVal)) {
        displayVal = rawVal.join(', ');
      } else if (rawVal !== null && rawVal !== undefined) {
        displayVal = String(rawVal);
      }
      
      td.textContent = displayVal;

      // Add visual diff style if it has changed from original candidate
      if (checkIsEdited(draft.original, draft.current, col.path)) {
        td.classList.add('edited-cell');
      }

      tr.appendChild(td);
    });

    tbody.appendChild(tr);
  });

  // Enable/disable buttons based on active session and edits state
  approveButton.disabled = false;
  updateButtonsState();
}

function updateButtonsState() {
  const suggestRulesButton = document.getElementById('suggest-rules-button');
  suggestRulesButton.disabled = !hasEdits();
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

  renderReviewTable();
  
  // Hide warning notice if open
  document.getElementById('skipped-rules-notice').classList.add('hidden');
}

export function initReview() {
  const tbody = document.getElementById('review-table-body');
  const approveButton = document.getElementById('approve-button');
  const suggestRulesButton = document.getElementById('suggest-rules-button');

  // Wires capture focusout (blur doesn't bubble, but focusout does)
  tbody.addEventListener('focusout', handleCellBlur);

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
