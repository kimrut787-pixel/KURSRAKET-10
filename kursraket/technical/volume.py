from statistics import mean

def analyze(bars):
    return {"rvol":bars[-1]["volume"]/mean(b["volume"] for b in bars[-21:-1]),"obv":sum((1 if b["close"]>p["close"] else -1 if b["close"]<p["close"] else 0)*b["volume"] for p,b in zip(bars,bars[1:]))}
