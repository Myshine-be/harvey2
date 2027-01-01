# Handboek FX-METALS-NL-1.0: uitslag

1 januari 2027 · alleen onderzoek, geen orders geplaatst

## Uitslag

**Geen enkele strategie uit het handboek is aantoonbaar winstgevend na kosten.** Ik deed 151 toetsen op goud, EURUSD en GBPUSD. Daarvan zijn er 127 gezakt en 24 onbeslist door te weinig trades. Geen enkele haalde de eindtest.

De reden is bij bijna elke regel dezelfde: vóór kosten ligt het resultaat rond nul, en daarna gaan de kosten eraf. Betere TP's lossen dat niet op, want er is bijna geen voordeel om te oogsten.

| Strategie | Trades | Vóór kosten | Kosten | Na kosten | Oordeel |
|---|---|---|---|---|---|
| A06 dollar vóór fixing | 14620 | +0,337 bp | 1,355 bp | **-1,018 bp** | gezakt |
| A06 omkering na fixing | 14622 | +0,176 bp | 1,355 bp | **-1,180 bp** | gezakt |
| A07 London breakout | 6536 | -0,015 R | 0,219 R | **-0,234 R** | gezakt |
| A08 Aziatische range | 6203 | -0,048 R | 0,253 R | **-0,301 R** | gezakt |
| A09 breakout + retest | 12152 | -0,012 R | 0,188 R | **-0,201 R** | gezakt |
| A10 trend pullback | 4935 | -0,027 R | 0,271 R | **-0,298 R** | gezakt |
| A11 mean reversion | 40 | -0,320 R | 0,181 R | **-0,501 R** | te weinig trades |
| A12 sweep binnen 2 candles | 21965 | -0,001 R | 0,095 R | **-0,096 R** | gezakt |
| A12 sweep zelfde candle | 33121 | -0,016 R | 0,156 R | **-0,172 R** | gezakt |
| B13 VWAP (tickvolume-proxy) | 111 | -0,090 R | 0,124 R | **-0,214 R** | te weinig trades |
| B14 fair value gap | 13088 | +0,015 R | 0,194 R | **-0,179 R** | gezakt |
| ICT change of character | 4085 | -0,011 R | 0,214 R | **-0,225 R** | gezakt |
| ICT order block | 2853 | -0,013 R | 0,138 R | **-0,151 R** | gezakt |
| S01 trendvervolg | 4241 | -0,027 R | 0,204 R | **-0,231 R** | gezakt |
| S02 steun/weerstand | 32365 | -0,016 R | 0,187 R | **-0,204 R** | gezakt |
| S03 nieuwsmomentum (NFP) | 241 | +0,068 R | 0,182 R | **-0,113 R** | gezakt, deels te weinig trades |
| S04 S01 + dollarfilter | 1155 | -0,008 R | 0,253 R | **-0,262 R** | gezakt |
| S05 A07 alleen met trend | 1811 | +0,026 R | 0,219 R | **-0,193 R** | gezakt |
| S05 S02 alleen in range | 226 | -0,109 R | 0,183 R | **-0,293 R** | gezakt, deels te weinig trades |

R = de afstand tot de stop (1R is één verlies). bp = honderdste procent. Gemiddelden per trade, ontwikkeling en validatie samen, gewogen over de markten.

**Twee zwakke sporen, allebei te klein om te handelen**

- Fair value gap op EURUSD: 0,56 bp vóór kosten, kosten 0,72 bp. Beter dan toeval (t 3,0), maar bij 151 toetsen verwacht je zo'n uitschieter soms ook door geluk.
- De dollar wordt iets sterker in het uur vóór een fixing (EURUSD): 0,47 bp vóór kosten, kosten 1,19 bp. Dat past bij bron R4.

## Wat getest is

- **Koersen:** vijfminutencandles van je broker, 5 januari 2015 tot 9 oktober 2026, 2,58 miljoen stuks.
- **Periodes:** ontwikkeling tot 25-01-2022, validatie tot 02-06-2024, daarna de eindtest. Een strategie mocht pas naar de eindtest als de eerste twee winst gaven.
- **Kosten per rondje:** goud $0,30, EURUSD 0,8 pip, GBPUSD 1,2 pip. Rond nieuws en de Tokio-fixing driemaal zoveel.
- **Drie uitgangen:** na 1 uur, stop met 2R-doel binnen 1 uur, en stop met 2R-doel tot het einde van de dag.
- **Controle op toeval:** elk signaal naast willekeurige instappen op hetzelfde tijdstip, en een Holm-correctie voor het aantal toetsen.
- **Controle op de testbank:** een ingebouwd voordeel werd gevonden (t 4,6), kop-of-munt niet (t 0,8). Geen regel keek vooruit.

## Per hoofdstuk

| Hoofdstuk | Had Harvey al | Nieuw gebouwd | Ontbreekt nog |
|---|---|---|---|
| 01 Opdracht | demo-slot, logboek | aparte onderzoeksmodus zonder orders | |
| 02 Prijs lezen | bied/laat, pips, lotgrootte | | commissie apart vastleggen |
| 03 Wat kon je weten | kluis, controle op oude koersen | UTC met zomertijd, gemiste kansen geteld | ontvangsttijd van elke koers, echte biedt/laat-historie |
| 04 Marktstructuur | ATR, trendfilters | swings, trend/range/onbekend, buffer | liquiditeit en volatiliteitspercentiel |
| 05 Nieuws en samenhang | nieuwskalender, rentes | banencijfers op datum | verwachting tegenover uitkomst (historisch), DXY, reële rente |
| 06 Strategieën | 238 eigen regels | 14 onderdelen plus 2 ICT-regels | beursvolume voor echte VWAP |
| 07 Risico | risico per trade, dagstop, noodrem | | totale dollarblootstelling begrenzen |
| 08 Eerlijk leren | auditor, onbekende periode | 60/20/20, Holm, 1,5x kosten | voortschrijdende test en alternatieve vermogenspaden |
| 09 Eerste proef | | volledig uitgevoerd | |
| 10 Scanformaat | beslissingslogboek | | exact het JSON-formaat |
| 11 Begripstoets | | 12 van 12 goed, als automatische test | |
| 12 Bronnen | | | video's en artikels niet bekeken voor deze test |

## Hoofdstuk 09: vorige dagbodem tegen een willekeurige grens

De echte dagbodem was op geen enkele markt duidelijk beter dan een willekeurige grens, en beide verloren na kosten.

| Markt | Trades echt / willekeurig | Na 1 uur echt | Na 1 uur willekeurig | t van het verschil |
|---|---|---|---|---|
| XAUUSD | 475 / 520 | -3,30 bp | -2,68 bp | -0,3 |
| EURUSD | 539 / 623 | -1,22 bp | -1,05 bp | -0,0 |
| GBPUSD | 556 / 601 | -0,70 bp | -1,58 bp | +1,1 |

## Wat je moet weten

- **Zilver is niet getest.** Die koersen staan alleen in de kluis op je laptop. `HANDBOEK_TEST.bat` test ze daar.
- **Range-regels (A11, B13 en S05 met S02)** kwamen bijna niet voor: de strenge definitie uit het handboek geldt maar 0,4% van de tijd. Dat is geen bewijs voor of tegen.
- **Nieuws (S03)** is alleen op banencijfers getest, zonder splitsing naar meevaller of tegenvaller. Juli en de Amerikaanse shutdown zijn weggelaten.
- **VWAP** rekent met het aantal koerswijzigingen van de broker, niet met echt beursvolume. **S04** gebruikt EURUSD als vervanger voor DXY.
- **Eigen keuzes waar het handboek niets vastlegt:** signalen van 06:00 tot 19:00 UTC, de instap bij B14 en het order block, en de nieuwsdrempel van een halve ATR.
- **Eindtest:** mijn eerste uitdraai telde de eindperiode mee in de kolom "vóór kosten". Ik heb dat hersteld. Het veranderde geen enkel oordeel, maar die periode is dus niet volledig ongezien.

## Alle toetsen

De variant met stop en 2R-doel binnen 1 uur staat in het resultatenbestand. Die zakte overal, of had te weinig trades.

| Strategie | Markt | Uitgang | Trades | Vóór kosten | Kosten | Ontwikkeling netto | Validatie netto | Winst | Profit factor | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| A06 dollar vóór fixing | EURUSD | 1 uur (bp) | 7309 | +0,473 | 1,191 | -0,674 (t -4,3) | -0,852 (t -3,0) | 45% | 0,85 | REJECTED |
| A06 dollar vóór fixing | GBPUSD | 1 uur (bp) | 7311 | +0,202 | 1,520 | -1,267 (t -6,8) | -1,467 (t -4,4) | 42% | 0,76 | REJECTED |
| A06 omkering na fixing | EURUSD | 1 uur (bp) | 7310 | +0,330 | 1,191 | -0,763 (t -4,2) | -1,156 (t -3,1) | 45% | 0,83 | REJECTED |
| A06 omkering na fixing | GBPUSD | 1 uur (bp) | 7312 | +0,021 | 1,519 | -1,523 (t -9,2) | -1,423 (t -3,4) | 41% | 0,70 | REJECTED |
| A07 London breakout | XAUUSD | 1 uur (bp) | 2106 | +0,150 | 2,015 | -2,047 (t -5,3) | -1,344 (t -1,9) | 39% | 0,69 | REJECTED |
| A07 London breakout | EURUSD | 1 uur (bp) | 2190 | -0,229 | 0,716 | -0,789 (t -2,8) | -1,399 (t -2,9) | 46% | 0,83 | REJECTED |
| A07 London breakout | GBPUSD | 1 uur (bp) | 2240 | -0,170 | 0,914 | -1,138 (t -2,9) | -0,925 (t -1,5) | 46% | 0,82 | REJECTED |
| A07 London breakout | XAUUSD | dagtrade (R) | 2106 | -0,021 | 0,307 | -0,327 (t -9,1) | -0,333 (t -5,6) | 33% | 0,63 | REJECTED |
| A07 London breakout | EURUSD | dagtrade (R) | 2190 | -0,018 | 0,172 | -0,186 (t -5,3) | -0,203 (t -3,4) | 33% | 0,76 | REJECTED |
| A07 London breakout | GBPUSD | dagtrade (R) | 2240 | -0,006 | 0,183 | -0,204 (t -6,0) | -0,141 (t -2,3) | 33% | 0,74 | REJECTED |
| A08 Aziatische range | XAUUSD | 1 uur (bp) | 1797 | +0,255 | 2,018 | -2,189 (t -4,9) | -0,550 (t -0,7) | 39% | 0,67 | REJECTED |
| A08 Aziatische range | EURUSD | 1 uur (bp) | 2170 | -0,721 | 0,715 | -1,340 (t -4,7) | -1,725 (t -2,7) | 44% | 0,72 | REJECTED |
| A08 Aziatische range | GBPUSD | 1 uur (bp) | 2239 | -0,648 | 0,912 | -1,560 (t -4,5) | -1,562 (t -2,3) | 45% | 0,74 | REJECTED |
| A08 Aziatische range | XAUUSD | dagtrade (R) | 1796 | -0,016 | 0,320 | -0,364 (t -9,4) | -0,259 (t -3,9) | 33% | 0,60 | REJECTED |
| A08 Aziatische range | EURUSD | dagtrade (R) | 2169 | -0,062 | 0,220 | -0,278 (t -8,0) | -0,297 (t -5,0) | 32% | 0,67 | REJECTED |
| A08 Aziatische range | GBPUSD | dagtrade (R) | 2238 | -0,060 | 0,230 | -0,285 (t -8,3) | -0,308 (t -5,2) | 32% | 0,66 | REJECTED |
| A09 breakout + retest | XAUUSD | 1 uur (bp) | 3883 | -0,443 | 1,963 | -2,918 (t -6,5) | -1,151 (t -1,6) | 41% | 0,67 | REJECTED |
| A09 breakout + retest | EURUSD | 1 uur (bp) | 3859 | -0,221 | 0,717 | -0,999 (t -4,2) | -0,758 (t -1,8) | 45% | 0,80 | REJECTED |
| A09 breakout + retest | GBPUSD | 1 uur (bp) | 4416 | -0,200 | 0,915 | -1,064 (t -3,8) | -1,260 (t -2,1) | 45% | 0,82 | REJECTED |
| A09 breakout + retest | XAUUSD | dagtrade (R) | 3881 | +0,001 | 0,247 | -0,263 (t -9,4) | -0,206 (t -4,7) | 35% | 0,68 | REJECTED |
| A09 breakout + retest | EURUSD | dagtrade (R) | 3857 | -0,034 | 0,158 | -0,196 (t -7,3) | -0,183 (t -3,9) | 33% | 0,74 | REJECTED |
| A09 breakout + retest | GBPUSD | dagtrade (R) | 4414 | -0,005 | 0,163 | -0,128 (t -5,0) | -0,277 (t -6,6) | 35% | 0,83 | REJECTED |
| A10 trend pullback | XAUUSD | 1 uur (bp) | 1756 | -0,595 | 2,027 | -2,986 (t -5,4) | -1,504 (t -1,7) | 41% | 0,64 | REJECTED |
| A10 trend pullback | EURUSD | 1 uur (bp) | 1607 | -0,070 | 0,716 | -1,013 (t -2,6) | -0,076 (t -0,1) | 45% | 0,80 | REJECTED |
| A10 trend pullback | GBPUSD | 1 uur (bp) | 1577 | +0,102 | 0,914 | -0,601 (t -1,3) | -1,412 (t -1,8) | 45% | 0,89 | REJECTED |
| A10 trend pullback | XAUUSD | dagtrade (R) | 1756 | -0,023 | 0,336 | -0,382 (t -9,9) | -0,289 (t -4,2) | 33% | 0,57 | REJECTED |
| A10 trend pullback | EURUSD | dagtrade (R) | 1604 | -0,050 | 0,228 | -0,270 (t -6,8) | -0,307 (t -4,3) | 33% | 0,67 | REJECTED |
| A10 trend pullback | GBPUSD | dagtrade (R) | 1575 | -0,006 | 0,243 | -0,251 (t -6,1) | -0,245 (t -3,5) | 33% | 0,69 | REJECTED |
| A11 mean reversion | XAUUSD | 1 uur (bp) | 13 | -0,972 | 1,881 | -5,004 (t -0,8) | +4,319 (t +0,4) | 50% | 0,49 | INCONCLUSIVE |
| A11 mean reversion | EURUSD | 1 uur (bp) | 12 | +0,598 | 0,724 | -4,289 (t -1,6) | +5,703 (t +0,9) | 43% | 0,10 | INCONCLUSIVE |
| A11 mean reversion | GBPUSD | 1 uur (bp) | 15 | -5,906 | 0,928 | -10,074 (t -4,4) | -1,974 (t -0,6) | 11% | 0,03 | INCONCLUSIVE |
| A11 mean reversion | XAUUSD | dagtrade (R) | 13 | -0,051 | 0,227 | -0,474 (t -1,2) | +0,378 (t +0,4) | 30% | 0,44 | INCONCLUSIVE |
| A11 mean reversion | EURUSD | dagtrade (R) | 12 | -0,183 | 0,164 | -0,404 (t -0,8) | -0,267 (t -0,5) | 29% | 0,54 | INCONCLUSIVE |
| A11 mean reversion | GBPUSD | dagtrade (R) | 15 | -0,664 | 0,155 | -1,170 (t -46,4) | -0,293 (t -0,6) | 0% | 0,00 | INCONCLUSIVE |
| A12 sweep binnen 2 candles | XAUUSD | 1 uur (bp) | 6593 | +0,202 | 1,956 | -2,163 (t -6,4) | -0,796 (t -1,4) | 43% | 0,76 | REJECTED |
| A12 sweep binnen 2 candles | EURUSD | 1 uur (bp) | 7187 | -0,327 | 0,716 | -0,962 (t -5,6) | -1,273 (t -3,9) | 45% | 0,82 | REJECTED |
| A12 sweep binnen 2 candles | GBPUSD | 1 uur (bp) | 8189 | -0,290 | 0,914 | -1,064 (t -5,7) | -1,603 (t -4,8) | 46% | 0,82 | REJECTED |
| A12 sweep binnen 2 candles | XAUUSD | dagtrade (R) | 6592 | +0,027 | 0,129 | -0,112 (t -5,7) | -0,082 (t -2,5) | 38% | 0,83 | REJECTED |
| A12 sweep binnen 2 candles | EURUSD | dagtrade (R) | 7187 | -0,026 | 0,078 | -0,104 (t -5,6) | -0,105 (t -3,4) | 36% | 0,84 | REJECTED |
| A12 sweep binnen 2 candles | GBPUSD | dagtrade (R) | 8186 | -0,002 | 0,083 | -0,059 (t -3,3) | -0,159 (t -5,6) | 37% | 0,91 | REJECTED |
| A12 sweep zelfde candle | XAUUSD | 1 uur (bp) | 10522 | -0,454 | 1,971 | -2,687 (t -8,7) | -1,775 (t -3,8) | 44% | 0,72 | REJECTED |
| A12 sweep zelfde candle | EURUSD | 1 uur (bp) | 10673 | -0,428 | 0,716 | -1,099 (t -6,5) | -1,278 (t -4,5) | 47% | 0,80 | REJECTED |
| A12 sweep zelfde candle | GBPUSD | 1 uur (bp) | 11937 | -0,428 | 0,913 | -1,198 (t -6,6) | -1,774 (t -4,7) | 46% | 0,81 | REJECTED |
| A12 sweep zelfde candle | XAUUSD | dagtrade (R) | 10520 | -0,011 | 0,207 | -0,232 (t -13,8) | -0,181 (t -7,0) | 34% | 0,70 | REJECTED |
| A12 sweep zelfde candle | EURUSD | dagtrade (R) | 10670 | -0,025 | 0,127 | -0,151 (t -9,3) | -0,155 (t -5,7) | 34% | 0,79 | REJECTED |
| A12 sweep zelfde candle | GBPUSD | dagtrade (R) | 11931 | -0,013 | 0,137 | -0,147 (t -9,2) | -0,161 (t -6,0) | 34% | 0,80 | REJECTED |
| B13 VWAP (tickvolume-proxy) | XAUUSD | 1 uur (bp) | 36 | +0,239 | 1,949 | -3,964 (t -0,9) | +7,628 (t +2,5) | 31% | 0,59 | INCONCLUSIVE |
| B13 VWAP (tickvolume-proxy) | EURUSD | 1 uur (bp) | 38 | -1,317 | 0,718 | -2,087 (t -0,7) | -1,869 (t -0,3) | 59% | 0,63 | INCONCLUSIVE |
| B13 VWAP (tickvolume-proxy) | GBPUSD | 1 uur (bp) | 38 | -0,715 | 0,909 | -1,464 (t -0,7) | -2,221 (t -0,8) | 47% | 0,69 | INCONCLUSIVE |
| B13 VWAP (tickvolume-proxy) | XAUUSD | dagtrade (R) | 35 | -0,059 | 0,154 | -0,331 (t -2,4) | +0,360 (t +1,1) | 48% | 0,33 | INCONCLUSIVE |
| B13 VWAP (tickvolume-proxy) | EURUSD | dagtrade (R) | 38 | +0,024 | 0,100 | +0,029 (t +0,2) | -0,415 (t -1,4) | 69% | 1,10 | INCONCLUSIVE |
| B13 VWAP (tickvolume-proxy) | GBPUSD | dagtrade (R) | 38 | -0,233 | 0,119 | -0,272 (t -1,8) | -0,654 (t -3,0) | 47% | 0,48 | INCONCLUSIVE |
| B14 fair value gap | XAUUSD | 1 uur (bp) | 4312 | +0,434 | 2,026 | -1,548 (t -4,8) | -1,723 (t -2,8) | 43% | 0,78 | REJECTED |
| B14 fair value gap | EURUSD | 1 uur (bp) | 4373 | +0,558 | 0,715 | -0,250 (t -1,2) | +0,121 (t +0,3) | 49% | 0,94 | REJECTED |
| B14 fair value gap | GBPUSD | 1 uur (bp) | 4408 | +0,290 | 0,913 | -0,795 (t -3,3) | -0,115 (t -0,3) | 47% | 0,86 | REJECTED |
| B14 fair value gap | XAUUSD | dagtrade (R) | 4311 | +0,017 | 0,250 | -0,247 (t -10,1) | -0,191 (t -4,5) | 35% | 0,70 | REJECTED |
| B14 fair value gap | EURUSD | dagtrade (R) | 4371 | +0,024 | 0,160 | -0,145 (t -6,1) | -0,108 (t -2,6) | 35% | 0,81 | REJECTED |
| B14 fair value gap | GBPUSD | dagtrade (R) | 4406 | +0,004 | 0,172 | -0,161 (t -6,6) | -0,186 (t -4,5) | 35% | 0,79 | REJECTED |
| ICT change of character | XAUUSD | 1 uur (bp) | 1304 | -0,005 | 2,028 | -2,838 (t -3,7) | +0,305 (t +0,2) | 40% | 0,69 | REJECTED |
| ICT change of character | EURUSD | 1 uur (bp) | 1399 | -0,165 | 0,715 | -0,695 (t -1,8) | -1,411 (t -1,8) | 46% | 0,85 | REJECTED |
| ICT change of character | GBPUSD | 1 uur (bp) | 1383 | -0,445 | 0,909 | -1,251 (t -2,6) | -1,672 (t -1,7) | 46% | 0,80 | REJECTED |
| ICT change of character | XAUUSD | dagtrade (R) | 1304 | +0,017 | 0,274 | -0,301 (t -6,7) | -0,129 (t -1,7) | 34% | 0,64 | REJECTED |
| ICT change of character | EURUSD | dagtrade (R) | 1398 | -0,033 | 0,178 | -0,185 (t -4,2) | -0,286 (t -4,0) | 34% | 0,76 | REJECTED |
| ICT change of character | GBPUSD | dagtrade (R) | 1383 | -0,016 | 0,194 | -0,246 (t -5,8) | -0,099 (t -1,3) | 32% | 0,69 | REJECTED |
| ICT order block | XAUUSD | 1 uur (bp) | 833 | -1,065 | 2,022 | -3,775 (t -4,3) | -0,992 (t -0,5) | 40% | 0,60 | REJECTED |
| ICT order block | EURUSD | 1 uur (bp) | 997 | +0,023 | 0,714 | -0,774 (t -1,5) | -0,433 (t -0,4) | 49% | 0,85 | REJECTED |
| ICT order block | GBPUSD | 1 uur (bp) | 1024 | -0,399 | 0,907 | -0,878 (t -1,6) | -2,695 (t -2,9) | 49% | 0,85 | REJECTED |
| ICT order block | XAUUSD | dagtrade (R) | 833 | -0,048 | 0,185 | -0,288 (t -5,5) | -0,068 (t -0,7) | 33% | 0,63 | REJECTED |
| ICT order block | EURUSD | dagtrade (R) | 997 | +0,026 | 0,108 | -0,113 (t -2,3) | +0,016 (t +0,2) | 35% | 0,84 | REJECTED |
| ICT order block | GBPUSD | dagtrade (R) | 1023 | -0,022 | 0,128 | -0,101 (t -2,1) | -0,309 (t -3,7) | 36% | 0,85 | REJECTED |
| S01 trendvervolg | XAUUSD | 1 uur (bp) | 1401 | -0,513 | 2,029 | -2,656 (t -3,7) | -2,204 (t -1,4) | 42% | 0,72 | REJECTED |
| S01 trendvervolg | EURUSD | 1 uur (bp) | 1422 | -0,615 | 0,715 | -1,257 (t -3,0) | -1,556 (t -2,0) | 45% | 0,77 | REJECTED |
| S01 trendvervolg | GBPUSD | 1 uur (bp) | 1419 | -0,153 | 0,914 | -0,778 (t -1,7) | -1,883 (t -1,8) | 45% | 0,86 | REJECTED |
| S01 trendvervolg | XAUUSD | dagtrade (R) | 1401 | -0,004 | 0,257 | -0,265 (t -6,0) | -0,251 (t -3,3) | 34% | 0,68 | REJECTED |
| S01 trendvervolg | EURUSD | dagtrade (R) | 1422 | -0,075 | 0,168 | -0,220 (t -5,4) | -0,317 (t -4,2) | 33% | 0,72 | REJECTED |
| S01 trendvervolg | GBPUSD | dagtrade (R) | 1418 | -0,001 | 0,187 | -0,175 (t -4,1) | -0,227 (t -3,2) | 35% | 0,77 | REJECTED |
| S02 steun/weerstand | XAUUSD | 1 uur (bp) | 10120 | -0,408 | 1,962 | -2,493 (t -9,9) | -2,069 (t -4,8) | 44% | 0,71 | REJECTED |
| S02 steun/weerstand | EURUSD | 1 uur (bp) | 10397 | -0,235 | 0,716 | -1,034 (t -6,8) | -0,707 (t -2,5) | 46% | 0,79 | REJECTED |
| S02 steun/weerstand | GBPUSD | 1 uur (bp) | 11857 | -0,295 | 0,914 | -1,298 (t -8,3) | -0,957 (t -2,9) | 45% | 0,79 | REJECTED |
| S02 steun/weerstand | XAUUSD | dagtrade (R) | 10117 | -0,004 | 0,245 | -0,272 (t -16,3) | -0,193 (t -7,6) | 34% | 0,67 | REJECTED |
| S02 steun/weerstand | EURUSD | dagtrade (R) | 10396 | -0,029 | 0,157 | -0,194 (t -11,9) | -0,165 (t -5,6) | 33% | 0,75 | REJECTED |
| S02 steun/weerstand | GBPUSD | dagtrade (R) | 11852 | -0,016 | 0,164 | -0,184 (t -12,0) | -0,169 (t -6,6) | 34% | 0,76 | REJECTED |
| S03 nieuwsmomentum (NFP) | XAUUSD | 1 uur (bp) | 85 | +2,601 | 6,118 | -3,252 (t -0,6) | -4,274 (t -0,4) | 43% | 0,83 | REJECTED |
| S03 nieuwsmomentum (NFP) | EURUSD | 1 uur (bp) | 82 | -0,397 | 2,143 | -2,228 (t -0,8) | -3,392 (t -0,7) | 47% | 0,76 | REJECTED |
| S03 nieuwsmomentum (NFP) | GBPUSD | 1 uur (bp) | 74 | +0,123 | 2,722 | -0,311 (t -0,1) | -8,006 (t -1,5) | 48% | 0,97 | INCONCLUSIVE |
| S03 nieuwsmomentum (NFP) | XAUUSD | dagtrade (R) | 85 | +0,182 | 0,215 | -0,001 (t -0,0) | -0,124 (t -0,5) | 48% | 1,00 | REJECTED |
| S03 nieuwsmomentum (NFP) | EURUSD | dagtrade (R) | 82 | +0,004 | 0,155 | -0,106 (t -0,7) | -0,275 (t -1,1) | 43% | 0,83 | REJECTED |
| S03 nieuwsmomentum (NFP) | GBPUSD | dagtrade (R) | 74 | +0,009 | 0,173 | -0,057 (t -0,3) | -0,416 (t -1,8) | 46% | 0,90 | INCONCLUSIVE |
| S04 S01 + dollarfilter | XAUUSD | 1 uur (bp) | 1155 | -0,807 | 2,033 | -2,594 (t -3,2) | -3,556 (t -2,3) | 42% | 0,73 | REJECTED |
| S04 S01 + dollarfilter | XAUUSD | dagtrade (R) | 1155 | -0,008 | 0,253 | -0,256 (t -5,3) | -0,279 (t -3,4) | 35% | 0,69 | REJECTED |
| S05 A07 alleen met trend | XAUUSD | 1 uur (bp) | 593 | +1,353 | 2,004 | -1,024 (t -1,3) | +0,432 (t +0,3) | 42% | 0,84 | REJECTED |
| S05 A07 alleen met trend | EURUSD | 1 uur (bp) | 591 | +0,320 | 0,717 | -0,294 (t -0,5) | -0,686 (t -0,8) | 47% | 0,93 | REJECTED |
| S05 A07 alleen met trend | GBPUSD | 1 uur (bp) | 627 | -0,017 | 0,914 | -1,344 (t -1,7) | +0,297 (t +0,2) | 45% | 0,80 | REJECTED |
| S05 A07 alleen met trend | XAUUSD | dagtrade (R) | 593 | +0,075 | 0,302 | -0,186 (t -2,7) | -0,349 (t -3,1) | 38% | 0,77 | REJECTED |
| S05 A07 alleen met trend | EURUSD | dagtrade (R) | 591 | +0,031 | 0,174 | -0,116 (t -1,7) | -0,221 (t -2,0) | 36% | 0,85 | REJECTED |
| S05 A07 alleen met trend | GBPUSD | dagtrade (R) | 627 | -0,024 | 0,182 | -0,243 (t -3,8) | -0,093 (t -0,8) | 31% | 0,70 | REJECTED |
| S05 S02 alleen in range | XAUUSD | 1 uur (bp) | 75 | +3,550 | 1,938 | +3,599 (t +0,9) | -4,681 (t -1,1) | 54% | 1,60 | REJECTED |
| S05 S02 alleen in range | EURUSD | 1 uur (bp) | 68 | +0,102 | 0,725 | -3,296 (t -1,8) | +3,696 (t +1,5) | 38% | 0,50 | INCONCLUSIVE |
| S05 S02 alleen in range | GBPUSD | 1 uur (bp) | 83 | -2,309 | 0,907 | -3,955 (t -2,4) | -0,889 (t -0,3) | 33% | 0,41 | REJECTED |
| S05 S02 alleen in range | XAUUSD | dagtrade (R) | 75 | -0,119 | 0,232 | -0,299 (t -1,5) | -0,515 (t -1,9) | 33% | 0,64 | REJECTED |
| S05 S02 alleen in range | EURUSD | dagtrade (R) | 68 | -0,069 | 0,149 | -0,445 (t -2,7) | +0,147 (t +0,5) | 24% | 0,48 | INCONCLUSIVE |
| S05 S02 alleen in range | GBPUSD | dagtrade (R) | 83 | -0,134 | 0,166 | -0,344 (t -2,1) | -0,163 (t -0,6) | 30% | 0,57 | REJECTED |
