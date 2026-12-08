import unittest
from datetime import date, timedelta
from kursraket.engine import analyze

def bars(mode='watch'):
    start = date(2026, 9, 1)
    data = []
    for i in range(31):
        close = 9.5 + 0.007 * i
        high, vol = 10.0, 1000
        if i == 30:
            if mode == 'breakout':
                close, high, vol = 10.2, 10.3, 2500
            elif mode == 'late':
                close, high, vol = 11.2, 11.3, 2500
            else:
                close, high = 9.95, 10.0
        data.append(dict(symbol='TEST', date=str(start+timedelta(days=i)), open=close,
                         high=high, low=9.0, close=close, volume=vol,
                         index_close=100.0, news_event=False))
    return data

class EngineTest(unittest.TestCase):
    def test_watch(self):
        self.assertEqual(analyze('TEST', bars())['signal'], 'WATCH')

    def test_breakout(self):
        r = analyze('TEST', bars('breakout'))
        self.assertEqual(r['signal'], 'BREAKOUT')
        self.assertEqual(r['reward_risk'], 2)

    def test_too_late(self):
        self.assertEqual(analyze('TEST', bars('late'))['signal'], 'TOO_LATE')

    def test_short_history(self):
        self.assertEqual(analyze('TEST', bars()[:20])['signal'], 'INSUFFICIENT_DATA')

if __name__ == '__main__':
    unittest.main()
