"""Static built frontend with synthetic API fixture for reproducible Lighthouse labs."""
import argparse,json
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
class Handler(SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  path=self.path.split('?')[0]
  if path=='/health' or path.startswith('/api/'):
   body={'catalog_count':45650,'database':'Fixture','groq_configured':False} if path=='/health' else [{'name':'Smartphones','count':1408},{'name':'Laptops','count':17031}] if path=='/api/categories' else {'items':[]}
   data=json.dumps(body).encode()
   self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
  else:super().do_GET()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--dist',default='frontend/dist');p.add_argument('--port',type=int,required=True);a=p.parse_args()
 ThreadingHTTPServer(('127.0.0.1',a.port),partial(Handler,directory=a.dist)).serve_forever()
