from .indicators import atr

def analyze(bars):
    a=atr(bars)
    h=[b["high"] for b in bars[-30:-1]]
    l=[b["low"] for b in bars[-30:-1]]
    peaks=[i for i in range(1,len(h)-1) if h[i]>h[i-1] and h[i]>=h[i+1]]
    troughs=[i for i in range(1,len(l)-1) if l[i]<l[i-1] and l[i]<=l[i+1]]
    ranges=[max(h[i:i+9])-min(l[i:i+9]) for i in (0,9,18)]
    out=[]
    if ranges[0]>ranges[1]>ranges[2]: out.append("VCP")
    if len(peaks)>=2 and len(troughs)>=2 and abs(h[peaks[-1]]-h[peaks[-2]])<=a*.5 and l[troughs[-1]]>l[troughs[-2]]: out.append("ASCENDING_TRIANGLE")
    if len(troughs)>=2 and abs(l[troughs[-1]]-l[troughs[-2]])<=a*.5: out.append("DOUBLE_BOTTOM")
    if max(h[-15:])-min(l[-15:])<=3*a: out.append("FLAT_BASE")
    return out
