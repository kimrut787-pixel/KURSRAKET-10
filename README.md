# KURSRAKET 10 — första prototypen

Mobilanpassat forskningsprojekt för att analysera potentiella kursutbrott i svenska och amerikanska småbolag.

## Innehåll
- Python-signalmotor med volym, relativ styrka, motstånd och volatilitet
- Signaler: WATCH, BREAKOUT, TOO_LATE, REJECT, INSUFFICIENT_DATA
- Invalideringsnivå, illustrativt 2R-mål och heuristisk setup-poäng
- Automatisk testning med GitHub Actions
- Responsiv webb-demo för Vercel under `web/`, med **syntetiska exempel**
- Exempeldata i `examples/prices.csv`

## Kör lokalt eller i en molnmiljö
Python 3.11+ (utan externa beroenden):

```bash
python -m unittest discover -s tests -v
python -m kursraket.engine --input examples/prices.csv --output signals.json
```

Dataformat: `symbol,date,open,high,low,close,volume,index_close,news_event`, en daglig OHLCV-rad per symbol/datum. Indexet ska vara samma jämförelseindex inom symbolen och prisserierna konsekvent justerade för bolagshändelser.

### Regler
- Minst 30 dagsobservationer
- TOO_LATE: mer än 10% över högsta high under föregående 20 observationer
- BREAKOUT: stängning över motstånd, volym minst 1,5x föregående medel och positiv relativ styrka
- WATCH: stängning inom 5% under motstånd

Poängen är **inte en statistisk sannolikhet**. 2R-målet är en konstruerad illustration och inte ett förväntat kursmål.

## Viktiga begränsningar
Det finns **ingen** live-marknadsdata, verifierad backtest, integrerad nyhetsfeed, fem separata AI-motorer, produktions-API, mäklarkoppling eller Android-APK ännu. Webb-demo använder syntetiska scenarier och är inte ansluten till Python-motorn. Använd inte som självständig handelsrekommendation.

## Nästa steg
1. Kontrollera GitHub Actions-teststatus
2. Importera repository i Vercel och testa webb-demo
3. Bygg backtest med walk-forward-utvärdering och kostnader/slippage
4. Koppla autentiserad dataleverantör och mobilfrontend
5. Konfigurera molnbygge av Android-APK

## Live-ready research API (v0.2)

The web UI calls `/api/analyze?market=US&symbol=AAPL&benchmark=SPY`.
The Vercel Python API fetches **daily historical OHLCV bars** from Twelve Data, aligns observations against a benchmark, then runs the deterministic engine. Data are **not streaming real-time quotes** and may be delayed or incomplete; output includes latest date and UTC retrieval timestamp. A missing API key or market-data error returns an explicit error and **no fake signal**.

To activate, create a Twelve Data account and add the secret `11a7b4e9d58c49c693b4fe36bd1f0b1e` under **Vercel → project `kursen` → Settings → Environment Variables** for Production and Preview. Redeploy after setting it. Never paste the API key into chat or put it in this public GitHub repository. Provider coverage, market availability, API quotas and data licensing depend on the plan; Swedish instruments may need separate entitlement. `EWD` is an ETF proxy, **not OMXS30**. The app does not stream prices, place orders, trade, or offer predictive confidence. Do not rely on it for real capital before rigorous evaluation.

### Research validation before use

- Exchange/time-zone mapping, stale data and split-adjusted price handling
- Walk-forward backtests including delistings, survivorship bias, spread, slippage and costs
- Out-of-sample precision, recall and false-breakout performance
- Benchmarks per exchange; no fabricated news intelligence
- Authentication, rate limiting, caching and budget monitoring before public launch
- Independent monitoring of upstream error rates and API usage

## Mobilwebb
Responsivt gränssnitt, webbmanifest och service worker. Historiska analysresultat cachas inte; offline visas endast ett informationsmeddelande. Ingen APK eller realtidsström.
