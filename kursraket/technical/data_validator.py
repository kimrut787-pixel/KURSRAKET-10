import math

def validate(bars):
    if len(bars)<30:
        raise ValueError("Insufficient history")
    dates=[b["date"] for b in bars]
    if dates!=sorted(set(dates)):
        raise ValueError("Unsorted or duplicate bars")
    for b in bars:
        for k in ("open","high","low","close","volume","index_close"):
            if not math.isfinite(b[k]) or b[k]<=0:
                raise ValueError("Invalid "+k)
        if not b["low"]<=min(b["open"],b["close"])<=max(b["open"],b["close"])<=b["high"]:
            raise ValueError("Invalid OHLC")
