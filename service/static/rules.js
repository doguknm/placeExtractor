import * as api from './api.js';
import { state, showToast } from './app.js';

export function initRules() {
  const filterSelect = document.getElementById('rules-filter-select');
  const addRuleForm = document.getElementById('add-rule-form');
  const actionSelect = document.getElementById('rule-action-select');
  const fieldSelect = document.getElementById('rule-field-select');
  const valueInput = document.getElementById('rule-value-input');
  const valueLabel = document.getElementById('rule-value-label');
  const valueHelp = document.getElementById('rule-value-help');

  // Wires filter status change event
  filterSelect.addEventListener('change', () => {
    fetchAndRenderRules();
  });

  // Client-side pairing validation: set_category→category_hint, add_keyword→keywords, boost_confidence→resolution_confidence
  actionSelect.addEventListener('change', () => {
    const action = actionSelect.value;
    if (action === 'set_category') {
      fieldSelect.value = 'category_hint';
      valueInput.placeholder = 'e.g. Restaurant';
      valueInput.required = true;
      valueLabel.textContent = 'Category Value';
      valueHelp.textContent = 'Category to assign to matching places.';
    } else if (action === 'add_keyword') {
      fieldSelect.value = 'keywords';
      valueInput.placeholder = 'e.g. vegan';
      valueInput.required = true;
      valueLabel.textContent = 'Keyword to Add';
      valueHelp.textContent = 'Keyword tag appended to matching places.';
    } else if (action === 'boost_confidence') {
      fieldSelect.value = 'resolution_confidence';
      valueInput.placeholder = 'e.g. 0.15';
      valueInput.required = true;
      valueLabel.textContent = 'Confidence Boost Amount';
      valueHelp.textContent = 'Amount to increment resolution confidence (0.0 to 1.0).';
    }
  });

  // Trigger initial change to lock state
  actionSelect.dispatchEvent(new Event('change'));

  // Wires add rule form submit
  addRuleForm.addEventListener('submit', async (e) => {
    e.preventDefault();

    const rule_type = document.getElementById('rule-type-select').value;
    const pattern = document.getElementById('rule-pattern-input').value.trim();
    const action = actionSelect.value;
    const field = fieldSelect.value;
    const value = valueInput.value.trim();

    // Client-side validation checks
    if (!pattern) {
      showToast('Pattern is required', 'warning');
      return;
    }

    if (action === 'boost_confidence') {
      const boostVal = parseFloat(value);
      if (isNaN(boostVal) || boostVal < 0 || boostVal > 1) {
        showToast('Confidence boost amount must be a number between 0.0 and 1.0', 'warning');
        return;
      }
    }

    try {
      showToast('Creating rule...', 'info');
      
      // Post to rules endpoint. Custom manually-created rules start as "approved".
      await api.createRule({
        rule_type,
        pattern,
        field,
        action,
        value: value || null
      });

      showToast('Rule created and approved successfully!', 'success');
      
      // Clear form inputs
      document.getElementById('rule-pattern-input').value = '';
      valueInput.value = '';
      
      // Refresh rules display
      await fetchAndRenderRules();
    } catch (err) {
      showToast(`Failed to create rule: ${err.message}`, 'danger');
    }
  });
}

// Fetches rules and renders them
export async function fetchAndRenderRules() {
  const tbody = document.getElementById('rules-table-body');
  const filterSelect = document.getElementById('rules-filter-select');
  const statusFilter = filterSelect.value || null;

  try {
    tbody.innerHTML = '<tr><td colspan="9" class="table-placeholder">Loading rules...</td></tr>';
    
    const response = await api.listRules(statusFilter);
    state.rules = response.rules;

    tbody.innerHTML = '';

    if (state.rules.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="9" class="table-placeholder">No rules found matching criteria.</td>
        </tr>
      `;
      return;
    }

    state.rules.forEach(rule => {
      const tr = document.createElement('tr');

      // Status Badge
      const tdStatus = document.createElement('td');
      const badge = document.createElement('span');
      badge.className = `badge badge-${rule.status}`;
      badge.textContent = rule.status;
      tdStatus.appendChild(badge);

      // Type, Pattern, Field, Action, Value, Source, Rationale, and Action cells
      const tdType = document.createElement('td');
      tdType.textContent = rule.rule_type;

      const tdPattern = document.createElement('td');
      tdPattern.textContent = rule.pattern;
      tdPattern.title = rule.pattern;

      const tdField = document.createElement('td');
      tdField.textContent = rule.field;

      const tdAction = document.createElement('td');
      tdAction.textContent = rule.action;

      const tdValue = document.createElement('td');
      tdValue.textContent = rule.value || '-';

      const tdSource = document.createElement('td');
      tdSource.textContent = rule.source === 'llm_suggested' ? 'LLM Suggestion' : 'Manual';

      const tdRationale = document.createElement('td');
      tdRationale.textContent = rule.rationale || '-';
      tdRationale.title = rule.rationale || '';

      const tdActions = document.createElement('td');
      
      if (rule.status === 'pending') {
        const btnGroup = document.createElement('div');
        btnGroup.className = 'btn-group-sm';

        // Approve Button
        const btnApprove = document.createElement('button');
        btnApprove.className = 'btn btn-success btn-sm';
        btnApprove.textContent = 'Approve';
        btnApprove.setAttribute('aria-label', `Approve rule: ${rule.rule_type} '${rule.pattern}'`);
        btnApprove.addEventListener('click', () => decideRule(rule.id, 'approved'));
        
        // Reject Button
        const btnReject = document.createElement('button');
        btnReject.className = 'btn btn-secondary btn-sm';
        btnReject.textContent = 'Reject';
        btnReject.setAttribute('aria-label', `Reject rule: ${rule.rule_type} '${rule.pattern}'`);
        btnReject.addEventListener('click', () => decideRule(rule.id, 'rejected'));

        btnGroup.appendChild(btnApprove);
        btnGroup.appendChild(btnReject);
        tdActions.appendChild(btnGroup);
      } else {
        tdActions.textContent = '-';
      }

      tr.appendChild(tdStatus);
      tr.appendChild(tdType);
      tr.appendChild(tdPattern);
      tr.appendChild(tdField);
      tr.appendChild(tdAction);
      tr.appendChild(tdValue);
      tr.appendChild(tdSource);
      tr.appendChild(tdRationale);
      tr.appendChild(tdActions);

      tbody.appendChild(tr);
    });
  } catch (err) {
    showToast(`Failed to load rules: ${err.message}`, 'danger');
    tbody.innerHTML = `
      <tr>
        <td colspan="9" class="table-placeholder error-text">⚠️ Error: ${err.message}</td>
      </tr>
    `;
  }
}

// Approve or reject a suggested rule
async function decideRule(ruleId, decision) {
  try {
    showToast(`${decision.charAt(0).toUpperCase() + decision.slice(1)} rule...`, 'info');
    await api.patchRule(ruleId, decision);
    showToast(`Rule ${decision}`, 'success');
    
    // Refresh table state
    await fetchAndRenderRules();
  } catch (err) {
    showToast(`Failed to ${decision} rule: ${err.message}`, 'danger');
  }
}
