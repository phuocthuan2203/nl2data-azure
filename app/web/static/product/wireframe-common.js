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
  if (response.headers.get('X-T3-Local-Review') === 'synthetic' && $('synthetic-review'))
    $('synthetic-review').hidden = false;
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
