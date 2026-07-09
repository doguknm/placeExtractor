import * as api from './api.js';
import { state, showToast, switchTab } from './app.js';
import { renderReviewTable } from './review-table.js';

let pollingIntervalId = null;

export function initUpload() {
  const dropzone = document.getElementById('dropzone');
  const fileInput = document.getElementById('file-input');
  const fileInfo = document.getElementById('file-info');
  const dropPrompt = document.querySelector('.dropzone-prompt');
  const selectedFileName = document.getElementById('selected-file-name');
  const btnClearFile = document.getElementById('btn-clear-file');
  const uploadButton = document.getElementById('upload-button');
  const cityHintInput = document.getElementById('city-hint-input');
  const viewReviewButton = document.getElementById('view-review-button');

  // Drag and drop event listeners
  ['dragenter', 'dragover'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.add('dragover');
    }, false);
  });

  ['dragleave', 'drop'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.remove('dragover');
    }, false);
  });

  dropzone.addEventListener('drop', (e) => {
    const dt = e.dataTransfer;
    const files = dt.files;
    if (files.length > 0) {
      fileInput.files = files;
      handleFileSelected(files[0]);
    }
  }, false);

  fileInput.addEventListener('change', () => {
    if (fileInput.files.length > 0) {
      handleFileSelected(fileInput.files[0]);
    }
  });

  btnClearFile.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopPropagation();
    clearFileSelection();
  });

  const ACCEPTED_EXTENSIONS = ['.zip', '.html', '.htm', '.md'];

  function handleFileSelected(file) {
    const name = file.name.toLowerCase();
    if (!ACCEPTED_EXTENSIONS.some(ext => name.endsWith(ext))) {
      showToast('Only .zip, .html, .htm, or .md files are allowed.', 'danger');
      clearFileSelection();
      return;
    }
    selectedFileName.textContent = file.name;
    dropPrompt.classList.add('hidden');
    fileInfo.classList.remove('hidden');
  }

  function clearFileSelection() {
    fileInput.value = '';
    fileInfo.classList.add('hidden');
    dropPrompt.classList.remove('hidden');
  }

  // Upload handler
  uploadButton.addEventListener('click', async () => {
    const file = fileInput.files[0];
    if (!file) {
      showToast('Please select an Instagram export file first.', 'warning');
      return;
    }

    const cityHint = cityHintInput.value;
    
    // Disable inputs during ingestion
    setIngestionUiState(true);

    try {
      showToast('Uploading file and starting ingestion...', 'info');
      const response = await api.ingest(file, cityHint);
      
      // Update state and cache in localStorage
      state.jobId = response.job_id;
      state.jobStatus = response.status;
      localStorage.setItem('place_extractor_job_id', response.job_id);
      localStorage.removeItem('place_extractor_session_id'); // clear old session cache
      
      // Display status card
      const statusCard = document.getElementById('status-card');
      statusCard.classList.remove('hidden');
      document.getElementById('error-banner').classList.add('hidden');
      viewReviewButton.classList.add('hidden');
      
      showToast('Job started successfully. Polling status...', 'success');
      startStatusPolling(response.job_id);
    } catch (err) {
      showToast(`Upload failed: ${err.message}`, 'danger');
      setIngestionUiState(false);
      
      // Show failed status card
      const statusCard = document.getElementById('status-card');
      statusCard.classList.remove('hidden');
      updateStatusDisplay('failed', null, err.message);
    }
  });

  viewReviewButton.addEventListener('click', () => {
    switchTab('review');
  });
}

function setIngestionUiState(isLoading) {
  const uploadButton = document.getElementById('upload-button');
  const uploadSpinner = document.getElementById('upload-spinner');
  const fileInput = document.getElementById('file-input');
  const cityHintInput = document.getElementById('city-hint-input');
  const btnClearFile = document.getElementById('btn-clear-file');

  if (isLoading) {
    uploadButton.disabled = true;
    uploadSpinner.classList.remove('hidden');
    fileInput.disabled = true;
    cityHintInput.disabled = true;
    btnClearFile.disabled = true;
  } else {
    uploadButton.disabled = false;
    uploadSpinner.classList.add('hidden');
    fileInput.disabled = false;
    cityHintInput.disabled = false;
    btnClearFile.disabled = false;
  }
}

export function restoreUploadPolling(jobId) {
  // Show status card and disable ingestion forms
  const statusCard = document.getElementById('status-card');
  statusCard.classList.remove('hidden');
  setIngestionUiState(true);
  startStatusPolling(jobId);
}

function startStatusPolling(jobId) {
  if (pollingIntervalId) {
    clearInterval(pollingIntervalId);
  }

  // Poll immediately, then every 2s
  pollJobStatus(jobId);
  pollingIntervalId = setInterval(() => {
    pollJobStatus(jobId);
  }, 2000);
}

async function pollJobStatus(jobId) {
  try {
    const job = await api.getJob(jobId);
    state.jobStatus = job.status;
    
    updateStatusDisplay(job.status, job.stats, job.error_message);
    
    if (job.status === 'succeeded') {
      clearInterval(pollingIntervalId);
      setIngestionUiState(false);
      showToast('Extraction succeeded! Ready for review.', 'success');
      
      // Show go to review button
      document.getElementById('view-review-button').classList.remove('hidden');
      
      // Fetch review drafts
      const reviewData = await api.getReview(jobId);
      state.drafts = reviewData.drafts;
      state.sessionId = reviewData.session_id;
      localStorage.setItem('place_extractor_session_id', reviewData.session_id);
      
      renderReviewTable();
    } else if (job.status === 'failed') {
      clearInterval(pollingIntervalId);
      setIngestionUiState(false);
      showToast(`Extraction job failed: ${job.error_message}`, 'danger');
    }
  } catch (err) {
    console.error('Error polling job status:', err);
    // Do not stop polling on a temporary fetch network failure
  }
}

function updateStatusDisplay(status, stats, errorMessage) {
  const dot = document.getElementById('status-dot');
  const label = document.getElementById('status-label');
  const progressBarContainer = document.getElementById('progress-bar-container');
  const statsGrid = document.getElementById('stats-grid');
  const errorBanner = document.getElementById('error-banner');
  const errorText = document.getElementById('error-text');

  // Reset classes
  dot.className = 'status-dot';
  progressBarContainer.className = 'progress-bar-container';
  
  dot.classList.add(`status-${status}`);
  label.textContent = status.charAt(0).toUpperCase() + status.slice(1);

  if (status === 'pending') {
    progressBarContainer.classList.remove('hidden');
    progressBarContainer.querySelector('.progress-bar-fill').style.width = '10%';
    statsGrid.classList.add('hidden');
    errorBanner.classList.add('hidden');
  } else if (status === 'running') {
    progressBarContainer.classList.remove('hidden');
    progressBarContainer.classList.add('running');
    statsGrid.classList.add('hidden');
    errorBanner.classList.add('hidden');
  } else if (status === 'succeeded') {
    progressBarContainer.classList.add('hidden');
    errorBanner.classList.add('hidden');
    
    if (stats) {
      statsGrid.classList.remove('hidden');
      document.getElementById('stat-extracted').textContent = stats.candidates_extracted || 0;
      document.getElementById('stat-resolved').textContent = stats.places_resolved || 0;
      document.getElementById('stat-failed').textContent = stats.resolution_failures || 0;
    }
  } else if (status === 'failed') {
    progressBarContainer.classList.add('hidden');
    statsGrid.classList.add('hidden');
    errorBanner.classList.remove('hidden');
    errorText.textContent = errorMessage || 'An unknown error occurred during extraction.';
  }
}
