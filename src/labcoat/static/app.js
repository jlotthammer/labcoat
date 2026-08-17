const LINEAGE_ZOOM_SENSITIVITY = 0.0009;
const LINEAGE_WHEEL_DELTA_LIMIT = 60;

const state = {
  data: null,
  view: 'lineage',
  selected: null,
  inspectorTab: 'overview',
  query: '',
  status: '',
  experimentClass: '',
  direction: '',
  zoom: 1,
  graphBaseWidth: 980,
  graphBaseHeight: 620,
  navHistory: [],
  navIndex: -1,
  hovered: null,
  pan: null,
  panMode: false,
  suppressClickUntil: 0,
  timelineOrder: 'asc',
};

const els = {
  viz: document.getElementById('visualization'),
  inspector: document.getElementById('inspector'),
  tooltip: document.getElementById('tooltip'),
  title: document.getElementById('viewTitle'),
  subtitle: document.getElementById('viewSubtitle'),
  legend: document.getElementById('legend'),
  search: document.getElementById('searchInput'),
  status: document.getElementById('statusFilter'),
  klass: document.getElementById('classFilter'),
  direction: document.getElementById('directionFilter'),
  repo: document.getElementById('repoLabel'),
  stats: document.getElementById('topStats'),
  lineageControls: document.getElementById('lineageControls'),
  zoomOut: document.getElementById('zoomOut'),
  zoomReset: document.getElementById('zoomReset'),
  zoomIn: document.getElementById('zoomIn'),
  zoomFit: document.getElementById('zoomFit'),
  panToggle: document.getElementById('panToggle'),
  zoomValue: document.getElementById('zoomValue'),
  hoverColor: document.getElementById('hoverColor'),
  timelineControls: document.getElementById('timelineControls'),
  timelineOldest: document.getElementById('timelineOldest'),
  timelineNewest: document.getElementById('timelineNewest'),
  liveStatus: document.getElementById('liveStatus'),
};

const statusColors = {
  SUPPORTED: 'var(--supported)',
  REJECTED: 'var(--rejected)',
  INCONCLUSIVE: 'var(--inconclusive)',
  BLOCKED: 'var(--blocked)',
  ACTIVE: 'var(--active)',
};

function esc(value) {
  return String(value ?? '').replace(/[&<>'"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[ch]));
}

function renderInlineMarkdown(value) {
  let text = esc(value);
  text = text.replace(/`([^`]+)`/g, '<code>$1</code>');
  text = text.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/__([^_]+)__/g, '<strong>$1</strong>');
  text = text.replace(/\*([^*]+)\*/g, '<em>$1</em>');
  return text;
}

function renderMarkdown(markdown) {
  const lines = String(markdown || '').replace(/\r\n/g, '\n').split('\n');
  const out = [];
  let paragraph = [];
  let listType = null;
  let inCode = false;
  let code = [];
  let codeLanguage = '';

  const flushParagraph = () => {
    if (!paragraph.length) return;
    out.push(`<p>${renderInlineMarkdown(paragraph.join(' '))}</p>`);
    paragraph = [];
  };
  const closeList = () => {
    if (!listType) return;
    out.push(`</${listType}>`);
    listType = null;
  };

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    const fence = line.match(/^```\s*([^\s]*)/);
    if (fence) {
      flushParagraph();
      closeList();
      if (!inCode) {
        inCode = true;
        codeLanguage = fence[1] || '';
        code = [];
      } else {
        out.push(`<pre><code${codeLanguage ? ` data-language="${esc(codeLanguage)}"` : ''}>${esc(code.join('\n'))}</code></pre>`);
        inCode = false;
        codeLanguage = '';
      }
      continue;
    }
    if (inCode) {
      code.push(rawLine);
      continue;
    }
    if (!line.trim()) {
      flushParagraph();
      closeList();
      continue;
    }

    const heading = line.match(/^(#{3,6})\s+(.+)$/);
    if (heading) {
      flushParagraph();
      closeList();
      const level = Math.min(6, heading[1].length + 1);
      out.push(`<h${level}>${renderInlineMarkdown(heading[2])}</h${level}>`);
      continue;
    }

    const bullet = line.match(/^[-*]\s+(.+)$/);
    const ordered = line.match(/^\d+\.\s+(.+)$/);
    if (bullet || ordered) {
      flushParagraph();
      const nextType = bullet ? 'ul' : 'ol';
      if (listType !== nextType) {
        closeList();
        listType = nextType;
        out.push(`<${listType}>`);
      }
      out.push(`<li>${renderInlineMarkdown((bullet || ordered)[1])}</li>`);
      continue;
    }

    const quote = line.match(/^>\s?(.*)$/);
    if (quote) {
      flushParagraph();
      closeList();
      out.push(`<blockquote>${renderInlineMarkdown(quote[1])}</blockquote>`);
      continue;
    }

    paragraph.push(line.trim());
  }

  if (inCode) out.push(`<pre><code>${esc(code.join('\n'))}</code></pre>`);
  flushParagraph();
  closeList();
  return out.join('');
}

function experimentText(e) {
  return [e.id, e.headline, e.domain, e.direction, ...(e.tags || []), e.body || '', ...(e.code_refs || []).flatMap(r => [r.path, r.symbol || '', r.role])].join(' ').toLowerCase();
}

function visibleExperiments() {
  return state.data.experiments.filter(e => {
    if (state.status && e.status !== state.status) return false;
    if (state.experimentClass && e.class !== state.experimentClass) return false;
    if (state.direction && e.direction !== state.direction) return false;
    if (state.query && !experimentText(e).includes(state.query.toLowerCase())) return false;
    return true;
  });
}

function badge(label, className='') {
  return `<span class="badge ${className}">${esc(label)}</span>`;
}

function replaceSelectOptions(select, values, currentValue='') {
  select.innerHTML = '<option value="">All</option>';
  values.forEach(value => {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = value;
    select.appendChild(option);
  });
  if (values.includes(currentValue)) select.value = currentValue;
  else if (currentValue) select.value = '';
}

function setLiveStatus(kind, label, title='') {
  els.liveStatus.className = `live-status ${kind}`;
  els.liveStatus.querySelector('.live-label').textContent = label;
  els.liveStatus.title = title;
}

function fillSelect(select, values) {
  values.forEach(value => {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = value;
    select.appendChild(option);
  });
}

function renderStats() {
  const exps = state.data.experiments;
  const supported = exps.filter(e => e.status === 'SUPPORTED').length;
  const active = exps.filter(e => e.state === 'ACTIVE').length;
  const directions = new Set(exps.map(e => e.direction)).size;
  els.stats.innerHTML = [
    ['Experiments', exps.length],
    ['Directions', directions],
    ['Supported', supported],
    ['Active', active],
  ].map(([label, value]) => `<div class="stat"><strong>${value}</strong><span>${label}</span></div>`).join('');
}

function renderLegend() {
  els.legend.innerHTML = ['SUPPORTED','REJECTED','INCONCLUSIVE','BLOCKED'].map(s =>
    `<span class="legend-item status-${s}"><span class="dot"></span>${s}</span>`
  ).join('');
}

function experimentById(id) {
  return state.data.experiments.find(e => e.id === id);
}

function sectionText(e, name) {
  return e.sections?.[name] || '';
}

function pushNavigation(id) {
  if (state.navHistory[state.navIndex] === id) return;
  state.navHistory = state.navHistory.slice(0, state.navIndex + 1);
  state.navHistory.push(id);
  state.navIndex = state.navHistory.length - 1;
}

function selectExperiment(id, {recordHistory=true, resetTab=true, reveal=true}={}) {
  const e = experimentById(id);
  if (!e) return;
  const changed = state.selected !== id;
  state.selected = id;
  if (changed && resetTab) state.inspectorTab = 'overview';
  if (recordHistory) pushNavigation(id);
  renderInspector(e);

  if (state.view === 'lineage') {
    renderLineage();
    if (reveal) requestAnimationFrame(() => focusExperimentNode(id));
  } else {
    document.querySelectorAll('[data-experiment]').forEach(node => {
      node.classList.toggle('selected', node.dataset.experiment === id);
    });
  }

  if (changed) {
    els.inspector.scrollTo({top: 0, behavior: 'smooth'});
    els.inspector.classList.remove('selection-changed');
    requestAnimationFrame(() => els.inspector.classList.add('selection-changed'));
  }
  history.replaceState(null, '', `#experiment=${encodeURIComponent(id)}`);
}

function navigateHistory(delta) {
  const next = state.navIndex + delta;
  if (next < 0 || next >= state.navHistory.length) return;
  state.navIndex = next;
  selectExperiment(state.navHistory[state.navIndex], {recordHistory:false});
}

function setInspectorTab(tab) {
  state.inspectorTab = tab;
  const e = experimentById(state.selected);
  if (e) renderInspector(e);
}

function metricCards(e) {
  return (e.summary_metrics || []).map(m => `
    <div class="metric-card">
      <div class="name">${esc(m.name)}</div>
      <div class="value">${esc(m.result)}${m.unit ? ' ' + esc(m.unit) : ''}</div>
      <small class="muted">baseline ${esc(m.baseline)} · ${esc(m.direction)}</small>
    </div>`).join('');
}

function renderOverviewTab(e) {
  const metrics = metricCards(e);
  const next = sectionText(e, 'Next hypothesis');
  return `
    <div class="inspector-content">
      <section class="inspector-section emphasis-section">
        <h3>Question</h3>
        <div class="markdown-body">${renderMarkdown(sectionText(e, 'Hypothesis'))}</div>
      </section>
      <section class="inspector-section">
        <h3>Expected observation</h3>
        <div class="markdown-body">${renderMarkdown(sectionText(e, 'Expected observation'))}</div>
      </section>
      <section class="inspector-section">
        <div class="section-title-row"><h3>Evidence</h3>${e.status ? badge(e.status, `status-${e.status}`) : badge(e.state, 'status-ACTIVE')}</div>
        <div class="markdown-body">${renderMarkdown(sectionText(e, 'Results'))}</div>
        ${metrics ? `<div class="metric-grid">${metrics}</div>` : ''}
      </section>
      <section class="inspector-section">
        <h3>What the evidence means</h3>
        <div class="markdown-body">${renderMarkdown(sectionText(e, 'Interpretation'))}</div>
      </section>
      ${next ? `<section class="inspector-section next-section"><h3>Next question</h3><div class="markdown-body">${renderMarkdown(next)}</div></section>` : ''}
    </div>`;
}

function lineageCard(targetId, relation, reason, direction) {
  const target = experimentById(targetId);
  const headline = target?.headline || targetId;
  return `
    <button class="lineage-link ${direction}" data-target="${esc(targetId)}">
      <div class="lineage-link-topline">
        <span class="lineage-kicker">${direction === 'upstream' ? 'CAME FROM' : 'LED TO'}</span>
        ${badge(relation)}
      </div>
      <strong>${esc(targetId)}</strong>
      <div class="lineage-headline">${esc(headline)}</div>
      <p>${esc(reason)}</p>
      <span class="lineage-action">Open experiment →</span>
    </button>`;
}

function renderLineageTab(e) {
  const parents = e.parents || [];
  const children = state.data.graph.edges.filter(edge => edge.parent_id === e.id);
  return `
    <div class="inspector-content lineage-inspector">
      <section class="lineage-group">
        <h3>Upstream evidence</h3>
        ${parents.length ? parents.map(p => lineageCard(p.id, p.relation, p.reason, 'upstream')).join('') : '<p class="muted">This is a root experiment; no earlier Labcoat experiment is recorded as its cause.</p>'}
      </section>
      <div class="current-experiment-card">
        <span>CURRENT EXPERIMENT</span>
        <strong>${esc(e.id)}</strong>
        <p>${esc(e.headline)}</p>
      </div>
      <section class="lineage-group">
        <h3>Downstream experiments</h3>
        ${children.length ? children.map(c => lineageCard(c.child_id, c.relation, c.reason, 'downstream')).join('') : '<p class="muted">No recorded follow-up yet. This may be a leaf or current frontier.</p>'}
      </section>
    </div>`;
}

function codeReferences(e) {
  return (e.code_refs || []).map(ref => `
    <button class="ref code-ref" data-path="${esc(ref.path)}">
      <div><code>${esc(ref.path)}${ref.symbol ? ' :: ' + esc(ref.symbol) : ''}</code><small>${esc(ref.role)}</small></div>
      <span class="ref-action">Open in VS Code ↗</span>
    </button>`).join('');
}

function artifactReferences(e) {
  return (e.artifacts || []).map(a => `
    <a class="ref artifact-ref" href="/api/file?path=${encodeURIComponent(a.path)}" target="_blank" rel="noreferrer">
      <div><code>${esc(a.path)}</code><small>${esc(a.kind)} · ${esc(a.description)}</small></div>
      <span class="ref-action">View artifact ↗</span>
    </a>`).join('');
}

function provenanceSection(title, markdown) {
  if (!markdown) return '';
  return `<section class="inspector-section"><h3>${esc(title)}</h3><div class="markdown-body">${renderMarkdown(markdown)}</div></section>`;
}

function renderProvenanceTab(e) {
  const code = codeReferences(e);
  const artifacts = artifactReferences(e);
  return `
    <div class="inspector-content">
      <section class="inspector-section">
        <h3>Code</h3>
        <div class="ref-list">${code || '<p class="muted">No code references recorded.</p>'}</div>
      </section>
      <section class="inspector-section">
        <h3>Exact code snapshot</h3>
        <div class="snapshot-card">
          <div><span>commit</span><code>${esc(e.code_snapshot.commit)}</code></div>
          <div><span>patch</span><code>${esc(e.code_snapshot.patch || 'none')}</code></div>
        </div>
      </section>
      ${provenanceSection('Experiment', sectionText(e, 'Experiment'))}
      ${provenanceSection('Configuration / environment', sectionText(e, 'Configuration / environment'))}
      ${provenanceSection('Commands / replay', sectionText(e, 'Commands / replay'))}
      ${provenanceSection('Inputs', sectionText(e, 'Inputs'))}
      <section class="inspector-section">
        <h3>Artifacts</h3>
        <div class="ref-list">${artifacts || '<p class="muted">No artifacts recorded.</p>'}</div>
      </section>
      <section class="inspector-section">
        <h3>Labcoat note</h3>
        <a class="ref artifact-ref" href="/api/file?path=${encodeURIComponent(e.note_path)}" target="_blank" rel="noreferrer">
          <div><code>${esc(e.note_path)}</code><small>canonical experiment record</small></div>
          <span class="ref-action">View note ↗</span>
        </a>
      </section>
    </div>`;
}

function renderInspector(e) {
  const canBack = state.navIndex > 0;
  const canForward = state.navIndex >= 0 && state.navIndex < state.navHistory.length - 1;
  let body = renderOverviewTab(e);
  if (state.inspectorTab === 'lineage') body = renderLineageTab(e);
  if (state.inspectorTab === 'provenance') body = renderProvenanceTab(e);

  els.inspector.innerHTML = `
    <div class="inspector-header">
      <div class="inspector-nav">
        <div class="nav-buttons">
          <button class="nav-button" data-nav="back" ${canBack ? '' : 'disabled'} title="Previous inspected experiment">←</button>
          <button class="nav-button" data-nav="forward" ${canForward ? '' : 'disabled'} title="Next inspected experiment">→</button>
        </div>
        <button class="locate-button" type="button">Locate in lineage</button>
      </div>
      <div class="selection-context">VIEWING · ${esc(e.direction)} · ${esc(e.date)}</div>
      <h2>${esc(e.headline)}</h2>
      <div class="experiment-id">${esc(e.id)}</div>
      <div class="badge-row">
        ${badge(e.class)} ${badge(e.domain)} ${badge(e.state)}
        ${e.status ? badge(e.status, `status-${e.status}`) : ''}
        ${e.decision ? badge(e.decision) : ''}
      </div>
    </div>
    <div class="inspector-tabs" role="tablist" aria-label="Experiment details">
      <button role="tab" class="inspector-tab ${state.inspectorTab === 'overview' ? 'active' : ''}" data-tab="overview">Overview</button>
      <button role="tab" class="inspector-tab ${state.inspectorTab === 'lineage' ? 'active' : ''}" data-tab="lineage">Lineage</button>
      <button role="tab" class="inspector-tab ${state.inspectorTab === 'provenance' ? 'active' : ''}" data-tab="provenance">Code & replay</button>
    </div>
    ${body}`;

  els.inspector.querySelector('[data-nav="back"]')?.addEventListener('click', () => navigateHistory(-1));
  els.inspector.querySelector('[data-nav="forward"]')?.addEventListener('click', () => navigateHistory(1));
  els.inspector.querySelector('.locate-button')?.addEventListener('click', locateSelectedInLineage);
  els.inspector.querySelectorAll('.inspector-tab').forEach(tab => tab.addEventListener('click', () => setInspectorTab(tab.dataset.tab)));
  els.inspector.querySelectorAll('.lineage-link').forEach(btn => {
    btn.addEventListener('click', () => selectExperiment(btn.dataset.target));
    btn.addEventListener('mouseenter', () => setHoverExperiment(btn.dataset.target));
    btn.addEventListener('mouseleave', () => setHoverExperiment(null));
    btn.addEventListener('focus', () => setHoverExperiment(btn.dataset.target));
    btn.addEventListener('blur', () => setHoverExperiment(null));
  });
  els.inspector.querySelectorAll('.code-ref').forEach(link => link.addEventListener('click', async () => {
    const response = await fetch(`/api/source-link?path=${encodeURIComponent(link.dataset.path)}&editor=vscode`);
    if (response.ok) window.location.href = (await response.json()).url;
  }));
}

function showTooltip(event, e) {
  if (state.pan?.moved) return;
  els.tooltip.innerHTML = `<strong>${esc(e.id)} · ${esc(e.status || e.state)}</strong>${esc(e.headline)}<br><span style="opacity:.75">${esc(e.class)} · ${esc(e.direction)} · ${esc(e.decision || '')}</span>`;
  els.tooltip.hidden = false;
  els.tooltip.style.left = `${Math.min(event.clientX + 14, window.innerWidth - 330)}px`;
  els.tooltip.style.top = `${Math.min(event.clientY + 14, window.innerHeight - 120)}px`;
}
function hideTooltip() { els.tooltip.hidden = true; }


function setHoverExperiment(id) {
  state.hovered = id || null;
  document.querySelectorAll('.node-card.hovered, .edge.hovered, .relation-label.hovered').forEach(el => el.classList.remove('hovered'));
  if (!state.hovered || state.view !== 'lineage') return;

  const node = els.viz.querySelector(`[data-experiment="${CSS.escape(state.hovered)}"]`);
  node?.classList.add('hovered');

  if (!state.selected || state.selected === state.hovered) return;
  const direct = els.viz.querySelector(`.edge[data-parent="${CSS.escape(state.selected)}"][data-child="${CSS.escape(state.hovered)}"], .edge[data-parent="${CSS.escape(state.hovered)}"][data-child="${CSS.escape(state.selected)}"]`);
  direct?.classList.add('hovered');
  const label = els.viz.querySelector(`.relation-label[data-parent="${CSS.escape(state.selected)}"][data-child="${CSS.escape(state.hovered)}"], .relation-label[data-parent="${CSS.escape(state.hovered)}"][data-child="${CSS.escape(state.selected)}"]`);
  label?.classList.add('hovered');
}

function togglePanMode(force) {
  state.panMode = typeof force === 'boolean' ? force : !state.panMode;
  els.panToggle.classList.toggle('active', state.panMode);
  els.panToggle.setAttribute('aria-pressed', String(state.panMode));
  els.viz.classList.toggle('pan-enabled', state.panMode && state.view === 'lineage');
}

function beginPan(event) {
  const modifierHeld = event.metaKey || event.ctrlKey;
  const canPan = state.panMode || modifierHeld;
  if (state.view !== 'lineage' || event.button !== 0 || !canPan) return;
  state.pan = {
    pointerId: event.pointerId,
    startX: event.clientX,
    startY: event.clientY,
    scrollLeft: els.viz.scrollLeft,
    scrollTop: els.viz.scrollTop,
    moved: false,
    captured: false,
  };
}

function movePan(event) {
  const pan = state.pan;
  if (!pan || pan.pointerId !== event.pointerId) return;
  const dx = event.clientX - pan.startX;
  const dy = event.clientY - pan.startY;
  if (!pan.moved && Math.hypot(dx, dy) > 4) {
    pan.moved = true;
    hideTooltip();
    els.viz.classList.add('panning');
    els.viz.setPointerCapture?.(event.pointerId);
    pan.captured = true;
  }
  if (!pan.moved) return;
  event.preventDefault();
  els.viz.scrollLeft = pan.scrollLeft - dx;
  els.viz.scrollTop = pan.scrollTop - dy;
}

function endPan(event) {
  const pan = state.pan;
  if (!pan || pan.pointerId !== event.pointerId) return;
  if (pan.moved) state.suppressClickUntil = performance.now() + 160;
  if (pan.captured) els.viz.releasePointerCapture?.(event.pointerId);
  els.viz.classList.remove('panning');
  state.pan = null;
}

function clampZoom(value) {
  return Math.max(0.4, Math.min(2.5, value));
}

function updateZoomLabel() {
  els.zoomValue.textContent = `${Math.round(state.zoom * 100)}%`;
}

function setZoom(value, {focusSelected=false, preserveCenter=true}={}) {
  const oldZoom = state.zoom;
  let centerX = 0;
  let centerY = 0;
  if (state.view === 'lineage' && preserveCenter && oldZoom > 0) {
    centerX = (els.viz.scrollLeft + els.viz.clientWidth / 2) / oldZoom;
    centerY = (els.viz.scrollTop + els.viz.clientHeight / 2) / oldZoom;
  }

  state.zoom = clampZoom(Math.round(value * 100) / 100);
  updateZoomLabel();
  if (state.view !== 'lineage') return;
  renderLineage();

  requestAnimationFrame(() => {
    if (focusSelected && state.selected) {
      focusExperimentNode(state.selected, 'auto');
      return;
    }
    if (preserveCenter) {
      els.viz.scrollTo({
        left: Math.max(0, centerX * state.zoom - els.viz.clientWidth / 2),
        top: Math.max(0, centerY * state.zoom - els.viz.clientHeight / 2),
        behavior: 'auto',
      });
    }
  });
}

function normalizeWheelDelta(event) {
  let delta = event.deltaY;
  if (event.deltaMode === 1) delta *= 16;
  else if (event.deltaMode === 2) delta *= Math.max(window.innerHeight, 800);
  return Math.max(-LINEAGE_WHEEL_DELTA_LIMIT, Math.min(LINEAGE_WHEEL_DELTA_LIMIT, delta));
}

function setZoomAt(value, clientX, clientY) {
  if (state.view !== 'lineage') return;
  const oldZoom = state.zoom;
  const nextZoom = clampZoom(value);
  if (Math.abs(nextZoom - oldZoom) < 0.001) return;

  const rect = els.viz.getBoundingClientRect();
  const localX = clientX - rect.left;
  const localY = clientY - rect.top;
  const graphX = (els.viz.scrollLeft + localX) / oldZoom;
  const graphY = (els.viz.scrollTop + localY) / oldZoom;

  state.zoom = Math.round(nextZoom * 1000) / 1000;
  updateZoomLabel();
  renderLineage();

  requestAnimationFrame(() => {
    els.viz.scrollTo({
      left: Math.max(0, graphX * state.zoom - localX),
      top: Math.max(0, graphY * state.zoom - localY),
      behavior: 'auto',
    });
  });
}

function fitLineage() {
  if (state.view !== 'lineage') return;
  const availableWidth = Math.max(320, els.viz.clientWidth - 30);
  const availableHeight = Math.max(360, els.viz.clientHeight - 30);
  const fit = Math.min(availableWidth / state.graphBaseWidth, availableHeight / state.graphBaseHeight);
  setZoom(Math.min(1.15, fit), {focusSelected:false, preserveCenter:false});
  els.viz.scrollTo({left:0, top:0, behavior:'smooth'});
}

function focusExperimentNode(id, behavior='smooth') {
  if (state.view !== 'lineage') return;
  const node = els.viz.querySelector(`[data-experiment="${CSS.escape(id)}"]`);
  if (!node) return;
  const containerRect = els.viz.getBoundingClientRect();
  const nodeRect = node.getBoundingClientRect();
  const dx = nodeRect.left - containerRect.left - containerRect.width / 2 + nodeRect.width / 2;
  const dy = nodeRect.top - containerRect.top - containerRect.height / 2 + nodeRect.height / 2;
  els.viz.scrollBy({left: dx, top: dy, behavior});
  node.classList.remove('pulse');
  requestAnimationFrame(() => node.classList.add('pulse'));
}

function locateSelectedInLineage() {
  state.view = 'lineage';
  render();
  if (state.selected) requestAnimationFrame(() => focusExperimentNode(state.selected));
}

function computeContext(selected) {
  const directNodes = new Set(selected ? [selected] : []);
  const directEdges = new Set();
  if (!selected) return {directNodes, directEdges};
  state.data.graph.edges.forEach((edge, index) => {
    if (edge.parent_id === selected || edge.child_id === selected) {
      directEdges.add(index);
      directNodes.add(edge.parent_id);
      directNodes.add(edge.child_id);
    }
  });
  return {directNodes, directEdges};
}

function renderLineage() {
  els.title.textContent = 'Reasoning lineage';
  els.subtitle.textContent = state.selected
    ? 'Selected experiment is highlighted. Connected arrows show what motivated it and what it led to; use Locate when you want to recenter.'
    : 'Explicit parent links from Labcoat notes. Select a node to reveal its local reasoning path.';
  els.lineageControls.hidden = false;
  els.timelineControls.hidden = true;
  els.viz.classList.add('lineage-mode');
  els.viz.classList.toggle('pan-enabled', state.panMode);

  const visible = new Set(visibleExperiments().map(e => e.id));
  const nodes = state.data.graph.nodes;
  const exps = Object.fromEntries(state.data.experiments.map(e => [e.id,e]));
  const dirs = [...new Set(nodes.map(n => n.direction))];
  const dirIndex = Object.fromEntries(dirs.map((d,i) => [d,i]));
  const depthMax = Math.max(...nodes.map(n => n.depth));
  const width = Math.max(980, 190 + (depthMax + 1) * 210);
  const height = Math.max(620, 90 + dirs.length * 130);
  state.graphBaseWidth = width;
  state.graphBaseHeight = height;

  const pos = {};
  const counts = {};
  nodes.forEach(n => {
    const key = `${n.direction}|${n.depth}`;
    const slot = counts[key] || 0;
    counts[key] = slot + 1;
    pos[n.id] = { x: 150 + n.depth * 210, y: 70 + dirIndex[n.direction] * 130 + slot * 54 };
  });

  const selected = state.selected;
  const {directNodes, directEdges} = computeContext(selected);
  const relationLabels = [];
  const edges = state.data.graph.edges.map((edge,i) => {
    const a = pos[edge.parent_id], b = pos[edge.child_id];
    if (!a || !b) return '';
    const x1 = a.x + 155, y1 = a.y + 24, x2 = b.x, y2 = b.y + 24;
    const c1 = x1 + 55, c2 = x2 - 55;
    const isDirect = directEdges.has(i);
    if (isDirect) {
      const mx = (x1 + x2) / 2;
      const my = (y1 + y2) / 2 - 8;
      const labelWidth = Math.max(58, edge.relation.length * 6.4 + 18);
      relationLabels.push(`<g class="relation-label" data-parent="${esc(edge.parent_id)}" data-child="${esc(edge.child_id)}" transform="translate(${mx},${my})"><rect x="${-labelWidth/2}" y="-10" width="${labelWidth}" height="20"></rect><text text-anchor="middle" y="4">${esc(edge.relation)}</text></g>`);
    }
    return `<path class="edge ${isDirect ? 'highlight' : selected ? 'context-dim' : ''}" data-parent="${esc(edge.parent_id)}" data-child="${esc(edge.child_id)}" d="M ${x1} ${y1} C ${c1} ${y1}, ${c2} ${y2}, ${x2} ${y2}"/>`;
  }).join('');
  const labels = dirs.map((d,i) => `<text class="direction-label" x="8" y="${82+i*130}">${esc(d)}</text>`).join('');
  const nodeSvg = nodes.map(n => {
    const p = pos[n.id], e = exps[n.id], isVisible = visible.has(n.id), isSelected = n.id === selected;
    const isContext = !selected || directNodes.has(n.id);
    const color = statusColors[n.status || n.state] || 'var(--muted)';
    const short = e.headline.length > 28 ? e.headline.slice(0,25) + '…' : e.headline;
    return `<g class="node-card ${!isVisible ? 'filter-dim' : ''} ${selected && !isContext ? 'context-dim' : ''} ${isSelected ? 'selected' : ''} ${state.hovered === n.id ? 'hovered' : ''}" data-experiment="${esc(n.id)}" transform="translate(${p.x},${p.y})" role="button" tabindex="0" aria-label="${esc(n.id)} ${esc(e.headline)}">
      ${isSelected ? '<rect class="selection-halo" x="-5" y="-5" width="165" height="58"></rect>' : ''}
      <rect class="node-body" width="155" height="48"></rect>
      <rect class="status-bar" width="4" height="48" style="fill:${color}"></rect>
      <g clip-path="url(#node-clip)">
        <text class="title" x="12" y="17">${esc(n.id.slice(-3))} · ${esc(n.domain)}</text>
        <text class="small" x="12" y="33">${esc(short)}</text>
      </g>
    </g>`;
  }).join('');

  const scaledWidth = Math.round(width * state.zoom);
  const scaledHeight = Math.round(height * state.zoom);
  els.viz.innerHTML = `<div class="lineage-wrap" style="width:${scaledWidth}px;height:${scaledHeight}px"><svg class="lineage-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="Labcoat experiment lineage graph"><defs><clipPath id="node-clip"><rect x="7" y="5" width="143" height="38" rx="5"></rect></clipPath></defs>${labels}${edges}${relationLabels.join('')}${nodeSvg}</svg></div>`;
  updateZoomLabel();

  els.viz.querySelectorAll('.node-card').forEach(node => {
    const e = exps[node.dataset.experiment];
    node.addEventListener('click', () => {
      if (performance.now() < state.suppressClickUntil) return;
      selectExperiment(e.id, {reveal:false});
    });
    node.addEventListener('keydown', ev => {
      if (ev.key === 'Enter' || ev.key === ' ') {
        ev.preventDefault();
        selectExperiment(e.id, {reveal:false});
      }
    });
    node.addEventListener('mouseenter', () => setHoverExperiment(e.id));
    node.addEventListener('mousemove', ev => showTooltip(ev,e));
    node.addEventListener('mouseleave', () => { hideTooltip(); setHoverExperiment(null); });
    node.addEventListener('focus', () => setHoverExperiment(e.id));
    node.addEventListener('blur', () => setHoverExperiment(null));
  });
}

function updateTimelineOrderControls() {
  const newestFirst = state.timelineOrder === 'desc';
  els.timelineOldest.classList.toggle('active', !newestFirst);
  els.timelineNewest.classList.toggle('active', newestFirst);
  els.timelineOldest.setAttribute('aria-pressed', String(!newestFirst));
  els.timelineNewest.setAttribute('aria-pressed', String(newestFirst));
}

function renderTimeline() {
  els.title.textContent = 'Timeline';
  els.subtitle.textContent = state.timelineOrder === 'desc'
    ? 'Reverse chronology: newest experiments first.'
    : 'Chronological history: oldest experiments first.';
  els.lineageControls.hidden = true;
  els.timelineControls.hidden = false;
  els.viz.classList.remove('lineage-mode');
  updateTimelineOrderControls();

  const ordered = [...visibleExperiments()].sort((a, b) => {
    const dateOrder = String(a.date).localeCompare(String(b.date));
    if (dateOrder) return dateOrder;
    return a.id.localeCompare(b.id);
  });
  if (state.timelineOrder === 'desc') ordered.reverse();

  const groups = new Map();
  ordered.forEach(e => {
    if (!groups.has(e.date)) groups.set(e.date, []);
    groups.get(e.date).push(e);
  });

  const html = [...groups.entries()].map(([date, items]) => `<div class="timeline-day"><div class="timeline-date">${esc(date)}</div><div class="timeline-items">${items.map(e => `<button class="list-card ${e.id === state.selected ? 'selected' : ''}" data-experiment="${esc(e.id)}"><strong>${esc(e.id)} · ${esc(e.headline)}</strong><div class="meta"><span>${esc(e.direction)}</span><span>${esc(e.class)}</span><span class="status-${esc(e.status)}">${esc(e.status || e.state)}</span><span>${esc(e.decision || '')}</span></div></button>`).join('')}</div></div>`).join('');
  els.viz.innerHTML = `<div class="timeline">${html || '<div class="empty">No experiments match these filters.</div>'}</div>`;
  bindExperimentButtons();
}

function renderDirections() {
  els.title.textContent = 'Research directions';
  els.subtitle.textContent = 'Human-defined direction clusters. These organize the search space without inventing causal edges.';
  els.lineageControls.hidden = true;
  els.timelineControls.hidden = true;
  els.viz.classList.remove('lineage-mode');
  const visible = visibleExperiments();
  const groups = {};
  visible.forEach(e => (groups[e.direction] ||= []).push(e));
  els.viz.innerHTML = `<div class="direction-grid">${Object.entries(groups).map(([direction, items]) => {
    const supported = items.filter(e => e.status === 'SUPPORTED').length;
    const rejected = items.filter(e => e.status === 'REJECTED').length;
    return `<section class="direction-card"><header><div><h3>${esc(direction)}</h3><small class="muted">${items.length} experiments</small></div><div>${supported ? badge(`${supported} supported`,'status-SUPPORTED') : ''}${rejected ? badge(`${rejected} rejected`,'status-REJECTED') : ''}</div></header><div class="experiments">${items.map(e => `<button class="list-card ${e.id === state.selected ? 'selected' : ''}" data-experiment="${esc(e.id)}"><strong>${esc(e.id)}</strong><div>${esc(e.headline)}</div></button>`).join('')}</div></section>`;
  }).join('') || '<div class="empty">No directions match these filters.</div>'}</div>`;
  bindExperimentButtons();
}

function renderFiles() {
  els.title.textContent = 'Code history';
  els.subtitle.textContent = 'Every recorded experiment that materially touched an implementation, test, benchmark, config, or analysis file.';
  els.lineageControls.hidden = true;
  els.timelineControls.hidden = true;
  els.viz.classList.remove('lineage-mode');
  const allowed = new Set(visibleExperiments().map(e => e.id));
  const cards = Object.entries(state.data.files).map(([path, history]) => {
    const filtered = history.filter(item => allowed.has(item.experiment_id));
    if (!filtered.length) return '';
    return `<section class="file-card"><header><code>${esc(path)}</code><span class="muted">${filtered.length} experiments</span></header><div class="file-history">${filtered.map(item => `<button class="list-card ${item.experiment_id === state.selected ? 'selected' : ''}" data-experiment="${esc(item.experiment_id)}"><strong>${esc(item.experiment_id)} · ${esc(item.symbol || item.role)}</strong><div class="meta"><span>${esc(item.role)}</span><span class="status-${esc(item.status)}">${esc(item.status || '')}</span><span>${esc(item.decision || '')}</span></div><div>${esc(item.headline)}</div></button>`).join('')}</div></section>`;
  }).join('');
  els.viz.innerHTML = `<div class="file-list">${cards || '<div class="empty">No code references match these filters.</div>'}</div>`;
  bindExperimentButtons();
}

function bindExperimentButtons() {
  els.viz.querySelectorAll('[data-experiment]').forEach(btn => btn.addEventListener('click', () => selectExperiment(btn.dataset.experiment)));
}

function render() {
  if (state.view !== 'lineage') els.viz.classList.remove('pan-enabled');
  document.querySelectorAll('.view-button').forEach(btn => btn.classList.toggle('active', btn.dataset.view === state.view));
  if (state.view === 'lineage') renderLineage();
  else if (state.view === 'timeline') renderTimeline();
  else if (state.view === 'directions') renderDirections();
  else renderFiles();
}

function setView(view) {
  state.view = view;
  render();
  if (view === 'lineage' && state.selected) requestAnimationFrame(() => focusExperimentNode(state.selected));
}

async function loadLabcoatExport() {
  const response = await fetch('/api/export', {cache:'no-store'});
  if (!response.ok) throw new Error(`Labcoat API failed: ${response.status}`);
  return response.json();
}

async function refreshLabcoat() {
  const previousScrollLeft = els.viz.scrollLeft;
  const previousScrollTop = els.viz.scrollTop;
  const previousDirection = state.direction;
  setLiveStatus('refreshing', 'Updating…');

  const next = await loadLabcoatExport();
  state.data = next;
  els.repo.textContent = state.data.repository_root;
  replaceSelectOptions(els.direction, Object.keys(state.data.graph.directions), previousDirection);
  state.direction = els.direction.value;

  const selectedStillExists = state.selected && experimentById(state.selected);
  if (!selectedStillExists) {
    state.selected = null;
    state.inspectorTab = 'overview';
    els.inspector.innerHTML = '<div class="inspector-placeholder"><div class="placeholder-mark">↗</div><h2>Inspect an experiment</h2><p>The previously selected experiment is no longer present in the current valid Labcoat history.</p></div>';
  }

  renderStats();
  renderLegend();
  render();
  if (state.view === 'lineage') {
    requestAnimationFrame(() => {
      els.viz.scrollLeft = previousScrollLeft;
      els.viz.scrollTop = previousScrollTop;
    });
  }
  if (state.selected && experimentById(state.selected)) renderInspector(experimentById(state.selected));
  setLiveStatus('live', 'Live');
}

function connectLiveUpdates() {
  const source = new EventSource('/api/events');
  source.addEventListener('labcoat-ready', event => {
    const payload = JSON.parse(event.data);
    if (payload.reload_error) setLiveStatus('error', 'Last good state', payload.reload_error);
    else setLiveStatus('live', 'Live');
  });
  source.addEventListener('labcoat-updated', async () => {
    try {
      await refreshLabcoat();
    } catch (error) {
      setLiveStatus('error', 'Refresh failed', error.message);
      console.error(error);
    }
  });
  source.addEventListener('labcoat-error', event => {
    const payload = JSON.parse(event.data);
    setLiveStatus('error', 'Last good state', payload.error);
  });
  source.onopen = () => {
    if (!els.liveStatus.classList.contains('error')) setLiveStatus('live', 'Live');
  };
  source.onerror = () => {
    if (!els.liveStatus.classList.contains('error')) setLiveStatus('reconnecting', 'Reconnecting…');
  };
  return source;
}

async function init() {
  state.data = await loadLabcoatExport();
  els.repo.textContent = state.data.repository_root;
  fillSelect(els.status, ['SUPPORTED','REJECTED','INCONCLUSIVE','BLOCKED']);
  fillSelect(els.klass, ['EXPLORATORY','CONFIRMATORY','REPRODUCTION']);
  fillSelect(els.direction, Object.keys(state.data.graph.directions));
  renderStats();
  renderLegend();
  render();

  const hash = new URLSearchParams(location.hash.replace(/^#/, '')).get('experiment');
  if (hash && experimentById(hash)) selectExperiment(hash);
  connectLiveUpdates();
}

document.querySelectorAll('.view-button').forEach(btn => btn.addEventListener('click', () => setView(btn.dataset.view)));
els.search.addEventListener('input', ev => { state.query = ev.target.value; render(); });
els.status.addEventListener('change', ev => { state.status = ev.target.value; render(); });
els.klass.addEventListener('change', ev => { state.experimentClass = ev.target.value; render(); });
els.direction.addEventListener('change', ev => { state.direction = ev.target.value; render(); });
els.zoomOut.addEventListener('click', () => setZoom(state.zoom / 1.2));
els.zoomIn.addEventListener('click', () => setZoom(state.zoom * 1.2));
els.zoomReset.addEventListener('click', () => setZoom(1));
els.zoomFit.addEventListener('click', fitLineage);
els.panToggle.addEventListener('click', () => togglePanMode());
els.hoverColor.addEventListener('input', ev => {
  document.documentElement.style.setProperty('--hover-accent', ev.target.value);
});
els.timelineOldest.addEventListener('click', () => { state.timelineOrder = 'asc'; if (state.view === 'timeline') renderTimeline(); });
els.timelineNewest.addEventListener('click', () => { state.timelineOrder = 'desc'; if (state.view === 'timeline') renderTimeline(); });
els.viz.addEventListener('pointerdown', beginPan);
els.viz.addEventListener('pointermove', movePan);
els.viz.addEventListener('pointerup', endPan);
els.viz.addEventListener('pointercancel', endPan);
els.viz.addEventListener('wheel', ev => {
  if (state.view !== 'lineage' || !(ev.ctrlKey || ev.metaKey)) return;
  ev.preventDefault();
  const delta = normalizeWheelDelta(ev);
  const factor = Math.exp(-delta * LINEAGE_ZOOM_SENSITIVITY);
  setZoomAt(state.zoom * factor, ev.clientX, ev.clientY);
}, {passive:false});

init().catch(err => {
  els.viz.innerHTML = `<div class="empty"><strong>Labcoat failed to load.</strong><br>${esc(err.message)}</div>`;
  console.error(err);
});
