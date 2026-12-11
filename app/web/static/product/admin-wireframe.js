'use strict';
let me, usersData = [], runsData = [], currentUser = null, currentRun = null;
document.querySelectorAll('#overview .bar span').forEach(span => {
  span.style.width = '0%';
});
function show(view) {
  $('error-status').hidden = true;
  document.querySelectorAll('.screen').forEach(x => x.hidden = x.id !== view);
  document.querySelectorAll('[data-view]').forEach(x => x.classList.toggle('active', x.dataset.view === view && !!x.closest('nav')));
  $('sidebar').classList.remove('open');
  $('menu-toggle').setAttribute('aria-expanded', 'false');
  document.querySelector('.main').scrollTo(0, 0);
}
function write(node, text) {
  if (node)
    node.textContent = val(text);
}
async function allPages(path) {
  let offset = 0, items = [], total;
  do {
    const q = new URLSearchParams({
      limit: '200',
      offset: String(offset)
    });
    const data = await api(path + '?' + q);
    items.push(...data.items);
    total = data.total;
    offset += data.items.length;
    if (!data.items.length)
      break;
  } while (offset < total);
  return items;
}
function observed(name, item) {
  return item?.observed_at ? `${ name } · ${ item.status } · observed ${ item.observed_at }` : `${ name } · no observation recorded`;
}
function statusClass(status) {
  switch ((status || '').toLowerCase()) {
    case 'success': case 'healthy': case 'complete': return 'status';
    case 'failure': case 'failed': case 'error': return 'status error';
    case 'partial': case 'warning': return 'status warn';
    default: return 'status neutral';
  }
}
async function applicationHealth() {
  try {
    const response = await fetch('/healthz', {cache: 'no-store', signal: AbortSignal.timeout(5000)});
    const observed_at = new Date().toISOString();
    if (response.status === 503) return {status: 'Failure', observed_at};
    if (response.ok && (await response.json()).status === 'ready') return {status: 'Success', observed_at};
  } catch (_) {
    // An unreachable or invalid health endpoint is not evidence of readiness.
  }
  return {status: 'Unavailable', observed_at: null};
}
async function overview() {
  const d = await api('/api/admin/overview'), host = $('overview'), metrics = host.querySelectorAll('.metric strong'), small = host.querySelectorAll('.metric small');
  write(metrics[0], d.questions);
  write(metrics[1], d.outcomes.answer ?? 0);
  write(metrics[2], d.processing_seconds.p50 == null ? null : `${ d.processing_seconds.p50.toFixed(3) } s`);
  write(metrics[3], d.cost.known_subtotal_usd == null ? null : `${ money(d.cost.known_subtotal_usd) } ${ d.cost.currency }`);
  write(small[3], d.cost.completeness === 'partial' ? 'Partial known subtotal' : d.cost.completeness);
  const vals = [
      d.outcomes.answer ?? 0,
      d.outcomes.waiting ?? 0,
      d.outcomes.refused ?? 0,
      d.outcomes.failed ?? 0
    ], names = [
      'Answered',
      'Needs input',
      'Refused',
      'Failed'
    ];
  host.querySelectorAll('.bar span').forEach((e, i) => e.style.width = d.questions ? `${ 100 * vals[i] / d.questions }%` : '0%');
  host.querySelectorAll('.legend span').forEach((e, i) => write(e, `${ names[i] } ${ vals[i] }`));
  const health = host.querySelectorAll('.cols .panel')[1];
  const rows = health.querySelectorAll('.row');
  const deps = [
    await applicationHealth(),
    d.dependency_health.sql,
    d.dependency_health.chat
  ];
  rows.forEach((r, i) => {
    const item = deps[i];
    write(r.querySelector('small'), observed([
      'Application',
      'SQL',
      'Chat'
    ][i], item));
    write(r.querySelector('.status'), item?.status || 'Unknown');
    r.querySelector('.status').className = statusClass(item?.status);
  });
  const attention = host.querySelectorAll(':scope > .panel .row');
  if (attention[0])
    write(attention[0].querySelector('small'), `${ d.outcomes.failed ?? 0 } failed runs`);
  if (attention[1]) {
    const completeness = d.cost.completeness;
    const badge = attention[1].querySelector('.status');
    write(attention[1].querySelector('small'), completeness === 'partial'
      ? 'Runs may be unfinished or lack usage or pricing; review run evidence.'
      : completeness === 'complete' ? 'Recorded usage and pricing are complete.'
      : 'Cost is unavailable; review run evidence and pricing.');
    write(badge, completeness === 'unknown' ? 'Unavailable' : completeness === 'partial' ? 'Partial' : 'Complete');
    badge.className = statusClass(completeness);
  }
}
async function loadUsers() {
  usersData = await allPages('/api/admin/users');
  renderUsers();
}
function renderUsers() {
  const search = $('user-search').value.trim().toLowerCase(), filter = $('user-filter').value;
  const list = usersData.filter(u => `${u.display_name || ''} ${u.email || ''}`.toLowerCase().includes(search) && (filter === 'All statuses' || filter === 'Pending approval' && u.status === 'PENDING' || filter === 'Active' && u.status === 'ACTIVE' || filter === 'Suspended' && u.status === 'DISABLED'));
  const body = $('user-rows');
  body.replaceChildren();
  for (const u of list) {
    const tr = el('tr'), name = el('td'), strong = el('strong', u.display_name || 'Unavailable'), email = el('span', u.email, 'label');
    name.append(strong, el('br'), email);
    const role = el('td', u.role), status = el('td');
    const label = u.status === 'PENDING' ? 'Pending approval' : u.status === 'ACTIVE' && u.role === 'USER' ? 'Approved' : u.status === 'DISABLED' ? 'Suspended' : u.status;
    const badge = el('span', label, u.status === 'ACTIVE' ? 'status' : 'status warn');
    status.append(badge);
    const credits = el('td', u.credits, 'num'), action = el('td');
    action.append(button('View', () => openUser(u), 'link user-open'));
    if (u.role === 'USER' && ['PENDING', 'ACTIVE'].includes(u.status)) {
      const approve = u.status === 'PENDING';
      const change = button(approve ? 'Approve' : 'Revoke access', async () => {
        await api('/api/admin/users/' + encodeURIComponent(u.id), {
          method: 'PATCH', body: JSON.stringify({status: approve ? 'ACTIVE' : 'PENDING'})
        });
        await loadUsers();
      }, 'link');
      change.style.marginLeft = '12px';
      action.append(change);
    }
    tr.append(name, role, status, credits, action);
    body.append(tr);
  }
  $('user-empty').hidden = list.length > 0;
}
function openUser(u) {
  currentUser = u;
  const d = $('user-detail');
  write(d.querySelector('h2'), u.display_name);
  write(d.querySelector('.section-head p'), u.email);
  write(d.querySelector('.section-head .status'), u.status === 'DISABLED' ? 'Suspended' : u.status);
  const fields = d.querySelectorAll('.row strong');
  write(fields[0], u.role);
  write(fields[1], u.status === 'DISABLED' ? 'Suspended' : u.status);
  write($('balance'), u.credits);
  const activity = d.querySelectorAll('.panel')[1];
  const notice = activity.querySelector('.notice');
  activity.querySelector('p.muted').textContent = 'Recorded initial grants, admissions and administrator adjustments.';
  notice.textContent = 'Loading credit activity…';
  api('/api/admin/users/' + encodeURIComponent(u.id) + '/credit-activity').then(data => {
    if (currentUser?.id !== u.id) return;
    notice.textContent = data.items.length ? data.items.map(x => `${x.created_at} · ${x.kind} · ${x.delta > 0 ? '+' : ''}${x.delta}${x.reason ? ' · ' + x.reason : ''}`).join('\n') : 'No recorded activity.';
    notice.style.whiteSpace = 'pre-wrap';
  }).catch(() => { notice.textContent = 'Credit activity unavailable.'; });
  $('users-list').hidden = true;
  d.hidden = false;
}
$('user-search').oninput = renderUsers;
$('user-filter').onchange = renderUsers;
$('back-users').onclick = () => {
  $('users-list').hidden = false;
  $('user-detail').hidden = true;
};
$('edit-quota').onclick = () => {
  if (!currentUser || currentUser.status === 'REMOVED') {
    showError(new Error('Removed accounts cannot be modified.'));
    return;
  }
  $('quota-dialog').querySelector('.muted').firstChild.textContent = currentUser.email + ' \xB7 current balance ';
  write($('dialog-balance'), currentUser.credits);
  $('quota-result').textContent = '';
  $('quota-reason').disabled = false;
  $('quota-reason').value = '';
  $('quota-reason').nextElementSibling.textContent = 'Recorded with the adjustment.';
  $('quota-dialog').showModal();
};
$('quota-mode').onchange = e => {
  const mode = e.target.value;
  write($('quota-label'), mode === 'set' ? 'New balance' : 'Credits to ' + mode);
  write($('quota-help'), mode === 'set' ? 'Enter the new balance.' : 'Enter the number of credits to ' + mode + '.');
};
$('quota-form').onsubmit = async e => {
  e.preventDefault();
  const n = Number($('quota-value').value), mode = $('quota-mode').value;
  if (!Number.isSafeInteger(n) || n < 0) {
    $('quota-result').textContent = 'Enter a non-negative whole number.';
    return;
  }
  if (!confirm('Apply this credit change?'))
    return;
  try {
    const payload = mode === 'set' ? { credits: n } : { credit_delta: mode === 'add' ? n : -n };
    payload.reason = $('quota-reason').value.trim() || null;
    currentUser = await api('/api/admin/users/' + currentUser.id, {
      method: 'PATCH',
      body: JSON.stringify(payload)
    });
    await loadUsers();
    openUser(currentUser);
    write($('dialog-balance'), currentUser.credits);
    $('quota-result').textContent = `Saved. Current balance: ${currentUser.credits} credits.`;
  } catch (err) {
    $('quota-result').textContent = err.message;
  }
};
$('edit-account').onclick = () => {
  if (!currentUser || currentUser.status === 'REMOVED') {
    showError(new Error('Removed accounts cannot be modified.'));
    return;
  }
  $('account-dialog').querySelector('.muted').textContent = currentUser.email;
  $('role').value = currentUser.role === 'ADMIN' ? 'Admin' : 'User';
  $('account-status').value = currentUser.status === 'PENDING' ? 'Pending approval' : currentUser.status === 'ACTIVE' ? 'Active' : 'Suspended';
  $('account-result').textContent = '';
  $('account-dialog').showModal();
};
$('account-form').onsubmit = async e => {
  e.preventDefault();
  if (!confirm('Apply this role and status change?'))
    return;
  try {
    const role = $('role').value === 'Admin' ? 'ADMIN' : 'USER';
    const status = $('account-status').value === 'Pending approval' ? 'PENDING' : $('account-status').value === 'Active' ? 'ACTIVE' : 'DISABLED';
    const changes = {};
    if (role !== currentUser.role) changes.role = role;
    if (status !== currentUser.status) changes.status = status;
    currentUser = await api('/api/admin/users/' + currentUser.id, {
      method: 'PATCH',
      body: JSON.stringify(changes)
    });
    await loadUsers();
    openUser(currentUser);
    $('account-result').textContent = `Saved. Role: ${currentUser.role}; status: ${currentUser.status}.`;
  } catch (err) {
    $('account-result').textContent = err.message;
  }
};
async function loadRuns() {
  runsData = await allPages('/api/admin/runs');
  renderRuns();
}
function renderRuns() {
  const q = $('run-search').value.trim().toLowerCase(), filter = $('run-filter').value;
  const list = runsData.filter(r => `${r.question || ''} ${r.user_id} ${r.user_email || ''} ${r.user_display_name || ''}`.toLowerCase().includes(q) && (filter === 'All outcomes' || filter === 'Answered' && r.outcome === 'answer' || filter === 'Needs input' && r.status === 'WAITING' || filter === 'Processing' && [
    'QUEUED',
    'PROCESSING'
  ].includes(r.status) || filter === 'Refused' && r.outcome === 'refused' || filter === 'Failed' && r.outcome === 'failed'));
  const body = $('run-rows');
  body.replaceChildren();
  for (const r of list) {
    const tr = el('tr'), first = el('td');
    first.append(el('strong', r.question || 'Unavailable'), el('br'), el('span', r.run_id, 'label'));
    const action = el('td');
    action.append(button('View', () => openRun(r), 'link run-open'));
    tr.append(first, el('td', r.engine), el('td', r.outcome), el('td', r.user_display_name || r.user_email || r.user_id), action);
    body.append(tr);
  }
  $('run-empty').hidden = list.length > 0;
}
async function openRun(run) {
  const detail = await api('/api/admin/runs/' + encodeURIComponent(run.run_id));
  currentRun = detail;
  const d = $('run-detail');
  write(d.querySelector('.section-head p'), `Run ${ run.run_id } · ${ run.user_id }`);
  const badge = d.querySelector('.section-head .status');
  write(badge, run.status);
  badge.className = run.status === 'FAILED' ? 'status error' : run.outcome === 'refused' || run.status === 'WAITING' ? 'status warn' : run.status === 'COMPLETED' ? 'status' : 'status neutral';
  const fields = d.querySelectorAll('.row strong');
  write(fields[0], run.question);
  write(fields[1], run.engine);
  const elapsed = detail.execution_evidence?.elapsed_seconds;
  write(fields[2], elapsed == null ? null : readableDuration(elapsed * 1000));
  write(d.querySelector('.notice'), run.error?.message || run.outcome_reason || 'No failure information recorded.');
  const disclosure = $('admin-evidence');
  disclosure.open = false;
  $('admin-evidence-frame').srcdoc = '';
  $('admin-evidence-status').textContent = '';
  disclosure.ontoggle = async () => {
    if (!disclosure.open || currentRun !== detail) return;
    const status = $('admin-evidence-status');
    status.textContent = 'Loading execution evidence…';
    try {
      const structured = detail.execution_evidence || {};
      const runStatus = {status: run.status, terminal_action: run.outcome === 'refused' ? 'REFUSE' : null};
      await renderExecutionTrace(structured, detail, runStatus, $('admin-evidence-frame'), () => currentRun === detail && disclosure.open);
      if (currentRun === detail) status.textContent = detail.execution_evidence ? '' : 'Detailed execution evidence is unavailable for this run.';
    } catch (error) {
      if (currentRun === detail) status.textContent = 'Execution evidence is unavailable.';
    }
  };
  $('run-list').hidden = true;
  d.hidden = false;
}
$('run-search').oninput = renderRuns;
$('run-filter').onchange = renderRuns;
$('back-runs').onclick = () => {
  $('run-list').hidden = false;
  $('run-detail').hidden = true;
};
async function usage() {
  const [d, groups] = await Promise.all([
      api('/api/admin/usage'),
      api('/api/admin/costs?group_by=category')
    ]), host = $('usage'), strong = host.querySelectorAll('.metric strong');
  [
    d.usage.chat_invocations,
    d.usage.embedding_invocations,
    d.usage.input_tokens,
    d.usage.output_tokens
  ].forEach((x, i) => write(strong[i], x));
  for (const [i, key] of [[2, 'input_tokens'], [3, 'output_tokens']]) {
    host.querySelectorAll('.metric small')[i].textContent = d.usage[key + '_completeness'] === 'partial' ? 'Partial · recorded subtotal' : 'Recorded total';
  }
  const p = host.querySelectorAll(':scope > .panel')[0];
  write(p.querySelector('.section-head strong'), d.cost.known_subtotal_usd == null ? null : `${ money(d.cost.known_subtotal_usd) } ${ d.cost.currency }`);
  write(p.querySelector('.cost-completeness'), d.cost.completeness === 'partial' ? 'Partial' : d.cost.completeness === 'complete' ? 'Complete' : 'Unavailable');
  const rows = host.querySelectorAll('tbody tr');
  for (let i = 0; i < rows.length; i++) {
    const type = i === 0 ? 'chat' : 'embedding', cells = rows[i].querySelectorAll('td'), group = groups.items.find(x => x.key === type);
    write(cells[1], i === 0 ? d.usage.chat_invocations : d.usage.embedding_invocations);
    for (const [index, key] of [[2, 'input_tokens'], [3, 'output_tokens']]) {
      const category = d.usage.by_category?.[type];
      write(cells[index], type === 'embedding' && index === 3 ? 'Not applicable' : category?.[key] == null ? null : `${category[key]}${category[key + '_completeness'] === 'partial' ? ' · Partial' : ''}`);
    }
    write(cells[4], group?.cost.known_subtotal_usd == null ? null : `${ money(group.cost.known_subtotal_usd) } ${ group.cost.currency } · ${ group.cost.completeness }`);
  }
}
async function settings() {
  const d = await api('/api/admin/settings'), host = $('settings'), rows = host.querySelectorAll('.row strong');
  write(rows[0], d.initial_credits);
  write(rows[1], d.enabled_engines.join(', ') || 'None');
  write(rows[2], d.configuration_source);
  write(rows[3], d.concurrent_run_limit);
  write(host.querySelector('.notice'), `Admission ${ d.admission_enabled ? 'enabled' : 'disabled' } · lifetime runs ${ d.admission_consumed } / ${ d.admission_limit } · effective runtime ${ d.effective_runtime_verified ? 'verified' : 'unverified' }.`);
  let edit = $('edit-settings');
  if (!edit) {
    edit = button('Edit settings', () => editSettings(d), 'btn');
    edit.id = 'edit-settings';
    host.querySelector('.panel').append(edit);
  } else {
    edit.onclick = () => editSettings(d);
  }
}
function editSettings(settingsData) {
  const dialog = el('dialog'), form = el('form');
  form.append(el('h2', 'Edit settings'));
  const field = (label, control) => {
    const wrap = el('div', null, 'field'), caption = el('label', label);
    caption.append(control); wrap.append(caption); return wrap;
  };
  const booleanSelect = value => {
    const select = el('select');
    for (const [key, text] of [['true', 'Enabled'], ['false', 'Disabled']]) {
      const option = el('option', text); option.value = key; option.selected = String(value) === key;
      select.append(option);
    }
    return select;
  };
  const enabled = booleanSelect(settingsData.admission_enabled);
  const credits = el('input'); credits.type = 'number'; credits.min = '0'; credits.step = '1'; credits.value = settingsData.initial_credits;
  const limit = el('input'); limit.type = 'number'; limit.min = String(settingsData.admission_limit); limit.step = '1'; limit.value = settingsData.admission_limit;
  const concurrent = el('input'); concurrent.type = 'number'; concurrent.min = '1'; concurrent.max = '5'; concurrent.step = '1'; concurrent.value = settingsData.concurrent_run_limit;
  const creditField = field('New user credits', credits);
  creditField.append(el('small', 'Applies only to newly created accounts.'));
  form.append(field('Enable new questions', enabled), creditField, field('Lifetime admission limit', limit), field('Concurrent run limit', concurrent));
  const engines = settingsData.supported_engines.map(name => {
    const input = booleanSelect(settingsData.enabled_engines.includes(name));
    form.append(field(name, input)); return [name, input];
  });
  const actions = el('div', null, 'actions'), status = el('p', null, 'note');
  status.setAttribute('role', 'status');
  actions.append(button('Save changes', async () => {
    const n = Number(credits.value);
    if (!credits.value.trim() || !Number.isSafeInteger(n) || n < 0) throw new Error('Enter a non-negative whole number.');
    const max = Number(limit.value);
    if (!limit.value.trim() || !Number.isSafeInteger(max) || max < settingsData.admission_limit) throw new Error('The lifetime limit may only increase.');
    const concurrency = Number(concurrent.value);
    if (!concurrent.value.trim() || !Number.isSafeInteger(concurrency) || concurrency < 1 || concurrency > 5) throw new Error('Concurrent run limit must be a whole number from 1 to 5.');
    if (!confirm('Apply these settings?')) return;
    await api('/api/admin/settings', {method: 'PATCH', body: JSON.stringify({
      admission_enabled: enabled.value === 'true', initial_credits: n, admission_limit: max, concurrent_run_limit: concurrency,
      enabled_engines: engines.filter(([, input]) => input.value === 'true').map(([name]) => name)
    })});
    dialog.close(); await settings();
  }, 'btn primary'), button('Cancel', () => dialog.close()));
  form.append(actions, status); dialog.append(form); document.body.append(dialog);
  dialog.addEventListener('close', () => dialog.remove()); dialog.showModal();
}
const loaders = {
  overview,
  users: loadUsers,
  runs: loadRuns,
  usage,
  settings
};
document.addEventListener('click', e => {
  const link = e.target.closest('[data-view]');
  if (link) {
    const target = link.dataset.view;
    show(target);
    loaders[target]().catch(showError);
  }
  const close = e.target.closest('[data-close]');
  if (close)
    $(close.dataset.close).close();
});
$('signout-admin').onclick = () => location.assign('/.auth/logout');
$('menu-toggle').onclick = () => {
  const open = $('sidebar').classList.toggle('open');
  $('menu-toggle').setAttribute('aria-expanded', String(open));
};
(async () => {
  me = await identity('ADMIN');
  if (!me)
    return;
  document.querySelector('.sidebar-bottom .label').textContent = me.display_name || me.email || 'Admin';
  document.querySelector('.top .label').textContent = me.display_name || me.email || 'Admin';
  show('overview');
  await overview();
})().catch(showError);
