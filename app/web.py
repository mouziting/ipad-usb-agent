import json,secrets,service,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from bridge import HERE,HOST,URL,run,step
token=secrets.token_urlsafe(32)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def reply(self,data,status=200,mime='application/json'):
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'nonce-"+token+"'; connect-src 'self'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.headers.get('Host')!=HOST:return self.reply(b'',403)
        if self.path=='/health':return self.reply(b'ipad-console-v1',200,'text/plain')
        if self.path not in ('/','/agent','/screen','/batch'):return self.reply(b'',404)
        self.reply((HERE/'agent.html').read_bytes().replace(b'__TOKEN__',token.encode()),200,'text/html')
    def do_POST(self):
        if self.path!='/api' or self.headers.get('Host')!=HOST or self.headers.get('Origin')!=URL or self.headers.get('X-Console')!=token:
            return self.reply(b'',403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=98304:raise ValueError('请求大小无效')
            req=json.loads(self.rfile.read(size))
            began=time.monotonic()
            data=service.dispatch(req)
            data['server_ms']=round((time.monotonic()-began)*1000)
        except Exception as e:
            data={'error':str(e)[:240] if isinstance(e,ValueError) else '请求失败，请先刷新核对屏幕'}
        self.reply(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode())
if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',18736),Handler).serve_forever()


