"""Synthetic loopback server for approval UI browser checks."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

WEB = Path(__file__).resolve().parents[3] / 'app/web'
state = {'role': 'USER', 'status': 'PENDING', 'posts': 0, 'concurrent': 5, 'initial': 3}


class Handler(BaseHTTPRequestHandler):
    def reply(self, payload, code=200, content_type='application/json'):
        data = json.dumps(payload).encode() if content_type == 'application/json' else payload
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path
        if path == '/test/state':
            state.update({k: v[0] for k, v in parse_qs(url.query).items()})
            return self.reply(state)
        if path in ('/product/user', '/product/admin'):
            return self.reply((WEB / 'templates/product' / (path.rsplit('/', 1)[-1] + '.html')).read_bytes(), content_type='text/html')
        if path in ('/product-assets/wireframe-common.js', '/product-assets/user-wireframe.js', '/product-assets/admin-wireframe.js', '/product-assets/evidence-template.html'):
            return self.reply((WEB / 'static/product' / path.rsplit('/', 1)[-1]).read_bytes(), content_type='text/html' if path.endswith('.html') else 'text/javascript')
        if path == '/api/me':
            return self.reply({'role': state['role'], 'status': state['status'] if state['role'] == 'USER' else 'ACTIVE', 'credits': 3, 'display_name': 'Test user'})
        if path == '/api/runs/engines':
            return self.reply({'engines': ['Baseline', 'Proposed'], 'profiles': ['interactive']})
        if path == '/api/runs':
            return self.reply({'items': [{'run_id': 'old', 'question': 'Previous question', 'engine': 'Baseline', 'status': 'COMPLETED'}], 'next_offset': None})
        if path == '/api/runs/old':
            return self.reply({'status': 'COMPLETED', 'terminal_action': 'ANSWER', 'response': None if state['status'] == 'PENDING' else {'message': 'An earlier answer.'}})
        if path.startswith('/api/admin/runs/'):
            if state['role'] != 'ADMIN':
                return self.reply({'detail': 'Forbidden'}, 403)
            run_id = path.rsplit('/', 1)[-1]
            detail = {'usage': {'input_tokens': 5, 'output_tokens': 2, 'cached_tokens': None,
                                'chat_invocations': 1, 'chat_attempts': 1},
                      'durations': {'complete': True, 'queue_wait_seconds': 0.1,
                                    'processing_seconds': 0.33, 'clarification_wait_seconds': 4.68},
                      'cost': {'known_subtotal_usd': '0.00000003', 'currency': 'USD',
                               'completeness': 'complete'}, 'attempts': []}
            if run_id.startswith('new'):
                detail['execution_evidence'] = {'elapsed_seconds': 5.03, 'timeline': [{'id': 's1', 'sequence': 1,
                    'component': 'Knowledge retrieval', 'responsibility': 'Retrieve knowledge',
                    'status': 'success', 'duration_ms': 12, 'events': [{'kind': 'retrieval',
                    'data': {'retrieved_ids': ['K001'], 'items': [{'id': 'K001',
                    'statement': 'Recorded public statement'}]}}]}], 'usage': [], 'candidates': []}
                if run_id.endswith('failed'):
                    detail['execution_evidence']['outcome_summary'] = {'category': 'FAILED',
                        'component': 'Knowledge retrieval', 'reason': 'Recorded failure',
                        'span_id': 's1', 'supporting_evidence': [{'span_id': 's1', 'kind': 'retrieval',
                        'data': {}, 'disposition': 'terminal'}]}
            return self.reply(detail)
        if path == '/api/admin/users':
            return self.reply({'items': [{'id': 'user-1', 'role': 'USER', 'status': state['status'], 'credits': 3, 'display_name': 'Ordinary user', 'email': 'user@example.test'}], 'total': 1})
        if path == '/api/admin/users/user-1/credit-activity':
            return self.reply({'items': []})
        if path == '/api/admin/settings':
            return self.reply({'initial_credits': state['initial'], 'concurrent_run_limit': state['concurrent'],
                               'admission_enabled': True, 'admission_consumed': 1, 'admission_limit': 300,
                               'enabled_engines': ['Baseline', 'Proposed'], 'supported_engines': ['Baseline', 'Proposed'],
                               'configuration_source': 'test', 'effective_runtime_verified': True})
        if path == '/api/admin/overview':
            return self.reply({'questions': 0, 'outcomes': {}, 'processing_seconds': {}, 'cost': {'known_subtotal_usd': None, 'completeness': 'unknown'}, 'dependency_health': {}})
        return self.reply({'detail': 'Not found'}, 404)

    def do_PATCH(self):
        if self.path == '/api/admin/settings' and state['role'] == 'ADMIN':
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if not 1 <= payload['concurrent_run_limit'] <= 5:
                return self.reply({'detail': 'Invalid concurrent run limit'}, 422)
            state['concurrent'] = payload['concurrent_run_limit']
            state['initial'] = payload['initial_credits']
            return self.reply(payload)
        if self.path != '/api/admin/users/user-1' or state['role'] != 'ADMIN':
            return self.reply({'detail': 'Forbidden'}, 403)
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        state['status'] = payload['status']
        return self.reply({'id': 'user-1', 'role': 'USER', 'status': state['status'], 'credits': 3})

    def do_POST(self):
        state['posts'] += 1
        return self.reply({'detail': 'Test submission'}, 403)

    def log_message(self, *_args):
        pass


if __name__ == '__main__':
    HTTPServer(('127.0.0.1', 19322), Handler).serve_forever()
