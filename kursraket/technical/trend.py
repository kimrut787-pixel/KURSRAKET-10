from .indicators import ema

def analyze(bars):
    c=[b["close"] for b in bars]
    return {"positive":c[-1]>ema(c,20),"relative_strength":c[-1]/c[-21]-bars[-1]["index_close"]/bars[-21]["index_close"]}
