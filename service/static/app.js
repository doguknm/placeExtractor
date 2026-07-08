import * as api from './api.js';
import { initUpload, restoreUploadPolling } from './upload.js';
import { initReview, renderReviewTable } from './review-table.js';
import { initRules, fetchAndRenderRules } from './rules.js';

// Module-level global state
export const state = {
  activeTab: 'upload',
  jobId: null,
  jobStatus: null,
  sessionId: null,
  drafts: [],
  rules: []
};

// Toast notification helper for UI feedback
export function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.setAttribute('role', 'alert');
  
  let icon = 'ℹ️';
  if (type === 'success') icon = '✅';
  if (type === 'danger') icon = '❌';
  if (type === 'warning') icon = '⚠️';

  toast.innerHTML = `<span class="toast-icon">${icon}</span><span class="toast-message">${message}</span>`;
  container.appendChild(toast);
  
  // Slide in/out animation logic
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(10px)';
    toast.style.transition = 'opacity 0.3s ease, transform 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

// Tab Switching logic
const tabButtons = document.querySelectorAll('button[role="tab"]');
const panels = document.querySelectorAll('section[role="tabpanel"]');

export function switchTab(tabName) {
  state.activeTab = tabName;
  
  tabButtons.forEach(btn => {
    const active = btn.id === `tab-${tabName}`;
    btn.setAttribute('aria-selected', active ? 'true' : 'false');
    if (active) {
      btn.classList.add('active');
    } else {
      btn.classList.remove('active');
    }
  });

  panels.forEach(panel => {
    const active = panel.id === `panel-${tabName}`;
    if (active) {
      panel.removeAttribute('hidden');
    } else {
      panel.setAttribute('hidden', '');
    }
  });
}

// Rehydrate state and initialize modules on load
document.addEventListener('DOMContentLoaded', async () => {
  // Tab click listeners
  tabButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const tabName = btn.id.replace('tab-', '');
      switchTab(tabName);
    });
  });

  // Wires and initializes sub-modules
  initUpload();
  initReview();
  initRules();

  // Restore session from localStorage
  const cachedJobId = localStorage.getItem('place_extractor_job_id');
  const cachedSessionId = localStorage.getItem('place_extractor_session_id');

  if (cachedJobId) {
    state.jobId = cachedJobId;
    state.sessionId = cachedSessionId;
    
    try {
      const job = await api.getJob(cachedJobId);
      state.jobStatus = job.status;
      
      if (job.status === 'succeeded') {
        const reviewData = await api.getReview(cachedJobId);
        state.drafts = reviewData.drafts;
        state.sessionId = reviewData.session_id;
        localStorage.setItem('place_extractor_session_id', reviewData.session_id);
        
        renderReviewTable();
        switchTab('review');
      } else if (job.status === 'pending' || job.status === 'running') {
        restoreUploadPolling(cachedJobId);
        switchTab('upload');
      } else {
        // failed job, clear cache so user can try again
        localStorage.removeItem('place_extractor_job_id');
        localStorage.removeItem('place_extractor_session_id');
        switchTab('upload');
      }
    } catch (err) {
      console.error('Failed to rehydrate session:', err);
      localStorage.removeItem('place_extractor_job_id');
      localStorage.removeItem('place_extractor_session_id');
      switchTab('upload');
    }
  } else {
    switchTab('upload');
  }

  // Load rules list
  try {
    await fetchAndRenderRules();
  } catch (err) {
    console.error('Failed to load rules list:', err);
  }
});
