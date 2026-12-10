'use strict';
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text != null)
    node.textContent = String(text);
  if (cls)
    node.className = cls;
  return node;
};
const val = x => x == null ? 'Unavailable' : typeof x === 'object' ? JSON.stringify(x) : String(x);
function money(value) {
  if (value == null) return 'Unavailable';
  return String(value).replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '');
}
async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: 'same-origin',
    ...options,
    headers: {
      ...options.body ? { 'Content-Type': 'application/json' } : {},
      ...options.headers || {}
    }
  });
  if (!response.ok) {
    let detail;
    try {
      detail = (await response.json()).detail;
    } catch {
    }
    const error = new Error(typeof detail === 'string' ? detail : `Request failed (${ response.status })`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}
function showError(error) {
  const modal = document.querySelector('dialog[open]');
  const notice = modal?.querySelector('[role="status"]') || $('error-status');
  if (notice) {
    notice.hidden = false;
    const message = error.message || 'Service unavailable';
    const strong = notice.querySelector('strong');
    if (strong && notice.lastChild?.nodeType === Node.TEXT_NODE) {
      strong.textContent = 'Error';
      notice.lastChild.nodeValue = ' \xB7 ' + message;
    } else
      notice.textContent = message;
  }
}
function button(label, handler, cls = 'btn') {
  const b = el('button', label, cls);
  b.type = 'button';
  b.onclick = async () => {
    if (b.disabled)
      return;
    b.disabled = true;
    try {
      await handler();
    } catch (e) {
      showError(e);
    } finally {
      b.disabled = false;
    }
  };
  return b;
}
function panel(title) {
  const p = el('div', null, 'panel');
  if (title)
    p.append(el('h2', title));
  return p;
}
function table(headers, rows) {
  const wrap = el('div', null, 'table-scroll'), t = el('table'), head = el('thead'), body = el('tbody'), tr = el('tr');
  for (const h of headers)
    tr.append(el('th', h));
  head.append(tr);
  for (const row of rows) {
    const r = el('tr');
    for (const item of row) {
      const td = el('td');
      td.append(item instanceof Node ? item : document.createTextNode(val(item)));
      r.append(td);
    }
    body.append(r);
  }
  t.append(head, body);
  wrap.append(t);
  return wrap;
}
function cost(host, c) {
  host.append(el('h2', 'Estimated AI cost'));
  if (!c) {
    host.append(el('p', 'Unavailable'));
    return;
  }
  host.append(el('p', `${ c.completeness }: ${ c.known_subtotal_usd == null ? 'Unavailable' : c.known_subtotal_usd + ' ' + c.currency }${ c.completeness === 'partial' ? ' (known subtotal)' : '' }`));
  host.append(el('p', `Chat: ${ val(c.chat_usd) } · Embedding: ${ val(c.embedding_usd) } · Unknown attempts: ${ val(c.unknown_attempts) }`, 'muted'));
  host.append(el('p', 'Estimated AI consumption, not Azure billing or total infrastructure cost.', 'muted'));
  for (const p of c.provenance || [])
    host.append(el('p', `Version: ${ val(p.version) } · Region: ${ val(p.region) } · Verification: ${ val(p.verification_status) } · Effective: ${ val(p.effective_at) } · Source: ${ val(p.source) }${ p.reference_region ? ' \xB7 Reference region: ' + p.reference_region : '' }${ p.verification_note ? ' \xB7 ' + p.verification_note : '' }`, 'muted'));
}
function details(host, title, data) {
  const p = panel(title);
  const rows = [];
  const flatten = (obj, prefix = '') => {
    for (const [key, value] of Object.entries(obj || {})) {
      const label = prefix + key.replaceAll('_', ' ');
      if (value && typeof value === 'object' && !Array.isArray(value))
        flatten(value, label + ' / ');
      else
        rows.push([
          label,
          value
        ]);
    }
  };
  flatten(data);
  p.append(rows.length ? table([
    'Measure',
    'Value'
  ], rows) : el('p', 'No records available.', 'muted'));
  host.append(p);
}
async function identity(role) {
  try {
    const me = await api('/api/me');
    if (me.role !== role) {
      location.replace(me.role === 'ADMIN' ? '/product/admin' : '/product/user');
      return null;
    }
    return me;
  } catch (e) {
    if (e.status === 401)
      location.replace('/');
    else
      showError(e);
    return null;
  }
}

function decimalCurrency(value) {
  if (value == null) return '—';
  const text = String(value);
  const match = /^(-?)(\d+)(?:\.(\d+))?[eE]([+-]?\d+)$/.exec(text);
  if (!match) return '$' + text;
  const digits = match[2] + (match[3] || '');
  const point = match[2].length + Number(match[4]);
  const decimal = point <= 0 ? '0.' + '0'.repeat(-point) + digits :
    point >= digits.length ? digits + '0'.repeat(point - digits.length) :
      digits.slice(0, point) + '.' + digits.slice(point);
  return '$' + match[1] + decimal;
}
function readableDuration(ms) {
  if (ms == null) return '—';
  const number = Number(ms);
  if (!Number.isFinite(number) || number < 0) return '—';
  const amount = number < 1000 ? number : number / 1000;
  const formatted = amount > 0 && amount < 0.005 ? decimalCurrency(amount.toPrecision(2)).slice(1) : amount.toFixed(2);
  return `${formatted} ${number < 1000 ? 'ms' : 's'}`;
}
async function renderExecutionTrace(e, u, currentRun, frame, isCurrent = () => true) {
  const response = await fetch('/product-assets/evidence-template.html');
  if (!response.ok) throw new Error('Trace template unavailable.');
  const template = await response.text();
  if (!isCurrent()) return;
  const doc = new DOMParser().parseFromString(template, 'text/html'), sections = doc.querySelectorAll('section.panel');
  const tiles = sections[0].querySelectorAll('.usage-tile strong');
  [
    u.usage.input_tokens,
    u.usage.output_tokens,
    u.usage.cached_tokens,
    u.usage.embedding_attempted_items == null ? null : `${u.usage.embedding_attempted_items} / ${val(u.usage.embedding_successful_items)}`
  ].forEach((v, i) => tiles[i].textContent = val(v));
  sections[0].querySelector('.subtle').textContent = `${ val(u.usage.chat_invocations) } chat invocations · ${ val(u.usage.chat_attempts) } attempts`;
  sections[0].querySelector('.cost-total b').textContent = u.cost.known_subtotal_usd == null ? 'Unavailable' : `${ money(u.cost.known_subtotal_usd) } ${ u.cost.currency } · ${ u.cost.completeness }${ u.cost.completeness === 'partial' ? ' subtotal' : '' }`;
  sections[0].querySelector('.cost-total small').textContent = (u.cost.provenance || []).map(p => `${ p.version } · ${ val(p.verification_status) } · ${ val(p.region) }${ p.reference_region ? ' \xB7 reference ' + p.reference_region : '' }${ p.verification_note ? ' \xB7 ' + p.verification_note : '' }`).join('; ') || 'Pricing provenance unavailable.';
  sections[1].querySelector('.subtle').textContent = u.durations.complete ? 'Complete' : 'Incomplete';
  const times = [
      u.durations.queue_wait_seconds,
      u.durations.processing_seconds,
      u.durations.clarification_wait_seconds
    ], total = times.reduce((a, b) => a + (b || 0), 0);
  sections[1].querySelectorAll('.timebar span').forEach((span, i) => {
    span.style.flex = `0 0 ${total && times[i] != null ? times[i] / total * 100 : 0}%`;
    span.title = `${ [
      'Queue',
      'Processing',
      'Clarification wait'
    ][i] } · ${ val(times[i]) } seconds`;
  });
  sections[1].querySelectorAll('.duration-legend span').forEach((span, i) => {
    const icon = span.querySelector('i');
    span.replaceChildren(icon, doc.createTextNode(`${ [
      'Queue',
      'Processing',
      'Clarification wait'
    ][i] } · ${ val(times[i]) } s`));
  });
  const timeline = sections[2].querySelector('.timeline');
  const fallbackCategory = currentRun?.outcome_category || (currentRun?.status === 'FAILED' ? 'FAILED' : currentRun?.terminal_action === 'REFUSE' ? 'REFUSED' : null);
  const recordedOutcome = e.outcome_summary || (fallbackCategory === 'FAILED' || fallbackCategory === 'REFUSED' ? {category: fallbackCategory, reason: currentRun.error?.message || currentRun.response?.message || currentRun.outcome_reason} : null);
  const category = recordedOutcome?.category;
  const terminalCategory = currentRun?.outcome_category || (currentRun?.status === 'FAILED' ? 'FAILED' : currentRun?.terminal_action === 'REFUSE' ? 'REFUSED' : null);
  if ((category === 'FAILED' || category === 'REFUSED') && category === terminalCategory) {
    const summary = doc.createElement('div'); summary.className = 'outcome-summary';
    const title = doc.createElement('strong'); title.textContent = `Outcome: ${category === 'FAILED' ? 'Failed' : 'Refused'}`; summary.append(title);
    for (const [label, field] of [['Component', 'component'], ['Reason', 'reason']]) if (recordedOutcome[field]) {
      const line = doc.createElement('p'); line.textContent = `${label}: ${recordedOutcome[field]}`; summary.append(line);
    }
    const terminal = (recordedOutcome.supporting_evidence || []).find(item => item.disposition === 'terminal' && item.span_id === recordedOutcome.span_id);
    const target = (e.timeline || []).find(entry => entry.id === recordedOutcome.span_id);
    if (target && terminal) {
      const matches = (target.events || []).map((event, index) => ({event, index})).filter(({event}) =>
        event.kind === terminal.kind && Object.entries(terminal.data || {}).every(([key, value]) => JSON.stringify(event.data?.[key]) === JSON.stringify(value)));
      const navigate = doc.createElement('button'); navigate.type = 'button'; navigate.textContent = 'View relevant step';
      navigate.dataset.targetSpan = target.id;
      if (matches.length === 1) navigate.dataset.eventIndex = String(matches[0].index);
      summary.append(navigate);
    }
    timeline.before(summary);
  }
  timeline.classList.add('bounded-timeline');
  timeline.tabIndex = 0;
  timeline.setAttribute('aria-label', 'Scrollable execution timeline');
  const entries = Array.isArray(e.timeline) ? e.timeline : [];
  if (!entries.length) {
    const empty = doc.createElement('p');
    empty.textContent = 'Timeline evidence is unavailable for this run.';
    timeline.append(empty);
  }
  const architecture = Array.isArray(e.architecture?.components) ? e.architecture.components : null;
  const componentById = new Map((architecture || []).map(item => [item.id, item]));
  const primaryIds = new Set(architecture ? architecture.map(item => item.id) : entries.filter(item =>
    ['baseline', 'proposed.workflow', 'retrieval', 'graph_retrieval', 'sql.execute'].includes(item.operation) ||
    (item.operation === 'model.invoke' && ['Interpreter', 'Planner', 'Validator'].includes(item.component))).map(item => item.id));
  const selectedKnowledge = new Set(entries.flatMap(entry => (entry.events || []).flatMap(event => event.data?.selected_ids || [])));
  const nodes = new Map();
  for (const item of entries) {
    const step = doc.createElement('div'); step.className = 'step'; step.dataset.spanId = item.id;
    const head = doc.createElement('div'); head.className = 'step-head';
    const name = doc.createElement('span'); name.className = 'op'; name.textContent = item.operation === 'model.invoke' && item.component === 'Model invocation' && item.model_purpose ? item.model_purpose : item.component || 'Recorded operation';
    const duration = doc.createElement('span'); duration.className = 'duration';
    duration.textContent = `${item.status || 'Unavailable'} · ${readableDuration(item.duration_ms)}`;
    head.append(name, duration); step.append(head);
    const responsibility = doc.createElement('div'); responsibility.className = 'step-meta';
    responsibility.textContent = `${item.sequence != null ? '#' + item.sequence + ' · ' : ''}${item.responsibility || 'Responsibility unavailable.'}`; step.append(responsibility);
    const parent = entries.find(entry => entry.id === item.parent_id);
    if (item.parent_id) {
      const relationship = doc.createElement('div'); relationship.className = 'step-meta';
      relationship.textContent = parent ? `Within: ${parent.component || 'Recorded operation'} · #${parent.sequence ?? '—'}` : 'Parent operation unavailable';
      step.append(relationship);
    }
    const detail = doc.createElement('details'); detail.className = 'event';
    const summary = doc.createElement('summary'); summary.textContent = 'Component details'; detail.append(summary);
    const body = doc.createElement('div'); body.className = 'evidence-details';
    const add = (label, text) => { const p = doc.createElement('p'); p.textContent = `${label}: ${text}`; body.append(p); };
    add('Started', item.started_at || 'Unavailable');
    add('Ended', item.ended_at || 'Unavailable');
    add('Model purpose', item.model_purpose || 'Unavailable');
    const component = componentById.get(item.id);
    const children = entries.filter(entry => entry.parent_id === item.id && entry.operation === 'product.model_summary');
    const modelSummary = children.length === 1 ? children[0] : null;
    const input = component?.input_summary || item.input_summary || modelSummary?.input_summary;
    const output = component?.output_summary || item.output_summary || modelSummary?.output_summary;
    if (item.operation === 'product.model_summary' || modelSummary || input?.fields || input?.question || input?.sql || output?.decision || output?.status || output?.sql) {
      const inputParts = [];
      if (input?.question) inputParts.push(`Question: ${input.question}`);
      if (input?.intent) inputParts.push(`Intent: ${input.intent}`);
      if (input?.knowledge_needs?.length) inputParts.push(`Knowledge needs: ${input.knowledge_needs.join(', ')}`);
      if (input?.sql) inputParts.push(`SQL: ${input.sql}`);
      if (input?.execution_status) inputParts.push(`Execution status: ${input.execution_status}`);
      if (input?.knowledge_ids?.length) inputParts.push(`Knowledge: ${input.knowledge_ids.join(', ')}`);
      if (input?.fields?.length) inputParts.push(`Recorded fields: ${input.fields.join(', ')}`);
      const outputParts = [];
      if (output?.decision) outputParts.push(`Decision: ${output.decision}`);
      if (output?.status) outputParts.push(`Status: ${output.status}`);
      if (output?.row_count != null) outputParts.push(`Rows: ${output.row_count}`);
      if (output?.intent) outputParts.push(`Intent: ${output.intent}`);
      if (output?.knowledge_needs?.length) outputParts.push(`Knowledge needs: ${output.knowledge_needs.join(', ')}`);
      if (output?.sql) outputParts.push(`Public SQL: ${output.sql}`);
      if (output?.requirement_count != null) outputParts.push(`Requirements: ${output.requirement_count}`);
      if (output?.requirement_status_counts && Object.keys(output.requirement_status_counts).length) outputParts.push(`Validation: ${Object.entries(output.requirement_status_counts).map(([status, count]) => `${status} ${count}`).join(', ')}`);
      add('Input', inputParts.join(' · ') || 'Unavailable');
      add('Output', outputParts.join(' · ') || 'Unavailable');
    } else {
      add('Input', input?.query_count != null ? `${input.query_count} recorded queries` : 'Unavailable');
      add('Output', output?.retrieved_count != null ? `${output.retrieved_count} knowledge IDs retrieved` : output?.selected_count != null ? `${output.selected_count} knowledge IDs selected` : 'Unavailable');
    }
    if (children.length > 1) for (const child of children) {
      const inputSummary = child.input_summary || {}, outputSummary = child.output_summary || {};
      const inputText = [inputSummary.question, inputSummary.intent, (inputSummary.knowledge_ids || []).join(', '), inputSummary.sql].filter(Boolean).join(' · ');
      const outputText = [outputSummary.decision, outputSummary.intent, outputSummary.sql].filter(Boolean).join(' · ');
      add(`Recorded model input #${child.sequence ?? '—'}`, inputText || 'Unavailable');
      add(`Recorded model output #${child.sequence ?? '—'}`, outputText || 'Unavailable');
    }
    for (const attempt of (e.usage || []).filter(usage => usage.span_id === item.id)) {
      add('Model attempt', [attempt.purpose || 'Purpose unavailable', attempt.model || 'Model unavailable', attempt.status || 'Status unavailable'].join(' · '));
      add('Tokens', `Input ${attempt.input_tokens == null ? '—' : Number(attempt.input_tokens).toLocaleString('en-US')} · Output ${attempt.output_tokens == null ? '—' : Number(attempt.output_tokens).toLocaleString('en-US')} · Cached ${attempt.cached_tokens == null ? '—' : Number(attempt.cached_tokens).toLocaleString('en-US')}`);
      add('Attempt duration and estimated cost', `${readableDuration(attempt.duration_ms)} · ${decimalCurrency(attempt.estimated_cost)}`);
    }
    for (const event of item.events || []) {
      const eventStart = body.childNodes.length;
      const data = event.data || {};
      const labels = {retrieved_ids:'Retrieved knowledge IDs', selected_ids:'Selected knowledge IDs', reused_ids:'Reused knowledge IDs', relations:'Recorded relationship types', recorded_path_count:'Recorded paths', verdict:'Verdict', decision:'Decision', action:'Action', status:'Status', attempt:'Iteration or attempt', source:'Correction source', candidate_id:'Candidate', result_id:'Result', queries:'Recorded retrieval queries', input_fields:'Recorded input fields', input_knowledge_ids:'Knowledge IDs supplied to model', requirement_count:'Requirement count', public_sql:'Public SQL', invocation_id:'Invocation'};
      const heading = doc.createElement('strong'); heading.textContent = (event.kind || 'Recorded event').replaceAll('_', ' '); body.append(heading);
      let shown = false;
      for (const [key, label] of Object.entries(labels)) {
        const v = data[key];
        if (v != null && (!Array.isArray(v) || v.length)) { add(label, Array.isArray(v) ? v.join(', ') : String(v)); shown = true; }
      }
      for (const [idsKey, itemsKey, label] of [['retrieved_ids', 'items', 'Retrieved knowledge'], ['selected_ids', 'selected_items', 'Selected knowledge']]) {
        const items = Array.isArray(data[itemsKey]) ? data[itemsKey] : [];
        const ids = [...new Set([...(Array.isArray(data[idsKey]) ? data[idsKey] : []), ...items.map(value => value.id).filter(Boolean)])];
        for (const id of ids) {
          const knowledge = items.find(value => value.id === id) || {};
          const heading = doc.createElement('p'); heading.textContent = `${label}: ${id} · ${knowledge.title || 'Title unavailable'}`; body.append(heading);
          add('Statement', knowledge.statement ?? 'Unavailable');
          add('Source', knowledge.source ? `${knowledge.source}${knowledge.source_version ? ' · ' + knowledge.source_version : ''}` : 'Unavailable');
          add('Rank', knowledge.rank == null ? 'Unavailable' : String(knowledge.rank));
          add('Relevance score', knowledge.score == null ? 'Unavailable' : Number(knowledge.score).toLocaleString('en-US', {maximumSignificantDigits: 6}));
          add('Selection', idsKey === 'selected_ids' ? 'Selected' : selectedKnowledge.has(id) ? 'Selected' : 'Not recorded as selected');
          shown = true;
        }
      }
      for (const edge of Array.isArray(data.knowledge_edges) ? data.knowledge_edges : []) {
        add('Knowledge relationship', `${edge.source_id} ${edge.relation} ${edge.target_id}`); shown = true;
      }
      if (data.requirement_status_counts && typeof data.requirement_status_counts === 'object') {
        for (const [status, count] of Object.entries(data.requirement_status_counts)) add(`Requirements ${status}`, String(count));
        shown = true;
      }
      if (!shown) add('Details', 'Unavailable');
      const eventNode = doc.createElement('div'); eventNode.className = 'event-record';
      while (body.childNodes.length > eventStart) eventNode.append(body.childNodes[eventStart]);
      body.append(eventNode);
    }
    detail.append(body); step.append(detail);
    nodes.set(item.id, step);
  }
  const placed = new Set();
  const byId = new Map(entries.map(entry => [entry.id, entry]));
  const ownerOf = item => {
    let parent = item.parent_id; const visited = new Set([item.id]);
    while (parent && !visited.has(parent)) {
      if (primaryIds.has(parent)) return parent;
      visited.add(parent); parent = byId.get(parent)?.parent_id;
    }
    return null;
  };
  const technical = (owner, child) => {
    let details = owner.querySelector(':scope > .technical-details');
    if (!details) {
      details = doc.createElement('details'); details.className = 'technical-details';
      const label = doc.createElement('summary'); label.textContent = 'Technical details';
      details.append(label); owner.append(details);
    }
    details.append(nodes.get(child.id)); placed.add(child.id);
  };
  const markers = [];
  for (const item of entries) for (const event of item.events || []) {
    const attempt = event.data?.attempt;
    if (!(event.kind === 'correction' || event.kind === 'attempt' && Number(attempt) > 1)) continue;
    const at = Date.parse(event.occurred_at);
    if (!Number.isFinite(at)) continue;
    const marker = doc.createElement('div'); marker.className = 'step iteration-marker';
    const title = doc.createElement('span'); title.className = 'op';
    title.textContent = `${event.kind === 'correction' ? 'Correction' : 'Retry'}${attempt != null ? ' · iteration ' + attempt : ''}`;
    const meta = doc.createElement('div'); meta.className = 'step-meta';
    meta.textContent = `Recorded by ${item.component || 'operation'} · ${event.occurred_at}`;
    marker.append(title, meta); markers.push({at, marker});
  }
  markers.sort((a, b) => a.at - b.at);
  let markerIndex = 0, previousPrimary = null, retrievalGroup = null;
  for (const item of entries) {
    if (!primaryIds.has(item.id)) continue;
    const started = Date.parse(item.started_at);
    let interrupted = false;
    if (Number.isFinite(started)) while (markerIndex < markers.length && markers[markerIndex].at < started) {
      timeline.append(markers[markerIndex++].marker); interrupted = true;
    }
    const retrieval = entry => entry && ['retrieval', 'graph_retrieval'].includes(entry.operation);
    const sibling = !interrupted && retrieval(item) && retrieval(previousPrimary) && item.parent_id &&
      item.parent_id === previousPrimary.parent_id && primaryIds.has(item.parent_id);
    const child = !interrupted && retrieval(item) && retrieval(previousPrimary) && item.parent_id === previousPrimary.id;
    if (sibling || child) {
      const owner = child ? nodes.get(previousPrimary.id) : retrievalGroup || nodes.get(previousPrimary.id);
      let related = owner.querySelector(':scope > .related-retrieval');
      if (!related) {
        related = doc.createElement('details'); related.className = 'related-retrieval';
        const label = doc.createElement('summary'); label.textContent = 'Related retrieval operations';
        related.append(label); owner.append(related);
      }
      related.append(nodes.get(item.id)); retrievalGroup = owner;
    } else {
      timeline.append(nodes.get(item.id)); retrievalGroup = retrieval(item) ? nodes.get(item.id) : null;
    }
    placed.add(item.id); previousPrimary = item;
    for (const child of entries) {
      if (primaryIds.has(child.id) || placed.has(child.id)) continue;
      if (ownerOf(child) === item.id) technical(nodes.get(item.id), child);
    }
  }
  while (markerIndex < markers.length) timeline.append(markers[markerIndex++].marker);
  const remaining = entries.filter(item => !placed.has(item.id));
  if (remaining.length) {
    const details = doc.createElement('details'); details.className = 'technical-details unassigned-technical';
    const summary = doc.createElement('summary'); summary.textContent = 'Other recorded technical evidence'; details.append(summary);
    for (const item of remaining) details.append(nodes.get(item.id));
    timeline.append(details);
  }
  sections[3].querySelector('.subtle').textContent = `Selected ${ val(e.selected_candidate_id) } · Delivered ${ val(e.delivered_result_id) }`;
  for (const c of e.candidates || []) {
    const candidate = doc.createElement('div');
    candidate.className = 'candidate';
    const block = doc.createElement('div'), label = doc.createElement('div');
    label.className = 'cand-label';
    label.textContent = `Candidate ${ val(c.candidate_id) }${ c.is_selected ? ' \xB7 selected' : '' }${ c.is_delivered ? ' \xB7 delivered' : '' }`;
    const sql = doc.createElement('div');
    sql.className = 'sqlbox';
    const code = doc.createElement('code');
    code.textContent = c.sql || 'Unavailable';
    sql.append(code);
    block.append(label, sql);
    candidate.append(block);
    sections[3].append(candidate);
  }
  const tbody = sections[4].querySelector('tbody');
  if (!(e.usage || []).length) {
    const row = doc.createElement('tr'), cell = doc.createElement('td');
    cell.colSpan = 7; cell.textContent = 'Model usage attempts are unavailable for this run.';
    row.append(cell); tbody.append(row);
  }
  for (const item of e.usage || []) {
    const tr = doc.createElement('tr');
    const values = [
        item.kind || (e.spans || []).find(span => span.span_id === item.span_id)?.attributes?.kind,
        item.model,
        item.status,
        item.input_tokens == null ? null : Number(item.input_tokens).toLocaleString('en-US'),
        item.output_tokens == null ? null : Number(item.output_tokens).toLocaleString('en-US'),
        readableDuration(item.duration_ms),
        (() => { const c = (u.attempts || []).find(a => a.invocation_id === item.invocation_id)?.cost;
          return c?.known_subtotal_usd == null ? (item.estimated_cost == null ? null : decimalCurrency(item.estimated_cost)) : `${decimalCurrency(c.known_subtotal_usd)} · ${c.completeness}`; })()
      ];
    values.forEach((v, index) => {
      const td = doc.createElement('td');
      td.textContent = v == null ? '—' : val(v);
      if (index >= 3) td.className = 'right';
      tr.append(td);
    });
    tbody.append(tr);
  }
  frame.onload = () => {
    const frameDoc = frame.contentDocument;
    const navigate = frameDoc?.querySelector('.outcome-summary button[data-target-span]');
    if (navigate) navigate.addEventListener('click', () => {
      const timeline = frameDoc.querySelector('.bounded-timeline');
      const step = [...timeline.querySelectorAll('.step')].find(node => node.dataset.spanId === navigate.dataset.targetSpan);
      if (!step) return;
      let ancestor = step.parentElement;
      while (ancestor && ancestor !== timeline) { if (ancestor.tagName === 'DETAILS') ancestor.open = true; ancestor = ancestor.parentElement; }
      const details = step.querySelector(':scope > details.event'); if (details) details.open = true;
      timeline.querySelectorAll('.outcome-highlight').forEach(node => node.classList.remove('outcome-highlight'));
      const event = navigate.dataset.eventIndex != null ? step.querySelectorAll('.event-record')[Number(navigate.dataset.eventIndex)] : null;
      (event || step).classList.add('outcome-highlight');
      timeline.scrollTop += (event || step).getBoundingClientRect().top - timeline.getBoundingClientRect().top - 12;
    });
    const resize = () => {
      if (frame.contentDocument?.body)
        frame.style.height = Math.ceil(frame.contentDocument.body.getBoundingClientRect().height) + 'px';
    };
    resize();
    if (window.ResizeObserver)
      new ResizeObserver(resize).observe(frame.contentDocument.body);
  };
  frame.srcdoc = '<!doctype html>' + doc.documentElement.outerHTML;
}
