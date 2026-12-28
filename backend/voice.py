"""Opt-in speech transcription. Audio is transient and never stored by ShopSmart.
The caller confirms the transcript before sending it as a shopping query."""
import base64,binascii,io,os,wave,subprocess,shutil,threading
from pathlib import Path
from functools import lru_cache
from typing import Literal
import httpx
from pydantic import BaseModel,Field
from fastapi import HTTPException
class VoiceRequest(BaseModel):
 mime:Literal['audio/wav','audio/mpeg','audio/webm','audio/mp4']
 audio_base64:str=Field(min_length=1,max_length=2800000)
 language:Literal['en','hi','te']='en'

# FFmpeg uses only the selected demuxer and pipe protocol; output is capped by
# decoded audio time (not by untrusted container headers). No files are stored.
def validated_pcm(raw,mime,normalize=False):
 if mime=='audio/wav' and not normalize:
  return raw
 if not shutil.which('ffmpeg'):
  raise HTTPException(503,'Compressed recording validation is unavailable. Use WAV or browser voice.')
 formats={'audio/wav':'wav','audio/mpeg':'mp3','audio/webm':'matroska','audio/mp4':'mov'}
 try:
  result=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-xerror','-protocol_whitelist','pipe','-f',formats[mime],'-i','pipe:0','-map','0:a:0','-vn','-sn','-dn','-t','30.125','-ac','1','-ar','16000','-f','s16le','pipe:1'],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=8,check=True)
  pcm=result.stdout
  if not pcm or len(pcm)%2 or len(pcm)>30*16000*2:raise ValueError()
  b=io.BytesIO()
  with wave.open(b,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(pcm)
  return b.getvalue()
 except (subprocess.SubprocessError,OSError,ValueError):
  raise HTTPException(422,'Invalid recording or decoded audio longer than 30 seconds')

_local_slot=threading.BoundedSemaphore(1)
@lru_cache(maxsize=1)
def local_model(path):
 from faster_whisper import WhisperModel
 return WhisperModel(path,device='cpu',compute_type='int8',cpu_threads=2,num_workers=1,local_files_only=True)

def local_transcribe(raw,language,path):
 if not _local_slot.acquire(blocking=False):raise HTTPException(429,'Local speech recognizer is busy; try again.')
 try:
  if not Path(path).is_dir():raise ValueError('Local model missing')
  model=local_model(path)
  import numpy as np
  with wave.open(io.BytesIO(raw)) as w:
   if (w.getframerate(),w.getnchannels(),w.getsampwidth())!=(16000,1,2):raise ValueError('Expected normalized PCM')
   samples=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(np.float32)/32768
  segments,_=model.transcribe(samples,language=language,beam_size=3,condition_on_previous_text=False,vad_filter=False)
  text=' '.join(s.text.strip() for s in segments).strip()[:2000]
  if not text:raise ValueError('No speech detected')
  return text
 except Exception:raise HTTPException(503,'Local speech recognition failed. Please retry or type.')
 finally:_local_slot.release()

def transcribe(req,reserve=None):
 try:raw=base64.b64decode(req.audio_base64,validate=True)
 except (ValueError,binascii.Error):raise HTTPException(422,'Invalid audio encoding')
 if not 0<len(raw)<=2_000_000:raise HTTPException(422,'Audio must be at most 2 MB')
 magic={'audio/wav':raw.startswith(b'RIFF') and raw[8:12]==b'WAVE','audio/mpeg':raw.startswith(b'ID3') or (len(raw)>2 and raw[0]==255 and raw[1]&224==224),'audio/webm':raw.startswith(bytes.fromhex('1a45dfa3')),'audio/mp4':raw[4:8]==b'ftyp'}
 if not magic[req.mime]:raise HTTPException(422,'Invalid or unsupported audio contents')
 if req.mime=='audio/wav':
  try:
   with wave.open(io.BytesIO(raw)) as w:
    frames=w.getnframes();rate=w.getframerate();channels=w.getnchannels();width=w.getsampwidth()
    if not frames or not 8000<=rate<=96000 or channels not in (1,2) or width not in (1,2,3,4) or frames/rate>30:raise ValueError()
    if len(w.readframes(frames))!=frames*channels*width:raise ValueError()
  except Exception:raise HTTPException(422,'Invalid WAV or audio longer than 30 seconds')
 provider=os.getenv('VOICE_TRANSCRIPTION_PROVIDER','groq').lower()
 local_path=os.getenv('VOICE_LOCAL_MODEL_PATH','')
 if os.getenv('VOICE_TRANSCRIPTION_ENABLED','').lower()!='true' or (provider=='groq' and not os.getenv('GROQ_API_KEY')) or (provider=='local' and not local_path) or provider not in ('groq','local'):
  raise HTTPException(503,'Server transcription is unavailable. Use supported browser voice or type your query.')
 raw=validated_pcm(raw,req.mime)
 if provider=='local' and req.language not in {x.strip() for x in os.getenv('VOICE_LOCAL_ALLOWED_LANGUAGES','en').split(',')}:
  raise HTTPException(503,'This language is not validated for the configured local speech model. Use browser voice, another configured provider, or type.')
 if provider=='local' and req.mime=='audio/wav':
  with wave.open(io.BytesIO(raw)) as w:needs_normalize=(w.getframerate(),w.getnchannels(),w.getsampwidth())!=(16000,1,2)
  if needs_normalize:raw=validated_pcm(raw,'audio/wav',normalize=True)
 if reserve is not None and not reserve():raise HTTPException(429,'Speech quota reached')
 if provider=='local':return {'transcript':local_transcribe(raw,req.language,local_path),'confirmation_required':True}
 try:
  with httpx.Client(timeout=25) as c:
   r=c.post('https://api.groq.com/openai/v1/audio/transcriptions',headers={'Authorization':'Bearer '+os.environ['GROQ_API_KEY']},files={'file':('query.wav',raw,'audio/wav')},data={'model':'whisper-large-v3-turbo','language':req.language,'response_format':'json'})
   r.raise_for_status();payload=r.json()
   if not isinstance(payload,dict) or not isinstance(payload.get('text'),str):raise ValueError()
   text=payload['text'].strip()[:2000]
  if not text:raise ValueError()
  return {'transcript':text,'confirmation_required':True}
 except (httpx.HTTPError,ValueError,KeyError):raise HTTPException(503,'Speech service failed. Please type or retry.')
