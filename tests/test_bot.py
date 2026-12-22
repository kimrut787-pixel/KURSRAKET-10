import json
import threading
import unittest
from datetime import datetime, timezone, timedelta
from http.client import HTTPConnection
from http.server import HTTPServer
from unittest.mock import patch
from urllib.error import HTTPError

from api.bot import execute, handler
from kursraket import watch as w

NOW = datetime(2026, 12, 22, 16, tzinfo=timezone.utc)
HEAD = 'symbol,date,open,high,low,close,volume,index_close'


def rows(close=102, volume=200, steps=60, end=NOW.date()-timedelta(days=1)):
    output = []
    day = end
    while len(output) < steps:
        if day.weekday() < 5:
            output.insert(0, dict(date=day.isoformat(), open=96, high=100, low=93,
                                  close=96, volume=100, index_close=100))
        day -= timedelta(days=1)
    output[-1].update(close=close, low=min(93, close), high=max(100, close), volume=volume)
    return output


def csv_string(data, name='TEST'):
    return HEAD + '\n' + '\n'.join(name + ',' + ','.join(str(r[k]) for k in w.REQUIRED[1:]) for r in data)


def summary(bars):
    return w.summarize('US:TEST', bars, NOW, 'Unit', 'SPY')


class WatchTest(unittest.TestCase):
    def test_exact_limits(self):
        self.assertEqual(summary(rows(110))['signal'], 'BREAKOUT')
        self.assertEqual(summary(rows(110.01))['signal'], 'TOO_LATE')
        self.assertEqual(summary(rows(95))['signal'], 'WATCH')
        self.assertEqual(summary(rows(94.99))['signal'], 'REJECT')
        self.assertEqual(summary(rows(100))['signal'], 'WATCH')

    def test_indicators_only(self):
        result = summary(rows())
        self.assertEqual(result['strength'], 6.25)
        self.assertEqual(result['volume'], 2)
        self.assertEqual(result['distance'], 2)
        self.assertEqual(result['series'][-1][1], result['strength'])
        self.assertEqual(len(result['series']), 30)
        self.assertFalse({'price', 'open', 'low', 'high', 'close', 'resistance'} & result.keys())
        self.assertAlmostEqual(result['risk'] * 2, result['twoR'], delta=.02)

    def test_requires_volume_and_strength(self):
        self.assertEqual(summary(rows(102, 149))['signal'], 'REJECT')
        self.assertEqual(summary(rows(102, 150))['signal'], 'BREAKOUT')
        series = rows()
        series[-1]['index_close'] = 110
        self.assertEqual(summary(series)['signal'], 'REJECT')

    def test_failed_breakout(self):
        series = rows(99)
        series[-2].update(close=102, high=103, volume=200)
        result = summary(series)
        self.assertEqual(result['signal'], 'FAILED')
        self.assertNotIn('risk', result)
        series[-2]['volume'] = 100
        self.assertEqual(summary(series)['signal'], 'WATCH')

    def test_malformed_price_or_volume(self):
        for field, value in [('close', 'inf'), ('volume', 0), ('open', None),
                             ('low', -3), ('high', 10), ('close', 'NaN'), ('close', True)]:
            data = rows()
            data[-1][field] = value
            with self.assertRaisesRegex(w.DataError, 'FORMAT'):
                w.sessions(data, 'US', NOW)

    def test_invalid_date(self):
        for value in ('2026-12-20', '2027-01-01', '2026-12-18', '22/12/2026'):
            data = rows()
            data[-1]['date'] = value
            with self.assertRaisesRegex(w.DataError, 'DATE'):
                w.sessions(data, 'US', NOW)

    def test_skip_today(self):
        data = rows(end=NOW.date())
        self.assertEqual(len(w.sessions(data, 'US', NOW)), 59)

    def test_data_age_and_short_history(self):
        with self.assertRaisesRegex(w.DataError, 'STALE'):
            summary(rows(end=NOW.date()-timedelta(days=20)))
        with self.assertRaisesRegex(w.DataError, 'SHORT'):
            summary(rows(steps=29))

    def test_large_gap_and_split_protection(self):
        series = rows()
        del series[-12:-3]
        with self.assertRaisesRegex(w.DataError, 'GAP'):
            summary(series)
        series = rows()
        series[-1].update(open=45, low=40, close=43, high=45)
        with self.assertRaisesRegex(w.DataError, 'JUMP'):
            summary(series)

    def test_api_guards_before_network(self):
        with patch.object(w, 'fetch') as fetch:
            for bad in [[], ['US:TEST'] * 2, ['SE:../ab'], ['US:AA&ZZ'], [42], ['US:'],
                        'US:TEST', ['UK:LLOY'], ['US:A' + str(i) for i in range(9)]]:
                with self.assertRaises(w.DataError):
                    execute({'symbols': bad})
            fetch.assert_not_called()

    def test_csv_older_history_marked_and_sorted(self):
        data = rows(end=NOW.date()-timedelta(days=20))
        content = '\ufeff' + csv_string(data[::-1], 'VOLV.B').replace(',', ';').replace(';102;', ';102,0;')
        with patch.object(w, 'fetch') as fetch:
            result = w.from_csv(content, 'SE', NOW)[0]
            fetch.assert_not_called()
        self.assertEqual(result['id'], 'SE:VOLV.B')
        self.assertTrue(result['historical'])
        self.assertEqual(result['signal'], 'BREAKOUT')

    def test_bad_csv(self):
        for data in ['', HEAD, 'abc\n123', HEAD + '\nBAD,123']:
            with self.assertRaisesRegex(w.DataError, 'CSV'):
                w.from_csv(data, 'US', NOW)
        record = w.from_csv(csv_string(rows(steps=3)), 'SE', NOW)[0]
        self.assertEqual(record['error'], 'SHORT')

    def test_batch_isolated_and_aligned(self):
        def fake(market, symbol):
            if symbol == 'SPY':
                return rows(96)
            if symbol == 'BAD':
                raise w.DataError('ACCESS')
            return rows()[0:-1] if symbol == 'OLD' else rows()
        with patch.object(w, 'fetch', fake):
            batch = w.scan(['US:TEST', 'US:BAD', 'US:OLD'], NOW)
        self.assertEqual(batch[0]['signal'], 'BREAKOUT')
        self.assertEqual(batch[1]['error'], 'ACCESS')
        self.assertEqual(batch[2]['error'], 'UNALIGNED')

    def test_missing_session_vs_index(self):
        def fake(_, symbol):
            seq = rows()
            if symbol == 'TEST':
                del seq[-10]
            return seq
        with patch.object(w, 'fetch', fake):
            self.assertEqual(w.online_one('US:TEST', NOW)['error'], 'GAP')

    def test_us_symbol_and_venue(self):
        bar = dict(rows()[-1], timestamp='2026-12-21T05:00:00Z', symbol='TEST', is_gap=False)
        with patch.object(w, 'body_of', return_value=json.dumps(bar)+'\n') as request:
            self.assertEqual(w.market_history('TEST')[0]['date'], '2026-12-21')
            self.assertEqual(request.call_args.args[0].full_url,
                             'https://getmarkethistory.com/api/v1/bars/stocks/us/TEST/1d')
            with self.assertRaisesRegex(w.DataError, 'MISMATCH'):
                w.market_history('DIFFERENT')

    def test_stockholm_validates_venue_and_currency(self):
        meta = {'symbol': 'VOLV.B', 'mic_code': 'XSTO', 'currency': 'SEK', 'interval': '1day'}
        with patch.dict('os.environ', TWELVE_DATA_API_KEY='local-test-only'):
            with patch.object(w, 'body_of', return_value=json.dumps({'meta': meta, 'values': []})) as request:
                w.stockholm('VOLV.B')
                url = request.call_args.args[0].full_url
                self.assertIn('mic_code=XSTO', url)
                self.assertNotIn('local-test-only', url)
            for field, wrong in [('currency', 'USD'), ('mic_code', 'XNAS'), ('symbol', 'OTHER')]:
                response = json.dumps({'meta': {**meta, field: wrong}, 'values': []})
                with patch.object(w, 'body_of', return_value=response):
                    with self.assertRaisesRegex(w.DataError, 'MISMATCH'):
                        w.stockholm('VOLV.B')

    def test_missing_key_fails_closed(self):
        w._load.cache_clear()
        with patch.dict('os.environ', TWELVE_DATA_API_KEY=''), patch.object(w, 'urlopen') as net:
            self.assertEqual(w.online_one('SE:VOLV.B', NOW)['error'], 'SE_KEY')
            net.assert_not_called()

    def test_http_errors_sanitized(self):
        for code, label in [(429, 'LIMIT'), (403, 'ACCESS'), (503, 'PROVIDER')]:
            err = HTTPError('https://example.invalid/', code, 'private', {}, None)
            with patch.object(w, 'urlopen', side_effect=err):
                with self.assertRaisesRegex(w.DataError, '^' + label + '$'):
                    w.body_of(None)

    def test_cache_for_shared_benchmark(self):
        w._load.cache_clear()
        self.addCleanup(w._load.cache_clear)
        with patch.object(w, 'market_history', side_effect=lambda s: rows(96 if s == 'SPY' else 102)) as get:
            result = w.scan(['US:AA', 'US:BB', 'US:CC'], NOW)
        self.assertEqual([r['signal'] for r in result], ['BREAKOUT']*3)
        self.assertEqual(get.call_count, 4)

    def test_serving_over_http(self):
        with HTTPServer(('127.0.0.1', 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for method, url, body, expected in [
                    ('GET', '/api/bot', None, 200),
                    ('GET', '/api/bot?symbol=US:../', None, 400),
                    ('POST', '/api/bot', '{', 400),
                    ('POST', '/api/bot', json.dumps({'csv': csv_string(rows()), 'market': 'SE'}), 200),
                ]:
                    conn = HTTPConnection(*server.server_address, timeout=2)
                    conn.request(method, url, body=body, headers={'Content-Type': 'application/json'})
                    response = conn.getresponse()
                    self.assertEqual(response.status, expected)
                    self.assertIn('no-store', response.getheader('Cache-Control'))
                    result = json.loads(response.read())
                    if expected == 200:
                        self.assertFalse(result['orders'])
                    conn.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    unittest.main()
