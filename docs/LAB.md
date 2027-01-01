# Harvey Lab: wat werkt, wat is getest, wat ontbreekt

1 januari 2027

Harvey Lab is een apart programma (`START_LAB.bat`) met een eigen database. Het kan geen orders versturen: elke orderfunctie van MT5 is geblokkeerd. De bestaande Harvey (`copier.py`, `dag.py`) is niet gewijzigd.

## Wat werkt

| Onderdeel | Wat het doet | Bewijs |
|---|---|---|
| Register | 180 eerdere resultaten en alle nieuwe ideeën, met REJECTED, INCONCLUSIVE, DATA_MISSING of VALIDATED. Een verworpen idee komt pas terug na 90 dagen nieuwe koersen | test |
| Scanner | koersen en spreads per minuut, elk kwartier trend, volatiliteit, liquiditeit, sessie en 13 kenmerken, met bron- en ontvangsttijd | naspelen; op de laptop verbonden met MT5, prijzen en bronnen komen binnen. Een kwartierscan op een open markt volgt maandag 4 januari |
| Onderzoek | bedenkt ideeën, toetst ze voortschrijdend, bouwt voort op wat bijna werkte | 2.000 ideeën getest |
| Criticus | de 9 gevraagde controles; één "nee" of een ontbrekend verplicht gegeven blokkeert | 13 blokkades getest |
| Papertrading | bied/laat, spread, slippage, commissie, vertraging, stop, doel, meelopende stop, halve winstneming, gemiste orders | test |
| Afgewezen kansen | worden allemaal uitgerekend, met vier manieren van winst nemen naast elkaar | naspelen |
| Risico | 5% dagverlies inclusief open verlies en kosten, dollarblootstelling, gezamenlijk risico, oude koersen, extreme spread, noodstop, nooit hogere inzet | 15 tests |
| Dagrapport | alle gevraagde onderdelen, in `lab/rapporten`, kort op Telegram | naspelen |

VALIDATED kan alleen met minstens 30 papertrades van na het oordeel en een 95%-interval volledig boven nul.

## Wat het onderzoek vond

- **2.000 nieuwe ideeën, 0 gevalideerd.** 1.234 hadden genoeg trades. Daarvan waren er 279 winstgevend in de ontwikkelperiode, 134 daarna ook in de validatie en 65 ook in de eindtest. Telkens valt ongeveer de helft weg. Dat is wat je bij toeval verwacht. Die 65 oefenen mee met virtueel geld.
- **Grote bewegingen zijn deels te zien aankomen.** Vooraf zijn de volatiliteit, de range van het laatste uur en het aantal koerswijzigingen hoger. Er is dus eerder onrust dan stilte vooraf. Het model scoort 0,74 op de eindtest (0,5 is gokken).
- **Maar 92% van de alarmen is loos**, en meegaan met het alarm verloor na kosten op alle drie de markten.
- **De richting** is bijna niet te voorspellen: hoogstens 0,59, en alleen als je al weet dát er een grote beweging komt.
- **Nieuws:** een verrassing ten opzichte van de verwachting beweegt goud, euro en pond in de eerste 5 minuten duidelijk (samenhang 0,34 tot 0,42). In het uur daarna blijft er gemiddeld niets over. Wie na het cijfer instapt, is te laat.

Periode: 2015 tot oktober 2026, goud, EURUSD en GBPUSD; nieuws tot maart 2023.

## Eerste onderzoek op de laptop (1 januari, met de kluis)

- Zilver en USDJPY zijn nu ook op het handboek getest: 99 toetsen, 0 geslaagd. Het handboek staat daarmee op 250 toetsen.
- 1.500 eigen ideeën op vijf markten: 1.241 met genoeg trades, daarvan 147, 66 en 24 positief na elke volgende periode. 0 gevalideerd.
- Het alarm voor grote bewegingen scoort ook op vijf markten 0,74, met 91% loos alarm.
- **Gerekende kosten tegen echte kosten.** De broker gaf deze week een spread van 0,35 pip op EURUSD, 0,54 op GBPUSD, $0,28 op goud en $0,006 op zilver. Ik rekende voor valuta ongeveer het dubbele en voor zilver het vijfvoudige. Opnieuw gerekend met de lage kosten slaagt nog steeds geen enkele handboekregel. Correctie (fase 2): de gemiddelde spread bleek in de zomer en herfst juist lager; zie FASE2.md.

## Naspelen

Vier weken (14 september tot 9 oktober 2026) door dezelfde code als live: 2.080 kansen, 0 orders naar de broker. Afgewezen ideeën uit het register verloren gemiddeld 0,32R per trade na kosten. De 89 geaccepteerde papertrades stonden op +€50,70. **Dat is geen bewijs van winst:** die ideeën zijn gekozen met kennis van deze periode.

## Gevonden fouten, hersteld

- Dollarkenmerken werden geschaald met een gemiddelde dat ook de toekomst bevatte. De test "live = backtest" ving dat. Onderzoek daarna volledig opnieuw gedaan.
- Live en backtest geven nu dezelfde kenmerken op 958 momenten en dezelfde 537 handboeksignalen.

## Bronnen uit het handboek

- R4 (fixings), R6 (technische handel in valuta), R1 (steun/weerstand), R2 en R3 (nieuws): samenvattingen gelezen, niet de volledige artikels. Ze passen bij onze uitkomsten: patronen bestaan, maar R6 vindt na kosten geen extra rendement.
- R5 en R7 en de tien video's: niet bekeken.

## Wat ontbreekt

| Gegeven | Stand |
|---|---|
| Brent | niet bij deze broker; WTI wel |
| DXY | werkt: berekend met de officiële formule uit zes koersen. De broker heeft ook USDX |
| US02Y, US10Y, reële rente, VIX | werken als dagcijfer (FRED, één à twee dagen vertraagd); live niet bij deze broker |
| Echt beursvolume en orderboekdiepte | niet beschikbaar; aantal koerswijzigingen als vervanger |
| Historische verwachtingen na maart 2023 | ontbreekt; het lab bewaart ze vanaf nu zelf |
| Historische bied/laat | werkt vanaf 27 december 2026, elke nacht aangevuld |
| Onafhankelijke toekomstperiode | begint zodra het lab live draait |
