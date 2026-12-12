"""Chronological single-symbol research backtest."""
import argparse, json, math
from statistics import mean
from .engine import analyze, load_csv

def run(symbol, bars, train=60, window=20, hold=10, fee=.001, slip=.001):
    if train < 30 or window < 1 or hold < 1 or not 0 <= fee < 1 or not 0 <= slip < 1:
        raise ValueError('Invalid settings')
    if len(bars) <= train: raise ValueError('Insufficient test data')
    if any(not math.isfinite(b[k]) for b in bars for k in ('open','high','low','close','volume','index_close')): raise ValueError('Nonfinite data')
    cash=1.; shares=0.; trades=[]; curve=[1.]; folds=[]; pos=None; pending=None
    for i in range(train,len(bars)):
        b=bars[i]; fold=(i-train)//window
        if (i-train)%window==0: folds.append({'start':b['date'],'end':bars[min(i+window-1,len(bars)-1)]['date']})
        if pending:
            entry=b['open']*(1+slip); stop=pending['invalidation']; target=pending['target_2r']
            if stop < entry < target and (target-entry)/(entry-stop)>=2-1e-8:
                initial=cash; shares=cash/(entry*(1+fee)); cash=0.; pos=dict(entry=entry,stop=stop,target=target,start=i,initial=initial,resistance=pending['metrics']['resistance'],false_breakout=False,signal_date=pending['as_of'],fold=fold)
            pending=None
        if pos:
            p=pos; reason=None; price=b['close']
            if b['open']<=p['stop']: reason,price='stop',b['open']
            elif b['open']>=p['target']: reason,price='target',b['open']
            elif b['low']<=p['stop']: reason,price='stop',p['stop']
            elif b['high']>=p['target']: reason,price='target',p['target']
            elif i-p['start']+1>=hold: reason='timeout'
            elif i==len(bars)-1: reason='end_of_data'
            if reason in (None,'timeout','end_of_data') and b['close']<p['resistance']: p['false_breakout']=True
            if reason:
                cash=shares*price*(1-slip)*(1-fee); shares=0.
                trades.append(dict(signal_date=p['signal_date'],entry_date=bars[p['start']]['date'],exit_date=b['date'],sessions=i-p['start']+1,net_return=cash/p['initial']-1,reason=reason,false_breakout=p['false_breakout'],fold=p['fold'])); pos=None
        curve.append(cash+shares*b['close']*(1-slip)*(1-fee))
        if not pos and i<len(bars)-1:
            r=analyze(symbol,bars[:i+1]); pending=r if r['signal']=='BREAKOUT' else None
    peak=1.; dd=0.
    for v in curve: peak=max(peak,v); dd=max(dd,1-v/peak)
    n=len(trades); ref=bars[-1]['close']*(1-slip)*(1-fee)/(bars[train]['open']*(1+slip)*(1+fee))-1
    return dict(symbol=symbol,folds=folds,trades=trades,trade_count=n,win_rate=sum(t['net_return']>0 for t in trades)/n if n else None,false_breakout_rate=sum(t['false_breakout'] for t in trades)/n if n else None,mean_holding_sessions=mean(t['sessions'] for t in trades) if n else None,net_return=cash-1,max_drawdown=dd,benchmark_return=ref,equity=curve)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--input',required=True); p.add_argument('--output',default='backtest.json'); p.add_argument('--train',type=int,default=60); p.add_argument('--window',type=int,default=20); p.add_argument('--hold',type=int,default=10); p.add_argument('--fee',type=float,default=.001); p.add_argument('--slip',type=float,default=.001); p.add_argument('--source',default='unspecified'); p.add_argument('--synthetic',action='store_true'); a=p.parse_args()
    results=[run(s,b,a.train,a.window,a.hold,a.fee,a.slip) for s,b in sorted(load_csv(a.input).items())]
    with open(a.output,'w',encoding='utf8') as f: json.dump({'data_status':'synthetic' if a.synthetic else 'historical_unverified','source':a.source,'settings':vars(a),'results':results},f,indent=2,allow_nan=False)
if __name__=='__main__': main()
