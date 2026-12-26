"""Explicit, capped web research via Tavily. Never blend web sources into the catalog."""
import os,re,httpx
from urllib.parse import urlparse
from datetime import datetime,timezone
def scrub_query(text):
 text=re.sub(r'(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b','',str(text))
 text=re.sub(r'https?://\S+','',text)
 text=re.sub(r'\b(?:\+?91[- ]?)?[6-9][0-9]{9}\b','',text)
 text=re.sub(r'(?i)\b(?:gsk_|tvly-)[A-Za-z0-9_-]{15,}\b','',text)
 return ' '.join(text.split())[:300]
def clean_excerpt(text,limit=300):
 text=re.sub(r'#{1,6}\s*',' ',str(text))
 text=re.sub(r'\s*\|\s*',' · ',text)
 text=re.sub(r'[-:]{3,}',' ',text)
 text=' '.join(text.split())
 if len(text)>limit:text=text[:limit].rsplit(' ',1)[0]+'…'
 return text
def research(query,reserve):
 key=os.getenv('TAVILY_API_KEY')
 if not key:return [],'not_configured',''
 if not reserve():return [],'quota',''
 q=scrub_query(query)
 if not q:return [],'empty',''
 try:
  r=httpx.post('https://api.tavily.com/search',headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},json={'query':q,'search_depth':'basic','max_results':5,'include_answer':'basic','include_raw_content':False,'include_images':False,'auto_parameters':False,'safe_search':True},timeout=18)
  r.raise_for_status();data=r.json();results=[]
  for item in data.get('results',[])[:5]:
   if not isinstance(item,dict):continue
   url=str(item.get('url',''));p=urlparse(url)
   if p.scheme!='https' or not p.hostname or p.username or p.password:continue
   title=' '.join(str(item.get('title','')).split())[:180]
   snippet=clean_excerpt(item.get('content',''),420)
   if not title or not snippet:continue
   if any(s['url']==url for s in results):continue
   results.append({'title':title,'url':url,'snippet':snippet,'domain':p.hostname,'retrieved_at':datetime.now(timezone.utc).isoformat()})
  return results,'ok' if results else 'no_results',clean_excerpt(data.get('answer') or '',1200) if results else ''
 except (httpx.HTTPError,ValueError,TypeError,AttributeError):return [],'unavailable',''
