'use strict';
$('role').selectedIndex = -1;
$('role').addEventListener('change', () => {
  $('role').selectedIndex = -1;
});
$('google').addEventListener('click', () => {
  location.assign('/.auth/login/google');
});
api('/api/me').then(me => location.replace(me.role === 'ADMIN' ? '/product/admin' : '/product/user')).catch(error => {
  if (error.status !== 401)
    document.querySelector('.signin-copy').textContent = error.message;
});
