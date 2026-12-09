"""Real browser smoke against the local product composition and a disposable database."""
import os
import shutil
import socket
import subprocess
import threading
import time

import pytest
import uvicorn
from fastapi.responses import HTMLResponse

from app.product.dev import create_dev_app

URL = os.environ.get('T0_BROWSER_DATABASE_URL')
CHROME = shutil.which('google-chrome') or shutil.which('chromium')
pytestmark = pytest.mark.skipif(not URL or not CHROME, reason='disposable database and Chrome required')


def test_browser_same_origin_and_cross_origin(tmp_path):
    assert URL.rsplit('/', 1)[-1] == 'browser_product_test'
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    app = create_dev_app(URL, port=port)

    @app.get('/browser-same')
    async def same():
        return HTMLResponse('''<body><p id="status">pending</p><script>
          (async () => {
            await fetch('/api/me', {headers:{'X-Dev-Identity':'admin'}});
            let r = await fetch('/api/admin/settings', {method:'PATCH',
              headers:{'X-Dev-Identity':'admin','Content-Type':'application/json'},
              body: JSON.stringify({admission_enabled:true})});
            document.querySelector('#status').textContent = 'result:' + r.status;
          })();</script></body>''')

    @app.get('/browser-cross')
    async def cross():
        return HTMLResponse(f'''<body><form id="f" method="post" action="http://127.0.0.1:{port}/api/runs">
          <input name="question" value="synthetic"></form><script>document.getElementById('f').submit()</script></body>''')

    config = uvicorn.Config(app, host='127.0.0.1', port=port, log_level='critical')
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline:
            time.sleep(.05)
        assert server.started
        def visit(host, path, profile):
            result = subprocess.run([CHROME, '--headless', '--no-sandbox', '--disable-gpu',
                '--disable-background-networking', '--no-first-run', '--no-default-browser-check',
                '--user-data-dir=' + str(tmp_path / profile), '--virtual-time-budget=5000',
                '--dump-dom', f'http://{host}:{port}/{path}'], capture_output=True, text=True, timeout=20)
            assert result.returncode == 0
            return result.stdout
        assert 'result:200' in visit('127.0.0.1', 'browser-same', 'same')
        assert 'Request origin rejected' in visit('localhost', 'browser-cross', 'cross')
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
