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
const view = $('view'), notice = $('notice');
let me, timer, selectedRun, pending, historyOffset = 0, viewVersion = 0, historyVersion = 0;
const value = v => v == null ? 'Unavailable' : typeof v === 'object' ? JSON.stringify(v) : String(v);
function error(message) {
  notice.replaceChildren(el('p', message, 'error'));
}
function clear() {
  viewVersion++;
  clearTimeout(timer);
  selectedRun = null;
  notice.replaceChildren();
  view.replaceChildren();
  $('application').querySelector('.sidebar').classList.remove('open');
  $('menu').setAttribute('aria-expanded', 'false');
}
function button(label, handler, cls = 'action') {
  const b = el('button', label, cls);
  b.type = 'button';
  b.addEventListener('click', handler);
  return b;
}
function panel(title) {
  const p = el('section', null, 'panel');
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
      td.append(item instanceof Node ? item : document.createTextNode(value(item)));
      r.append(td);
    }
    body.append(r);
  }
  t.append(head, body);
  wrap.append(t);
  return wrap;
}
function field(label, type = 'text', initial = '') {
  const wrapper = el('div'), input = el(type === 'textarea' ? 'textarea' : 'input');
  if (type !== 'textarea')
    input.type = type;
  input.value = initial;
  const caption = el('label', label);
  caption.append(input);
  wrapper.append(caption);
  return {
    wrapper,
    input
  };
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
  if (response.headers.get('X-T3-Local-Review') === 'synthetic') {
    document.querySelectorAll('.review-banner').forEach(node => { node.hidden = false; });
  }
  if (!response.ok) {
    let detail;
    try {
      detail = (await response.json()).detail;
    } catch {
    }
    const err = new Error(typeof detail === 'string' ? detail : `Request failed (${ response.status }).`);
    err.status = response.status;
    throw err;
  }
  return response.json();
}
function guarded(fn) {
  return async (...args) => {
    const target = args[0]?.currentTarget;
    if (target instanceof HTMLButtonElement && target.disabled)
      return;
    if (target instanceof HTMLButtonElement)
      target.disabled = true;
    notice.replaceChildren();
    try {
      await fn(...args);
    } catch (e) {
      error(e.message || 'Service unavailable.');
    } finally {
      if (target instanceof HTMLButtonElement)
        target.disabled = false;
    }
  };
}
function setMe() {
  $('account-summary').textContent = `${ me.credits } question credits left`;
}
async function refreshMe() {
  me = await api('/api/me');
  setMe();
}
async function account() {
  clear();
  const version = viewVersion;
  const accountHost = el('div');
  accountHost.append(el('p', 'Loading account\u2026', 'muted'));
  view.append(accountHost);
  await refreshMe();
  if (version !== viewVersion) return;
  if (window.htmx) {
    await window.htmx.ajax('GET', '/product/fragments/account', {
      target: accountHost,
      swap: 'innerHTML'
    });
  } else {
    accountHost.replaceChildren(el('h1', 'Account'));
    const p = panel('Profile');
    p.append(table([
      'Field',
      'Value'
    ], [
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
    ]));
    accountHost.append(p);
  }
}
async function history(offset = 0) {
  const version = ++historyVersion;
  historyOffset = offset;
  const h = $('history');
  h.replaceChildren(el('strong', 'Recent sessions'), el('p', 'Loading sessions\u2026', 'muted'));
  const data = await api(`/api/runs?limit=20&offset=${ offset }`);
  if (version !== historyVersion) return;
  h.replaceChildren(el('strong', 'Recent sessions'));
  if (!data.items.length)
    h.append(el('p', 'No sessions yet.', 'muted'));
  for (const item of data.items) {
    const session = button('', guarded(() => run(item.run_id, item.question)), 'session');
    session.title = item.question;
    session.append(el('strong', item.question), el('span', `${item.engine} · ${item.status}`));
    h.append(session);
  }
  const controls = el('div', null, 'inline-actions');
  if (offset > 0)
    controls.append(button('Previous', guarded(() => history(Math.max(0, offset - 20)))));
  if (data.next_offset != null)
    controls.append(button('Next', guarded(() => history(data.next_offset))));
  h.append(controls);
}
async function compose() {
  clear();
  const version = viewVersion;
  view.append(el('h1', 'Ask your data'), el('p', 'Ask a question in plain language and explore the answer.', 'muted'));
  const p = panel('New question');
  p.append(el('p', 'A new question starts a separate session, without context from previous questions.', 'muted'));
  const question = field('Your question', 'textarea');
  question.input.required = true;
  p.append(question.wrapper);
  const supported = await api('/api/runs/engines');
  if (version !== viewVersion)
    return;
  const engineField = el('fieldset', null, 'engine-field');
  engineField.append(el('legend', 'Choose an engine'));
  const engineChoices = el('div', null, 'engine-choices');
  supported.engines.forEach((name, index) => {
    const option = el('label', null, 'engine-choice');
    const radio = el('input');
    radio.type = 'radio';
    radio.name = 'engine';
    radio.value = name;
    radio.checked = index === 0;
    option.append(radio, document.createTextNode(name));
    engineChoices.append(option);
  });
  engineField.append(engineChoices);
  p.append(engineField);
  const profile = el('select');
  const profileLabel = el('label', 'Profile');
  profileLabel.append(profile);
  for (const name of supported.profiles) {
    const o = el('option', name);
    o.value = name;
    profile.append(o);
  }
  p.append(profileLabel, el('p', '1 question credit \xB7 clarification does not use an extra credit', 'muted'));
  const submit = button('Ask question', guarded(async () => {
    const q = question.input.value.trim();
    if (!q) {
      error('Enter a question.');
      return;
    }
    const payload = {
      engine: engineField.querySelector('input:checked')?.value,
      target: 'financial',
      profile: profile.value,
      question: q
    };
    const serialized = JSON.stringify(payload);
    if (!pending || pending.payload !== serialized)
      pending = {
        payload: serialized,
        key: crypto.randomUUID()
      };
    submit.disabled = true;
    try {
      const result = await api('/api/runs', {
        method: 'POST',
        headers: { 'Idempotency-Key': pending.key },
        body: serialized
      });
      pending = null;
      await run(result.run_id, q);
      try {
        await refreshMe();
        await history();
      } catch (e) {
        error('Run accepted; account or history refresh failed: ' + e.message);
      }
    } finally {
      submit.disabled = false;
    }
  }), 'action primary');
  submit.disabled = !supported.engines.length || !supported.profiles.length;
  p.append(submit);
  if (submit.disabled)
    p.append(el('p', 'No engine or profile is currently available.', 'muted'));
  view.append(p);
}
function renderCost(container, data) {
  const c = data.cost;
  container.append(el('h3', 'Estimated AI cost'));
  if (!c) {
    container.append(el('p', 'Unavailable'));
    return;
  }
  container.append(el('p', `${ c.completeness }: ${ c.known_subtotal_usd == null ? 'Unavailable' : c.known_subtotal_usd + ' ' + c.currency }${ c.completeness === 'partial' ? ' (known subtotal)' : '' }`));
  container.append(el('p', `Chat: ${ value(c.chat_usd) } · Embedding: ${ value(c.embedding_usd) } · Unknown attempts: ${ value(c.unknown_attempts) }`, 'muted'));
  container.append(el('p', 'Estimated AI consumption, not Azure billing or total infrastructure cost.', 'muted'));
  for (const p of c.provenance || []) {
    const parts = [
      `Version: ${value(p.version)}`,
      `Region: ${value(p.region)}`,
      `Price verification: ${value(p.verification_status)}`,
      `Effective: ${value(p.effective_at)}`,
      `Source: ${value(p.source)}`
    ];
    if (p.reference_region) parts.push(`Reference region: ${p.reference_region}`);
    if (p.deployment_type) parts.push(`Deployment: ${p.deployment_type}`);
    if (p.verification_note) parts.push(p.verification_note);
    container.append(el('p', parts.join(' · '), 'muted'));
  }
}
function renderData(container, name, data) {
  const section = panel(name);
  if (Array.isArray(data)) {
    if (!data.length)
      section.append(el('p', 'No records available.', 'muted'));
    else {
      const keys = [...new Set(data.flatMap(item => Object.keys(item)))];
      section.append(table(keys.map(k => k.replaceAll('_', ' ')), data.map(item => keys.map(k => item[k]))));
    }
  } else if (data && typeof data === 'object') {
    const rows = [];
    const flatten = (object, prefix = '') => {
      for (const [key, item] of Object.entries(object)) {
        const label = prefix + key.replaceAll('_', ' ');
        if (item && typeof item === 'object' && !Array.isArray(item)) {
          if (Object.keys(item).length) flatten(item, label + ' / ');
          else rows.push([label, 'No records']);
        } else rows.push([label, item]);
      }
    };
    flatten(data);
    if (rows.length)
      section.append(table([
        'Measure',
        'Value'
      ], rows));
    else
      section.append(el('p', 'No records available.', 'muted'));
  } else
    section.append(el('p', value(data)));
  container.append(section);
}
async function trace(id, host) {
  host.replaceChildren(el('p', 'Loading trace\u2026'));
  const [e, u] = await Promise.all([
    api(`/api/runs/${ id }/evidence`),
    api(`/api/runs/${ id }/usage`)
  ]);
  host.replaceChildren();
  renderCost(host, u);
  renderData(host, 'Usage and duration', {
    usage: u.usage,
    durations: u.durations
  });
  if (e.selected_sql) {
    const sql = panel('Selected SQL');
    sql.append(el('pre', e.selected_sql));
    host.append(sql);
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
async function run(id, question = '') {
  clear();
  selectedRun = id;
  const heading = el('h1', question || 'Question session'), section = panel('Run');
  view.append(heading, section);
  const update = async () => {
    if (selectedRun !== id)
      return;
    try {
      const r = await api(`/api/runs/${ id }`);
      if (selectedRun !== id)
        return;
      section.replaceChildren(el('h2', 'Run'), el('p', r.status, 'status'));
      if (r.response?.message)
        section.append(el('p', r.response.message));
      if (r.outcome_reason)
        section.append(el('p', r.outcome_reason));
      if (r.error)
        section.append(el('p', r.error.message || r.error.code, 'error'));
      if (r.status === 'WAITING') {
        const reply = field('Your clarification', 'textarea');
        section.append(reply.wrapper);
        section.append(button('Send clarification', guarded(async () => {
          if (!reply.input.value.trim()) {
            error('Enter a clarification.');
            return;
          }
          const b = section.querySelector('button');
          b.disabled = true;
          try {
            await api(`/api/runs/${ id }/clarifications`, {
              method: 'POST',
              body: JSON.stringify({ reply: reply.input.value.trim() })
            });
            await update();
          } finally {
            b.disabled = false;
          }
        }), 'action primary'));
      }
      if (r.status === 'COMPLETED' && r.terminal_action === 'ANSWER' && r.response?.delivered_result_id) {
        const res = await api(`/api/runs/${ id }/result`);
        if (selectedRun !== id)
          return;
        const result = res.result;
        section.append(el('h3', 'Results'), resultPages(result));
        if (!result.is_complete)
          section.append(el('p', 'Result is incomplete.', 'muted'));
      }
      if (!document.getElementById('trace-area')) {
        const details = el('details', null, 'trace');
        details.id = 'trace-area';
        details.append(el('summary', 'View execution trace'));
        const body = el('div');
        details.append(body);
        details.addEventListener('toggle', () => {
          if (details.open)
            guarded(() => trace(id, body))();
        });
        view.append(details);
      }
      if ([
          'QUEUED',
          'PROCESSING'
        ].includes(r.status))
        timer = setTimeout(update, 2500);
    } catch (e) {
      error(e.message);
    }
  };
  await update();
}
function summaryFields(host, data) {
  const grid = el('div', null, 'grid');
  for (const [label, v] of Object.entries(data)) {
    const card = el('div', null, 'metric');
    card.append(el('span', label, 'muted'), el('strong', value(v)));
    grid.append(card);
  }
  host.append(grid);
}
async function overview() {
  clear();
  const version = viewVersion;
  view.append(el('h1', 'Overview'));
  const data = await api('/api/admin/overview');
  if (version !== viewVersion)
    return;
  summaryFields(view, {
    'Users': data.users.total,
    'Active users': data.users.active,
    'Questions': data.questions,
    'Mean processing time (s)': data.processing_seconds.mean == null
      ? null : data.processing_seconds.mean.toFixed(3)
  });
  renderCost(view, data);
  renderData(view, 'Outcomes', data.outcomes);
  renderData(view, 'Engine breakdown', data.engines);
  renderData(view, 'Usage', data.usage);
  renderData(view, 'Processing duration', data.processing_seconds);
  renderData(view, 'Latest recorded dependency observations (not live health)', data.dependency_health);
}
async function users(offset = 0, search = '', status = '', role = '') {
  clear();
  const version = viewVersion;
  view.append(el('h1', 'Users'));
  const filters = panel('Find users'), f = field('Search email', 'search', search), statusSelect = el('select'), roleSelect = el('select');
  for (const x of [
      '',
      'ACTIVE',
      'DISABLED',
      'REMOVED'
    ]) {
    const o = el('option', x || 'All statuses');
    o.value = x;
    o.selected = x === status;
    statusSelect.append(o);
  }
  for (const x of [
      '',
      'USER',
      'ADMIN'
    ]) {
    const o = el('option', x || 'All roles');
    o.value = x;
    o.selected = x === role;
    roleSelect.append(o);
  }
  const sl = el('label', 'Status'), rl = el('label', 'Role');
  sl.append(statusSelect);
  rl.append(roleSelect);
  filters.append(f.wrapper, sl, rl, button('Apply filters', guarded(() => users(0, f.input.value, statusSelect.value, roleSelect.value))));
  view.append(filters);
  const query = new URLSearchParams({
    limit: '20',
    offset: String(offset)
  });
  if (search)
    query.set('search', search);
  if (status)
    query.set('status', status);
  if (role)
    query.set('role', role);
  const data = await api('/api/admin/users?' + query);
  if (version !== viewVersion)
    return;
  const p = panel(`${ data.total } users`);
  if (!data.items.length)
    p.append(el('p', 'No users found.', 'muted'));
  else
    p.append(table([
      'Email',
      'Role',
      'Status',
      'Credits',
      ''
    ], data.items.map(u => [
      u.email,
      u.role,
      u.status,
      u.credits,
      button('Details', guarded(() => userDetails(u.id)))
    ])));
  const controls = el('div', null, 'inline-actions');
  if (offset)
    controls.append(button('Previous', guarded(() => users(Math.max(0, offset - 20), search, status, role))));
  if (offset + 20 < data.total)
    controls.append(button('Next', guarded(() => users(offset + 20, search, status, role))));
  p.append(controls);
  view.append(p);
}
async function userDetails(id) {
  clear();
  const version = viewVersion;
  const user = await api('/api/admin/users/' + encodeURIComponent(id));
  if (version !== viewVersion)
    return;
  view.append(button('\u2190 Users', guarded(() => users())), el('h1', user.email));
  const p = panel('Account');
  p.append(table([
    'Field',
    'Value'
  ], [
    [
      'Role',
      user.role
    ],
    [
      'Status',
      user.status
    ],
    [
      'Credits',
      user.credits
    ],
    [
      'Created',
      user.created_at
    ]
  ]));
  if (user.status === 'REMOVED') {
    p.append(el('p', 'Removed accounts cannot be modified.', 'muted'));
    view.append(p);
    return;
  }
  const role = el('select');
  for (const name of [
      'USER',
      'ADMIN'
    ]) {
    const o = el('option', name);
    o.value = name;
    o.selected = name === user.role;
    role.append(o);
  }
  const status = el('select');
  for (const name of [
      'ACTIVE',
      'DISABLED',
      'REMOVED'
    ]) {
    const o = el('option', name);
    o.value = name;
    o.selected = name === user.status;
    o.disabled = user.status === 'DISABLED' && name === 'ACTIVE';
    status.append(o);
  }
  const rl = el('label', 'Role'), sl = el('label', 'Status');
  rl.append(role);
  sl.append(status);
  if (user.status === 'DISABLED') {
    p.append(el('p', 'Reactivation is unavailable until a policy is established.', 'muted'));
  }
  p.append(rl, sl, button('Update account', guarded(async () => {
    if (!confirm('Apply this role and status change?'))
      return;
    await api('/api/admin/users/' + encodeURIComponent(id), {
      method: 'PATCH',
      body: JSON.stringify({
        role: role.value,
        status: status.value
      })
    });
    await userDetails(id);
    notice.append(el('p', 'Account updated.'));
  })));
  const amount = field('Credit amount', 'number');
  amount.input.step = '1';
  p.append(amount.wrapper);
  const mutate = async key => {
    if (!Number.isSafeInteger(Number(amount.input.value)) || amount.input.value.trim() === '') {
      error('Enter a whole number.');
      return;
    }
    if (!confirm('Apply this credit change?'))
      return;
    await api('/api/admin/users/' + encodeURIComponent(id), {
      method: 'PATCH',
      body: JSON.stringify({ [key]: Number(amount.input.value) })
    });
    await userDetails(id);
    notice.append(el('p', 'Credits updated.'));
  };
  p.append(button('Set balance', guarded(() => mutate('credits'))), button('Add or subtract credits', guarded(() => mutate('credit_delta'))));
  view.append(p);
}
function resultPages(result) {
  const container = el('div');
  const size = 25;
  let page = 0;
  function render() {
    const start = page * size;
    container.replaceChildren(table(result.columns.map(c => c.name), result.rows.slice(start, start + size).map(row => row.map(cell => cell.value))));
    if (!result.rows.length)
      container.append(el('p', 'No rows returned.', 'muted'));
    const controls = el('div', null, 'pagination');
    const pages = Math.max(1, Math.ceil(result.rows.length / size));
    const previous = button('Previous', () => {
      page--;
      render();
    });
    previous.disabled = page === 0;
    const next = button('Next', () => {
      page++;
      render();
    });
    next.disabled = page + 1 >= pages;
    controls.append(previous, el('span', `Page ${ page + 1 } of ${ pages } · ${ result.row_count } rows`), next);
    container.append(controls);
  }
  render();
  return container;
}
function filterFields(filters, includeRunFields = false) {
  const panelNode = panel('Filters');
  const fields = {};
  for (const [key, title, type] of [
      [
        'user_id',
        'User ID',
        'text'
      ],
      [
        'engine',
        'Engine',
        'text'
      ],
      [
        'start',
        'From (local time, inclusive)',
        'datetime-local'
      ],
      [
        'end',
        'Until (local time, exclusive)',
        'datetime-local'
      ]
    ]) {
    fields[key] = field(title, type, filters[key] || '');
    panelNode.append(fields[key].wrapper);
  }
  if (includeRunFields) {
    for (const [key, title, options] of [
        [
          'status',
          'Status',
          [
            '',
            'QUEUED',
            'PROCESSING',
            'WAITING',
            'COMPLETED',
            'FAILED'
          ]
        ],
        [
          'outcome',
          'Outcome',
          [
            '',
            'answer',
            'refused',
            'failed'
          ]
        ]
      ]) {
      const select = el('select');
      for (const item of options) {
        const option = el('option', item || 'All');
        option.value = item;
        option.selected = item === filters[key];
        select.append(option);
      }
      const label = el('label', title);
      label.append(select);
      panelNode.append(label);
      fields[key] = { input: select };
    }
  }
  return {
    panelNode,
    values: () => Object.fromEntries(Object.entries(fields).map(([k, f]) => [
      k,
      f.input.value.trim()
    ]))
  };
}
function filterQuery(filters, initial = {}) {
  const query = new URLSearchParams(initial);
  for (const [key, value] of Object.entries(filters)) {
    if (!value)
      continue;
    if (key === 'start' || key === 'end') {
      const date = new Date(value);
      if (Number.isNaN(date.getTime()))
        throw new Error('Enter a valid date and time.');
      query.set(key, date.toISOString());
    } else
      query.set(key, value);
  }
  if (query.has('start') && query.has('end') && query.get('start') >= query.get('end'))
    throw new Error('The end time must be after the start time.');
  return query;
}
async function adminRuns(offset = 0, filters = {}) {
  clear();
  const version = viewVersion;
  view.append(el('h1', 'Runs'));
  const controls = filterFields(filters, true);
  controls.panelNode.append(button('Apply filters', guarded(() => adminRuns(0, controls.values()))));
  view.append(controls.panelNode);
  const query = filterQuery(filters, {
    limit: '20',
    offset: String(offset)
  });
  const data = await api('/api/admin/runs?' + query);
  if (version !== viewVersion)
    return;
  const list = panel(`${ data.total } runs`);
  if (!data.items.length)
    list.append(el('p', 'No runs found.', 'muted'));
  else
    list.append(table([
      'Created',
      'User',
      'Engine',
      'Status',
      'Outcome',
      ''
    ], data.items.map(r => [
      r.created_at,
      r.user_id,
      r.engine,
      r.status,
      r.outcome,
      button('Details', guarded(() => adminRun(r.run_id, offset, filters)))
    ])));
  const navigation = el('div', null, 'pagination');
  const prev = button('Previous', guarded(() => adminRuns(Math.max(0, offset - 20), filters)));
  const next = button('Next', guarded(() => adminRuns(offset + 20, filters)));
  prev.disabled = !offset;
  next.disabled = offset + 20 >= data.total;
  navigation.append(prev, el('span', `Page ${ Math.floor(offset / 20) + 1 }`), next);
  list.append(navigation);
  view.append(list);
}
async function adminRun(id, offset = 0, filters = {}) {
  clear();
  const version = viewVersion;
  view.append(el('p', 'Loading run\u2026', 'muted'));
  const r = await api('/api/admin/runs/' + encodeURIComponent(id));
  if (version !== viewVersion)
    return;
  view.replaceChildren(button('\u2190 Runs', guarded(() => adminRuns(offset, filters))), el('h1', 'Run details'));
  renderData(view, 'Lifecycle and outcome', r.run);
  renderCost(view, r);
  renderData(view, 'Usage and duration', {
    usage: r.usage,
    durations: r.durations
  });
  renderData(view, 'Execution evidence', r.evidence);
}
async function usage(group = 'day', filters = {}) {
  clear();
  const version = viewVersion;
  view.append(el('h1', 'Usage'));
  const controls = filterFields(filters);
  controls.panelNode.append(button('Apply filters', guarded(() => usage(group, controls.values()))));
  view.append(controls.panelNode);
  const nav = el('div', null, 'inline-actions');
  for (const g of [
      'day',
      'engine',
      'user',
      'category'
    ])
    nav.append(button(g, guarded(() => usage(g, filters))));
  view.append(nav);
  const query = filterQuery(filters);
  const costsQuery = filterQuery(filters, { group_by: group });
  const [aggregate, costs] = await Promise.all([
    api('/api/admin/usage?' + query),
    api('/api/admin/costs?' + costsQuery)
  ]);
  if (version !== viewVersion)
    return;
  renderCost(view, aggregate);
  renderData(view, 'Usage and processing', {
    usage: aggregate.usage,
    processing_seconds: aggregate.processing_seconds
  });
  const p = panel('Estimated cost by ' + group);
  if (!costs.items.length)
    p.append(el('p', 'No usage for this period.', 'muted'));
  else {
    const max = Math.max(...costs.items.map(i => i.runs));
    const chart = el('div', null, 'chart');
    chart.setAttribute('aria-label', 'Run counts by ' + group);
    for (const item of costs.items) {
      const row = el('div', null, 'chart-row');
      row.append(el('span', item.key));
      const track = el('div', null, 'chart-track'), bar = el('div', null, 'chart-bar');
      bar.style.width = (max ? item.runs / max * 100 : 0) + '%';
      track.append(bar);
      row.append(track, el('span', item.runs));
      chart.append(row);
    }
    p.append(chart, table([
      'Group',
      'Runs',
      'Known subtotal (USD)',
      'Completeness'
    ], costs.items.map(i => [
      i.key,
      i.runs,
      i.cost.known_subtotal_usd,
      i.cost.completeness
    ])));
  }
  view.append(p);
}
async function settings() {
  clear();
  const version = viewVersion;
  view.append(el('h1', 'Settings'));
  const data = await api('/api/admin/settings');
  if (version !== viewVersion)
    return;
  const p = panel('Admission and engines');
  const enabled = el('input');
  enabled.type = 'checkbox';
  enabled.checked = data.admission_enabled;
  const label = el('label', 'Enable new questions ');
  label.append(enabled);
  const initial = field('Initial credits', 'number', data.initial_credits);
  initial.input.min = '0';
  initial.input.step = '1';
  p.append(label, initial.wrapper);
  const boxes = [];
  for (const engine of data.supported_engines) {
    const box = el('input');
    box.type = 'checkbox';
    box.checked = data.enabled_engines.includes(engine);
    const l = el('label', engine + ' ');
    l.append(box);
    p.append(l);
    boxes.push([
      engine,
      box
    ]);
  }
  p.append(el('p', `Effective runtime configuration verified: ${ data.effective_runtime_verified ? 'Yes' : 'No' }`, 'muted'));
  p.append(button('Save settings', guarded(async () => {
    if (initial.input.value.trim() === '' || !Number.isSafeInteger(Number(initial.input.value)) || Number(initial.input.value) < 0) {
      error('Enter a non-negative whole number of credits.');
      return;
    }
    if (!confirm('Apply these settings?'))
      return;
    await api('/api/admin/settings', {
      method: 'PATCH',
      body: JSON.stringify({
        admission_enabled: enabled.checked,
        initial_credits: Number(initial.input.value),
        enabled_engines: boxes.filter(x => x[1].checked).map(x => x[0])
      })
    });
    await settings();
    notice.append(el('p', 'Settings saved.'));
  }), 'action primary'));
  view.append(p);
  const prices = await api('/api/admin/prices');
  if (version !== viewVersion)
    return;
  const pricePanel = panel('Pricing configuration (read-only)');
  pricePanel.append(el('p', 'Pricing verification and region are shown independently of usage completeness.', 'muted'));
  if (!prices.items.length)
    pricePanel.append(el('p', 'No pricing records available.'));
  else
    pricePanel.append(table([
      'Version',
      'Category',
      'Region',
      'Verification',
      'Effective'
    ], prices.items.map(x => [
      x.version,
      x.category,
      x.region,
      x.verification_status,
      x.effective_at
    ])));
  view.append(pricePanel);
}
async function start() {
  try {
    me = await api('/api/me');
    if (![
        'USER',
        'ADMIN'
      ].includes(me.role))
      throw new Error('Account role unavailable.');
    $('startup').hidden = true;
    $('application').hidden = false;
    setMe();
    $('workspace-label').textContent = me.role === 'ADMIN' ? 'Admin workspace' : 'Question workspace';
    $('account').onclick = guarded(account);
    $('menu').onclick = () => {
      const side = document.querySelector('.sidebar');
      side.classList.toggle('open');
      $('menu').setAttribute('aria-expanded', String(side.classList.contains('open')));
    };
    const nav = $('navigation');
    nav.addEventListener('click', event => {
      const chosen = event.target.closest('button');
      if (!chosen) return;
      for (const item of nav.querySelectorAll('button')) {
        item.classList.toggle('active', item === chosen);
        if (item === chosen) item.setAttribute('aria-current', 'page');
        else item.removeAttribute('aria-current');
      }
    });
    if (me.role === 'USER') {
      nav.append(button('+ New question', guarded(compose)));
      await history();
      await compose();
    } else {
      for (const [label, handler] of [
          [
            'Overview',
            overview
          ],
          [
            'Users',
            users
          ],
          [
            'Runs',
            adminRuns
          ],
          [
            'Usage',
            usage
          ],
          [
            'Settings',
            settings
          ]
        ])
        nav.append(button(label, guarded(() => handler())));
      nav.firstElementChild.classList.add('active');
      nav.firstElementChild.setAttribute('aria-current', 'page');
      await overview();
    }
  } catch (e) {
    $('startup').hidden = true;
    if (e.status === 401) {
      $('login').hidden = false;
    } else {
      $('startup').hidden = false;
      $('startup').replaceChildren(el('p', e.message || 'Account unavailable.', 'error'), el('a', 'Sign in again'));
      $('startup').lastChild.href = '/.auth/login/google';
    }
  }
}
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && document.querySelector('.sidebar').classList.contains('open')) {
    document.querySelector('.sidebar').classList.remove('open');
    $('menu').setAttribute('aria-expanded', 'false');
    $('menu').focus();
  }
});
start();
