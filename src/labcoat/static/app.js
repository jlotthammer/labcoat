const LINEAGE_ZOOM_SENSITIVITY = 0.0009;
const LINEAGE_WHEEL_DELTA_LIMIT = 60;

const state = {
  data: null,
  view: 'lineage',
  selected: null,
  inspectorTab: 'overview',
  query: '',
  outcome: '',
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
  annotations: {},
  preregistration: {},
  annotationsInFlight: new Set(),
};

const els = {
  viz: document.getElementById('visualization'),
  inspector: document.getElementById('inspector'),
  tooltip: document.getElementById('tooltip'),
  title: document.getElementById('viewTitle'),
  subtitle: document.getElementById('viewSubtitle'),
  legend: document.getElementById('legend'),
  search: document.getElementById('searchInput'),
  outcome: document.getElementById('outcomeFilter'),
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

const outcomeColors = {
  SUPPORTED: 'var(--supported)',
  REJECTED: 'var(--rejected)',
  INCONCLUSIVE: 'var(--inconclusive)',
  BLOCKED: 'var(--blocked)',
  ACTIVE: 'var(--active)',
};

// Desktop preferences arrive as query parameters because the main window runs
// on the backend's origin, where Tauri IPC is unavailable. Absent in a plain
// browser, which is why both have defaults.
const shellPrefs = new URLSearchParams(location.search);
const PREFERRED_EDITOR = shellPrefs.get('editor') === 'cursor' ? 'cursor' : 'vscode';
const PREFERRED_THEME = ['light', 'dark'].includes(shellPrefs.get('theme'))
  ? shellPrefs.get('theme')
  : 'system';

if (PREFERRED_THEME !== 'system') {
  document.documentElement.dataset.theme = PREFERRED_THEME;
}

function esc(value) {
  return String(value ?? '').replace(/[&<>'"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[ch]));
}

// Values reaching here are already HTML-escaped by esc(), so quoting is safe.
// Reject any scheme that could execute (javascript:, data:, vbscript:).
function safeHref(url) {
  const scheme = /^([a-z][a-z0-9+.-]*):/i.exec(url);
  if (!scheme) return url;
  return ['http', 'https', 'mailto'].includes(scheme[1].toLowerCase()) ? url : '';
}

function renderInlineMarkdown(value) {
  let text = esc(value);
  text = text.replace(/`([^`]+)`/g, '<code>$1</code>');
  text = text.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/__([^_]+)__/g, '<strong>$1</strong>');
  text = text.replace(/\*([^*]+)\*/g, '<em>$1</em>');
  text = text.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (whole, label, target) => {
    // A repo-relative source path, optionally "path:symbol", opens in the editor
    // through the same handler as structured code_refs.
    // The character class excludes ":" and "//", so URIs never match here.
    const source = /^([\w./-]+\.\w+)(?::([\w.]+))?$/.exec(target);
    if (source) {
      const symbol = source[2] ? ` data-symbol="${source[2]}"` : '';
      return `<a class="code-ref inline-code-ref" data-path="${source[1]}"${symbol}>${label}</a>`;
    }
    const href = safeHref(target);
    return href ? `<a href="${href}">${label}</a>` : label;
  });
  return text;
}

// Split one GFM table row into trimmed cells, honouring backslash-escaped pipes.
function splitTableRow(line) {
  const HOLD = '\u0000';
  let text = line.trim().replace(/\\\|/g, HOLD);
  if (text.startsWith('|')) text = text.slice(1);
  if (text.endsWith('|')) text = text.slice(0, -1);
  return text.split('|').map(cell => cell.trim().split(HOLD).join('|'));
}

// Return per-column alignment if `line` is a GFM delimiter row, else null.
function tableAlignments(line) {
  if (!line || !line.includes('-')) return null;
  const cells = splitTableRow(line);
  if (!cells.length || !cells.every(cell => /^:?-+:?$/.test(cell))) return null;
  return cells.map(cell => {
    const left = cell.startsWith(':');
    const right = cell.endsWith(':');
    if (left && right) return 'center';
    if (right) return 'right';
    if (left) return 'left';
    return '';
  });
}

function renderMarkdown(markdown) {
  const lines = String(markdown || '').replace(/\r\n/g, '\n').split('\n');
  const out = [];
  let paragraph = [];
  let listStack = [];
  let inCode = false;
  let code = [];
  let codeLanguage = '';

  const flushParagraph = () => {
    if (!paragraph.length) return;
    out.push(`<p>${renderInlineMarkdown(paragraph.join(' '))}</p>`);
    paragraph = [];
  };
  const closeList = (toDepth = 0) => {
    while (listStack.length > toDepth) out.push(`</${listStack.pop().type}>`);
  };

  for (let i = 0; i < lines.length; i++) {
    const rawLine = lines[i];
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

    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      flushParagraph();
      closeList();
      const level = Math.min(6, heading[1].length + 1);
      out.push(`<h${level}>${renderInlineMarkdown(heading[2])}</h${level}>`);
      continue;
    }

    // GFM pipe table: a header row followed by a delimiter row.
    if (line.includes('|')) {
      const align = tableAlignments(lines[i + 1]);
      if (align) {
        flushParagraph();
        closeList();
        const header = splitTableRow(line);
        const body = [];
        let j = i + 2;
        while (j < lines.length && lines[j].trim() && lines[j].includes('|')) {
          body.push(splitTableRow(lines[j]));
          j += 1;
        }
        const cell = (tag, text, index) => {
          const style = align[index] ? ` style="text-align:${align[index]}"` : '';
          return `<${tag}${style}>${renderInlineMarkdown(text ?? '')}</${tag}>`;
        };
        // Normalise ragged rows to the header width, as GFM specifies.
        const headRow = header.map((text, index) => cell('th', text, index)).join('');
        out.push(`<table><thead><tr>${headRow}</tr></thead>`);
        if (body.length) {
          const rows = body
            .map(row => `<tr>${header.map((ignored, index) => cell('td', row[index], index)).join('')}</tr>`)
            .join('');
          out.push(`<tbody>${rows}</tbody>`);
        }
        out.push('</table>');
        i = j - 1;
        continue;
      }
    }

    const item = line.match(/^(\s*)([-*]|\d+\.)\s+(.+)$/);
    if (item) {
      flushParagraph();
      const indent = item[1].length;
      const type = /^\d/.test(item[2]) ? 'ol' : 'ul';
      while (listStack.length && indent < listStack[listStack.length - 1].indent) {
        out.push(`</${listStack.pop().type}>`);
      }
      const top = listStack[listStack.length - 1];
      if (!top || indent > top.indent) {
        listStack.push({ type, indent });
        out.push(`<${type}>`);
      } else if (top.type !== type) {
        out.push(`</${listStack.pop().type}>`);
        listStack.push({ type, indent });
        out.push(`<${type}>`);
      }
      out.push(`<li>${renderInlineMarkdown(item[3])}</li>`);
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
    if (state.outcome && e.outcome !== state.outcome) return false;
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
  const supported = exps.filter(e => e.outcome === 'SUPPORTED').length;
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
    `<span class="legend-item outcome-${s}"><span class="dot"></span>${s}</span>`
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
  // Annotations are read fresh rather than pushed: they are not part of the note
  // graph, so they must not force a full store reload through the note watcher.
  if (changed || state.annotations[id] === undefined) loadAnnotations(id);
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

// Split a CSV line, honouring double-quoted fields (pandas quotes on demand).
function splitCsvLine(line) {
  const cells = [];
  let cell = '';
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (quoted) {
      if (ch === '"' && line[i + 1] === '"') { cell += '"'; i++; }
      else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ',') { cells.push(cell); cell = ''; }
    else cell += ch;
  }
  cells.push(cell);
  return cells;
}

const PREVIEW_ROWS = 200;

function csvTable(text) {
  const lines = text.replace(/\r\n/g, '\n').split('\n').filter(l => l.trim());
  if (!lines.length) return '<p class="muted">Empty file.</p>';
  const head = splitCsvLine(lines[0]);
  const body = lines.slice(1, PREVIEW_ROWS + 1).map(splitCsvLine);
  const truncated = lines.length - 1 - body.length;
  return `<table><thead><tr>${head.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead>`
    + `<tbody>${body.map(r => `<tr>${head.map((ignored, i) => `<td>${esc(r[i] ?? '')}</td>`).join('')}</tr>`).join('')}</tbody></table>`
    + (truncated > 0 ? `<p class="muted">${truncated.toLocaleString()} further rows not shown.</p>` : '');
}

function directoryList(payload) {
  return `<ul class="artifact-dir">${payload.entries.map(entry => entry.is_dir
    ? `<li><code>${esc(entry.name)}/</code></li>`
    : `<li><button class="artifact-child" data-artifact="${esc(entry.path)}"><code>${esc(entry.name)}</code></button>`
      + `<small class="muted">${entry.bytes.toLocaleString()} B</small></li>`).join('')}</ul>`;
}

// Evidence is rendered from the artifact itself, never retyped into the note.
async function renderArtifactPreview(host, path) {
  host.innerHTML = '<p class="muted">Loading…</p>';
  const url = `/api/file?path=${encodeURIComponent(path)}`;
  const response = await fetch(url);
  if (!response.ok) {
    host.innerHTML = `<p class="muted">Could not read artifact (${response.status}).</p>`;
    return;
  }
  const type = response.headers.get('content-type') || '';
  if (type.includes('application/json') && !/\.json$/i.test(path)) {
    host.innerHTML = directoryList(await response.json());
    return;
  }
  if (/\.(png|jpe?g|gif|webp|svg)$/i.test(path)) {
    host.innerHTML = `<img class="artifact-image" src="${url}" alt="${esc(path)}">`;
    return;
  }
  const text = await response.text();
  if (/\.csv$/i.test(path)) host.innerHTML = csvTable(text);
  else if (/\.json$/i.test(path)) {
    let pretty = text;
    try { pretty = JSON.stringify(JSON.parse(text), null, 2); } catch { /* show raw */ }
    host.innerHTML = `<pre><code>${esc(pretty)}</code></pre>`;
  } else host.innerHTML = `<pre><code>${esc(text.slice(0, 20000))}</code></pre>`;
}

function metricCards(e) {
  return (e.summary_metrics || []).map(m => `
    <div class="metric-card">
      <div class="name">${esc(m.name)}</div>
      <div class="value">${esc(m.result)}${m.unit ? ' ' + esc(m.unit) : ''}</div>
      <small class="muted">baseline ${esc(m.baseline)} · ${esc(m.direction)}</small>
    </div>`).join('');
}

// Pull one "### Name" subsection out of a section body. "#### x" does not split,
// because the pattern requires whitespace after the third #.
function subsectionText(section, name) {
  for (const block of String(section || '').split(/^###\s+/m).slice(1)) {
    const newline = block.indexOf('\n');
    const title = (newline === -1 ? block : block.slice(0, newline)).trim();
    if (title === name) return (newline === -1 ? '' : block.slice(newline + 1)).trim();
  }
  return '';
}

// Drop one "### Name" block. Needed because the overview lifts the plain-language
// summary into its own section, and rendering the whole Interpretation body below
// it would print that subsection twice.
function withoutSubsection(section, name) {
  const parts = String(section || '').split(/^(?=###\s+)/m);
  return parts
    .filter(part => {
      const heading = /^###\s+(.+?)\s*$/m.exec(part);
      return !(heading && heading[1].trim() === name);
    })
    .join('')
    .trim();
}

function collapsible(title, markdown, {open = false} = {}) {
  if (!markdown) return '';
  return `<details class="inspector-details"${open ? ' open' : ''}>`
    + `<summary>${esc(title)}</summary>`
    + `<div class="markdown-body">${renderMarkdown(markdown)}</div></details>`;
}

// Pre-registration is meaningful only where a hypothesis was prespecified;
// exploratory work has none to protect. Mirrors PREREGISTERED_CLASSES.
const PREREGISTERED_CLASSES = new Set(['CONFIRMATORY', 'REPRODUCTION']);

async function loadPreregistration() {
  // Deferred off the first paint: the server walks git history to answer it.
  try {
    const response = await fetch('/api/preregistration', {cache:'no-store'});
    if (!response.ok) return;
    state.preregistration = (await response.json()).preregistration || {};
  } catch (problem) {
    return;  // an absent mark is not a claim either way
  }
  const current = experimentById(state.selected);
  if (current) renderInspector(current);
}

function preregistrationBadge(e) {
  if (!PREREGISTERED_CLASSES.has(e.class)) return '';
  const known = state.preregistration[e.id];
  if (known === true) return badge('pre-registered', 'outcome-SUPPORTED');
  if (known === false) return badge('not pre-registered', 'outcome-REJECTED');
  return '';  // null/undefined: unknowable, which is not the same as "no"
}

async function loadAnnotations(id) {
  // Agents append replies directly to disk, so this is refetched on every
  // selection rather than cached: the alternative is a cache whose only
  // invalidation signal is the note watcher, which deliberately ignores
  // annotations. `inFlight` guards against a render loop, not staleness.
  if (state.annotationsInFlight.has(id)) return;
  state.annotationsInFlight.add(id);
  if (state.annotations[id] === undefined) state.annotations[id] = null;
  try {
    const response = await fetch(`/api/annotations/${encodeURIComponent(id)}`);
    state.annotations[id] = response.ok ? await response.json() : {error: response.status};
  } catch (problem) {
    state.annotations[id] = {error: String(problem)};
  } finally {
    state.annotationsInFlight.delete(id);
  }
  const current = experimentById(state.selected);
  if (current && current.id === id) renderInspector(current);
}

async function submitAnnotation(id, body, scope) {
  const response = await fetch(`/api/annotations/${encodeURIComponent(id)}`, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({body, scope}),
  });
  state.annotations[id] = response.ok ? await response.json() : {error: response.status};
  const current = experimentById(state.selected);
  if (current && current.id === id) renderInspector(current);
}

function openAnnotationCount(e) {
  const data = state.annotations[e.id];
  if (!data || data.error) return 0;
  return (data.open || []).length + (data.malformed || []).length;
}

function annotationSection(e) {
  const data = state.annotations[e.id];
  const form = `
    <form class="annotation-form" data-experiment="${esc(e.id)}">
      <textarea name="body" rows="2" placeholder="Guidance for the agent on this experiment…" required></textarea>
      <div class="annotation-form-row">
        <input name="scope" type="text" placeholder="scope (optional): protocol, analysis, …">
        <button type="submit">Leave annotation</button>
      </div>
    </form>`;
  if (!data) return `<section class="inspector-section"><h3>Guidance</h3><p class="muted">Loading annotations…</p></section>`;
  if (data.error) {
    return `<section class="inspector-section"><h3>Guidance</h3>
      <p class="muted">Could not load annotations (${esc(data.error)}).</p></section>`;
  }
  const open = (data.open || []).map(a => `
    <li class="annotation is-open">
      <div class="annotation-body">${renderInlineMarkdown(a.body)}</div>
      <small class="muted">${esc(a.id)}${a.scope ? ' · ' + esc(a.scope) : ''}${a.at ? ' · ' + esc(a.at) : ''} · awaiting reply</small>
    </li>`).join('');
  const malformed = (data.malformed || []).map(m => `
    <li class="annotation is-malformed">
      <div class="annotation-body">Unreadable annotation</div>
      <small class="muted">${esc(m.path)} line ${esc(m.line)} — ${esc(m.reason)}</small>
    </li>`).join('');
  const resolved = (data.resolved || []).map(a => `
    <li class="annotation">
      <div class="annotation-body">${renderInlineMarkdown(a.body)}</div>
      <small class="muted">${esc(a.id)}${a.scope ? ' · ' + esc(a.scope) : ''}</small>
      <ul class="annotation-replies">${(a.replies || []).map(r => `
        <li><span class="reply-action">${esc(r.action)}</span> ${renderInlineMarkdown(r.body || '')}</li>`).join('')}</ul>
    </li>`).join('');
  const outstanding = open + malformed;
  return `
    <section class="inspector-section${outstanding ? ' emphasis-section' : ''}">
      <div class="section-title-row"><h3>Guidance</h3>${outstanding ? badge('awaiting reply', 'outcome-ACTIVE') : ''}</div>
      ${outstanding ? `<ul class="annotation-list">${outstanding}</ul>` : '<p class="muted">No annotations awaiting a reply.</p>'}
      ${form}
      ${resolved ? `<details class="inspector-details"><summary>Answered annotations</summary>
        <ul class="annotation-list">${resolved}</ul></details>` : ''}
    </section>`;
}

function renderOverviewTab(e) {
  const metrics = metricCards(e);
  const next = sectionText(e, 'Next hypothesis');
  const interpretation = sectionText(e, 'Interpretation');
  // Lead with the plain-language restatement when the note has one; fall back to
  // the full block so older notes still render.
  const plain = subsectionText(interpretation, 'Plain-language summary');
  const outcome = sectionText(e, 'Outcome');
  const outcomeBadge = e.outcome ? badge(e.outcome, `outcome-${e.outcome}`) : badge(e.state, 'outcome-ACTIVE');
  return `
    <div class="inspector-content">
      <section class="inspector-section emphasis-section">
        <div class="section-title-row"><h3>Question</h3>${preregistrationBadge(e)}</div>
        <div class="markdown-body">${renderMarkdown(sectionText(e, 'Hypothesis'))}</div>
      </section>
      <section class="inspector-section">
        <div class="section-title-row"><h3>Outcome</h3>${outcomeBadge}</div>
        <div class="markdown-body">${renderMarkdown(outcome || 'Not yet recorded.')}</div>
        ${metrics ? `<div class="metric-grid">${metrics}</div>` : ''}
      </section>
      ${annotationSection(e)}
      ${plain ? `<section class="inspector-section">
        <h3>What the evidence means</h3>
        <div class="markdown-body">${renderMarkdown(plain)}</div>
      </section>` : ''}
      <section class="inspector-section">
        ${collapsible('Expected observation', sectionText(e, 'Expected observation'))}
        ${collapsible('Evidence', sectionText(e, 'Results'))}
        ${plain
          ? collapsible('Observation, interpretation, limitations', withoutSubsection(interpretation, 'Plain-language summary'))
          : collapsible('What the evidence means', interpretation, {open: true})}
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
    <button class="ref code-ref" data-path="${esc(ref.path)}"${ref.symbol ? ` data-symbol="${esc(ref.symbol)}"` : ''}>
      <div><code>${esc(ref.path)}${ref.symbol ? ' :: ' + esc(ref.symbol) : ''}</code><small>${esc(ref.role)}</small></div>
      <span class="ref-action">Open in VS Code ↗</span>
    </button>`).join('');
}

function artifactReferences(e) {
  return (e.artifacts || []).map(a => {
    const meta = `<div><code>${esc(a.path)}</code><small>${esc(a.kind)} · ${esc(a.description)}${a.digest ? ` · ${esc(a.digest)}` : ''}</small></div>`;
    if (!a.is_external) {
      // Rendered inline rather than opened in a new window: the desktop webview
      // has no new-window handling, so target="_blank" silently did nothing.
      return `
    <div class="ref-group">
      <button class="ref artifact-ref" data-artifact="${esc(a.path)}" aria-expanded="false">
        ${meta}
        <span class="ref-action">View artifact</span>
      </button>
      <div class="artifact-preview" hidden></div>
    </div>`;
    }
    // External evidence is a reference, not a repository file. Only schemes a
    // browser can follow become links; the rest render as selectable text.
    const href = safeHref(esc(a.path));
    const badge = a.digest ? 'External ↗' : 'External · unverified ↗';
    if (href) {
      return `
    <a class="ref artifact-ref is-external" href="${href}" target="_blank" rel="noreferrer noopener">
      ${meta}
      <span class="ref-action">${badge}</span>
    </a>`;
    }
    return `
    <div class="ref artifact-ref is-external" title="External reference; not retrievable from this repository">
      ${meta}
      <span class="ref-action">${a.digest ? 'External reference' : 'External · unverified'}</span>
    </div>`;
  }).join('');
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
          <div><span>commit</span><code>${esc(e.code_snapshot?.commit || 'none')}</code></div>
          <div><span>patch</span><code>${esc(e.code_snapshot?.patch || 'none')}</code></div>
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
        ${e.outcome ? badge(e.outcome, `status-${e.outcome}`) : ''}
        ${e.decision ? badge(e.decision) : ''}
        ${openAnnotationCount(e) ? badge(`${openAnnotationCount(e)} awaiting reply`, 'outcome-ACTIVE') : ''}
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
    // The server launches the editor. Navigating to a vscode:// URL from here
    // works in a browser but is silently dropped by the desktop webview.
    const response = await fetch(
      `/api/open-in-editor?path=${encodeURIComponent(link.dataset.path)}&editor=${PREFERRED_EDITOR}`
        + (link.dataset.symbol ? `&symbol=${encodeURIComponent(link.dataset.symbol)}` : ''),
      {method: 'POST'},
    );
    if (!response.ok) {
      const detail = await response.json().catch(() => ({detail: response.status}));
      console.error('Could not open in editor:', detail.detail);
    }
  }));
  els.inspector.querySelector('.annotation-form')?.addEventListener('submit', event => {
    event.preventDefault();
    const form = event.currentTarget;
    const body = form.elements.body.value.trim();
    if (!body) return;
    submitAnnotation(form.dataset.experiment, body, form.elements.scope.value.trim());
  });
  els.inspector.querySelectorAll('.artifact-ref[data-artifact]').forEach(button => {
    button.addEventListener('click', async () => {
      const host = button.parentElement.querySelector('.artifact-preview');
      const open = button.getAttribute('aria-expanded') === 'true';
      button.setAttribute('aria-expanded', String(!open));
      host.hidden = open;
      if (!open && !host.dataset.loaded) {
        await renderArtifactPreview(host, button.dataset.artifact);
        host.dataset.loaded = '1';
      }
    });
  });
  els.inspector.querySelectorAll('.artifact-child[data-artifact]').forEach(button => {
    button.addEventListener('click', async () => {
      let host = button.parentElement.querySelector('.artifact-preview');
      if (!host) {
        host = document.createElement('div');
        host.className = 'artifact-preview';
        button.parentElement.appendChild(host);
      }
      host.hidden = !host.hidden;
      if (!host.hidden && !host.dataset.loaded) {
        await renderArtifactPreview(host, button.dataset.artifact);
        host.dataset.loaded = '1';
      }
    });
  });
}

function showTooltip(event, e) {
  if (state.pan?.moved) return;
  els.tooltip.innerHTML = `<strong>${esc(e.id)} · ${esc(e.outcome || e.state)}</strong>${esc(e.headline)}<br><span style="opacity:.75">${esc(e.class)} · ${esc(e.direction)} · ${esc(e.decision || '')}</span>`;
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
    const color = outcomeColors[n.outcome || n.state] || 'var(--muted)';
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

  const html = [...groups.entries()].map(([date, items]) => `<div class="timeline-day"><div class="timeline-date">${esc(date)}</div><div class="timeline-items">${items.map(e => `<button class="list-card ${e.id === state.selected ? 'selected' : ''}" data-experiment="${esc(e.id)}"><strong>${esc(e.id)} · ${esc(e.headline)}</strong><div class="meta"><span>${esc(e.direction)}</span><span>${esc(e.class)}</span><span class="outcome-${esc(e.outcome)}">${esc(e.outcome || e.state)}</span><span>${esc(e.decision || '')}</span></div></button>`).join('')}</div></div>`).join('');
  els.viz.innerHTML = `<div class="timeline">${html || '<div class="empty">No experiments match these filters.</div>'}</div>`;
  bindExperimentButtons();
}

function renderDirections() {
  els.title.textContent = 'Research directions';
  els.subtitle.textContent = 'Grouped by each experiment\'s direction field, which is authored per note rather than inferred. There is no separate registry: these groups are derived, and reuse of a slug is what puts two experiments together.';
  els.lineageControls.hidden = true;
  els.timelineControls.hidden = true;
  els.viz.classList.remove('lineage-mode');
  const visible = visibleExperiments();
  const groups = {};
  visible.forEach(e => (groups[e.direction] ||= []).push(e));
  els.viz.innerHTML = `<div class="direction-grid">${Object.entries(groups).map(([direction, items]) => {
    const supported = items.filter(e => e.outcome === 'SUPPORTED').length;
    const rejected = items.filter(e => e.outcome === 'REJECTED').length;
    return `<section class="direction-card"><header><div><h3>${esc(direction)}</h3><small class="muted">${items.length} experiments</small></div><div>${supported ? badge(`${supported} supported`,'outcome-SUPPORTED') : ''}${rejected ? badge(`${rejected} rejected`,'outcome-REJECTED') : ''}</div></header><div class="experiments">${items.map(e => `<button class="list-card ${e.id === state.selected ? 'selected' : ''}" data-experiment="${esc(e.id)}"><strong>${esc(e.id)}</strong><div>${esc(e.headline)}</div></button>`).join('')}</div></section>`;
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
    return `<section class="file-card"><header><code>${esc(path)}</code><span class="muted">${filtered.length} experiments</span></header><div class="file-history">${filtered.map(item => `<button class="list-card ${item.experiment_id === state.selected ? 'selected' : ''}" data-experiment="${esc(item.experiment_id)}"><strong>${esc(item.experiment_id)} · ${esc(item.symbol || item.role)}</strong><div class="meta"><span>${esc(item.role)}</span><span class="outcome-${esc(item.outcome)}">${esc(item.outcome || '')}</span><span>${esc(item.decision || '')}</span></div><div>${esc(item.headline)}</div></button>`).join('')}</div></section>`;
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

  loadPreregistration();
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
  fillSelect(els.outcome, ['SUPPORTED','REJECTED','INCONCLUSIVE','BLOCKED']);
  fillSelect(els.klass, ['EXPLORATORY','CONFIRMATORY','REPRODUCTION']);
  fillSelect(els.direction, Object.keys(state.data.graph.directions));
  loadPreregistration();
  renderStats();
  renderLegend();
  render();

  const hash = new URLSearchParams(location.hash.replace(/^#/, '')).get('experiment');
  if (hash && experimentById(hash)) selectExperiment(hash);
  connectLiveUpdates();
}

document.querySelectorAll('.view-button').forEach(btn => btn.addEventListener('click', () => setView(btn.dataset.view)));
els.search.addEventListener('input', ev => { state.query = ev.target.value; render(); });
els.outcome.addEventListener('change', ev => { state.outcome = ev.target.value; render(); });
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
