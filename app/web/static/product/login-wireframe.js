'use strict';
api('/api/me').then(me => location.replace(me.role === 'ADMIN' ? '/product/admin' : '/product/user')).catch(e => {
  if (e.status !== 401) {
    const p = el('p', e.message, 'signin-note');
    document.querySelector('.signin').append(p);
  }
});
