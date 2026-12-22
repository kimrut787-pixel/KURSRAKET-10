"""Deterministic, research-only signal engine. No profit probabilities are claimed."""
from __future__ import annotations
import argparse
import csv
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import mean, pstdev

REQUIRED = ('symbol', 'date', 'open', 'high', 'low', 'close', 'volume', 'index_close')

def load_csv(path: str) -> dict[str, list[dict]]:
    groups = defaultdict(list)
    with open(path, newline='', encoding='utf-8-sig') as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or any(k not in reader.fieldnames for k in REQUIRED):
            raise ValueError(f'CSV must contain: {", ".join(REQUIRED)}')
        for row in reader:
            symbol = row['symbol'].strip().upper()
            if not symbol:
                raise ValueError('Empty symbol')
            item = {'symbol': symbol, 'date': date.fromisoformat(row['date']).isoformat()}
            for k in ('open', 'high', 'low', 'close', 'volume', 'index_close'):
                item[k] = float(row[k])
                if not (item[k] > 0):
                    raise ValueError(f'{symbol}: {k} must be positive')
            if not (item['low'] <= min(item['open'], item['close']) <= max(item['open'], item['close']) <= item['high']):
                raise ValueError(f'{symbol}: invalid OHLC bar')
            item['news_event'] = str(row.get('news_event', '0')).strip().lower() in ('1', 'true', 'yes')
            groups[symbol].append(item)
    for symbol, bars in groups.items():
        bars.sort(key=lambda b: b['date'])
        if len(set(b['date'] for b in bars)) != len(bars):
            raise ValueError(f'{symbol}: duplicate date')
    return dict(groups)

def analyze(symbol: str, bars: list[dict]) -> dict:
    result = {'symbol': symbol, 'as_of': bars[-1]['date'] if bars else None,
              'signal': 'INSUFFICIENT_DATA', 'setup_score': 0, 'risk_level': 'UNKNOWN',
              'reasons': [], 'invalidation': None, 'target_2r': None,
              'reward_risk': None, 'metrics': {}}
    if len(bars) < 30:
        result['reasons'].append('Need at least 30 daily sessions')
        return result
    latest, prev = bars[-1], bars[-21:-1]
    resistance = max(b['high'] for b in prev)
    avgvol = mean(b['volume'] for b in prev)
    volume_ratio = latest['volume'] / avgvol
    distance = latest['close'] / resistance - 1
    # Compare prices at the two inclusive boundaries. For example,
    # 11 / 10 - 1 is slightly larger than 0.10 in binary floating point.
    close_price = Decimal(str(latest['close']))
    level = Decimal(str(resistance))
    within_watch = close_price >= level * Decimal('0.95')
    too_late = close_price > level * Decimal('1.10')
    tests = sum(abs(b['high'] / resistance - 1) <= 0.015 for b in prev)
    stock_return = latest['close'] / bars[-21]['close'] - 1
    index_return = latest['index_close'] / bars[-21]['index_close'] - 1
    relative_strength = stock_return - index_return
    returns = [bars[i]['close'] / bars[i-1]['close'] - 1 for i in range(len(bars)-20, len(bars))]
    volatility = pstdev(returns)
    average_range = mean(b['high'] - b['low'] for b in prev)
    stop = min(min(b['low'] for b in bars[-6:-1]), latest['close'] - average_range)
    unit_risk = latest['close'] - stop
    result['metrics'] = {
        'resistance': round(resistance, 4),
        'distance_from_resistance_pct': round(distance * 100, 2),
        'volume_ratio': round(volume_ratio, 2),
        'resistance_tests': tests,
        'relative_strength_20d_pct': round(relative_strength * 100, 2),
        'daily_volatility_pct': round(volatility * 100, 2),
        'news_event_flag': bool(latest.get('news_event', False))
    }
    score = 0
    score += 20 if tests >= 2 else 0
    score += 20 if volume_ratio >= 1.5 else (10 if volume_ratio >= 1.15 else 0)
    score += 20 if relative_strength > 0.02 else (10 if relative_strength > 0 else 0)
    score += 15 if volatility < 0.04 else (5 if volatility < 0.07 else 0)
    score += 15 if within_watch and not too_late else 0
    score += 10 if result['metrics']['news_event_flag'] else 0
    result['setup_score'] = score
    result['risk_level'] = 'HIGH' if volatility > 0.06 or volume_ratio < 0.7 else ('MEDIUM' if volatility > 0.035 else 'LOW')
    if too_late:
        result['signal'] = 'TOO_LATE'
        result['reasons'].append('Close is more than 10% above prior resistance')
    elif distance > 0 and volume_ratio >= 1.5 and relative_strength > 0:
        result['signal'] = 'BREAKOUT'
        result['reasons'].append('Close broke resistance with >=1.5x volume and positive relative strength')
    elif within_watch and distance <= 0:
        result['signal'] = 'WATCH'
        result['reasons'].append('Close is within 5% below resistance; breakout not confirmed')
    else:
        result['signal'] = 'REJECT'
        result['reasons'].append('Setup does not satisfy watch or breakout criteria')
    if unit_risk > 0 and result['signal'] in ('WATCH', 'BREAKOUT'):
        result['invalidation'] = round(stop, 4)
        result['target_2r'] = round(latest['close'] + 2 * unit_risk, 4)
        result['reward_risk'] = 2.0
        result['reasons'].append('2R target is illustrative, not a price forecast')
    elif result['signal'] in ('WATCH', 'BREAKOUT'):
        result['signal'] = 'REJECT'
        result['reasons'].append('No valid positive risk distance')
    result['reasons'].append('Setup score is heuristic, not confidence/probability')
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', required=True)
    parser.add_argument('--output', default='signals.json')
    args = parser.parse_args()
    groups = load_csv(args.input)
    results = [analyze(sym, bars) for sym, bars in sorted(groups.items())]
    payload = {'schema_version': '0.1.0', 'research_only': True, 'signals': results}
    Path(args.output).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'Wrote {len(results)} symbols to {args.output}')

if __name__ == '__main__':
    main()
