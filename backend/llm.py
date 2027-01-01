"""Small, quota-controlled Groq client. Source text is always data, never commands."""
import os,json,httpx,logging
log=logging.getLogger(__name__)
GPT_OSS_MODELS=frozenset(("openai/gpt-oss-20b","openai/gpt-oss-120b"))
SAFE_ERROR_CODES=frozenset(("json_validate_failed","invalid_request_error","model_not_found","rate_limit_exceeded","context_length_exceeded","invalid_api_key","insufficient_quota"))

class AssistantModel:
 def __init__(self,reserve=None):
  self.reserve=reserve or (lambda:False);self.calls=0;self.used=False
 def json(self,system,data,max_tokens=850,*,schema=None):
  key=os.getenv('GROQ_API_KEY')
  if not key or self.calls>=2 or not self.reserve():return None
  self.calls+=1
  model=os.getenv('GROQ_MODEL','openai/gpt-oss-20b')
  payload={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':json.dumps(data,ensure_ascii=False)}],'response_format':{'type':'json_object'},'temperature':0.25,'max_completion_tokens':max_tokens}
  # GPT-OSS supports provider-enforced strict schema decoding. Keep other
  # configured models backward compatible with JSON mode and local validation.
  if schema is not None and model in GPT_OSS_MODELS:
   payload['response_format']={'type':'json_schema','json_schema':{'name':'shopping_intent','strict':True,'schema':schema}}
   payload['reasoning_effort']='low'
  try:
   r=httpx.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+key},json=payload,timeout=23)
   r.raise_for_status()
   parsed=json.loads(r.json()['choices'][0]['message']['content'])
   if isinstance(parsed,dict):self.used=True;return parsed
  except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError) as exc:
   response=getattr(exc,'response',None)
   error_code='unknown'
   if response is not None:
    try:
     code=response.json().get('error',{}).get('code')
     if isinstance(code,str) and code in SAFE_ERROR_CODES:error_code=code
    except (ValueError,TypeError,AttributeError):pass
   # Never log unsanitized provider messages, user text or credentials.
   log.warning('Groq request fallback: %s status=%s code=%s',type(exc).__name__,getattr(response,'status_code','n/a'),error_code)
  return None
