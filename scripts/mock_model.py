"""Deterministic OpenAI-compatible endpoint for Prompt Ledger CI evidence."""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/health':
            body = json.dumps({'status': 'ok', 'calls': self.server.calls}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        if self.path != '/v1/chat/completions':
            self.send_error(404)
            return
        length = int(self.headers.get('Content-Length', '0'))
        payload = json.loads(self.rfile.read(length) or b'{}')
        with LOCK:
            self.server.calls += 1
            entry = {'seq': self.server.calls,
                     'headers': {k.lower(): v for k, v in self.headers.items()},
                     'body': payload}
            with self.server.requests_path.open('a', encoding='utf-8') as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + '\n')
        messages = payload.get('messages', [])
        system = messages[0].get('content', '') if messages else ''
        user = messages[-1].get('content', '{}') if messages else '{}'
        try:
            context = json.loads(user)
        except ValueError:
            context = {}
        if 'Capability: plan.' in system:
            if context.get('observations'):
                content = json.dumps({'action': 'finish', 'args': {}, 'reason': '已读取版本与评测证据'})
            else:
                content = json.dumps({'action': 'inspect_version', 'args': {}, 'reason': '先读取所选版本、用例和变量'})
        elif 'Capability: judge.' in system or 'Capability: explain.' in system or 'Capability: generate.' in system:
            evidence = [x['id'] for x in context.get('evidence', []) if x.get('id')][:2]
            content = json.dumps({
                'summary': '版本与确定性检查已记录，可进入发布评审；语义质量仍需人工抽样。',
                'items': [{
                    'title': '先核对低分用例与变量覆盖',
                    'body': '按用例 id 回到实际渲染文本和模型输出，区分缺变量、Schema 失败和语义失败。',
                    'refs': evidence,
                    'status': 'needs_review',
                }],
                'unknowns': ['未验证真实用户语义质量', '未使用真实供应商 Key'],
            }, ensure_ascii=False)
        else:
            text = (system + ' ' + user).lower()
            category = 'billing' if 'charged' in text or 'billing' in text else 'delivery'
            content = json.dumps({'category': category, 'reply': 'We will investigate and reply with the next step.'})
        body = json.dumps({'choices': [{'message': {'content': content}}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        return


def main():
    port = int(os.environ.get('MOCK_MODEL_PORT', '8766'))
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.calls = 0
    server.requests_path = Path(os.environ.get('MOCK_REQUESTS', ROOT / 'artifacts' / 'mock-requests.jsonl'))
    server.requests_path.parent.mkdir(parents=True, exist_ok=True)
    server.requests_path.write_text('', encoding='utf-8')
    print(f'mock model listening on http://127.0.0.1:{port}/v1', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
