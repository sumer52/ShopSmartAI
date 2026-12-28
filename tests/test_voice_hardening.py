"""Voice validation and provider contract tests; no external speech service calls."""
import base64,io,os,unittest,wave
from unittest.mock import patch,Mock
from fastapi import HTTPException
from backend import voice

def wav(frames=80,channels=1):
    b=io.BytesIO()
    with wave.open(b,'wb') as w:
        w.setnchannels(channels);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b'\0'*2*frames*channels)
    return b.getvalue()

def req(raw,lang='en'):
    return voice.VoiceRequest(mime='audio/wav',audio_base64=base64.b64encode(raw).decode(),language=lang)

class VoiceHardeningTests(unittest.TestCase):
    def test_invalid_and_truncated_audio_never_reserve_quota(self):
        for raw in (b'bad',wav(0),wav()[:-10],wav(channels=3),wav(240001)):
            reserve=Mock(return_value=True)
            with patch.dict(os.environ,{'VOICE_TRANSCRIPTION_ENABLED':'true','GROQ_API_KEY':'test-fixture-only'}),patch('backend.voice.httpx.Client') as client:
                with self.assertRaises(HTTPException) as err:voice.transcribe(req(raw),reserve)
                self.assertEqual(err.exception.status_code,422);reserve.assert_not_called();client.assert_not_called()

    def test_disabled_provider_does_not_reserve(self):
        reserve=Mock(return_value=True)
        with patch.dict(os.environ,{'VOICE_TRANSCRIPTION_ENABLED':'false'}):
            with self.assertRaises(HTTPException) as err:voice.transcribe(req(wav()),reserve)
        self.assertEqual(err.exception.status_code,503);reserve.assert_not_called()

    def test_quota_denial_never_calls_provider(self):
        reserve=Mock(return_value=False)
        with patch.dict(os.environ,{'VOICE_TRANSCRIPTION_ENABLED':'true','GROQ_API_KEY':'test-fixture-only'}),patch('backend.voice.httpx.Client') as client:
            with self.assertRaises(HTTPException) as err:voice.transcribe(req(wav()),reserve)
            self.assertEqual(err.exception.status_code,429);client.assert_not_called()

    def test_three_language_provider_contract_requires_confirmation(self):
        for lang,transcript in [('en','shoes under 2000'),('hi','जूते'),('te','షూస్')]:
            reserve=Mock(return_value=True)
            with patch.dict(os.environ,{'VOICE_TRANSCRIPTION_ENABLED':'true','GROQ_API_KEY':'test-fixture-only'}),patch('backend.voice.httpx.Client') as client:
                post=client.return_value.__enter__.return_value.post
                post.return_value.json.return_value={'text':transcript}
                self.assertEqual(voice.transcribe(req(wav(),lang),reserve),{'transcript':transcript,'confirmation_required':True})
                reserve.assert_called_once();self.assertEqual(post.call_args.kwargs['data']['language'],lang)

    def test_malformed_provider_response_is_service_error(self):
        with patch.dict(os.environ,{'VOICE_TRANSCRIPTION_ENABLED':'true','GROQ_API_KEY':'test-fixture-only'}),patch('backend.voice.httpx.Client') as client:
            post=client.return_value.__enter__.return_value.post
            for payload in ([],{'text':None},{'text':' '},{'text':123}):
                post.return_value.json.return_value=payload
                with self.assertRaises(HTTPException) as err:voice.transcribe(req(wav()),lambda:True)
                self.assertEqual(err.exception.status_code,503)
