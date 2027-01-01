# Ideeëncatalogus Harvey

Elk idee dat getest werd, met de uitkomst. Een idee dat hier als **gezakt** staat, stellen we niet opnieuw voor, tenzij er een nieuwe reden is. Die reden schrijf je er dan bij.

Werkwijze: de regels worden vooraf vastgelegd en kosten tellen altijd mee. Er wordt getest met walk-forward of met de kluis (2023–nu). Een signaalgroep testen we alleen live.

| # | Datum | Idee | Data | Uitkomst | Oordeel |
|---|---|---|---|---|---|
| 1 | 09-10-2026 | H4 Donchian-breakout + EMA200 + ATR-trailing | 6 markten 2014–26 | +0,6%/jaar, walk-forward −14,7% | gezakt |
| 2 | 10-10 | 12-maanden momentum (TSMOM) | 6 markten | Sharpe 0,02 | gezakt |
| 3 | 10-10 | TSMOM breed | 23–25 markten | Sharpe 0,19, 2e helft vlak | gezakt |
| 4 | 11-10 | Faber 10-maandenregel | S&P500 + DAX | 2,9%/jaar vs kopen-en-houden 8,1% | gezakt |
| 5 | 11-10 | Mechanische SMC (Azië-range sweep + break of structure) | goud M5 2015–26 | 1.001 trades, −0,10R, PF 0,82; ook DAX/Dow/EURUSD/GBPUSD negatief | gezakt |
| 6 | 11-10 | Opening range breakout | Dow/DAX | −0,05R | gezakt |
| 7 | 11-10 | Maandwissel-effect | indexen | niet beter dan toeval | gezakt |
| 8 | 11-10 | Kopiëren SMC ANALYSIS GOLD (audit van de geschiedenis) | 399 calls | +0,19R, maar 35% van de berichten gewist (rode vlag) | alleen live te bewijzen → live test |
| 9 | 13-10 | Break-even na TP1 / TP2 / op de geposte prijs | 399 calls | geen BE +0,189R is beter dan alle varianten | BE uit |
| 10 | 13-10 | Kopiëren DIGITAL ASSET CLUB (crypto) | export | 99,5% van de berichten gewist | onbruikbaar |
| 11 | 14-10 | Kopiëren GOLD FX TRADER (audit) | 220 calls | +0,18R (t 4,7), 21% gewist | alleen live te bewijzen → live sinds 26-10 |
| 12 | 15-10 | VIP-calls van SMC kopiëren | live, vooruit | pas oordeel na ≥30 verse calls | loopt (logt alleen) |
| 13 | 18-10 | Dip kopen + klein vast doel | goud M5 2015–26, 18 varianten | zonder stop: rekening leeg bij hefboom 10/30; met stop: verlies na kosten | gezakt |
| 14 | 12–22-10 | SMC ANALYSIS GOLD live (demo) | 18 calls | −€55,90, −0,09R; de 4 gewiste calls = −€157 | loopt (oordeel na 100 calls) |
| 15 | — | Range-trading, dubbele bodem, strategie-wisselaar, martingale, grid, averaging down, hoge hefboom | — | afgewezen zonder test: kansloos of te gevaarlijk | afgewezen |
| 16 | 07-12-2026 | Nieuwspauze (30 min voor/na zwaar USD-nieuws) | live, vooruit | overgeslagen calls worden gelogd; meten met M5-data | loopt |
| 17 | 07-12-2026 | "ZIT UIT" (call > 2,5% of samen > 6% risico → overslaan) | live, vooruit | historisch zou geen enkele call zijn overgeslagen (max 2,1%) | veiligheidsregel |
| 18 | 14-12-2026 | **Tijdmachine** als voorspeller (10.000 replays van 24 u uit de eigen M5-koersen van de laatste 60 dagen; idee van day-trader-skill) | 619 historische calls (399 SMC + 220 GOLD FX), 2025-08 → 2026-10 | calls met verwacht > 0: echt +0,30R; ≤ 0: echt +0,13R; verschil +0,175R (Welch t 2,53), positief in beide helften (+0,10 / +0,22); rangcorrelatie +0,21; netjes oplopend per vijfde | **vooraf-criterium gehaald**, maar de geschiedenis is te mooi (gewiste verliezers) → eerst live in schaduw (≥ 30 calls), filter staat UIT |
| 19 | 14-12-2026 | Day-trader-skill: opening-range-breakout-scanner, entry-timer, earnings-analist, Pelosi-tracker, broker met "ja" per order | — | ORB al gezakt (#6); de rest is voor Amerikaanse aandelen of botst met Mo's wens dat Harvey zelfstandig handelt | niet overgenomen |
| 20 | 14-12-2026 | Risicocontrole als checklist per call (idee van trader-risk) | — | alleen transparantie: elke melding toont stop, risico %, totaal %, nieuws, dagstop-ruimte, R:R | ingebouwd (info) |
| 21 | 14-12-2026 | **Flexx-zones** (video @flexxtrades_): break of structure → terugtest van de demand/supply-zone → voortzetting naar de liquiditeit; ook "chain" (alleen na een eerdere BOS in dezelfde richting) | goud M15 en H1, ontwikkelperiode 2015–2022, 36 varianten | M15 zoals in de video: −0,10R (t −3,8). Beste variant (H1, chain, vast 1,5R) eerst +0,14R (t 3,6), maar dat kwam van een vooruitkijkfout in de instap-bar; na correctie +0,04R (t 0,95). Geen enkele variant t ≥ 2 | gezakt (kluis niet geopend) |
| 22 | 15-12-2026 | **Harvey ZELF**: Flexx-zones v2 live en zelfstandig (zelf.py), op Mo's vraag ("laat hem zelf traden") | ontwikkelperiode 2015–2022 met EXACT de live-regels (alles op volgorde, 24 u) | 915 trades, −0,10R (t −2,5), 39% winst; 2 van 8 jaren positief. De +0,04R van #21 kwam uit een backtest die net anders rekende dan live kan | **live demo-proef** (geen bewezen voorsprong; verwachting licht negatief) |
| 23 | 20-12-2026 | **Strategietoernooi**: Harvey draait 239 strategieën (8 families: uitbraak, MA, RSI, Bollinger, momentum, Azië-range, Flexx-zones, regimefilters ADX/EMA200) en kiest elke maand zelf de top 10 van de laatste 3/6/12 maanden (Mo's idee) | goud H1 2015–2022, walk-forward, kosten, 1.000 willekeurige keuzes als toevalstoets | bibliotheek −0,027R/trade (t −7,8), 0 van 239 met t ≥ 2; "kiezen" −0,037 / −0,027 / +0,004R, niet beter dan willekeurig kiezen | gezakt (kluis dicht) |
| 24 | 20-12-2026 | **Harvey Multi**: 22 markten (16 forexparen, goud, zilver, olie, S&P, Dow, DAX), dagbasis, gelijk risico per markt: S1 trend 3-6-12 mnd, S2 relatief momentum, S3 ML (gradient boosting, maandelijks hertraind, alleen verleden), S4 combinatie | 2013–2026, kosten = spread + 2%/jaar swap | na kosten alles negatief (Sharpe −0,4 tot −0,8). Trend vóór kosten +0,26 Sharpe; de kosten (spread 3%, swap ±7%/jaar bij 3,8x hefboom) eten alles op. ML zelfs vóór kosten zwak | gezakt — les: kosten zijn de vijand |
| 25 | 20-12-2026 | **RSI(2) op indexen** (Larry Connors, gepubliceerd 2008; online het meest genoemde "werkt nog steeds"): long als RSI(2) < 5 en slot > 200-daags gemiddelde, uit boven het 5-daags gemiddelde | S&P500, Dow, DAX 2013–2026 (volledig na publicatie), kosten spread + 6%/jaar swap | 181 trades, +0,33%/trade (t 2,64), 70% winst, beide helften positief | **GESLAAGD** — eerste positieve; zonder stop-loss, met noodstop zwakker (t 1,2–1,6) → live demo met verre rampstop |
| 26 | 22-12-2026 | **Daghandelaar-selectie** (dag.py): per uur de regel die nu vuurt én de laatste 3000 uur >= 30 dagtrades, gem >= 0,05R, t >= 2 had | XAUUSD H1 2015-2026 (11 jaar), dagtrades met SL/TP/einde dag, kosten | alle dagtrades -0,084R; geselecteerd 749 trades -0,093R (t -2,7) | **GEZAKT op goud én op alle 20 markten** (kluis, ~4 jaar H1): geselecteerd 5.811 trades -0,060R (t -4,8); 17 van 20 markten negatief, olie had geen enkele trade, zilver +0,003R, DAX licht positief (+0,03R, t 1,55, niet bewezen). Alle dagtrades samen -0,154R = de kosten. Zie research/dag_test_resultaat_2026-12-22.txt |
| 27 | 01-01-2027 | **Felste beweger van de dag** (Mo's idee; regels vooraf vastgelegd naar 'Beat the Market' van Zarattini/Aziz/Barbon): elk half uur kijken welke markt het hardst beweegt t.o.v. zijn eigen normale dag en meegaan, 's avonds plat. `research/bewegers.py` | 6 markten M5 2015–2026 (DAX, Dow, Nasdaq, EURUSD, GBPUSD, goud), ontwikkel t/m 2022, kluis 2023+; eenheid = gemiddelde dagrange | felste volgen: bruto +0,009 (t 3,2) / +0,005 (t 1,3), kosten 0,014 / 0,012, netto −0,005 (t −1,9) / −0,007 (t −1,7). Alleen heel fel (>2x): netto +0,006 (t 0,8) / +0,005 (t 0,4). Omdraaien: netto −0,023 / −0,017. Dow en Nasdaq apart netto +0,01 à +0,03 (t ≤ 1,5), achteraf bekeken | **gezakt** zoals vastgelegd; richting klopt, kosten eten het op. Aandelen, ETF's en crypto niet getest |

**Tel:** 26 ideeën (+ 239 strategieën in het toernooi). Geen enkele eigen strategie haalde de kluis; de Tijdmachine haalde haar vooraf-criterium op de (te mooie) groepsgeschiedenis en moet zich nu live bewijzen. Ter vergelijking: de bouwer van "Thanos AI" testte 687 ideeën en hield er ±3% over. Bij ons ligt dat percentage tot nu toe op 0. Dat is normaal, en het is precies waarom we blijven testen in plaats van te gokken.

## Een idee toevoegen
1. Voeg een regel toe **vóór** je iets uitrekent: datum, idee, welke data, en wat "geslaagd" betekent.
2. Na de test vul je de uitkomst en het oordeel in. Een gezakt idee blijft staan.
