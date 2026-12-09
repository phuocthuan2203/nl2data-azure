'use strict';
let me, selected, timer, pending, engines;
function screen(name) {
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
async function refresh() {
  me = await api('/api/me');
  $('account-summary').textContent = `${ me.credits } question credits left`;
}
async function history(offset = 0) {
  const target = $('sessions');
  target.replaceChildren(el('p', 'Loading\u2026', 'hint'));
  const data = await api(`/api/runs?limit=20&offset=${ offset }`);
  target.replaceChildren();
  if (!data.items.length)
    target.append(el('p', 'No sessions yet.', 'hint'));
  for (const item of data.items) {
    const b = button('', () => openRun(item.run_id, item.question, item.engine), 'session');
    b.title = item.question;
    b.append(el('strong', item.question), el('span', `${ item.engine } · ${ item.status }`));
    target.append(b);
  }
  if (offset)
    target.append(button('Previous', () => history(Math.max(0, offset - 20)), 'btn'));
  if (data.next_offset != null)
    target.append(button('Next', () => history(data.next_offset), 'btn'));
}
async function compose() {
  selected = null;
  screen('compose');
  $('notice').replaceChildren();
  engines = await api('/api/runs/engines');
  const host = $('engine-options');
  host.replaceChildren();
  engines.engines.forEach((name, index) => {
    const label = el('label', null, 'engine'), input = el('input');
    input.type = 'radio';
    input.name = 'engine';
    input.value = name;
    input.checked = index === 0;
    label.append(input, document.createTextNode(' ' + name));
    host.append(label);
  });
  const profile = $('profile');
  $('profile-field').hidden = engines.profiles.length <= 1;
  profile.replaceChildren();
  for (const name of engines.profiles) {
    const option = el('option', name);
    option.value = name;
    profile.append(option);
  }
  const submit = $('question-form').querySelector('[type=submit]');
  submit.disabled = !engines.engines.length || !engines.profiles.length;
  if (submit.disabled)
    $('notice').textContent = 'No engine or profile is currently available.';
}
function resultPages(result) {
  const host = el('div');
  let page = 0;
  function draw() {
    host.replaceChildren(table(result.columns.map(c => c.name), result.rows.slice(page * 25, (page + 1) * 25).map(row => row.map(c => c.value))));
    const pages = Math.max(1, Math.ceil(result.rows.length / 25)), prev = button('Previous', () => {
        page--;
        draw();
      }), next = button('Next', () => {
        page++;
        draw();
      });
    prev.disabled = !page;
    next.disabled = page + 1 >= pages;
    host.append(prev, el('span', ` Page ${ page + 1 } of ${ pages } · ${ result.row_count } rows `), next);
  }
  draw();
  return host;
}
async function openRun(id, question, engine) {
  selected = id;
  screen('result');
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
      $('result-status').replaceChildren(el('span', r.status, 'status'));
      content.replaceChildren();
      if (r.response?.message)
        content.append(el('p', r.response.message));
      if (r.outcome_reason)
        content.append(el('p', r.outcome_reason));
      if (r.error)
        content.append(el('p', r.error.message || r.error.code, 'notice error'));
      if (r.status === 'WAITING') {
        const wrap = el('div', null, 'field'), label = el('label', 'Your clarification'), reply = el('textarea');
        label.append(reply);
        wrap.append(label);
        content.append(wrap, button('Send clarification', async () => {
          if (!reply.value.trim())
            throw new Error('Enter a clarification.');
          await api(`/api/runs/${ id }/clarifications`, {
            method: 'POST',
            body: JSON.stringify({ reply: reply.value.trim() })
          });
          await update();
        }, 'btn primary'));
      }
      if (r.status === 'COMPLETED' && r.terminal_action === 'ANSWER' && r.response?.delivered_result_id) {
        const answer = await api(`/api/runs/${ id }/result`);
        content.append(el('h2', 'Results'), resultPages(answer.result));
        if (!answer.result.is_complete)
          content.append(el('p', 'Result is incomplete.', 'hint'));
      }
      if ([
          'QUEUED',
          'PROCESSING'
        ].includes(r.status))
        timer = setTimeout(update, 2500);
    } catch (e) {
      showError(e);
    }
  }
  await update();
}
async function trace() {
  const host = $('evidence-content');
  host.replaceChildren(el('p', 'Loading trace\u2026'));
  const [e, u] = await Promise.all([
    api(`/api/runs/${ selected }/evidence`),
    api(`/api/runs/${ selected }/usage`)
  ]);
  host.replaceChildren();
  const c = panel();
  cost(c, u.cost);
  host.append(c);
  details(host, 'Usage and duration', {
    usage: u.usage,
    durations: u.durations
  });
  if (e.selected_sql) {
    const p = panel('Selected SQL');
    p.append(el('pre', e.selected_sql));
    host.append(p);
  }
  const spans = panel('Execution evidence');
  spans.append(table([
    'Operation',
    'Component',
    'Status',
    'Started',
    'Ended'
  ], (e.spans || []).map(s => [
    s.operation,
    s.component,
    s.status,
    s.started_at,
    s.ended_at
  ])));
  host.append(spans);
}
$('question-form').onsubmit = async event => {
  event.preventDefault();
  const submit = event.currentTarget.querySelector('[type=submit]');
  if (submit.disabled)
    return;
  const question = $('question').value.trim();
  if (!question)
    return;
  const payload = JSON.stringify({
    engine: document.querySelector('input[name=engine]:checked')?.value,
    profile: $('profile').value,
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
    await openRun(r.run_id, question, JSON.parse(payload).engine);
    await refresh();
    await history();
  } catch (e) {
    showError(e);
  } finally {
    submit.disabled = false;
  }
};
$('new-question').onclick = () => compose().catch(showError);
$('sidebar-toggle').onclick = () => {
  const open = $('sidebar').classList.toggle('open');
  $('sidebar-toggle').setAttribute('aria-expanded', String(open));
};
$('account-button').onclick = async () => {
  screen('account-panel');
  try {
    await refresh();
    const host = $('account-content');
    host.replaceChildren(el('h2', 'Profile'));
    for (const [label, value] of [
        [
          'Name',
          me.display_name
        ],
        [
          'Email',
          me.email
        ],
        [
          'Role',
          me.role
        ],
        [
          'Status',
          me.status
        ],
        [
          'Question credits',
          me.credits
        ]
      ]) {
      const row = el('div', null, 'account-row');
      row.append(el('span', label, 'hint'), el('strong', val(value)));
      host.append(row);
    }
    const link = el('a', 'Sign out', 'btn');
    link.href = '/.auth/logout';
    host.append(link);
  } catch (e) {
    showError(e);
  }
};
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
