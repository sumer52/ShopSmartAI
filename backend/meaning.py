"""Small, auditable multilingual concept mapping for specification-based search.

No embeddings are implied; these are conservative, user-stated use-case synonyms.
Exact models, budget numbers, brand restrictions and database filters remain
owned by the catalog engine, not this module.
"""
import re

CONCEPTS={
 'gaming':r'gaming|game play|games?|play games|गेमिंग|गेम खेल|గేమింగ్|గేమ్స్|game khel',
 'photography':r'photography|taking photos|camera quality|photo quality|camera phone|फोटोग्राफी|कैमरा अच्छा|ఫోటోగ్రఫీ|ఫోటోలు|camera achha',
 'coding':r'coding|programming|software development|developer|कोडिंग|प्रोग्रामिंग|కోడింగ్|ప్రోగ్రామింగ్',
 'college':r'college|student|studying|classwork|students|कॉलेज|स्टूडेंट|पढ़ाई|కాలేజ్|విద్యార్థి|study ke liye',
 'office':r'office|business|meetings|work from home|productivity|ऑफिस|ऑफिस का काम|ఆఫీస్|office ka kaam',
 'travel':r'travel|portable|portability|lightweight|light weight|thin and light|carry around|commute|हल्का|यात्रा|తేలిక|ప్రయాణం|halka',
 'battery':r'long battery|good battery|battery life|all day|all-day|battery backup|बैटरी बैकअप|लंबी बैटरी|బ్యాటరీ బ్యాకప్|ఎక్కువ బ్యాటరీ|battery acchi'
}
def use_case(text):
    t=' '.join(text.casefold().split())
    for case,pattern in CONCEPTS.items():
        for m in re.finditer(r'(?<!\w)(?:'+pattern+r')(?!\w)',t):
            prefix=t[max(0,m.start()-22):m.start()]
            if re.search(r'\b(?:not|no|without|avoid|except)\b[^.!?]{0,16}$',prefix):continue
            return case
    return None
