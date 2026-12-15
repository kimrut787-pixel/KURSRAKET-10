from .indicators import ema

def analyze(bars):
    c=[b["close"] for b in bars]
    roc={n:100*(c[-1]/c[-1-n]-1) for n in (5,10,20)}
    acceleration=roc[5]-100*(c[-2]/c[-7]-1)
    d=[b-a for a,b in zip(c,c[1:])]
    g=sum(max(x,0) for x in d[-14:])/14
    l=sum(max(-x,0) for x in d[-14:])/14
    rsi=100*g/(g+l) if g+l else 50
    return {"roc":roc,"acceleration":acceleration,"rsi_simple":rsi,"ema20":ema(c,20),"ema50":ema(c,50),"ema200":ema(c,200)}
