'use strict';
$('google').addEventListener('click', () => {
  location.assign('/.auth/login/google?post_login_redirect_uri=%2F');
});
api('/api/me').then(me => location.replace(me.role === 'ADMIN' ? '/product/admin' : '/product/user')).catch(error => {
  if (error.status !== 401)
    document.querySelector('.signin-copy').textContent = error.message;
});
