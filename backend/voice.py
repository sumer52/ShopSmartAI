"""Opt-in speech transcription. Audio is transient and never stored by ShopSmart.
The caller confirms the transcript before sending it as a shopping query."""
import base64,binascii,io,os,wave
from typing import Literal
import httpx
from pydantic import BaseModel,Field
from fastapi import HTTPException
class VoiceRequest(BaseModel):
 mime:Literal['audio/wav','audio/mpeg','audio/webm','audio/mp4']
 audio_base64:str=Field(min_length=1,max_length=2800000)
 language:Literal['en','hi','te']='en'

def transcribe(req):
 try:raw=base64.b64decode(req.audio_base64,validate=True)
 except (ValueError,binascii.Error):raise HTTPException(422,'Invalid audio encoding')
 if not 0<len(raw)<=2_000_000:raise HTTPException(422,'Audio must be at most 2 MB')
 magic={'audio/wav':raw.startswith(b'RIFF') and raw[8:12]==b'WAVE','audio/mpeg':raw.startswith(b'ID3') or (len(raw)>2 and raw[0]==255 and raw[1]&224==224),'audio/webm':raw.startswith(bytes.fromhex('1a45dfa3')),'audio/mp4':raw[4:8]==b'ftyp'}
 if not magic[req.mime]:raise HTTPException(422,'Invalid or unsupported audio contents')
 if req.mime=='audio/wav':
  try:
   with wave.open(io.BytesIO(raw)) as w:
    if w.getnframes()/w.getframerate()>30:raise ValueError()
  except Exception:raise HTTPException(422,'Invalid WAV or audio longer than 30 seconds')
 if os.getenv('VOICE_TRANSCRIPTION_ENABLED','').lower()!='true' or not os.getenv('GROQ_API_KEY'):raise HTTPException(503,'Server transcription is unavailable. Use supported browser voice or type your query.')
 try:
  extensions={'audio/wav':'wav','audio/mpeg':'mp3','audio/webm':'webm','audio/mp4':'mp4'}
  with httpx.Client(timeout=25) as c:
   r=c.post('https://api.groq.com/openai/v1/audio/transcriptions',headers={'Authorization':'Bearer '+os.environ['GROQ_API_KEY']},files={'file':('query.'+extensions[req.mime],raw,req.mime)},data={'model':'whisper-large-v3-turbo','language':req.language,'response_format':'json'})
   r.raise_for_status();text=str(r.json().get('text','')).strip()[:2000]
  if not text:raise ValueError()
  return {'transcript':text,'confirmation_required':True}
 except (httpx.HTTPError,ValueError,KeyError):raise HTTPException(503,'Speech service failed. Please type or retry.')
