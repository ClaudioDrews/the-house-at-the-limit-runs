"""Local fixture HTTP server; only native tool responses. No secrets, no network egress."""
import json
from http.server import HTTPServer,BaseHTTPRequestHandler
import sys
class H(BaseHTTPRequestHandler):
 def do_POST(self):
    if self.path!='/chat/completions':self.send_error(404);return
    request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
    assert request['tools'][0]['type']=='function'
    value={'id':'fake-native','choices':[{'finish_reason':'tool_calls','message':{'role':'assistant','content':None,'tool_calls':[{'id':'call-fixture','type':'function','function':{'name':'git_status','arguments':'{}'}}]}}]}
    self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(value).encode())
 def do_GET(self):
    if self.path.startswith('/generation?id='):
      value={'data':{'total_cost':0,'provider_name':'fake','id':'fake-native'}}
      self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(value).encode())
    else:self.send_error(404)
if __name__=='__main__':HTTPServer(('127.0.0.1',int(sys.argv[1])),H).serve_forever()
