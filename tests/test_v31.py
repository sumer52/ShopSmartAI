"""Regression cases on isolated fixtures; genuine catalog checks run separately."""
import io,base64,wave,json,os
from unittest.mock import patch
import unittest,test_v3
class ReleaseTests(unittest.TestCase):
 setUpClass=classmethod(test_v3.AdvancedTests.setUpClass.__func__)
 tearDownClass=classmethod(test_v3.AdvancedTests.tearDownClass.__func__)
 post=test_v3.AdvancedTests.post
 chat=test_v3.AdvancedTests.chat
 def test_correct_budget_and_references(self):
  d=self.chat('shoes under 2000');sid=d['session_id'];self.assertEqual(d['preferences']['criteria']['max_price'],2000)
  d=self.chat('Increase my budget to 2400',session_id=sid);self.assertEqual(d['preferences']['criteria']['max_price'],2400)
  d=self.chat('Please reduce budget by 200',session_id=sid);self.assertEqual(d['preferences']['criteria']['max_price'],2200)
  ids=[p['id'] for p in d['products']]
  d=self.chat('Compare first and second products',session_id=sid);self.assertEqual([p['id'] for p in d['comparison']['products']],ids[:2])
  d=self.chat('Compare first and ninth products',session_id=sid);self.assertFalse(d['products'])
  d=self.chat('Compare products 1 and 9',session_id=sid);self.assertIsNone(d['comparison'])
 def test_negative_preferences_and_roman_telugu(self):
  d=self.chat('shoes under 2000');sid=d['session_id']
  d=self.chat('Black nahi chahiye',session_id=sid)
  self.assertEqual([p['id'] for p in d['products']],[f'{3:024x}'])
  d=self.chat('Nike nahi chahiye',session_id=sid)
  self.assertTrue(all(p['brand']!='Nike' for p in d['products']))
  d=self.chat('naku shoes 2000 lopu kavali')
  self.assertEqual(d['language'],'te');self.assertTrue(d['products'])
 def test_stream_delete_voice(self):
  d=self.post('/api/chat',{'message':'shoes under 2000'})
  sid=d['session_id']
  r=self.client.post('/api/chat/stream',json={'message':'Show only blue colour','session_id':sid})
  events=[json.loads(x) for x in r.text.splitlines()]
  self.assertEqual(events[0]['type'],'status');self.assertEqual(events[-1]['type'],'final');self.assertEqual(events[-1]['data']['products'][0]['id'],f'{3:024x}')
  self.assertEqual(self.client.delete('/api/chat/sessions/'+sid).status_code,200)
  self.assertEqual(self.client.delete('/api/chat/sessions/'+sid).status_code,404)
  b=io.BytesIO()
  with wave.open(b,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b'\x00\x00'*80)
  with patch.dict(os.environ,{'VOICE_TRANSCRIPTION_ENABLED':'false'}):
   self.post('/api/v3/voice',{'mime':'audio/wav','audio_base64':base64.b64encode(b.getvalue()).decode()},503)
  self.post('/api/v3/voice',{'mime':'audio/wav','audio_base64':'eHh4'},422)

 def test_metrics_and_actual_body_size(self):
  self.assertEqual(self.client.get('/api/metrics').status_code,403)
  with patch.dict(os.environ,{'METRICS_TOKEN':'fixture-only'}):
   self.assertEqual(self.client.get('/api/metrics',headers={'Authorization':'Bearer fixture-only'}).status_code,200)
  self.assertEqual(self.client.post('/api/chat',content=b'x'*520000,headers={'Content-Type':'application/json'}).status_code,413)
