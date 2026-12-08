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
