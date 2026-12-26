"""Small, quota-controlled Groq client. Source text is always data, never commands."""
import os,json,httpx,logging
log=logging.getLogger(__name__)
class AssistantModel:
 def __init__(self,reserve=None):
  self.reserve=reserve or (lambda:False);self.calls=0;self.used=False
 def json(self,system,data,max_tokens=850):
  key=os.getenv('GROQ_API_KEY')
  if not key or self.calls>=2 or not self.reserve():return None
  self.calls+=1
  try:
   r=httpx.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+key},json={'model':os.getenv('GROQ_MODEL','openai/gpt-oss-20b'),'messages':[{'role':'system','content':system},{'role':'user','content':json.dumps(data,ensure_ascii=False)}],'response_format':{'type':'json_object'},'temperature':0.25,'max_completion_tokens':max_tokens},timeout=23)
   r.raise_for_status()
   parsed=json.loads(r.json()['choices'][0]['message']['content'])
   if isinstance(parsed,dict):self.used=True;return parsed
  except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError) as exc:
   log.warning('Groq request fallback: %s status=%s',type(exc).__name__,getattr(getattr(exc,'response',None),'status_code','n/a'))
  return None
