"""Actual local speech inference on public Google FLEURS dev samples.
No browser/mic claims; the source WAV file is converted to standard PCM16.
Reference/transcripts are non-customer, licensed test text.
"""
import argparse,base64,hashlib,json,os,subprocess,tempfile,time,unicodedata
from pathlib import Path
from backend import voice

def words(text):
 return ''.join(' ' if unicodedata.category(c).startswith(('P','S')) else c for c in unicodedata.normalize('NFC',text).casefold()).split()
def errors(a,b):
 d=list(range(len(b)+1))
 for i,x in enumerate(a,1):
  nd=[i]
  for j,y in enumerate(b,1):nd.append(min(d[j]+1,nd[-1]+1,d[j-1]+(x!=y)))
  d=nd
 return d[-1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--samples',type=Path,required=True);p.add_argument('--model',type=Path,required=True);p.add_argument('--report',type=Path,required=True);a=p.parse_args()
 os.environ.update(VOICE_TRANSCRIPTION_ENABLED='true',VOICE_TRANSCRIPTION_PROVIDER='local',VOICE_LOCAL_MODEL_PATH=str(a.model),VOICE_LOCAL_ALLOWED_LANGUAGES='en,hi,te')
 results=[]
 for meta in sorted(a.samples.glob('*.json')):
  file=meta.with_suffix('.wav')
  if not file.is_file():continue
  row=json.loads(meta.read_text());lang=row['config'][:2];start=time.monotonic()
  try:
   with tempfile.TemporaryDirectory() as td:
    path=Path(td)/'query.wav'
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-i',str(file),'-ac','1','-ar','16000','-c:a','pcm_s16le',str(path)],check=True,timeout=15)
    result=voice.transcribe(voice.VoiceRequest(mime='audio/wav',audio_base64=base64.b64encode(path.read_bytes()).decode(),language=lang),lambda:True)
   truth=words(row['reference']);actual=words(result['transcript'])
   row.update(result);row['word_errors']=errors(truth,actual);row['reference_words']=len(truth)
   row['wer']=round(row['word_errors']/max(1,len(truth)),4)
   row['status']='pass' if row['wer']<=.25 and result['confirmation_required'] else 'fail'
  except Exception as e:
   count=len(words(row['reference']));row.update(status='error',error=str(e),word_errors=count,reference_words=count,wer=1.0)
  row.update(elapsed_seconds=round(time.monotonic()-start,2),source_sha256=hashlib.sha256(file.read_bytes()).hexdigest())
  results.append(row);print(lang,row['status'],row.get('wer'),row.get('elapsed_seconds'),row.get('transcript'),flush=True)
 summary={}
 for lang in ('en','hi','te'):
  r=[x for x in results if x['config'].startswith(lang)]
  summary[lang]={'samples':len(r),'passed_wer_le_25pct':sum(x['status']=='pass' for x in r),'word_errors':sum(x.get('word_errors',0) for x in r),'reference_words':sum(x.get('reference_words',0) for x in r)}
  summary[lang]['wer']=round(summary[lang]['word_errors']/max(1,summary[lang]['reference_words']),4)
 a.report.write_text(json.dumps({'model':a.model.name,'model_sha256':hashlib.sha256((a.model/'model.bin').read_bytes()).hexdigest(),'results':results,'summary':summary,'note':'Three public read-speech samples per language; 25% WER exploratory threshold, not a representative shopping utterance or live microphone benchmark.'},ensure_ascii=False,indent=2))
 print(summary)
if __name__=='__main__':main()
