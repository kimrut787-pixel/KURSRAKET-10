# KURSRAKET 10

På **/bot** finns en regelbaserad bevakning för USA och Sverige. Den analyserar tidigare handelsdagar. Boten har ingen mäklaranslutning och kan aldrig lägga order. Reglerna har inte utvärderats för lönsamhet.

## Börja här

1. Öppna **/bot** i din Vercel-förhandsvisning. Vid första besöket skannas fyra amerikanska symboler. De är startvärden som går att ta bort.
2. Välj **Lägg till** och skriv en aktiesymbol. Under **Ändra** kan du ta bort en symbol. Du kan bevaka upp till åtta aktier.
3. Klicka på en rad för att se den senaste handelsdagen, förklaringen och relativ styrka. **Skanna nu** hämtar en ny analys. Servern återanvänder serier i högst 15 minuter per instans.
4. **Automatisk bevakning** kontrollerar listan vid öppning och ungefär en gång i timmen medan fliken är synlig. Stängda flikar gör inga kontroller. Sidan har ingen nattlig serverkörning.
5. Aktivera **Aviseringar** för att få en lokal webbläsaravisering när en tidigare känd signal ändras. Stöd kräver webbläsarens tillstånd och kan saknas på mobil. Historiken visar den första signalen och därefter ändringar, högst 50 poster. Listan och historiken gäller aktuell webbläsare och adress.

Startsidan på **/** har kvar den tidigare enskilda analysen med Twelve Data. **/avanza.html** är den fristående lokala Avanza-listan. De har andra datakrav och delar inte lista med boten.

## Datakällor

- USA använder [Market Historys öppna dagsdata](https://getmarkethistory.com/docs/quickstart) med högst 100 observationer. Endast sökvägen `/api/v1/bars/stocks/us/{symbol}/1d` används, utan nyckel eller betalfunktion. Resultatet innehåller härledda signaler och indikatorer enligt [villkoren](https://getmarkethistory.com/terms/). Råserierna skickas aldrig till klienten. Jämförelsen är SPY eller, för SPY, QQQ. Kurserna är ojusterade och bolagshändelser kan påverka analysen.
- Svenska aktier via nätet kräver en egen behörig Twelve Data-nyckel för [Nasdaq Stockholm](https://twelvedata.com/exchanges/XSTO). Vid befintlig behörighet sätts **TWELVE_DATA_API_KEY** på servern för rätt Vercel-miljö. Lagra aldrig nycklar i klienten, git eller chatt. Skapa ett nytt bygge efter ändring. Boten kontrollerar symbol, XSTO och SEK. EWD från Market History är en USA-handlad Sverigefond i USD. EWD påverkas av valuta och senare stängning. Signalen beräknas först när jämförelsedagen är avslutad. EWD följer inte exakt ett svenskt börsindex.
- Boten använder bara dagar före dagens lokala börsdatum. Fördröjd leverans, kalenderavvikelser och avbrott kan ge uteblivna signaler. En äldre nätserie än fyra kalenderdagar, ogiltiga värden eller en stor öppningsrörelse (minst 45 %) i de senaste 30 observationerna stoppar analysen. Den senare regeln kan även stoppa stora verkliga rörelser. Kontroll av alla börshelger, splitar och andra bolagshändelser saknas.
- Välj **CSV** för historisk analys utan leverantör. Filen skickas för beräkning till samma Vercel-projekt. Applikationen sparar varken filen eller resultaten i den löpande historiken. Ange endast kursuppgifter. Återgå med **Till bevakning**.

### Format för CSV

```csv
symbol,date,open,high,low,close,volume,index_close
```

UTF-8, komma eller semikolon. Semikolon tillåter decimalkomma. Minst 30 avslutade handelsdagar per symbol. En rad per datum i formatet ÅÅÅÅ-MM-DD. Max åtta symboler, 500 rader per symbol och 200 kB. Använd jämförbara, konsekvent justerade priser och samma index för hela serien. Marknaden väljs i formuläret. Importörens uppgifter om marknaden och kurserna kan inte verifieras mot en börs. Inga CSV-resultat ger automatiska aviseringar.

## Signalregler

Volym och motstånd beräknas på de 20 föregående gemensamma handelsdagarna utan aktuell stapel. Relativ styrka är aktiens avkastning minus jämförelsens avkastning över 20 dagar i procentenheter. Diagrammet visar upp till 30 rullande värden.

| Signal | Regel |
| --- | --- |
| Utbrott | Stängning över tidigare högsta, högst 10 % över, minst 1,5 gånger snittvolymen och positiv relativ styrka |
| Nära utbrott | Från 5 % under motståndet till och med nivån |
| För sent | Mer än 10 % över föregående motstånd |
| Återfall | Första stängningen efter ett bekräftat utbrott är på eller under den ursprungliga nivån |
| Avvakta | Övriga analyserbara lägen |

Riskavståndet mäts från stängningen till den lägre av de senaste fem föregående dagarnas lägsta och stängning minus genomsnittligt dagligt spann. 2R visar dubbla avståndet i procent som räkneexempel. Det finns ingen prognos, träffsäkerhet, nyhetsbevakning eller utlovad avkastning. Spread, avgifter och likviditet ingår inte.

## Tester och API

Python 3.11 eller senare med tidszonsdata. Produktionskoden använder bara standardbiblioteket. Chromium-testet behöver Playwright och en webbläsare.

```sh
python -m unittest discover -s tests -v
node --check web/bot.js
python -m pip install playwright==1.55.0
python -m playwright install chromium
python scripts/check_bot_ui.py
```

Webbläsartesterna använder testserier lokalt och gör inga leverantörsanrop. Källorna kan kontrolleras separat med **GET /api/bot?symbol=US:NVDA**. **GET /api/bot** rapporterar konfiguration utan hemliga värden. **POST /api/bot** tar JSON med antingen `{"symbols":["US:NVDA","SE:INVE.B"]}` eller `{"market":"SE","csv":"..."}`. En symbol med fel får en felkod och saknar signal. Felaktiga indata avvisas innan hämtning.

Den tidigare kommandoradsmotorn kan köras med `python -m kursraket.engine --input examples/prices.csv --output signals.json`. Exempelfilen är syntetisk och läses aldrig av webbappen. Innan bredare drift behövs bland annat åtkomstkontroll, gemensam anropsbegränsning, granskning av datavillkor och historiska tester utanför träningsperioden.
