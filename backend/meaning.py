"""Small, auditable multilingual concept mapping for specification-based search.

No embeddings are implied; these are conservative, user-stated use-case synonyms.
Exact models, budget numbers, brand restrictions and database filters remain
owned by the catalog engine, not this module.
"""
import re

CONCEPTS={
 'gaming':r'gaming|game play|games?|play games|गेमिंग|गेम खेल|గేమింగ్|గేమ్స్|game khel|games? aadataniki|games? aadali',
 'photography':r'photography|taking photos|good camera|camera quality|photo quality|camera phone|camera wala|camera wali|फोटोग्राफी|कैमरा अच्छा|अच्छा कैमरा|ఫోటోగ్రఫీ|ఫోటోలు|మంచి కెమెరా|camera achha|accha camera|manchi camera|camera bagundali',
 'coding':r'coding|programming|software development|developer|कोडिंग|प्रोग्रामिंग|కోడింగ్|ప్రోగ్రామింగ్',
 'college':r'college|student|studying|classwork|students|कॉलेज|स्टूडेंट|पढ़ाई|కాలేజ్|విద్యార్థి|చదువు|study ke liye|chaduvu kosam',
 'office':r'office|business|meetings|work from home|productivity|ऑफिस का काम|ऑफिस|ఆఫీస్|ఆఫీసు|office ka kaam|office pani',
 'travel':r'travel|portable|portability|lightweight|light weight|thin and light|carry around|commute|हल्का|यात्रा|తేలిక|ప్రయాణం|halka|takkuva baruvu|light ga',
 'display':r'good display|achha display|display achha|amoled display|oled display|bright display|अच्छा डिस्प्ले',
 'performance':r'good performance|fast performance|smooth performance|performance achha|achha performance',
 'battery':r'long battery|good battery|battery life|all day|all-day|battery backup|बैटरी बैकअप|लंबी बैटरी|अच्छी बैटरी|బ్యాటరీ బ్యాకప్|ఎక్కువ బ్యాటరీ|మంచి బ్యాటరీ|battery acchi|battery achhi|achhi battery|manchi battery|battery ekkuva|battery bagundali'
}
# Scope negation to an adjacent use-case expression; avoid accidentally
# negating “not expensive gaming phone” or a different clause.
BEFORE=re.compile(r'(?:^|[\s,;.!?])(?:not(?: for)?|no|without|avoid|except|forget|remove|skip|नहीं|बिना|मत|వద్దు|కాదు|nahi|nahin|vaddu|kaadu)\s*$')
AFTER=re.compile(r'^\s*(?:के लिए\s+|ke liye\s+|కోసం\s+|kosam\s+)?(?:नहीं(?: चाहिए)?|मत|వద్దు|కాదు|nahi(?: chahiye)?|nahin(?: chahiye)?|vaddu|kaadu|not needed|not required)(?=$|[\s,;.!?])')

def _mentions(text):
    t=' '.join(text.casefold().split())
    matches=[]
    for case,pattern in CONCEPTS.items():
        for m in re.finditer(r'(?<!\w)(?:'+pattern+r')(?!\w)',t):
            negative=bool(BEFORE.search(t[:m.start()]) or AFTER.search(t[m.end():]))
            matches.append((m.start(),case,negative))
    return sorted(matches)

def use_case(text):
    """Return first explicitly positive concept, excluding any negated concept."""
    mentions=_mentions(text)
    rejected={case for _,case,negative in mentions if negative}
    return next((case for _,case,negative in mentions if not negative and case not in rejected),None)

def rejected_cases(text):
    return {case for _,case,negative in _mentions(text) if negative}
