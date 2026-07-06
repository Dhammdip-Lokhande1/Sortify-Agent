/* ========================================
   Sortify — App.js
   Full UI orchestration logic
   ======================================== */

'use strict';

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------
const state = {
  plan: null,             // SortPlan from API
  approvals: {},          // cluster_id -> 'approved' | 'rejected'
  lastUndoLogPath: null,
  currentFolder: '',
};

// ---------------------------------------------------------------------------
// View management
// ---------------------------------------------------------------------------
function showView(id) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  window.scrollTo(0, 0);
}

function resetToLanding() {
  state.plan = null;
  state.approvals = {};
  showView('landingView');
}

// ---------------------------------------------------------------------------
// Status bar
// ---------------------------------------------------------------------------
async function initStatus() {
  try {
    const res = await fetch('/api/status');
    const data = await res.json();
    const dot = document.getElementById('statusDot');
    const txt = document.getElementById('statusText');
    dot.classList.add('ok');
    if (data.ollama?.available) {
      txt.textContent = `🟢 Ollama: ${data.ollama.model}`;
    } else {
      txt.textContent = '🟡 Heuristic mode (Ollama not found)';
    }
  } catch {
    document.getElementById('statusDot').classList.add('error');
    document.getElementById('statusText').textContent = '🔴 Server offline';
  }
}

// ---------------------------------------------------------------------------
// Main analysis pipeline
// ---------------------------------------------------------------------------
async function startAnalysis() {
  const folderInput = document.getElementById('folderInput');
  const folder = folderInput.value.trim();
  if (!folder) {
    folderInput.focus();
    folderInput.style.borderColor = 'var(--accent-3)';
    setTimeout(() => { folderInput.style.borderColor = ''; }, 2000);
    return;
  }

  state.currentFolder = folder;
  showView('progressView');
  resetStepUI();

  const STAGE_ICONS = {
    scanning:      '🔍',
    extracting:    '📖',
    embedding:     '🧠',
    clustering:    '🔗',
    critic_review: '🕵️',
    planning:      '📋',
    safety_checks: '🛡️',
    finishing:     '⚡',
    done:          '✅',
    error:         '❌',
  };

  try {
    const response = await fetch('/api/scan-stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ folder_path: folder }),
    });

    if (!response.ok) {
      const err = await response.json();
      throw new Error(err.detail || 'Server error');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split('\n');
      buffer = lines.pop(); // keep incomplete line

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const payload = JSON.parse(line.slice(6));
        handleProgressEvent(payload, STAGE_ICONS);
      }
    }
  } catch (err) {
    setProgressError(err.message);
  }
}

function handleProgressEvent(payload, icons) {
  const { stage, message, progress, data } = payload;

  // Update progress bar
  document.getElementById('progressBar').style.width = `${Math.round(progress * 100)}%`;
  document.getElementById('progressPercent').textContent = `${Math.round(progress * 100)}%`;

  // Update header
  document.getElementById('progressIcon').textContent = icons[stage] || '⚡';
  document.getElementById('progressTitle').textContent = message;
  document.getElementById('progressSub').textContent = stage === 'done'
    ? `Found ${data?.plan?.clusters?.length ?? 0} cluster(s) · ${data?.plan?.total_files ?? 0} files`
    : '';

  // Update step indicators
  const stageOrder = ['scanning', 'extracting', 'embedding', 'clustering', 'reasoning'];
  let uiStage = stage;
  if (stage === 'critic_review' || stage === 'planning' || stage === 'safety_checks' || stage === 'finishing') {
    uiStage = 'reasoning';
  }
  const currentIdx = stageOrder.indexOf(uiStage);
  stageOrder.forEach((s, i) => {
    const el = document.getElementById(`step-${s}`);
    if (!el) return;
    el.classList.remove('active', 'done');
    if (stage === 'done') {
      el.classList.add('done');
    } else {
      if (i < currentIdx) el.classList.add('done');
      else if (i === currentIdx) el.classList.add('active');
    }
  });

  if (stage === 'done' && data?.plan) {
    state.plan = data.plan;
    setTimeout(() => renderReviewView(), 300);
  }

  if (stage === 'error') {
    setProgressError(message);
  }
}

function resetStepUI() {
  ['scanning', 'extracting', 'embedding', 'clustering', 'reasoning'].forEach(s => {
    const el = document.getElementById(`step-${s}`);
    if (el) el.classList.remove('active', 'done');
  });
  document.getElementById('progressBar').style.width = '0%';
  document.getElementById('progressPercent').textContent = '0%';
  document.getElementById('progressIcon').textContent = '🔍';
  document.getElementById('progressTitle').textContent = 'Initializing…';
  document.getElementById('progressSub').textContent = '';
}

function setProgressError(msg) {
  document.getElementById('progressIcon').textContent = '❌';
  document.getElementById('progressTitle').textContent = 'Error';
  document.getElementById('progressSub').textContent = msg;
  document.getElementById('progressBar').style.background = 'var(--accent-3)';
}

// ---------------------------------------------------------------------------
// Review View
// ---------------------------------------------------------------------------
function renderReviewView() {
  const plan = state.plan;
  if (!plan) return;

  showView('reviewView');

  // Topbar meta
  const n = plan.clusters.filter(c => !c.is_misc).length;
  document.getElementById('reviewMeta').textContent =
    `📂 ${plan.target_folder} · ${plan.clusters.reduce((acc, c) => acc + c.files.length, 0)} files · ${n} clusters · ${plan.processing_time_seconds || 0}s`;

  // Default all non-misc clusters to approved
  plan.clusters.forEach(c => {
    if (!c.is_misc) state.approvals[c.cluster_id] = 'approved';
    else state.approvals[c.cluster_id] = 'rejected'; // misc defaults to skipped
  });

  // Safety Guardian status
  const safety = plan.safety || { risk_status: 'SAFE', warnings: [], blocked_actions: [] };
  const safetyBanner = document.getElementById('safetyBanner');
  const safetyStatusText = document.getElementById('safetyStatusText');
  const safetyWarningsText = document.getElementById('safetyWarningsText');

  safetyBanner.style.display = 'block';
  safetyBanner.className = 'safety-banner ' + safety.risk_status.toLowerCase();
  safetyStatusText.textContent = `🛡️ Safety Guardian: ${safety.risk_status}`;

  let warnings = safety.warnings || [];
  if (safety.blocked_actions && safety.blocked_actions.length > 0) {
    warnings = warnings.concat(safety.blocked_actions);
  }
  if (warnings.length > 0) {
    safetyWarningsText.innerHTML = warnings.map(w => `• ${escHtml(w)}`).join('<br/>');
  } else {
    safetyWarningsText.textContent = 'No issues detected.';
  }

  // If blocked, disable Approve button
  const approveBtn = document.getElementById('approveAllBtn');
  if (safety.risk_status === 'BLOCKED') {
    approveBtn.disabled = true;
    approveBtn.textContent = '🚫 Blocked by Safety Guardian';
  } else {
    approveBtn.disabled = false;
    approveBtn.textContent = '✅ Approve All & Execute';
  }

  renderBeforePanel(plan);
  renderAfterPanel(plan);
}

function renderBeforePanel(plan) {
  const tree = document.getElementById('beforeTree');
  tree.innerHTML = '';

  const allFiles = plan.clusters.flatMap(c => c.files);
  document.getElementById('beforeCount').textContent = `${allFiles.length} files`;

  allFiles.forEach(f => {
    const div = document.createElement('div');
    div.className = 'file-entry';
    div.innerHTML = `
      <span class="file-entry-icon">${getFileIcon(f.extension)}</span>
      <span class="file-entry-name" title="${f.path}">${f.filename}</span>
    `;
    tree.appendChild(div);
  });
}

function renderAfterPanel(plan) {
  const list = document.getElementById('clustersList');
  list.innerHTML = '';

  const approvedCount = plan.clusters.filter(c => !c.is_misc).length;
  document.getElementById('afterCount').textContent = `${approvedCount} cluster(s)`;

  plan.clusters.forEach(cluster => {
    const card = buildClusterCard(cluster);
    list.appendChild(card);
  });
}

function buildClusterCard(cluster) {
  const div = document.createElement('div');
  const approval = state.approvals[cluster.cluster_id] ?? 'approved';
  div.className = `cluster-card ${approval} ${cluster.is_misc ? 'misc' : ''} open`;
  div.dataset.clusterId = cluster.cluster_id;

  const folderIcon = cluster.is_misc ? '🗃️' : '📁';

  // Critic Confidence & Concerns
  const confidencePercent = cluster.confidence ? Math.round(cluster.confidence * 100) : 100;
  const criticBadge = cluster.is_misc ? '' : `<span class="critic-badge">Critic: ${confidencePercent}%</span>`;
  
  const concerns = cluster.concerns || [];
  const concernsHtml = concerns.length > 0
    ? `<div class="cluster-critic-warnings">
         ${concerns.map(c => `⚠️ ${escHtml(c)}`).join('<br/>')}
       </div>`
    : '';

  div.innerHTML = `
    <div class="cluster-header" onclick="toggleCluster(${cluster.cluster_id})">
      <span class="cluster-toggle">▶</span>
      <span class="cluster-folder-icon">${folderIcon}</span>
      <div class="cluster-name-wrap">
        <div class="cluster-name" id="cname-${cluster.cluster_id}">${escHtml(cluster.name)}</div>
        <div class="cluster-file-count">${cluster.files.length} file${cluster.files.length !== 1 ? 's' : ''} ${criticBadge}</div>
      </div>
      <div class="cluster-actions" onclick="event.stopPropagation()">
        ${!cluster.is_misc ? `
        <button class="cluster-btn approve" onclick="setApproval(${cluster.cluster_id}, 'approved')">✅ Keep</button>
        <button class="cluster-btn reject"  onclick="setApproval(${cluster.cluster_id}, 'rejected')">✗ Skip</button>
        <button class="cluster-btn edit"    onclick="openEditModal(${cluster.cluster_id})">✏️</button>
        ` : '<span style="font-size:0.72rem;color:var(--text-muted)">Manual review</span>'}
      </div>
    </div>
    ${cluster.rationale ? `<div class="cluster-rationale">${escHtml(cluster.rationale)}</div>` : ''}
    ${concernsHtml}
    <div class="cluster-files">
      ${cluster.files.map(f => `
        <div class="cluster-file-item ${f.is_misfit ? 'misfit' : ''}">
          <span class="cluster-file-item-icon">${getFileIcon(f.extension)}</span>
          <span class="cluster-file-item-name" title="${f.path}">${escHtml(f.filename)}</span>
          ${f.is_misfit ? '<span style="font-size:0.68rem;color:var(--accent-3)">⚠️ misfit outlier</span>' : ''}
        </div>
      `).join('')}
    </div>
  `;

  return div;
}

function toggleCluster(id) {
  const card = document.querySelector(`[data-cluster-id="${id}"]`);
  if (card) card.classList.toggle('open');
}

function setApproval(clusterId, status) {
  state.approvals[clusterId] = status;
  const card = document.querySelector(`[data-cluster-id="${clusterId}"]`);
  if (card) {
    card.classList.remove('approved', 'rejected');
    card.classList.add(status);
  }
}

function approveAll() {
  const plan = state.plan;
  if (!plan) return;
  plan.clusters.forEach(c => {
    if (!c.is_misc) state.approvals[c.cluster_id] = 'approved';
  });
  executePlan(false);
}

// ---------------------------------------------------------------------------
// Execute
// ---------------------------------------------------------------------------
async function executePlan(dryRun = false) {
  const plan = state.plan;
  if (!plan) return;

  const approvedMoves = [];
  plan.clusters.forEach(c => {
    if (state.approvals[c.cluster_id] === 'approved') {
      const customName = (document.getElementById(`cname-${c.cluster_id}`)?.textContent || c.name).trim();
      c.files.forEach(f => {
        const destDir = plan.target_folder + '/' + customName;
        const destPath = destDir + '/' + f.filename;
        approvedMoves.push({
          src: f.path,
          dest: destPath
        });
      });
    }
  });

  if (approvedMoves.length === 0) {
    alert('No files are approved for moving. Please check your cluster approvals.');
    return;
  }

  const btn = document.getElementById('approveAllBtn');
  const dryBtn = document.getElementById('dryRunBtn');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ Executing…'; }
  if (dryBtn) { dryBtn.disabled = true; }

  try {
    // 1. Send the approval request with approved custom moves
    const approvalRes = await fetch('/api/approve-plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        plan_id: plan.plan_id,
        custom_moves: approvedMoves
      }),
    });

    if (!approvalRes.ok) {
      const err = await approvalRes.json();
      throw new Error(err.detail || 'Plan approval failed');
    }

    const approvalData = await approvalRes.json();
    const approvedPlanId = approvalData.plan_id;

    // 2. Call the execution endpoint with the approved plan ID
    const res = await fetch('/api/execute', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        plan_id: approvedPlanId,
        dry_run: dryRun,
      }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Execution failed');
    }

    const result = await res.json();

    if (dryRun) {
      showDryRunBanner(result);
    } else {
      state.lastUndoLogPath = result.undo_log_path;
      renderSuccessView(result);
    }
  } catch (err) {
    alert(`Execution failed: ${err.message}`);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '✅ Approve All & Execute'; }
    if (dryBtn) { dryBtn.disabled = false; }
  }
}

function showDryRunBanner(result) {
  const banner = document.getElementById('undoBanner');
  const text   = document.getElementById('undoBannerText');
  banner.style.display = 'flex';
  banner.style.borderColor = 'rgba(79,163,247,0.4)';
  banner.style.background  = 'rgba(79,163,247,0.06)';
  banner.style.color = 'var(--accent-2)';
  text.textContent = `Dry run: ${result.moved.length} files would be moved, ${result.errors.length} error(s)`;
  document.getElementById('undoBtn').style.display = 'none';
}

// ---------------------------------------------------------------------------
// Success view
// ---------------------------------------------------------------------------
function renderSuccessView(result) {
  showView('successView');
  document.getElementById('successSub').textContent =
    `${result.moved.length} files organized · ${result.errors.length} error(s)`;

  const log = document.getElementById('successLog');
  const logLines = result.moved.map(m => `✅ ${shortPath(m.from)} → ${shortPath(m.to)}`);
  if (result.errors.length) {
    result.errors.forEach(e => logLines.push(`❌ ${e}`));
  }
  log.textContent = logLines.join('\n');

  // Wire undo button
  document.getElementById('successUndoBtn').onclick = undoLastRun;
}

// ---------------------------------------------------------------------------
// Undo
// ---------------------------------------------------------------------------
async function undoLastRun() {
  if (!state.lastUndoLogPath) {
    alert('No undo log available for this session. Run analysis again.');
    return;
  }

  if (!confirm('Undo the last run? This will move all files back to their original locations.')) return;

  try {
    const res = await fetch('/api/undo', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ undo_log_path: state.lastUndoLogPath }),
    });
    const result = await res.json();
    alert(`✅ Restored ${result.restored.length} files.\n${result.errors.length} error(s).`);
    state.lastUndoLogPath = null;
    resetToLanding();
  } catch (err) {
    alert(`Undo failed: ${err.message}`);
  }
}

// ---------------------------------------------------------------------------
// Edit modal
// ---------------------------------------------------------------------------
let _editingClusterId = null;

function openEditModal(clusterId) {
  _editingClusterId = clusterId;
  const current = document.getElementById(`cname-${clusterId}`)?.textContent || '';
  document.getElementById('editNameInput').value = current;
  document.getElementById('editModal').style.display = 'flex';
  setTimeout(() => document.getElementById('editNameInput').focus(), 50);
}

function saveClusterName() {
  if (_editingClusterId === null) return;
  const newName = document.getElementById('editNameInput').value.trim();
  if (!newName) return;
  const el = document.getElementById(`cname-${_editingClusterId}`);
  if (el) el.textContent = newName;
  closeModal();
}

function closeModal(e) {
  if (e && e.target !== document.getElementById('editModal')) return;
  document.getElementById('editModal').style.display = 'none';
  _editingClusterId = null;
}

// Close modal on Escape
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeModal();
});

// Enter key on folder input
document.getElementById('folderInput').addEventListener('keydown', e => {
  if (e.key === 'Enter') startAnalysis();
});

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
function getFileIcon(ext) {
  const e = (ext || '').toLowerCase();
  const map = {
    '.pdf': '📄', '.doc': '📝', '.docx': '📝', '.txt': '📄', '.md': '📋',
    '.xls': '📊', '.xlsx': '📊', '.csv': '📊',
    '.ppt': '📽️', '.pptx': '📽️',
    '.py': '🐍', '.js': '📜', '.ts': '📜', '.jsx': '⚛️', '.tsx': '⚛️',
    '.html': '🌐', '.css': '🎨', '.go': '🔵', '.rs': '🦀', '.java': '☕',
    '.png': '🖼️', '.jpg': '🖼️', '.jpeg': '🖼️', '.svg': '🎨', '.gif': '🖼️',
    '.json': '⚙️', '.yaml': '⚙️', '.yml': '⚙️', '.toml': '⚙️', '.env': '🔑',
    '.zip': '📦', '.tar': '📦', '.gz': '📦', '.rar': '📦',
    '.sh': '💻', '.bat': '💻', '.ps1': '💻',
    '.mp4': '🎬', '.mp3': '🎵',
  };
  return map[e] || '📄';
}

function escHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function shortPath(p) {
  const parts = p.replace(/\\/g, '/').split('/');
  return parts.slice(-2).join('/');
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------
initStatus();
