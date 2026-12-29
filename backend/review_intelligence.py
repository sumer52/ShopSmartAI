"""Conservative review cue analysis. No authenticity verdict or accuracy claim.
Original texts stay in evidence_reviews. Returned row IDs and reasons make the
heuristic decisions reproducible; aggregate review bundles are not individuals.
"""
import re
from collections import Counter,defaultdict
from difflib import SequenceMatcher
VERSION='review-cues-1'
ASPECTS={'battery':r'\bbattery|charging|charge\b','performance':r'\bperformance|speed|lag|slow|fast\b','heating':r'\bheat(?:ing|ed)?|overheat\w*\b','camera':r'\bcamera|photos?|pictures?\b','display':r'\bdisplay|screen|brightness\b','build quality':r'\bbuild|durability|material\b','software':r'\bsoftware|updates?|bugs?\b','long-term use':r'\bmonths?|years?|long.term\b','delivery/seller':r'\bdelivery|packaging|shipping|seller|courier\b','sound':r'\bsound|audio|speaker\b'}
POS=r'\b(?:good|great|excellent|smooth|fast|bright|durable|reliable|impressive|love|works well|comfortable|long lasting)\b'
NEG=r'\b(?:bad|poor|slow|lag|lags|laggy|drains?|defective|broken|broke|overheats?|heating|disappointed|terrible|worst|does not work|not good|not great)\b'
PROMO=r'\b(?:buy now|must buy|best ever|use (?:my|the) code|discount code|limited offer|highly recommend to everyone|100% recommend)\b'
INCENTIVE=r'\b(?:free product|incentivi[sz]ed|paid review|received .* for (?:a |my )?review|sponsored)\b'

def normalized(text):return ' '.join(re.findall(r'\w+',text.casefold()))
def cues(text):
    negative=bool(re.search(NEG,text,re.I))
    positive=any(not re.search(r'\b(?:not|never|no|isn.t|doesn.t)\b[^.!?;]{0,20}$',text[max(0,m.start()-30):m.start()],re.I) for m in re.finditer(POS,text,re.I))
    return 'mixed' if positive and negative else 'positive' if positive else 'negative' if negative else 'neutral'

def analyze(rows):
    # rows: (id, text, source_url). Bounded by the permitted evidence query.
    normalized_rows=[normalized(t) for _,t,_ in rows];counts=Counter(normalized_rows)
    aspects=defaultdict(Counter);sentiment=Counter();credibility=Counter();flags=Counter();audit=[]
    for i,(rid,text,url) in enumerate(rows):
        n=normalized_rows[i]; reasons=[]
        if n and counts[n]>1:reasons.append('duplicate text')
        elif len(n)>=30 and any(len(m)>=30 and .8<=len(m)/len(n)<=1.25 and SequenceMatcher(None,n[:800],m[:800],autojunk=True).ratio()>=.92 for j,m in enumerate(normalized_rows[:i]) if m!=n and m[:12]==n[:12]):reasons.append('near-identical text')
        if re.search(PROMO,text,re.I):reasons.append('promotional language')
        if re.search(INCENTIVE,text,re.I):reasons.append('incentive disclosure')
        if len(n.split())<4:reasons.append('very short or generic')
        level='potentially suspicious' if any(r in reasons for r in ('duplicate text','near-identical text','promotional language','incentive disclosure')) else 'insufficient evidence' if not n or len(n.split())<4 else 'uncertain credibility'
        credibility[level]+=1;flags.update(reasons);audit.append({'review_id':rid,'classification':level,'reasons':reasons});sentiment[cues(text)]+=1
        if level=='potentially suspicious':continue # excluded from aspect counts, original row preserved
        for clause in re.split(r'[.!?;]+|\bbut\b|\bhowever\b',text,flags=re.I):
            for aspect,pattern in ASPECTS.items():
                if re.search(pattern,clause,re.I):aspects[aspect][cues(clause)]+=1
    return {'method':VERSION,'analyzed_reviews':len(rows),'credibility_counts':dict(credibility),'suspicious_patterns':dict(flags),'sentiment_cues':dict(sentiment),'aspects':[{'aspect':k,**dict(v)} for k,v in sorted(aspects.items())], 'audit':audit,'source_count':len(set(u for _,_,u in rows)),'limitations':'Heuristic cue analysis, not proof of authenticity. Rating consistency, reviewer history, time bursts and verified purchase could not be assessed without metadata. Counts are not representative of all customers. No externally labeled validation yet.'}
