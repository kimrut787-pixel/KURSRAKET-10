def analyze(bars,volume):
    r=max(b["high"] for b in bars[-21:-1])
    d=bars[-1]["close"]/r-1
    return {"resistance":r,"extension":d,"confirmed":0<d<=.1 and volume["rvol"]>=1.5}
