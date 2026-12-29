import unittest
from unittest.mock import patch
from backend import advisor, v3
import test_v4_advisor as fixture

class LocalLanguageTests(unittest.TestCase):
    def test_all_technical_definitions_translated(self):
        for lang in ("hi","hinglish","te"):
            self.assertEqual(set(advisor.LOCAL[lang]),set(advisor.KNOWLEDGE))
            for term,answer in advisor.LOCAL[lang].items():
                self.assertNotEqual(answer,advisor.KNOWLEDGE[term])
                self.assertTrue(len(answer)>20)
                if lang=="hi": self.assertRegex(answer,r"[\u0900-\u097f]")
                if lang=="te": self.assertRegex(answer,r"[\u0c00-\u0c7f]")
    def test_natural_definitions_and_safe_misspellings(self):
        for message,lang,term in [
            ("What is AMOLED display?","en","amoled"),
            ("What is procesor?","en","processor"),
            ("What is Color Accuracy?","en","colour accuracy"),
            ("What does solid state drive mean?","en","ssd"),
            ("RAM kya hota hai?","hinglish","ram"),
            ("CPU matlab kya hai?","hinglish","cpu"),
            ("OLED का मतलब क्या है?","hi","oled"),
            ("HDD అంటే ఏంటి?","te","hdd"),
            ("warranty ante enti?","te","warranty"),
            ("thermal performance ante emiti?","te","thermal performance"),
        ]:
            with self.subTest(message=message):
                self.assertEqual(v3.detect(message),lang)
                self.assertEqual(advisor.local_decision(message,lang),
                                 ("shopping_knowledge",advisor.LOCAL.get(lang,{}).get(term,advisor.KNOWLEDGE[term])))
        for message in ["What is RAM on Galaxy S24?","What is processor in Samsung A14?",
                        "AMOLED display phones under 20,000","GPU laptop ante enti under 50000",
                        "What is Snapdragon 8?","Show RAM phones","Explain ram and recommend a phone"]:
            self.assertIsNone(advisor.local_decision(message,v3.detect(message)),message)
    def test_multilingual_use_cases_and_negation(self):
        from backend.meaning import use_case,rejected_cases
        cases={
            "gaming vaddu, coding kavali":"coding",
            "gaming nahi chahiye, achhi battery":"battery",
            "గేమింగ్ వద్దు, కోడింగ్ కోసం":"coding",
            "not gaming, just programming":"coding",
            "manchi camera":"photography",
            "battery bagundali":"battery",
            "చదువు కోసం":"college",
            "takkuva baruvu":"travel",
            "office pani":"office",
            "not expensive gaming phone":"gaming",
        }
        for text,expected in cases.items():
            with self.subTest(text=text): self.assertEqual(use_case(text),expected)
        for text in ("gaming vaddu","not gaming","गेमिंग नहीं चाहिए","గేమింగ్ వద్దు","gaming nahi chahiye","without gaming"):
            self.assertIsNone(use_case(text),text)
            self.assertIn("gaming",rejected_cases(text))
    def test_romanized_knowledge_and_catalog_boundary(self):
        with patch("backend.llm.AssistantModel.json",return_value={"intent":"general_knowledge","answer":"Clean the device with a soft cloth."}) as model:
            for q,lang in [("Laptop ki care kaise karein?","hinglish"),
                           ("Laptop ela clean cheyali?","te"),
                           ("Why does ventilation matter?","en"),
                           ("उपकरण की देखभाल कैसे करें?","hi"),
                           ("ఎలక్ట్రానిక్ పరికరాలు వేడెక్కకుండా ఎలా చూసుకోవాలి?","te")]:
                with self.subTest(q=q):
                    self.assertEqual(v3.detect(q),lang)
                    self.assertEqual(advisor.general_decision(q,lang,with_source=True)[2],"groq")
            self.assertEqual(model.call_count,5)
            for q in ["Kaunsa laptop achha hai?", "Laptop dikhao", "Phone chahiye", "Iska battery kaisa hai?",
                      "Laptop kavali", "Laptop ela konali?", "Samsung phone 20000 tak", "कौन सा लैपटॉप अच्छा है?",
                      "ఫోన్ కావాలి", "ఈ ఫోన్ ధర ఎంత?"]:
                self.assertIsNone(advisor.general_decision(q,v3.detect(q),with_source=True),q)
            self.assertEqual(model.call_count,5)
    def test_actual_source_signal(self):
        with patch("backend.llm.AssistantModel.json",return_value={"intent":"general_knowledge","answer":"Consider durability and suitability."}):
            self.assertEqual(advisor.general_decision("How does durability work","en",with_source=True),("general_knowledge","Consider durability and suitability.","groq"))
            self.assertEqual(advisor.general_decision("What is RAM?","en",with_source=True)[2],"local_knowledge")
        with patch("backend.llm.AssistantModel.json",return_value={"intent":"general_knowledge","answer":"Visit https://untrusted.invalid"}):
            self.assertIsNone(advisor.general_decision("How does durability work","en",with_source=True))

class LanguageHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.V4Test.setUpClass();cls.client=fixture.V4Test.client
    @classmethod
    def tearDownClass(cls):fixture.V4Test.tearDownClass()
    def test_all_localized_knowledge_http(self):
        # 108 endpoint requests, spanning formal and regional speech.
        forms=[("hi","{} क्या है?"),("hinglish","{} kya hota hai?"),
               ("te","{} అంటే ఏమిటి?"),("te","{} ante enti?")]
        with patch("backend.master.recommend",side_effect=AssertionError("Knowledge cannot rank inventory")):
            for lang,fmt in forms:
                for term,answer in advisor.LOCAL[lang].items():
                    with self.subTest(lang=lang,term=term,form=fmt):
                        r=self.client.post("/api/chat",json={"message":fmt.format(term)})
                        self.assertEqual(r.status_code,200,r.text)
                        d=r.json()
                        self.assertEqual(d["intent"],"shopping_knowledge")
                        self.assertEqual(d["text"],answer)
                        self.assertEqual(d["language"],lang)
                        self.assertEqual(d["products"],[])
                        self.assertIsNone(d.get("provider"))
    def test_remove_rejected_usage_preserves_budget(self):
        r=self.client.post("/api/chat",json={"message":"Samsung smartphones under ₹20,000 for gaming"})
        self.assertEqual(r.status_code,200,r.text)
        d=r.json(); self.assertEqual(d["preferences"]["use_case"],"gaming")
        r=self.client.post("/api/chat",json={"message":"gaming vaddu","session_id":d["session_id"]})
        self.assertEqual(r.status_code,200,r.text)
        d=r.json();self.assertNotEqual(d["preferences"].get("use_case"),"gaming")
        self.assertEqual(d["preferences"]["budget"],20000)
        self.assertTrue(all(x["brand"]=="Samsung" and x["price"]<=20000 for x in d["products"]))
    def test_model_route_provider(self):
        with patch("backend.llm.AssistantModel.json",return_value={"intent":"general_knowledge","answer":"Consider durability and suitability."}):
            r=self.client.post("/api/chat",json={"message":"How does durability work?"})
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["provider"],"groq")
            self.assertFalse(r.json()["products"])
            for q,lang in [("Laptop ki care kaise karein?","hinglish"),("Laptop ela clean cheyali?","te")]:
                r=self.client.post("/api/chat",json={"message":q})
                self.assertEqual(r.status_code,200,r.text)
                self.assertEqual(r.json()["provider"],"groq")
                self.assertEqual(r.json()["language"],lang)
                self.assertFalse(r.json()["products"])
