"""Research-only daily stock analysis from Twelve Data; no invented fallback prices."""
import json
import os
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse, urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from kursraket.engine import analyze

VALID = re.compile(r'^[A-Z0-9][A-Z0-9.:-]{0,19}$')

def series(symbol, key):
    query = urlencode({'symbol': symbol, 'interval': '1day', 'outputsize': 65})
    req = Request('https://api.twelvedata.com/time_series?'+query,
                  headers={'Authorization': 'apikey '+key})
    with urlopen(req, timeout=7) as f:
        data = json.loads(f.read(150000))
    if data.get('status') == 'error' or not isinstance(data.get('values'), list):
        raise ValueError('Market provider returned no historical data')
    return {row['datetime'][:10]: row for row in data['values']}, data.get('meta', {})

def compute(symbol, benchmark, key):
    prices, meta = series(symbol, key)
    index, _ = series(benchmark, key)
    dates = sorted(set(prices) & set(index))
    if len(dates) < 30:
        raise ValueError('Fewer than 30 matching trading dates')
    bars = []
    for day in dates[-65:]:
        p, b = prices[day], index[day]
        bars.append({'symbol': symbol, 'date': day, 'open': float(p['open']),
                     'high': float(p['high']), 'low': float(p['low']),
                     'close': float(p['close']), 'volume': float(p['volume']),
                     'index_close': float(b['close']), 'news_event': False})
    result = analyze(symbol, bars)
    result['data'] = {'provider': 'Twelve Data', 'interval': '1day',
                      'latest_session': dates[-1], 'benchmark': benchmark,
                      'benchmark_note': 'EWD is a Sweden ETF proxy, not OMXS30' if benchmark == 'EWD' else '',
                      'exchange': meta.get('exchange'), 'currency': meta.get('currency'),
                      'feed_status': 'HISTORICAL_DAILY_NOT_STREAMING',
                      'accessed_utc': datetime.now(timezone.utc).isoformat(),
                      'news_feed_connected': False, 'order_execution_enabled': False}
    return result

class handler(BaseHTTPRequestHandler):
    def respond(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        params = parse_qs(urlparse(self.path).query)
        symbol = params.get('symbol', ['AAPL'])[0].strip().upper()
        market = params.get('market', ['US'])[0].strip().upper()
        benchmark = params.get('benchmark', ['EWD' if market == 'SE' else 'SPY'])[0].strip().upper()
        if market not in ('US', 'SE') or not VALID.fullmatch(symbol) or not VALID.fullmatch(benchmark) or symbol == benchmark:
            return self.respond(400, {'code': 'BAD_INPUT', 'error': 'Invalid ticker, market, or benchmark'})
        key = os.getenv('TWELVE_DATA_API_KEY', '').strip()
        if not key:
            return self.respond(503, {'code': 'PROVIDER_NOT_CONFIGURED', 'error': 'Data provider not configured. Add TWELVE_DATA_API_KEY in Vercel.'})
        try:
            self.respond(200, {'research_only': True, 'result': compute(symbol, benchmark, key)})
        except HTTPError as exc:
            self.respond(502, {'code': 'UPSTREAM_ERROR', 'error': 'Market provider HTTP '+str(exc.code)})
        except (URLError, TimeoutError):
            self.respond(504, {'code': 'UPSTREAM_TIMEOUT', 'error': 'Data provider timed out'})
        except (ValueError, KeyError, TypeError) as exc:
            self.respond(422, {'code': 'DATA_UNAVAILABLE', 'error': 'Historical data unavailable or invalid'})
        except Exception:
            self.respond(500, {'code': 'INTERNAL_ERROR', 'error': 'Analysis failed'})
