"""Conservative review cue analysis. No authenticity verdict or accuracy claim.
Original texts stay in evidence_reviews. Returned row IDs and reasons make the
heuristic decisions reproducible; aggregate review bundles are not individuals.
"""
import re
from collections import Counter,defaultdict
from difflib import SequenceMatcher
VERSION='review-cues-3'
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

def analyze(rows,metadata=None):
    # Rows are per-product evidence only. Metadata is optional and never inferred.
    metadata=metadata or {}
    normalized_rows=[normalized(t) for _,t,_ in rows];counts=Counter(normalized_rows)
    near=set();prefix_groups=defaultdict(list)
    for i,n in enumerate(normalized_rows):
        if len(n)<30:continue
        group=prefix_groups[n[:12]]
        # Bounded comparisons; exact duplicates are handled independently.
        for j in group[-40:]:
            m=normalized_rows[j]
            if m!=n and .8<=len(m)/len(n)<=1.25 and SequenceMatcher(None,n[:800],m[:800],autojunk=True).ratio()>=.92:near.update((i,j))
        group.append(i)
    dates=Counter(str(m['reviewed_at'])[:10] for m in metadata.values() if m.get('reviewed_at'))
    dated=sum(dates.values())
    burst_days={d for d,n in dates.items() if dated>=10 and n>=5 and n/dated>=.60}
    aspects=defaultdict(Counter);sentiment=Counter();credibility=Counter();flags=Counter();audit=[]
    for i,(rid,text,url) in enumerate(rows):
        n=normalized_rows[i]; reasons=[];m=metadata.get(rid,{})
        if len(n)>=24 and len(n.split())>=5 and counts[n]>1:reasons.append('duplicate text')
        elif i in near:reasons.append('near-identical text')
        if re.search(PROMO,text,re.I):reasons.append('promotional language')
        if re.search(INCENTIVE,text,re.I):reasons.append('incentive disclosure')
        if len(n.split())<4:reasons.append('very short or generic')
        polarity=cues(text);rating=m.get('rating')
        if rating is not None and ((rating<=2 and polarity=='positive') or (rating>=4 and polarity=='negative')):reasons.append('rating-text inconsistency')
        if m.get('reviewed_at') and str(m['reviewed_at'])[:10] in burst_days:reasons.append('concentrated review date')
        strong={'duplicate text','near-identical text','promotional language','incentive disclosure'}
        weak={'rating-text inconsistency','concentrated review date'}
        suspected=bool(strong.intersection(reasons)) or len(weak.intersection(reasons))>=2
        level='potentially suspicious' if suspected else 'insufficient evidence' if not n or len(n.split())<4 else 'uncertain credibility'
        credibility[level]+=1;flags.update(reasons);audit.append({'review_id':rid,'classification':level,'reasons':reasons});sentiment[polarity]+=1
        if level=='potentially suspicious':continue
        for clause in re.split(r'[.!?;]+|\bbut\b|\bhowever\b',text,flags=re.I):
            for aspect,pattern in ASPECTS.items():
                if re.search(pattern,clause,re.I):aspects[aspect][cues(clause)]+=1
    return {'method':VERSION,'analyzed_reviews':len(rows),'credibility_counts':dict(credibility),'suspicious_patterns':dict(flags),'sentiment_cues':dict(sentiment),'aspects':[{'aspect':k,**dict(v)} for k,v in sorted(aspects.items())], 'audit':audit,'source_count':len(set(u for _,_,u in rows)),'metadata_coverage':{'ratings':sum(m.get('rating') is not None for m in metadata.values()),'dates':dated,'verified_purchase':sum(m.get('verified_purchase') is not None for m in metadata.values())},'limitations':'Heuristic cue analysis, not proof of authenticity. Date concentration can reflect a promotion or launch; rating mismatch can be legitimate. Verified-purchase status is not proof. Reviewer-network behavior is not assessed. Counts are not representative of all customers.'}
