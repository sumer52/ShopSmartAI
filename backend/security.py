"""Bound actual ASGI request bytes, not just untrusted Content-Length."""
class BodyLimit:
 def __init__(self,app):self.app=app
 async def __call__(self,scope,receive,send):
  if scope.get('type')!='http' or scope.get('method') not in ('POST','PUT','PATCH'):return await self.app(scope,receive,send)
  path=scope.get('path','')
  cap=2_850_000 if path in ('/api/v3/image-search','/api/v3/voice') else 8_000_000 if path in ('/api/workspace','/api/datasets/import') else 512_000
  messages=[];n=0
  while True:
   event=await receive()
   if event['type']=='http.disconnect':return
   n+=len(event.get('body',b''))
   if n>cap:
    await send({'type':'http.response.start','status':413,'headers':[(b'content-type',b'application/json')]})
    await send({'type':'http.response.body','body':b'{"detail":"Request too large"}'})
    return
   messages.append(event)
   if not event.get('more_body',False):break
  async def replay():
   if messages:return messages.pop(0)
   return await receive()
  await self.app(scope,replay,send)
