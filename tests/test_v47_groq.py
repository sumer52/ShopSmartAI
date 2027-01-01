import json,unittest
from unittest.mock import patch,Mock
from backend.advisor import INTENT_SCHEMA,general_decision
from backend.llm import AssistantModel
import httpx

class GroqStructuredTests(unittest.TestCase):
 def response(self,intent='general_knowledge'):
  r=Mock()
  r.json.return_value={'choices':[{'message':{'content':json.dumps({'intent':intent,'answer':'Use a soft cloth.'})}}]}
  return r
 def test_known_model_strict_schema_and_budget(self):
  with patch.dict('os.environ',{'GROQ_API_KEY':'test-only','GROQ_MODEL':'openai/gpt-oss-20b'}),patch('backend.llm.httpx.post',return_value=self.response()) as post:
   result=general_decision("Laptop ela clean cheyali?","te",lambda:True,with_source=True)
   self.assertEqual(result,('general_knowledge','Use a soft cloth.','groq'))
   payload=post.call_args.kwargs['json']
   self.assertEqual(payload['response_format']['type'],'json_schema')
   self.assertTrue(payload['response_format']['json_schema']['strict'])
   self.assertEqual(payload['response_format']['json_schema']['schema'],INTENT_SCHEMA)
   self.assertEqual(payload['reasoning_effort'],'low')
   self.assertEqual(payload['max_completion_tokens'],1000)
 def test_unknown_model_uses_compatible_json_object(self):
  with patch.dict('os.environ',{'GROQ_API_KEY':'test-only','GROQ_MODEL':'configured-other-model'}),patch('backend.llm.httpx.post',return_value=self.response()) as post:
   self.assertIsNotNone(AssistantModel(lambda:True).json('JSON only',{},schema=INTENT_SCHEMA))
   payload=post.call_args.kwargs['json'];self.assertEqual(payload['response_format'],{'type':'json_object'})
   self.assertNotIn('reasoning_effort',payload)
 def test_failure_never_logged_with_provider_text(self):
  r=httpx.Response(400,json={'error':{'code':'json_validate_failed','message':'SENSITIVE SENTINEL'}},request=httpx.Request('POST','https://api.groq.com/openai/v1/chat/completions'))
  with patch.dict('os.environ',{'GROQ_API_KEY':'test-only'}),patch('backend.llm.httpx.post',return_value=r),self.assertLogs('backend.llm',level='WARNING') as logs:
   self.assertIsNone(AssistantModel(lambda:True).json('JSON only',{},schema=INTENT_SCHEMA))
  self.assertIn('json_validate_failed',' '.join(logs.output));self.assertNotIn('SENSITIVE SENTINEL',' '.join(logs.output))
 def test_missing_budget_no_request(self):
  with patch.dict('os.environ',{'GROQ_API_KEY':'test-only'}),patch('backend.llm.httpx.post') as post:
   self.assertIsNone(AssistantModel(lambda:False).json('JSON only',{},schema=INTENT_SCHEMA));post.assert_not_called()
