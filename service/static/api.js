/**
 * Thin Fetch wrappers for FastAPI endpoints.
 * Handles parsing detail errors of shape {"detail": ...} on failure.
 */

async function request(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let errorMsg = response.statusText;
    try {
      const errorJson = await response.json();
      if (errorJson && errorJson.detail) {
        if (typeof errorJson.detail === 'string') {
          errorMsg = errorJson.detail;
        } else if (Array.isArray(errorJson.detail)) {
          // Parse FastAPI validation error details
          errorMsg = errorJson.detail
            .map(d => `${d.loc ? d.loc.join('.') + ': ' : ''}${d.msg}`)
            .join(', ');
        } else {
          errorMsg = JSON.stringify(errorJson.detail);
        }
      }
    } catch (e) {
      // Body is not JSON or parsing failed
    }
    const err = new Error(errorMsg);
    err.status = response.status;
    throw err;
  }
  return response.json();
}

/**
 * Uploads an Instagram export zip file with an optional city hint.
 * @param {File} file - Zip file to upload
 * @param {string|null} cityHint - Optional city location context
 * @returns {Promise<{job_id: string, status: string}>}
 */
export async function ingest(file, cityHint) {
  const formData = new FormData();
  formData.append('file', file);
  // Add query param if present. The FastAPI endpoint accepts city_hint as a query param.
  // Wait! In main.py: async def ingest(..., city_hint: str | None = None, ...)
  // As a FastAPI dependency query/path/body, if it is a simple type (like str) in a POST,
  // it is treated as a query parameter by default unless it is specified otherwise,
  // or it is part of Form/Body. Let's double check main.py.
  // Line 108: city_hint: str | None = None
  // Yes! Since it's a simple parameter, FastAPI expects it as a query parameter: `/ingest?city_hint=...`
  // Let's form the URL correctly.
  let url = '/ingest';
  if (cityHint && cityHint.trim() !== '') {
    url += `?city_hint=${encodeURIComponent(cityHint.trim())}`;
  }
  return request(url, {
    method: 'POST',
    body: formData,
  });
}

/**
 * Retrieves the status and stats of a given extraction job.
 * @param {string} jobId 
 * @returns {Promise<{job_id: string, status: string, session_id: string|null, error_message: string|null, stats: object|null}>}
 */
export async function getJob(jobId) {
  return request(`/jobs/${jobId}`);
}

/**
 * Retrieves the draft resolved places for a succeeded job's review session.
 * @param {string} jobId 
 * @returns {Promise<{session_id: string, drafts: Array}>}
 */
export async function getReview(jobId) {
  return request(`/jobs/${jobId}/review`);
}

/**
 * Patches a field in a place draft.
 * @param {string} jobId 
 * @param {string} draftId 
 * @param {string} field - Dotted field path (e.g. 'candidate.name', 'address')
 * @param {any} value - The updated value
 * @returns {Promise<{draft_id: string, updated_field: string, new_value: any}>}
 */
export async function patchReview(jobId, draftId, field, value) {
  return request(`/jobs/${jobId}/review/${draftId}`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ field, value }),
  });
}

/**
 * Toggles a draft's export-inclusion flag.
 * @param {string} jobId
 * @param {string} draftId
 * @param {boolean} included
 * @returns {Promise<{draft_id: string, included: boolean}>}
 */
export async function patchReviewIncluded(jobId, draftId, included) {
  return request(`/jobs/${jobId}/review/${draftId}/included`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ included }),
  });
}

/**
 * Soft-deletes a single draft.
 * @param {string} jobId
 * @param {string} draftId
 * @returns {Promise<{draft_id: string, deleted_at: string}>}
 */
export async function deleteReviewDraft(jobId, draftId) {
  return request(`/jobs/${jobId}/review/${draftId}`, {
    method: 'DELETE',
  });
}

/**
 * Soft-deletes multiple drafts in one call.
 * @param {string} jobId
 * @param {string[]} draftIds
 * @returns {Promise<{deleted_at: string, draft_ids: string[]}>}
 */
export async function bulkDeleteReviewDrafts(jobId, draftIds) {
  return request(`/jobs/${jobId}/review/bulk-delete`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ draft_ids: draftIds }),
  });
}

/**
 * Finalizes the review session, returning the ExtractionResult and closing it.
 * @param {string} jobId 
 * @returns {Promise<object>} ExtractionResult contract JSON
 */
export async function approveJob(jobId) {
  return request(`/jobs/${jobId}/approve`, {
    method: 'POST',
  });
}

/**
 * Lists all custom extraction rules, optionally filtered by status.
 * @param {string|null} status - 'pending', 'approved', or 'rejected'
 * @returns {Promise<{rules: Array}>}
 */
export async function listRules(status = null) {
  let url = '/rules';
  if (status) {
    url += `?status=${encodeURIComponent(status)}`;
  }
  return request(url);
}

/**
 * Manually adds a custom rule.
 * @param {object} ruleData - {rule_type, pattern, field, action, value}
 * @returns {Promise<object>} Created rule object
 */
export async function createRule(ruleData) {
  return request('/rules', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(ruleData),
  });
}

/**
 * Approves or rejects a pending rule suggestion.
 * @param {string} ruleId 
 * @param {string} status - 'approved' or 'rejected'
 * @returns {Promise<object>} Updated rule object
 */
export async function patchRule(ruleId, status) {
  return request(`/rules/${ruleId}`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ status }),
  });
}

/**
 * Generates rule recommendations based on edits in a review session.
 * @param {string} sessionId 
 * @returns {Promise<{proposed: Array, skipped: number}>}
 */
export async function suggestRules(sessionId) {
  return request('/rules/suggest', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ session_id: sessionId }),
  });
}
