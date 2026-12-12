import unittest
from unittest.mock import patch
from kursraket.backtest import run
from tests.test_engine import bars

def fixture():
    return [dict(date=str(i),open=10.,high=10.1,low=9.9,close=10.,volume=100.,index_close=100.) for i in range(65)]
class BacktestTest(unittest.TestCase):
    def test_no_signals(self):
        with patch('kursraket.backtest.analyze',return_value={'signal':'WATCH'}):
            r=run('X',fixture()); self.assertEqual(r['trade_count'],0); self.assertEqual(r['net_return'],0); self.assertIsNone(r['win_rate']); self.assertLess(r['benchmark_return'],0)
    def test_next_open_and_stop_priority(self):
        b=fixture(); b[61].update(high=13.,low=8.)
        def signal(s,history):
            self.assertLessEqual(len(history),64)
            return dict(signal='BREAKOUT',invalidation=9.,target_2r=12.1,metrics={'resistance':10.},as_of='60') if len(history)==61 else {'signal':'WATCH'}
        with patch('kursraket.backtest.analyze',side_effect=signal):
            r=run('X',b); t=r['trades'][0]; self.assertEqual(t['entry_date'],'61'); self.assertEqual(t['reason'],'stop'); self.assertLess(t['net_return'],-.1); self.assertGreater(r['max_drawdown'],.1)
    def test_short(self):
        with self.assertRaises(ValueError): run('X',fixture()[:30])
    def test_real_engine_synthetic_breakout(self):
        b=bars('breakout')
        b.append(dict(b[-1],date='2026-10-02',open=10.1,low=9.9,high=13.,close=12.5))
        r=run('TEST',b,train=30)
        self.assertEqual(r['trade_count'],1)
        self.assertEqual(r['trades'][0]['reason'],'target')
