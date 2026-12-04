"""Local dashboard gateway. Keeps the connector key out of the browser."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

ORIGIN='https://groww-mcp-production.up.railway.app'
LOCAL='http://127.0.0.1:8769'
ALLOWED={'/','/dashboard','/assets/dashboard.js','/assets/dashboard.css','/api/holdings','/api/positions','/api/orders','/api/margin','/api/profile'}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.headers.get('Host')!='127.0.0.1:8769' or self.headers.get('Origin',LOCAL)!=LOCAL or self.headers.get('Sec-Fetch-Site','none') not in ('same-origin','none'):
            self.send_error(403);return
        if self.path not in ALLOWED:
            self.send_error(404);return
        try:
            headers={}
            if self.path.startswith('/api/'):
                token=(Path.home()/'.codex/groww/private.token').read_text().strip()
                headers['Authorization']='Bearer '+token
            response=build_opener(NoRedirect()).open(Request(ORIGIN+self.path,headers=headers),timeout=25)
            status=response.status
        except HTTPError as error:
            response=error;status=error.code
        except (URLError,OSError):
            self.send_response(502);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b'{"error":"Cannot reach the hosted connector or read the private key"}');return
        with response:
            content=response.read(2_000_001)
            if len(content)>2_000_000:self.send_error(502);return
            self.send_response(status)
            for key in ('Content-Type','Content-Security-Policy','X-Content-Type-Options','X-Frame-Options','Referrer-Policy'):
                if response.headers.get(key):self.send_header(key,response.headers[key])
            self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
    def do_POST(self): self.send_error(405)
if __name__=='__main__':
    print('Private Groww dashboard: '+LOCAL,flush=True)
    ThreadingHTTPServer(('127.0.0.1',8769),Handler).serve_forever()
