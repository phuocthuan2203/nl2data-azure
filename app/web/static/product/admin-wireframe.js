'use strict';
let me, sequence = 0;
function heading(title, subtitle) {
  const h = el('div', null, 'heading'), d = el('div');
  d.append(el('h1', title), el('p', subtitle));
  h.append(d);
  return h;
}
function row(label, value, note) {
  const r = el('div', null, 'row'), d = el('div', label);
  if (note)
    d.append(el('small', note));
  r.append(d, el('strong', val(value)));
  return r;
}
function metric(label, value, note) {
  const m = el('div', null, 'metric');
  m.append(el('span', label), el('strong', val(value)), el('small', note));
  return m;
}
function select(options, current) {
  const s = el('select');
  for (const [value, label] of options) {
    const o = el('option', label);
    o.value = value;
    o.selected = value === current;
    s.append(o);
  }
  return s;
}
function input(placeholder, type = 'text', value = '') {
  const e = el('input');
  e.type = type;
  e.placeholder = placeholder;
  e.value = value;
  return e;
}
function field(label, control) {
  const w = el('div', null, 'field'), l = el('label', label);
  l.append(control);
  w.append(l);
  return w;
}
function show(name) {
  sequence++;
  for (const node of document.querySelectorAll('.screen'))
    node.hidden = node.id !== name;
  for (const b of document.querySelectorAll('.menu button'))
    b.classList.toggle('active', b.dataset.view === name);
  $('sidebar').classList.remove('open');
  $('menu-toggle').setAttribute('aria-expanded', 'false');
  document.querySelector('.main').scrollTo(0, 0);
  $('notice').replaceChildren();
}
async function overview() {
  show('overview');
  const version = sequence, host = $('overview');
  host.replaceChildren(heading('System overview', 'See activity, health and usage at a glance.'), el('p', 'Loading\u2026', 'muted'));
  const d = await api('/api/admin/overview');
  if (version !== sequence)
    return;
  host.replaceChildren(heading('System overview', 'See activity, health and usage at a glance.'));
  const grid = el('div', null, 'grid');
  grid.append(metric('Questions', d.questions, 'Submitted questions'), metric('Answered', d.outcomes.answer ?? 0, 'Completed answers'), metric('Median processing time', d.processing_seconds.p50 == null ? null : `${ d.processing_seconds.p50.toFixed(3) } s`, 'Runs with timing'), metric('Estimated AI cost', d.cost.known_subtotal_usd == null ? null : `${ d.cost.known_subtotal_usd } ${ d.cost.currency }`, d.cost.completeness === 'partial' ? 'Partial known subtotal' : d.cost.completeness));
  host.append(grid);
  const cols = el('div', null, 'cols'), out = panel('Question outcomes'), dep = panel('Dependency observations');
  out.append(el('p', 'Recorded outcomes', 'muted'));
  const bar = el('div', null, 'bar'), legend = el('div', null, 'legend');
  bar.setAttribute('aria-hidden', 'true');
  const outcomeNames = [
    [
      'answer',
      'Answered'
    ],
    [
      'waiting',
      'Needs input'
    ],
    [
      'refused',
      'Refused'
    ],
    [
      'failed',
      'Failed'
    ]
  ];
  for (const [name, label] of outcomeNames) {
    const count = d.outcomes[name] ?? 0, segment = el('span');
    segment.style.width = (d.questions ? count / d.questions * 100 : 0) + '%';
    bar.append(segment);
    legend.append(el('span', `${ label } ${ count }`));
  }
  out.append(bar, legend);
  if (!d.questions)
    out.append(el('p', 'No runs recorded.', 'muted'));
  for (const [name, item] of Object.entries(d.dependency_health))
    dep.append(row(name, item.status, item.observed_at ? `Observed ${ item.observed_at }` : 'No observation recorded'));
  cols.append(out, dep);
  host.append(cols);
  const info = panel('Activity and usage');
  info.append(row('Users', d.users.total), row('Active users', d.users.active), row('Chat invocations', d.usage.chat_invocations), row('Embedding invocations', d.usage.embedding_invocations), row('Input tokens', d.usage.input_tokens), row('Output tokens', d.usage.output_tokens));
  cost(info, d.cost);
  host.append(info);
}
async function users(offset = 0, filters = {}) {
  show('users');
  const v = sequence, host = $('users');
  host.replaceChildren(heading('Users', 'Manage account access, roles and question credits.'));
  const toolbar = el('div', null, 'toolbar'), search = input('Search email', 'search', filters.search || ''), status = select([
      [
        '',
        'All statuses'
      ],
      [
        'ACTIVE',
        'Active'
      ],
      [
        'DISABLED',
        'Disabled'
      ],
      [
        'REMOVED',
        'Removed'
      ]
    ], filters.status || ''), role = select([
      [
        '',
        'All roles'
      ],
      [
        'USER',
        'User'
      ],
      [
        'ADMIN',
        'Admin'
      ]
    ], filters.role || '');
  search.setAttribute('aria-label', 'Search users');
  status.setAttribute('aria-label', 'Filter status');
  role.setAttribute('aria-label', 'Filter role');
  toolbar.append(search, status, role, button('Apply', () => users(0, {
    search: search.value,
    status: status.value,
    role: role.value
  })));
  host.append(toolbar);
  const q = new URLSearchParams({
    limit: '20',
    offset: String(offset)
  });
  for (const [k, v] of Object.entries(filters))
    if (v)
      q.set(k, v);
  const d = await api('/api/admin/users?' + q);
  if (v !== sequence)
    return;
  host.append(table([
    'User',
    'Role',
    'Status',
    'Credits left',
    ''
  ], d.items.map(u => [
    u.email,
    u.role,
    u.status,
    u.credits,
    button('Details', () => userDetail(u.id, offset, filters), 'link')
  ])));
  if (!d.items.length)
    host.append(el('p', 'No users match your search.', 'note'));
  const actions = el('div', null, 'actions');
  if (offset)
    actions.append(button('Previous', () => users(Math.max(0, offset - 20), filters)));
  if (offset + 20 < d.total)
    actions.append(button('Next', () => users(offset + 20, filters)));
  host.append(actions);
}
async function userDetail(id, offset = 0, filters = {}) {
  show('users');
  const v = sequence, host = $('users');
  const u = await api('/api/admin/users/' + encodeURIComponent(id));
  if (v !== sequence)
    return;
  host.replaceChildren(heading('Users', 'Manage account access, roles and question credits.'), button('\u2190 Back to users', () => users(offset, filters), 'link back'));
  const p = panel(u.email);
  p.append(row('Role', u.role), row('Account status', u.status), row('Question credits remaining', u.credits));
  if (u.status === 'REMOVED') {
    p.append(el('p', 'Removed accounts cannot be modified.', 'notice'));
    host.append(p);
    return;
  }
  const actions = el('div', null, 'actions');
  actions.append(button('Edit role or status', () => editAccount(u, offset, filters)), button('Manage credits', () => editCredits(u, offset, filters), 'btn primary'));
  p.append(actions);
  host.append(p);
}
function dialog(title) {
  const d = el('dialog'), form = el('form');
  form.append(el('h2', title));
  d.append(form);
  document.body.append(d);
  d.addEventListener('close', () => d.remove());
  d.showModal();
  return {
    d,
    form
  };
}
function editAccount(u, offset, filters) {
  const {d, form} = dialog('Edit account'), role = select([
      [
        'USER',
        'User'
      ],
      [
        'ADMIN',
        'Admin'
      ]
    ], u.role), status = select([
      [
        'ACTIVE',
        'Active'
      ],
      [
        'DISABLED',
        'Disabled'
      ],
      [
        'REMOVED',
        'Removed'
      ]
    ], u.status);
  if (u.status === 'DISABLED')
    status.querySelector('[value=ACTIVE]').disabled = true;
  form.append(el('p', u.email, 'muted'), field('Role', role), field('Status', status));
  const actions = el('div', null, 'actions');
  actions.append(button('Save changes', async () => {
    if (!confirm('Apply this role and status change?'))
      return;
    await api('/api/admin/users/' + u.id, {
      method: 'PATCH',
      body: JSON.stringify({
        role: role.value,
        status: status.value
      })
    });
    d.close();
    await userDetail(u.id, offset, filters);
    $('notice').textContent = 'Account updated.';
  }, 'btn primary'), button('Cancel', () => d.close()));
  form.append(actions);
}
function editCredits(u, offset, filters) {
  const {d, form} = dialog('Manage question credits'), mode = select([
      [
        'set',
        'Set balance'
      ],
      [
        'add',
        'Add credits'
      ],
      [
        'subtract',
        'Subtract credits'
      ]
    ], 'set'), amount = input('Amount', 'number');
  amount.min = '0';
  amount.step = '1';
  form.append(el('p', `Current balance: ${ u.credits }`, 'muted'), field('Adjustment', mode), field('Amount', amount));
  const actions = el('div', null, 'actions');
  actions.append(button('Save changes', async () => {
    const n = Number(amount.value);
    if (amount.value.trim() === '' || !Number.isSafeInteger(n) || n < 0)
      throw new Error('Enter a non-negative whole number.');
    if (!confirm('Apply this credit change?'))
      return;
    const data = mode.value === 'set' ? { credits: n } : { credit_delta: mode.value === 'add' ? n : -n };
    await api('/api/admin/users/' + u.id, {
      method: 'PATCH',
      body: JSON.stringify(data)
    });
    d.close();
    await userDetail(u.id, offset, filters);
    $('notice').textContent = 'Credits updated.';
  }, 'btn primary'), button('Cancel', () => d.close()));
  form.append(actions);
}
function filtersPanel(filters, withStatus) {
  const p = panel('Filters'), entries = [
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
    ], fields = {};
  for (const [name, label, type] of entries) {
    fields[name] = input(label, type, filters[name] || '');
    p.append(field(label, fields[name]));
  }
  if (withStatus) {
    fields.status = select([
      [
        '',
        'All statuses'
      ],
      ...[
        'QUEUED',
        'PROCESSING',
        'WAITING',
        'COMPLETED',
        'FAILED'
      ].map(x => [
        x,
        x
      ])
    ], filters.status || '');
    fields.outcome = select([
      [
        '',
        'All outcomes'
      ],
      [
        'answer',
        'Answered'
      ],
      [
        'refused',
        'Refused'
      ],
      [
        'failed',
        'Failed'
      ]
    ], filters.outcome || '');
    p.append(field('Status', fields.status), field('Outcome', fields.outcome));
  }
  return {
    p,
    values: () => Object.fromEntries(Object.entries(fields).map(([k, v]) => [
      k,
      v.value.trim()
    ]))
  };
}
function query(filters, initial = {}) {
  const q = new URLSearchParams(initial);
  for (const [k, v] of Object.entries(filters)) {
    if (!v)
      continue;
    if (k === 'start' || k === 'end') {
      const d = new Date(v);
      if (isNaN(d))
        throw Error('Enter a valid date and time.');
      q.set(k, d.toISOString());
    } else
      q.set(k, v);
  }
  if (q.has('start') && q.has('end') && q.get('start') >= q.get('end'))
    throw Error('The end time must be after the start time.');
  return q;
}
async function runs(offset = 0, filters = {}) {
  show('runs');
  const v = sequence, host = $('runs');
  host.replaceChildren(heading('Runs', 'Monitor independent question sessions and their outcomes.'));
  const f = filtersPanel(filters, true), filterDetails = el('details');
  filterDetails.append(el('summary', 'Filters'), f.p);
  f.p.append(button('Apply filters', () => runs(0, f.values())));
  host.append(filterDetails);
  const d = await api('/api/admin/runs?' + query(filters, {
    limit: '20',
    offset: String(offset)
  }));
  if (v !== sequence)
    return;
  host.append(table([
    'Created / user',
    'Engine',
    'Outcome',
    'Status',
    ''
  ], d.items.map(r => [
    `${ r.created_at } · ${ r.user_id }`,
    r.engine,
    r.outcome,
    r.status,
    button('Details', () => runDetail(r.run_id, offset, filters), 'link')
  ])));
  if (!d.items.length)
    host.append(el('p', 'No runs match your filters.', 'note'));
  const actions = el('div', null, 'actions');
  if (offset)
    actions.append(button('Previous', () => runs(Math.max(0, offset - 20), filters)));
  if (offset + 20 < d.total)
    actions.append(button('Next', () => runs(offset + 20, filters)));
  host.append(actions);
}
async function runDetail(id, offset = 0, filters = {}) {
  show('runs');
  const v = sequence, host = $('runs');
  const d = await api('/api/admin/runs/' + encodeURIComponent(id));
  if (v !== sequence)
    return;
  host.replaceChildren(heading('Runs', 'Monitor independent question sessions and their outcomes.'), button('\u2190 Back to runs', () => runs(offset, filters), 'link back'));
  const p = panel('Run details');
  for (const [k, value] of Object.entries(d.run))
    p.append(row(k.replaceAll('_', ' '), value));
  cost(p, d.cost);
  host.append(p);
  details(host, 'Usage and duration', {
    usage: d.usage,
    durations: d.durations
  });
  const evidence = panel('Execution evidence');
  evidence.append(table([
    'Operation',
    'Component',
    'Status',
    'Started',
    'Ended'
  ], (d.evidence || []).map(x => [
    x.operation,
    x.component,
    x.status,
    x.started_at,
    x.ended_at
  ])));
  host.append(evidence);
}
async function usage(group = 'day', filters = {}) {
  show('usage');
  const v = sequence, host = $('usage');
  host.replaceChildren(heading('Usage and cost', 'Recorded model activity for the selected period.'));
  const f = filtersPanel(filters, false), filterDetails = el('details');
  filterDetails.append(el('summary', 'Filters'), f.p);
  f.p.append(button('Apply filters', () => usage(group, f.values())));
  host.append(filterDetails);
  const [d, c] = await Promise.all([
    api('/api/admin/usage?' + query(filters)),
    api('/api/admin/costs?' + query(filters, { group_by: group }))
  ]);
  if (v !== sequence)
    return;
  const grid = el('div', null, 'grid');
  grid.append(metric('Chat invocations', d.usage.chat_invocations, 'Recorded invocations'), metric('Embedding invocations', d.usage.embedding_invocations, 'Recorded invocations'), metric('Input tokens', d.usage.input_tokens, 'Recorded total'), metric('Output tokens', d.usage.output_tokens, 'Recorded total'));
  host.append(grid);
  const costPanel = panel();
  cost(costPanel, d.cost);
  host.append(costPanel);
  const p = panel('Usage breakdown'), actions = el('div', null, 'actions');
  for (const name of [
      'day',
      'engine',
      'user',
      'category'
    ])
    actions.append(button(name, () => usage(name, filters)));
  p.append(actions, table([
    'Group',
    'Runs',
    'Known subtotal (USD)',
    'Completeness'
  ], c.items.map(x => [
    x.key,
    x.runs,
    x.cost.known_subtotal_usd,
    x.cost.completeness
  ])));
  if (!c.items.length)
    p.append(el('p', 'No usage for this period.', 'muted'));
  host.append(p);
  details(host, 'Recorded usage and processing', {
    usage: d.usage,
    processing: d.processing_seconds
  });
}
async function settings() {
  show('settings');
  const v = sequence, host = $('settings');
  host.replaceChildren(heading('Settings', 'Basic system configuration and current values.'));
  const [d, prices] = await Promise.all([
    api('/api/admin/settings'),
    api('/api/admin/prices')
  ]);
  if (v !== sequence)
    return;
  const p = panel('Application');
  p.append(el('p', 'Current persisted configuration.', 'muted'));
  p.append(row('New user credits', d.initial_credits, 'Initial question credits'), row('Enabled engines', d.enabled_engines.join(', ') || 'None', 'Available to users'), row('New questions', d.admission_enabled ? 'Enabled' : 'Disabled', 'Admission setting'), row('Effective runtime configuration', d.effective_runtime_verified ? 'Verified' : 'Unverified', 'Runtime verification'));
  p.append(button('Edit settings', () => editSettings(d), 'btn primary'));
  host.append(p);
  const price = panel('Pricing configuration');
  price.append(el('p', 'Price verification is separate from usage completeness.', 'muted'), table([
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
  host.append(price);
}
function editSettings(d) {
  const {
      d: modal,
      form
    } = dialog('Edit settings'), admission = el('input');
  admission.type = 'checkbox';
  admission.checked = d.admission_enabled;
  const credits = input('Initial credits', 'number', String(d.initial_credits));
  credits.min = '0';
  credits.step = '1';
  form.append(field('Enable new questions', admission), field('New user credits', credits));
  const checks = [];
  for (const name of d.supported_engines) {
    const box = el('input');
    box.type = 'checkbox';
    box.checked = d.enabled_engines.includes(name);
    checks.push([
      name,
      box
    ]);
    form.append(field(name, box));
  }
  const actions = el('div', null, 'actions');
  actions.append(button('Save settings', async () => {
    const n = Number(credits.value);
    if (!Number.isSafeInteger(n) || n < 0 || !credits.value.trim())
      throw Error('Enter a non-negative whole number.');
    if (!confirm('Apply these settings?'))
      return;
    await api('/api/admin/settings', {
      method: 'PATCH',
      body: JSON.stringify({
        admission_enabled: admission.checked,
        initial_credits: n,
        enabled_engines: checks.filter(x => x[1].checked).map(x => x[0])
      })
    });
    modal.close();
    await settings();
    $('notice').textContent = 'Settings saved.';
  }, 'btn primary'), button('Cancel', () => modal.close()));
  form.append(actions);
}
const screens = {
  overview,
  users,
  runs,
  usage,
  settings
};
for (const b of document.querySelectorAll('.menu button'))
  b.onclick = () => screens[b.dataset.view]().catch(showError);
$('menu-toggle').onclick = () => {
  const open = $('sidebar').classList.toggle('open');
  $('menu-toggle').setAttribute('aria-expanded', String(open));
};
$('signout-admin').onclick = () => location.assign('/.auth/logout');
(async () => {
  me = await identity('ADMIN');
  if (!me)
    return;
  $('admin-identity').textContent = me.display_name || me.email || 'Admin';
  $('admin-identity-top').textContent = me.display_name || me.email || 'Admin';
  await overview();
})().catch(showError);
