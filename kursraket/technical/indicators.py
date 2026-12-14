from statistics import mean, pstdev

def ema(values,n):
    if len(values)<n: return None
    x=mean(values[:n])
    for v in values[n:]: x+=(v-x)*2/(n+1)
    return x

def atr(bars,n=14):
    tr=[max(b["high"]-b["low"],abs(b["high"]-p["close"]),abs(b["low"]-p["close"])) for p,b in zip(bars,bars[1:])]
    if len(tr)<n: return None
    x=mean(tr[:n])
    for v in tr[n:]: x+=(v-x)/n
    return x

def bandwidth(values):
    return 4*pstdev(values)/mean(values)
