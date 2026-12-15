from .indicators import atr, bandwidth
from statistics import pstdev

def analyze(bars):
    c=[b["close"] for b in bars]
    a=atr(bars)
    bw=bandwidth(c[-20:])
    history=[bandwidth(c[i-20:i]) for i in range(20,len(c))]
    percentile=sum(x<=bw for x in history)/len(history)
    return {"atr":a,"atr_pct":100*a/c[-1],"bandwidth":bw,"percentile":percentile,"squeeze":len(history)>=120 and percentile<=.2,"realized_volatility":pstdev([y/x-1 for x,y in zip(c[-21:],c[-20:])])}
