'use strict';
let me, selected, timer, pending, supported, currentRun;
const engineOptionTemplate = document.querySelector('#question-form .engine').cloneNode(true);
function screen(name) {
  $('error-status').hidden = true;
  for (const id of [
      'compose',
      'result',
      'account-panel'
    ])
    $(id).hidden = id !== name;
  clearTimeout(timer);
  $('sidebar').classList.remove('open');
  $('sidebar-toggle').setAttribute('aria-expanded', 'false');
  document.querySelector('.main').scrollTo(0, 0);
}
let approvalTimer;
function updateApproval() {
  clearTimeout(approvalTimer);
  const notice = $('approval-notice'), submit = $('question-form').querySelector('[type=submit]');
  const pending = me?.status === 'PENDING', approved = me?.status === 'ACTIVE';
  notice.hidden = approved;
  notice.textContent = pending ? 'Your account is pending approval. You can submit questions once an administrator approves your access.' : 'Your account access is unavailable.';
  submit.disabled = !approved || !supported?.engines?.length || !supported?.profiles?.length;
  $('trace-toggle').hidden = !approved;
  $('trace-toggle').disabled = !approved;
  if (!approved) {
    $('trace').hidden = true;
    $('trace-toggle').setAttribute('aria-expanded', 'false');
    $('evidence-frame').srcdoc = '';
    if (selected) $('result-content').replaceChildren(el('p', 'Approval required to view this session.'));
  }
  if (pending) approvalTimer = setTimeout(() => refresh().catch(showError), 15000);
}
async function refresh() {
  try {
    me = await api('/api/me');
    document.querySelector('.sidebar-bottom strong').textContent = `${ me.credits } question credits left`;
    updateApproval();
  } catch (error) {
    me = null; updateApproval(); throw error;
  }
}

let historyNext = 0, historyLoading = false, historyGeneration = 0;
const historySeen = new Set();
async function history(reset = false) {
  const target = $('sessions');
  if (historyLoading) return;
  if (reset) { historyNext = 0; historySeen.clear(); target.replaceChildren(); historyGeneration++; }
  if (historyNext == null) return;
  historyLoading = true;
  const offset = historyNext, generation = historyGeneration;
  let loaded = false;
  const status = el('p', 'Loading sessions…', 'hint'); status.setAttribute('role', 'status'); target.append(status);
  try {
    const page = await api(`/api/runs?limit=20&offset=${offset}`);
    if (generation !== historyGeneration) return;
    status.remove();
    for (const item of page.items) {
      if (historySeen.has(item.run_id)) continue;
      historySeen.add(item.run_id);
      const b = button('', () => openRun(item.run_id, item.question, item.engine), 'session');
      b.dataset.run = item.run_id;
      b.classList.toggle('active', selected === item.run_id);
      b.setAttribute('aria-pressed', String(selected === item.run_id));
      b.title = item.question;
      b.append(el('strong', item.question), el('span', `${ item.engine } · ${ item.status }`));
      target.append(b);
    }
    historyNext = page.next_offset === offset ? null : page.next_offset;
    loaded = true;
    if (!historySeen.size && historyNext == null) target.append(el('p', 'No sessions yet.', 'hint'));
  } catch (error) {
    status.textContent = 'Could not load sessions. ';
    const retry = button('Retry', () => { status.remove(); return history(); }, 'account');
    status.append(retry);
  } finally {
    historyLoading = false;
    if (loaded && historyNext != null && target.clientHeight > 0 && target.scrollHeight <= target.clientHeight) queueMicrotask(() => history());
  }
}
$('sessions').addEventListener('scroll', () => {
  const target = $('sessions');
  if (target.scrollHeight - target.scrollTop - target.clientHeight < 100 && !target.querySelector('[role=status]')) history();
});

async function compose() {
  selected = null;
  screen('compose');
  $('account-button').setAttribute('aria-expanded', 'false');
  document.querySelectorAll('#sessions .session').forEach(b => {
    b.classList.remove('active');
    b.setAttribute('aria-pressed', 'false');
  });
  supported = await api('/api/runs/engines');
  const container = document.querySelector('#question-form .engines');
  container.replaceChildren();
  supported.engines.forEach((name, i) => {
    const label = engineOptionTemplate.cloneNode(true), radio = label.querySelector('input');
    radio.disabled = false;
    radio.value = name;
    radio.checked = i === 0;
    label.lastChild.textContent = ' ' + name;
    container.append(label);
  });
  updateApproval();
  if (!supported.engines.length || !supported.profiles.length)
    showError(new Error('No engine or profile is currently available.'));
}
function sectionTitle(title) {
  const h = el('div', null, 'section-head');
  h.append(el('h2', title));
  return h;
}
function resultPages(result, heading) {
  const host = el('div');
  const size = 10, count = result.rows.length;
  const headers = result.columns.map(column => column.name);
  const rows = result.rows.map(row => row.map(cell => cell.value));
  const countLabel = `${count} available ${count === 1 ? 'row' : 'rows'}`;
  let page = 0;

  if (count > size) {
    const dialog = el('dialog', null, 'result-modal');
    dialog.setAttribute('aria-labelledby', 'result-modal-title');
    dialog.setAttribute('aria-describedby', 'result-modal-description');
    const shell = el('div', null, 'result-modal-shell');
    const modalHead = el('div', null, 'result-modal-head');
    const title = el('div'), modalTitle = el('h2', 'All available rows');
    modalTitle.id = 'result-modal-title';
    const description = el('p', countLabel + (result.is_complete ? '' : ' · Result is incomplete.'));
    description.id = 'result-modal-description';
    title.append(modalTitle, description);
    const close = button('Close', () => dialog.close());
    close.setAttribute('aria-label', 'Close all rows');
    modalHead.append(title, close);
    const scroll = table(headers, rows);
    scroll.classList.add('result-modal-scroll');
    scroll.tabIndex = 0;
    scroll.setAttribute('aria-label', 'All available result rows');
    shell.append(modalHead, scroll);
    dialog.append(shell);
    const viewAll = button('View all', () => {
      dialog.showModal();
      document.body.classList.add('result-modal-open');
      close.focus();
    });
    dialog.addEventListener('close', () => {
      document.body.classList.remove('result-modal-open');
      viewAll.focus();
    });
    heading.append(viewAll);
    host.append(dialog);
  }
  const pageContent = el('div');
  host.append(pageContent);
  const draw = () => {
    const pages = Math.ceil(count / size);
    pageContent.replaceChildren();
    if (!count) {
      pageContent.append(el('p', 'No rows available.', 'hint'));
    } else {
      pageContent.append(table(headers, rows.slice(page * size, (page + 1) * size)));
    }
    if (pages > 1) {
      const actions = el('div', null, 'result-pagination');
      const previous = button('Previous', () => { page--; draw(); });
      previous.disabled = page === 0;
      const next = button('Next', () => { page++; draw(); });
      next.disabled = page + 1 >= pages;
      const status = el('span', `Page ${page + 1} of ${pages} · ${countLabel}`, 'hint');
      status.setAttribute('aria-live', 'polite');
      actions.append(previous, status, next);
      pageContent.append(actions);
    } else {
      pageContent.append(el('p', countLabel, 'hint'));
    }
    if (!result.is_complete)
      pageContent.append(el('p', 'Result is incomplete; additional rows may be unavailable.', 'hint'));
  };
  draw();
  return host;
}

async function openRun(id, question, engine) {
  selected = id;
  screen('result');
  $('account-button').setAttribute('aria-expanded', 'false');
  document.querySelectorAll('#sessions .session').forEach(b => {
    const active = b.dataset.run === id;
    b.classList.toggle('active', active);
    b.setAttribute('aria-pressed', String(active));
  });
  $('result-question').textContent = question;
  $('result-engine').textContent = engine || '';
  $('trace').hidden = true;
  $('trace-toggle').setAttribute('aria-expanded', 'false');
  $('trace-toggle').firstElementChild.textContent = 'View execution trace';
  $('trace-icon').textContent = '\uFF0B';
  const content = $('result-content');
  async function update() {
    try {
      const r = await api(`/api/runs/${ id }`);
      if (selected !== id || $('result').hidden)
        return;
      const outcomeLabels = {ANSWERED: 'Answered', NEEDS_CLARIFICATION: 'Needs clarification', REFUSED: 'Refused', FAILED: 'Failed'};
      const outcome = outcomeLabels[r.outcome_category] || (r.status === 'WAITING' ? 'Needs clarification' : r.status === 'FAILED' ? 'Failed' : r.terminal_action === 'REFUSE' ? 'Refused' : r.terminal_action === 'ANSWER' ? 'Answered' : r.status);
      currentRun = r;
      $('result-status').replaceChildren(el('span', outcome, 'status'));
      content.replaceChildren();
      if (r.status === 'WAITING') {
        const notice = el('div', null, 'notice warn');
        notice.append(el('strong', 'One detail will help us continue'), el('p', r.response?.message || 'Clarification required.'));
        content.append(notice);
        const form = el('form'), field = el('div', null, 'field'), label = el('label', 'Your clarification'), reply = el('textarea');
        reply.required = true;
        label.append(reply);
        field.append(label, el('small', 'Your reply continues this session without using another credit.'));
        const actions = el('div', null, 'actions'), submit = el('button', 'Continue session', 'btn primary');
        submit.type = 'submit';
        actions.append(el('span'), submit);
        form.append(field, actions);
        form.onsubmit = async event => {
          event.preventDefault();
          if (!reply.value.trim() || submit.disabled)
            return;
          submit.disabled = true;
          try {
            await api(`/api/runs/${ id }/clarifications`, {
              method: 'POST',
              body: JSON.stringify({ reply: reply.value.trim() })
            });
            await update();
          } catch (e) {
            showError(e);
          } finally {
            submit.disabled = false;
          }
        };
        content.append(form);
      } else if ([
          'QUEUED',
          'PROCESSING'
        ].includes(r.status)) {
        const notice = el('div', null, 'notice');
        notice.append(el('strong', 'Working on your question'), el('p', 'Status updates will appear here. You can return to this session from the sidebar.'));
        content.append(notice);
        timer = setTimeout(update, 2500);
      } else if (r.outcome_category === 'NEEDS_CLARIFICATION') {
        const notice = el('div', null, 'notice warn');
        notice.append(el('strong', 'Further clarification is required'), el('p', r.response?.message || r.outcome_reason || 'Unavailable'));
        content.append(notice);
      } else if (r.status === 'FAILED' || r.terminal_action === 'REFUSE') {
        const notice = el('div', null, r.status === 'FAILED' ? 'notice error' : 'notice warn');
        notice.append(el('strong', r.status === 'FAILED' ? 'We could not complete this question' : 'This request cannot be completed'), el('p', r.error?.message || r.response?.message || r.outcome_reason || 'Unavailable'));
        content.append(notice);
      } else if (r.terminal_action === 'ANSWER') {
        const answer = r.response?.message || '';
        const safeAnswer = /^\s*[\[{]/.test(answer) || /\"(?:columns|rows)\"\s*:/.test(answer) ? '' : answer;
        content.append(sectionTitle('Answer'), el('p', safeAnswer || 'Answer unavailable. See the result table for details.'));
        if (r.response?.delivered_result_id) {
          const result = (await api(`/api/runs/${ id }/result`)).result;
          const head = sectionTitle('Results');
          content.append(head, resultPages(result, head));
        }
      }
    } catch (e) {
      showError(e);
    }
  }
  await update();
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
async function trace() {
  const [e, u, response] = await Promise.all([
    api(`/api/runs/${ selected }/evidence`),
    api(`/api/runs/${ selected }/usage`),
    fetch('/product-assets/evidence-template.html')
  ]);
  if (!response.ok)
    throw new Error('Trace template unavailable.');
  const doc = new DOMParser().parseFromString(await response.text(), 'text/html'), sections = doc.querySelectorAll('section.panel');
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
  const selectedKnowledge = new Set(entries.flatMap(entry => (entry.events || []).flatMap(event => event.data?.selected_ids || [])));
  const nodes = new Map();
  for (const item of entries) {
    const step = doc.createElement('div'); step.className = 'step'; step.dataset.spanId = item.id;
    const head = doc.createElement('div'); head.className = 'step-head';
    const name = doc.createElement('span'); name.className = 'op'; name.textContent = item.component || 'Recorded operation';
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
    const input = item.input_summary, output = item.output_summary;
    if (item.operation === 'product.model_summary') {
      const inputParts = [];
      if (input?.question) inputParts.push(`Question: ${input.question}`);
      if (input?.intent) inputParts.push(`Intent: ${input.intent}`);
      if (input?.knowledge_needs?.length) inputParts.push(`Knowledge needs: ${input.knowledge_needs.join(', ')}`);
      if (input?.sql) inputParts.push(`Validation SQL: ${input.sql}`);
      if (input?.execution_status) inputParts.push(`Execution status: ${input.execution_status}`);
      if (input?.knowledge_ids?.length) inputParts.push(`Knowledge: ${input.knowledge_ids.join(', ')}`);
      if (input?.fields?.length) inputParts.push(`Recorded fields: ${input.fields.join(', ')}`);
      const outputParts = [];
      if (output?.decision) outputParts.push(`Decision: ${output.decision}`);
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
  for (const item of entries) timeline.append(nodes.get(item.id));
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
  const frame = $('evidence-frame');
  frame.onload = () => {
    const frameDoc = frame.contentDocument;
    const navigate = frameDoc?.querySelector('.outcome-summary button[data-target-span]');
    if (navigate) navigate.addEventListener('click', () => {
      const timeline = frameDoc.querySelector('.bounded-timeline');
      const step = [...timeline.querySelectorAll('.step')].find(node => node.dataset.spanId === navigate.dataset.targetSpan);
      if (!step) return;
      const details = step.querySelector('details'); if (details) details.open = true;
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
$('question-form').onsubmit = async event => {
  event.preventDefault();
  const submit = event.currentTarget.querySelector('[type=submit]');
  if (submit.disabled)
    return;
  try { await refresh(); } catch (e) { showError(e); return; }
  if (me?.status !== 'ACTIVE') return;
  const question = $('question').value.trim();
  if (!question)
    return;
  const engine = document.querySelector('input[name=engine]:checked')?.value, profile = supported.profiles.includes('interactive') ? 'interactive' : supported.profiles[0];
  const payload = JSON.stringify({
    engine,
    profile,
    target: 'financial',
    question
  });
  if (!pending || pending.payload !== payload)
    pending = {
      payload,
      key: crypto.randomUUID()
    };
  submit.disabled = true;
  try {
    const r = await api('/api/runs', {
      method: 'POST',
      headers: { 'Idempotency-Key': pending.key },
      body: payload
    });
    pending = null;
    await openRun(r.run_id, question, engine);
    await refresh();
    if (!historySeen.has(r.run_id)) {
      const list = $('sessions'), before = list.scrollHeight, top = list.scrollTop;
      const empty = [...list.children].find(node => node.textContent === 'No sessions yet.'); if (empty) empty.remove();
      const entry = button('', () => openRun(r.run_id, question, engine), 'session active');
      entry.dataset.run = r.run_id; entry.title = question; entry.setAttribute('aria-pressed', 'true');
      entry.append(el('strong', question), el('span', `${engine} · ${r.status || 'QUEUED'}`));
      historySeen.add(r.run_id); list.prepend(entry);
      if (top > 0) list.scrollTop = top + list.scrollHeight - before;
    }
  } catch (e) {
    showError(e);
  } finally {
    submit.disabled = false;
  }
};
$('new-question').onclick = () => {
  $('question').value = '';
  refresh().then(compose).then(() => $('question').focus()).catch(showError);
};
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) refresh().catch(showError);
});
$('sidebar-toggle').onclick = () => {
  const open = $('sidebar').classList.toggle('open');
  $('sidebar-toggle').setAttribute('aria-expanded', String(open));
  if (open && $('sessions').scrollHeight <= $('sessions').clientHeight) history();
};
$('account-button').onclick = async () => {
  screen('account-panel');
  $('account-button').setAttribute('aria-expanded', 'true');
  try {
    await refresh();
    const fields = $('account-panel').querySelectorAll('.account-row strong');
    fields[0].textContent = val(me.display_name);
    fields[1].textContent = val(me.email);
    document.querySelector('#account-panel p.hint').textContent = `${ me.credits } question credits left`;
  } catch (e) {
    showError(e);
  }
};
$('signout').onclick = () => location.assign('/.auth/logout');
$('trace-toggle').onclick = async () => {
  const open = $('trace').hidden;
  $('trace').hidden = !open;
  $('trace-toggle').setAttribute('aria-expanded', String(open));
  $('trace-toggle').firstElementChild.textContent = open ? 'Hide execution trace' : 'View execution trace';
  $('trace-icon').textContent = open ? '\u2212' : '\uFF0B';
  if (open)
    try {
      await trace();
    } catch (e) {
      showError(e);
    }
};
(async () => {
  me = await identity('USER');
  if (!me)
    return;
  await refresh();
  await history();
  await compose();
})().catch(showError);
