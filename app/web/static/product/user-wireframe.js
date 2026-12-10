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
let historyTimer, historyPolling = false, historyCursor = 0;
const activeSession = status => ['QUEUED', 'PROCESSING', 'WAITING'].includes(status);
function syncSession(id, status) {
  const session = [...document.querySelectorAll('#sessions .session')].find(node => node.dataset.run === id);
  if (!session || !status) return;
  // A late background response must not undo a terminal state.
  if (!activeSession(session.dataset.status) && activeSession(status)) return;
  session.dataset.status = status;
  session.querySelector('span').textContent = `${session.dataset.engine} · ${status}`;
  const remove = session.parentElement.querySelector('.session-delete');
  remove.disabled = !['COMPLETED', 'FAILED'].includes(status);
  remove.title = remove.disabled ? 'Active sessions cannot be deleted' : 'Delete session';
}
function scheduleHistoryPoll() {
  if (historyTimer || historyPolling || document.hidden || me?.status !== 'ACTIVE') return;
  if (!document.querySelector('#sessions .session[data-status="QUEUED"], #sessions .session[data-status="PROCESSING"], #sessions .session[data-status="WAITING"]')) return;
  historyTimer = setTimeout(pollHistory, 5000);
}
async function pollHistory() {
  historyTimer = null;
  if (document.hidden || me?.status !== 'ACTIVE') return;
  historyPolling = true;
  const sessions = [...document.querySelectorAll('#sessions .session')].filter(node => activeSession(node.dataset.status));
  // Bound background traffic even when a user has many sessions waiting for clarification.
  const count = Math.min(sessions.length, 5), start = sessions.length ? historyCursor % sessions.length : 0;
  const batch = Array.from({length: count}, (_, i) => sessions[(start + i) % sessions.length]);
  historyCursor = start + count;
  await Promise.all(batch.map(async session => {
    const id = session.dataset.run;
    if (id === selected && !$('result').hidden && session.dataset.status !== 'WAITING') return;
    try {
      const r = await api(`/api/runs/${encodeURIComponent(id)}`);
      if (!session.isConnected || (id === selected && !$('result').hidden && session.dataset.status !== 'WAITING')) return;
      const previous = session.dataset.status;
      syncSession(id, r.status);
      if (id === selected && !$('result').hidden && previous === 'WAITING' && r.status !== previous)
        await openRun(id, session.querySelector('strong').textContent, session.dataset.engine);
    } catch {} // Retry transient failures on the next bounded poll.
  }));
  historyPolling = false;
  scheduleHistoryPoll();
}
function sessionRow(item) {
  const row = el('div', null, 'session-row');
  const open = button('', () => openRun(item.run_id, item.question, item.engine), 'session');
  open.dataset.run = item.run_id;
  open.dataset.status = item.status;
  open.dataset.engine = item.engine;
  open.classList.toggle('active', selected === item.run_id);
  open.setAttribute('aria-pressed', String(selected === item.run_id));
  open.title = item.question;
  open.append(el('strong', item.question), el('span', `${item.engine} · ${item.status}`));
  const remove = button('', async () => {
    if (!confirm(`Delete this question session?\n\n${item.question}`)) return;
    const response = await fetch(`/api/runs/${encodeURIComponent(item.run_id)}`, {method: 'DELETE', credentials: 'same-origin'});
    if (!response.ok) {
      let message = `Could not delete session (${response.status}).`;
      try { const payload = await response.json(); if (typeof payload.detail === 'string') message = payload.detail; } catch {}
      throw new Error(message);
    }
    const list = $('sessions'), top = list.scrollTop;
    const nextFocus = row.nextElementSibling?.querySelector('.session') || row.previousElementSibling?.querySelector('.session') || $('new-question');
    historyGeneration++;
    if (historyNext != null) historyNext = Math.max(0, historyNext - 1);
    historySeen.delete(item.run_id);
    row.remove(); list.scrollTop = top;
    if (!historySeen.size && historyNext == null) list.append(el('p', 'No sessions yet.', 'hint'));
    if (selected === item.run_id) { selected = null; currentRun = null; await compose(); $('question').focus({preventScroll: true}); }
    else nextFocus.focus({preventScroll: true});
    if (!historyLoading && historyNext != null && list.scrollHeight - list.scrollTop - list.clientHeight < 100) history();
  }, 'session-delete');
  remove.setAttribute('aria-label', `Delete session: ${item.question}`);
  remove.title = 'Delete session';
  remove.disabled = !['COMPLETED', 'FAILED'].includes(item.status);
  if (remove.disabled) remove.title = 'Active sessions cannot be deleted';
  const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  icon.setAttribute('viewBox', '0 0 24 24'); icon.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', 'M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v6m4-6v6');
  path.setAttribute('fill', 'none'); path.setAttribute('stroke', 'currentColor'); path.setAttribute('stroke-width', '1.7'); path.setAttribute('stroke-linecap', 'round'); path.setAttribute('stroke-linejoin', 'round');
  icon.append(path); remove.append(icon); row.append(open, remove); return row;
}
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
    status.remove();
    if (generation !== historyGeneration) return;
    for (const item of page.items) {
      if (historySeen.has(item.run_id)) continue;
      historySeen.add(item.run_id);
      target.append(sessionRow(item));
    }
    scheduleHistoryPoll();
    historyNext = page.next_offset === offset ? null : page.next_offset;
    loaded = true;
    if (!historySeen.size && historyNext == null) target.append(el('p', 'No sessions yet.', 'hint'));
  } catch (error) {
    status.textContent = 'Could not load sessions. ';
    const retry = button('Retry', () => { status.remove(); return history(); }, 'account');
    status.append(retry);
  } finally {
    historyLoading = false;
    if ((loaded || generation !== historyGeneration) && historyNext != null && target.clientHeight > 0 && target.scrollHeight - target.scrollTop - target.clientHeight < 100) queueMicrotask(() => history());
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
      syncSession(id, r.status);
      scheduleHistoryPoll();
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
          if (selected !== id || $('result').hidden) return;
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
async function trace() {
  const [evidence, usage] = await Promise.all([
    api(`/api/runs/${ selected }/evidence`),
    api(`/api/runs/${ selected }/usage`)
  ]);
  await renderExecutionTrace(evidence, usage, currentRun, $('evidence-frame'));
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
    if (!historySeen.has(r.run_id)) {
      const list = $('sessions'), before = list.scrollHeight, top = list.scrollTop;
      const empty = [...list.children].find(node => node.textContent === 'No sessions yet.'); if (empty) empty.remove();
      const entry = sessionRow({run_id: r.run_id, question, engine, status: r.status || 'QUEUED'});
      historySeen.add(r.run_id); list.prepend(entry);
      if (top > 0) list.scrollTop = top + list.scrollHeight - before;
    }
    scheduleHistoryPoll();
    await openRun(r.run_id, question, engine);
    await refresh();
  } catch (e) {
    showError(e);
  } finally {
    updateApproval();
  }
};
$('new-question').onclick = () => {
  $('question').value = '';
  refresh().then(compose).then(() => $('question').focus()).catch(showError);
};
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) refresh().then(scheduleHistoryPoll).catch(showError);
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
