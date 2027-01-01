# Harvey Lab, fase 3: waarom levert een goede voorspelling geen winst op?

1 januari 2027. Bedragen in basispunten (bp): 1 bp is 0,01%, ongeveer $0,43 op goud van $4.300. Alles is gesimuleerd. Er zijn geen orders geplaatst.

## Uitkomst

**In de beschikbare prijsdata is geen voordeel gevonden dat na kosten standhoudt.** Harvey voorspelt dát er beweging komt, maar niet goed genoeg welke kant op.

1. **Richting is het hoofdprobleem.** Bij een streng alarm moet Harvey 54,6% van de keren de goede kant kiezen om de kosten terug te verdienen. Hij haalt 48,8%, of 52,0% als grote bewegingen zwaarder tellen.
2. **De winst van het Ridge-model hangt aan vijf dagen.** Van de +2.886 bp komt +2.883 bp van de beste vijf van 638 handelsdagen. Eén dag, 30 januari 2026, gaf +1.545 bp.
3. **Extra richtingsinformatie hielp niet aantoonbaar.** Geen van de negen groepen haalde de vooraf gestelde eis.
4. **Kalibratie was al goed** en lost het probleem niet op. Het verwachtingsmodel voorspelt zelf gemiddeld verlies, en dat klopt.
5. Drie hypothesen zijn bevroren als v3 voor een eigen toekomsttest. Versie v1 is niet aangeraakt.

## 1. Het Ridge-model ontleed

De 1.527 trades uit fase 2 zijn eerst exact nagemaakt.

| Maatstaf | Ontwikkeling | Validatie | Eindtest | Alles |
|---|---|---|---|---|
| Trades | 474 | 361 | 692 | 1527 |
| Bruto per trade (bp) | +3,25 | +0,05 | +4,32 | +2,98 |
| Netto per trade (bp) | +2,16 | -0,92 | +3,17 | +1,89 |
| t-waarde op dagtotalen | +1,7 | -0,8 | +1,2 | +1,4 |
| 95% ondergrens | -0,04 | -3,02 | -0,45 | +0,00 |
| 95% bovengrens | +4,54 | +1,50 | +6,66 | +4,04 |
| Profit factor | 1,26 | 0,88 | 1,20 | 1,16 |
| Winrate | 51,1% | 46,8% | 50,9% | 50,0% |
| Gemiddelde winst (bp) | +20,4 | +15,0 | +37,3 | +27,0 |
| Gemiddeld verlies (bp) | -16,8 | -15,0 | -32,1 | -23,2 |
| Grootste terugval (bp, opgeteld) | 560 | 594 | 1046 | 1292 |
| Sharpe per jaar | +0,98 | -0,49 | +0,72 | +0,50 |
| Sortino per jaar | +1,95 | -0,72 | +2,04 | +1,28 |
| Langste verliesreeks | 14 | 10 | 8 | 14 |
| Netto bij 1,5x kosten | +1,62 | -1,41 | +2,60 | +1,35 |
| Netto bij 2x kosten | +1,08 | -1,89 | +2,02 | +0,80 |
| Zonder beste 1% | +0,69 | -1,89 | -0,04 | -0,50 |
| Zonder beste 5% | -2,26 | -3,87 | -5,26 | -4,41 |
| Zonder beste 10% | -4,47 | -5,51 | -9,55 | -7,35 |

Sharpe en Sortino tellen ook de dagen zonder trade mee. De eindtest is in fase 2 al bekeken en is hier dus geen vers bewijs.

**Waarom wisselen de periodes?** Vooral door toeval en enkele uitschieters:

- Het verschil tussen de beste en de slechtste periode is 4,1 bp. Als je de weken willekeurig over de periodes schudt, komt zo'n verschil in 19% van de gevallen voor.
- Zonder de beste dag blijft +0,90 bp per trade over, zonder de beste drie +0,31, zonder de beste vijf 0,00.
- Dezelfde regel een kwartier later toegepast (:15 en :45) geeft −2,4 / +0,3 / +2,7 bp. Ontwikkeling en validatie wisselen dus van teken. Een echt voordeel zou zo'n verschuiving moeten overleven.
- 30 januari 2026 bestond uit 34 trades, waarvan 33 in goud of zilver, allemaal verkoop. Dat was in feite één weddenschap. Met de normale spread is gerekend; op zo'n dag is die waarschijnlijk veel groter.
- Eén punt spreekt vóór het model: een willekeurige richting per week doet het maar in 0,2% van de gevallen beter. Gecorrigeerd voor de twaalf varianten uit fase 2 is dat 2,4%. Dat gaat over de richting vóór kosten, niet over nettowinst, en het leunt op dezelfde uitschieters. Een aanwijzing dus, geen bewijs.

**Hoe lang duurt bewijs?** Als het gemiddelde van +1,89 bp echt is, zijn er ongeveer 5.700 trades nodig. Aan 191 per jaar is dat 30 jaar. Alleen goud en zilver: ongeveer 20 jaar. Dit model kan dus niet binnen redelijke tijd bewezen worden, ook niet als het werkt.

### Per onderdeel

| Markt | Trades | Netto bp | t | Winrate | Per periode: netto (trades) |
|---|---|---|---|---|---|
| EURUSD | 357 | -0,56 | -0,6 | 49% | ont +0,0 (143), val -1,5 (152), ein +0,4 (62) |
| GBPUSD | 356 | -0,49 | -0,5 | 49% | ont +0,1 (220), val -0,8 (97), ein -3,0 (39) |
| USDJPY | 168 | -0,60 | -0,6 | 41% | ont -3,2 (3), val +0,1 (64), ein -0,9 (101) |
| XAGUSD | 82 | +22,59 | +1,5 | 60% | ont +134,4 (1), val +108,7 (1), ein +20,1 (80) |
| XAUUSD | 564 | +2,67 | +1,5 | 52% | ont +8,3 (107), val -3,2 (47), ein +1,9 (410) |

| Jaar | Trades | Netto bp | t | Winrate | Per periode: netto (trades) |
|---|---|---|---|---|---|
| 2019 | 123 | +2,48 | +2,3 | 59% | ont +2,5 (123) |
| 2020 | 292 | +2,01 | +1,0 | 48% | ont +2,0 (292) |
| 2021 | 59 | +2,27 | +0,9 | 53% | ont +2,3 (59) |
| 2022 | 166 | -1,05 | -0,5 | 51% | val -1,1 (166) |
| 2023 | 154 | -0,09 | -0,1 | 45% | val -0,1 (154) |
| 2024 | 123 | -2,46 | -1,1 | 43% | val -3,5 (41), ein -1,9 (82) |
| 2025 | 191 | -0,93 | -0,4 | 53% | ein -0,9 (191) |
| 2026 | 419 | +6,04 | +1,4 | 51% | ein +6,0 (419) |

| Weekdag | Trades | Netto bp | t | Winrate | Per periode: netto (trades) |
|---|---|---|---|---|---|
| maandag | 262 | +1,12 | +0,4 | 47% | ont +4,1 (85), val -3,2 (35), ein +0,4 (142) |
| dinsdag | 201 | +0,53 | +0,3 | 51% | ont +3,4 (74), val -1,0 (56), ein -1,2 (71) |
| woensdag | 276 | -0,05 | -0,0 | 50% | ont -0,7 (82), val -4,5 (69), ein +2,8 (125) |
| donderdag | 380 | +1,25 | +0,8 | 51% | ont +1,1 (121), val +0,5 (88), ein +1,8 (171) |
| vrijdag | 408 | +4,96 | +1,2 | 50% | ont +3,1 (112), val +0,9 (113), ein +8,6 (183) |

| Sessie | Trades | Netto bp | t | Winrate | Per periode: netto (trades) |
|---|---|---|---|---|---|
| Azie | 148 | -1,67 | -0,5 | 51% | ont -0,1 (37), val -0,3 (37), ein -3,1 (74) |
| Londen | 358 | -0,95 | -0,4 | 48% | ont +3,4 (145), val +0,8 (61), ein -5,7 (152) |
| Londen + New York | 844 | +2,02 | +1,4 | 50% | ont +2,9 (239), val -1,5 (232), ein +3,7 (373) |
| New York | 177 | +9,99 | +1,3 | 51% | ont -2,6 (53), val -0,8 (31), ein +20,8 (93) |

| Beweeglijkheid | Trades | Netto bp | t | Winrate | Per periode: netto (trades) |
|---|---|---|---|---|---|
| druk (1,5-2,5x) | 633 | +2,46 | +1,7 | 51% | ont +3,5 (171), val -2,1 (202), ein +5,4 (260) |
| extreem (>2,5x) | 420 | +2,96 | +0,7 | 49% | ont +2,0 (183), val +1,5 (47), ein +4,2 (190) |
| normaal (1-1,5x) | 315 | +0,33 | +0,2 | 52% | ont +0,7 (73), val -0,6 (79), ein +0,6 (163) |
| rustig (<1x) | 159 | -0,11 | -0,0 | 45% | ont +0,3 (47), val +2,3 (33), ein -1,3 (79) |

| Nieuws | Trades | Netto bp | t | Winrate | Per periode: netto (trades) |
|---|---|---|---|---|---|
| geen nieuws | 633 | +1,61 | +1,6 | 50% | ont +2,5 (441), val -0,4 (192) |
| nieuws binnen 30 min | 39 | -11,73 | -1,6 | 44% | ont -13,1 (22), val -10,0 (17) |
| nieuws net geweest | 18 | +20,77 | +2,8 | 83% | ont +19,2 (11), val +23,2 (7) |
| onbekend (na maart 2023) | 837 | +2,33 | +1,0 | 49% | val -1,7 (145), ein +3,2 (692) |

| Kant | Trades | Netto bp | t | Winrate | Per periode: netto (trades) |
|---|---|---|---|---|---|
| koop | 630 | +2,08 | +1,7 | 52% | ont +1,4 (230), val -1,6 (128), ein +4,4 (272) |
| verkoop | 897 | +1,76 | +0,8 | 49% | ont +2,9 (244), val -0,6 (233), ein +2,4 (420) |

| Richting t.o.v. laatste 30 min | Trades | Netto bp | t | Winrate | Per periode: netto (trades) |
|---|---|---|---|---|---|
| met laatste 30 min mee | 435 | +6,38 | +1,5 | 48% | ont +3,5 (113), val -0,5 (74), ein +9,8 (248) |
| tegen laatste 30 min in | 1092 | +0,10 | +0,1 | 51% | ont +1,7 (361), val -1,0 (287), ein -0,5 (444) |

Goud en zilver dragen het resultaat, de drie valutaparen verliezen elk ongeveer 0,5 bp. Het resultaat vlak na nieuws (+20,8 bp) komt van 18 trades; de eenvoudige regel "volg de eerste reactie" leverde over ruim 3.800 nieuwsmomenten niets op (deel 2). Dit zijn 34 deelgroepen naast elkaar, dus een paar mooie uitschieters zijn normaal.

Positieve kwartalen: 19 van 32. Positieve maanden: 50 van 96. Alle cijfers staan in de bijlage.

## 2. Richting: voegt extra informatie iets toe?

Het basismodel schat, als er een grote beweging komt, of die omhoog of omlaag gaat. AUC 0,585 / 0,561 / 0,584; 0,5 is gokken. Daar kwam telkens één groep bij. Eis vooraf: de verbetering moet in ontwikkeling én validatie met 95% zekerheid boven nul liggen.

| Groep informatie | Erbij in ontwikkeling (95%) | Erbij in validatie (95%) | Netto validatie (bp) | Telt? |
|---|---|---|---|---|
| versnelling | +0,0013 (-0,003 tot +0,005) | -0,0019 (-0,008 tot +0,004) | -2,51 | nee |
| aantal koerswijzigingen | +0,0019 (-0,002 tot +0,007) | +0,0054 (+0,000 tot +0,011) | -2,45 | nee |
| op/neer-candles en slotplek | -0,0004 (-0,005 tot +0,004) | +0,0021 (-0,004 tot +0,008) | -1,44 | nee |
| scheve beweeglijkheid | +0,0032 (-0,002 tot +0,010) | +0,0089 (-0,002 tot +0,021) | -2,43 | nee |
| andere markten eerst | +0,0020 (-0,002 tot +0,007) | +0,0003 (-0,013 tot +0,010) | -1,28 | nee |
| relatieve valutasterkte | +0,0000 (-0,001 tot +0,002) | +0,0007 (-0,004 tot +0,005) | -1,81 | nee |
| veranderende samenhang | +0,0001 (-0,002 tot +0,001) | +0,0000 (-0,006 tot +0,006) | -2,57 | nee |
| nieuws (tot maart 2023) | +0,0092 (-0,001 tot +0,021) | +0,0105 (-0,034 tot +0,053) | -2,57 | nee |
| ALLES samen | +0,0056 (-0,003 tot +0,015) | +0,0144 (-0,003 tot +0,034) | -1,34 | nee |

Een zwaarder model (beslisbomen) met alle extra informatie werd in ontwikkeling slechter en in validatie niet beter. Omdat geen groep slaagde, is de eindtest voor deze groepen dicht gebleven.

**Rond nieuws.** De eerste reactie volgen na 5, 15 of 30 minuten gaf bruto tussen −1,6 en +0,7 bp, zonder vast teken. Ook de koers vóór het nieuws voorspelde de richting erna niet.

**Koerswijzigingen uit ticks.** De laptop leverde vijf markten sinds 16 april 2026: 48.983 momenten, 1.007 grote bewegingen. Het model met ticks haalde 0,566 tegen 0,559 zonder (verschil tussen -0,027 en +0,039, n 620). Dat is niet te onderscheiden van nul. De periode is te kort om een klein effect uit te sluiten.

**Dit is geen orderstroom.** De broker laat alleen zien dat bied- of laatprijs verandert. Wie er kocht of verkocht, hoeveel, en welke orders nog klaarstaan, zit er niet in. Echte orderstroom is dus niet getest.

### De valstrik achter AUC 0,58

| Periode | Grote beweging kwam | Grote beweging bleef uit | Samen | Kosten |
|---|---|---|---|---|
| ontwikkeling | +8,9 bp (638) | -1,4 bp (2062) | +1,00 | 2,03 |
| validatie | +0,6 bp (361) | -1,0 bp (1040) | -0,61 | 1,60 |
| eindtest | +9,4 bp (464) | -2,7 bp (976) | +1,20 | 1,31 |

De richting klopt iets vaker als de grote beweging echt komt. Blijft ze uit, dan loopt de koers licht de andere kant op. Vooraf weet Harvey niet in welk van de twee gevallen hij zit. Samen blijft er minder over dan de kosten.

## 3. De gemiste bewegingen

De 69% gemist uit fase 2 geldt per meetmoment, met nieuwskalender, in de validatie. Deze analyse gebruikt het model zonder kalender, omdat de kalender in maart 2023 stopt; dat mist ongeveer 75%. Per losse beweging is het beeld strenger: het strenge alarm gaat bij **19 tot 25%** van de bewegingen op enig moment af, en bij 8 tot 13% al op het eerste meetmoment.

| Soort grote beweging | Deel van alle | Gevonden | Deel van gemist | Kans op zo'n moment |
|---|---|---|---|---|
| gepland nieuws komt eraan | 8% | 23% | 9% | 13,0% |
| nieuws net geweest | 2% | 53% | 1% | 6,1% |
| markt was al druk | 63% | 35% | 55% | 3,0% |
| cijferuur New York (8:00-8:30) | 3% | 0% | 4% | 2,0% |
| opening beurs New York | 1% | 0% | 1% | 0,7% |
| opening Londen | 1% | 1% | 2% | 0,9% |
| rustig, meerdere markten tegelijk | 6% | 6% | 7% | 72,1% |
| rustig, alleen deze markt | 15% | 1% | 20% | 0,7% |

- **Gevonden bewegingen** beginnen in een markt die al druk is: het laatste uur bewoog 1,66x normaal. Bij gemiste is dat 0,90x, bijna gelijk aan gewone momenten (0,81x).
- **Rustig begin** is ongeveer een vijfde van wat gemist wordt. Daarvan vindt Harvey 1%. De kans op zo'n beweging is 0,7% per moment en er is vooraf niets bijzonders te zien.
- **Gepland nieuws** is het enige verbeterbare type: met de kalender stijgt het gevonden deel van 22% naar 58% in ontwikkeling en van 21% naar 48% in validatie.
- "Meerdere markten tegelijk" is pas achteraf bekend en is dus geen bruikbaar signaal.

**Kan een extra model ze vangen?** Het is alleen getraind op momenten zonder streng alarm.

| Periode | Manier | Extra alarmen | Extra goed | Extra loos | Loos per goed | Totaal gevonden |
|---|---|---|---|---|---|---|
| ontwikkeling | apart extra model | 866 | 68 | 798 | 11,7 | 32,1% |
| ontwikkeling | oude model, lagere drempel | 2069 | 181 | 1888 | 10,4 | 35,9% |
| validatie | apart extra model | 1129 | 137 | 992 | 7,2 | 28,5% |
| validatie | oude model, lagere drempel | 1708 | 161 | 1547 | 9,6 | 29,3% |
| eindtest | apart extra model | 2021 | 284 | 1737 | 6,1 | 32,4% |
| eindtest | oude model, lagere drempel | 2140 | 276 | 1864 | 6,8 | 32,2% |

Het extra model rangschikte beter in validatie en eindtest, maar niet in ontwikkeling. Het kost 6 tot 12 loze alarmen per extra goede. De winst tegenover gewoon een lagere drempel is klein. Het is niet toegevoegd.

### Basiskans per markt

| Markt | Periode | Basiskans | PR-AUC | Keer beter dan gokken | Precisie | Gevonden |
|---|---|---|---|---|---|---|
| XAUUSD | ontwikkeling | 2,2% | 0,169 | 7,7x | 23% | 27% |
| XAUUSD | validatie | 2,0% | 0,163 | 8,0x | 26% | 20% |
| XAUUSD | eindtest | 2,2% | 0,289 | 13,1x | 44% | 25% |
| XAGUSD | ontwikkeling | 2,3% | 0,231 | 10,2x | 27% | 34% |
| XAGUSD | validatie | 1,6% | 0,151 | 9,8x | 22% | 20% |
| XAGUSD | eindtest | 2,2% | 0,238 | 10,7x | 33% | 26% |
| EURUSD | ontwikkeling | 1,8% | 0,174 | 9,8x | 21% | 25% |
| EURUSD | validatie | 1,7% | 0,151 | 8,8x | 22% | 18% |
| EURUSD | eindtest | 1,9% | 0,174 | 9,0x | 27% | 20% |
| GBPUSD | ontwikkeling | 1,8% | 0,146 | 8,0x | 21% | 24% |
| GBPUSD | validatie | 1,6% | 0,193 | 12,3x | 29% | 27% |
| GBPUSD | eindtest | 1,6% | 0,133 | 8,2x | 27% | 17% |
| USDJPY | ontwikkeling | 2,4% | 0,151 | 6,4x | 21% | 26% |
| USDJPY | validatie | 2,6% | 0,253 | 9,7x | 30% | 31% |
| USDJPY | eindtest | 2,7% | 0,273 | 10,2x | 33% | 32% |

USDJPY heeft inderdaad een hogere basiskans (2,4–2,7%), wat zijn PR-AUC optrekt. Gemeten in "keer beter dan gokken" springt geen markt er in alle periodes uit. Goud is het best in de eindtest (13x), zilver is het stabielst (10 tot 11x).

## 4. Kalibratie

Platt, isotoon en beta zijn telkens alleen op eerdere voorspellingen geijkt.

**Kans op een grote beweging**

| Periode | Methode | Logverlies | ECE | Hoogste 10%: voorspeld | Echt |
|---|---|---|---|---|---|
| ontwikkeling | ruw | 0,0839 | 0,0037 | 10,3% | 11,4% |
| ontwikkeling | Platt | 0,0842 | 0,0027 | 11,1% | 11,3% |
| ontwikkeling | isotoon | 0,0843 | 0,0021 | 11,4% | 11,4% |
| ontwikkeling | beta | 0,0843 | 0,0024 | 11,1% | 11,2% |
| validatie | ruw | 0,0792 | 0,0011 | 9,3% | 9,0% |
| validatie | Platt | 0,0793 | 0,0017 | 9,6% | 9,0% |
| validatie | isotoon | 0,0795 | 0,0023 | 9,9% | 9,0% |
| validatie | beta | 0,0794 | 0,0020 | 9,7% | 9,0% |
| eindtest | ruw | 0,0838 | 0,0019 | 10,0% | 11,0% |
| eindtest | Platt | 0,0839 | 0,0022 | 10,2% | 11,0% |
| eindtest | isotoon | 0,0840 | 0,0022 | 10,4% | 11,0% |
| eindtest | beta | 0,0839 | 0,0023 | 10,2% | 11,0% |

Geen methode verbetert het logverlies. De ruwe kansen blijven dus in gebruik.

**Kans op de richting**

| Periode | Methode | Logverlies | ECE | Hoogste 10%: voorspeld | Echt |
|---|---|---|---|---|---|
| ontwikkeling | ruw | 0,6786 | 0,0585 | 65,5% | 57,5% |
| ontwikkeling | Platt | 0,6722 | 0,0332 | 57,1% | 57,1% |
| ontwikkeling | isotoon | 0,6759 | 0,0278 | 60,2% | 54,4% |
| ontwikkeling | beta | 0,6718 | 0,0284 | 57,9% | 56,8% |
| validatie | ruw | 0,6866 | 0,0425 | 60,6% | 48,5% |
| validatie | Platt | 0,6856 | 0,0401 | 52,6% | 47,5% |
| validatie | isotoon | 0,6873 | 0,0390 | 53,2% | 47,8% |
| validatie | beta | 0,6866 | 0,0420 | 52,8% | 47,5% |
| eindtest | ruw | 0,6681 | 0,0282 | 56,2% | 57,3% |
| eindtest | Platt | 0,6687 | 0,0314 | 50,2% | 58,2% |
| eindtest | isotoon | 0,6686 | 0,0185 | 50,1% | 54,1% |
| eindtest | beta | 0,6687 | 0,0314 | 50,2% | 57,9% |

Het ruwe richtingsmodel was in ontwikkeling te zelfverzekerd. Platt en beta corrigeerden dat daar aantoonbaar, maar in validatie en eindtest niet meer. IJken maakt een kans eerlijker, niet informatiever.

## 5. Verwachte nettowinst per gesimuleerde trade

Elk alarm uit de hoogste 10%, op hele en halve uren, 30 minuten vasthouden. Waar twee getallen staan: voorspeld / echt.

| Onderdeel | ontwikkeling | validatie | eindtest |
|---|---|---|---|
| Trades | 3232 | 7817 | 9351 |
| Winstkans: voorspeld / echt | 42,4% / 43,1% | 44,1% / 44,9% | 44,5% / 44,2% |
| Winst als hij wint (bp) | 15,8 / 13,5 | 15,4 / 14,5 | 16,0 / 18,9 |
| Verlies als hij verliest (bp) | 15,5 / 13,5 | 15,4 / 14,9 | 15,5 / 17,2 |
| Spread | 1,08 | 0,95 | 0,60 |
| Slippage (aanname) | 0,22 | 0,19 | 0,12 |
| Commissie (aanname) | 0,60 | 0,60 | 0,60 |
| Netto: voorspeld / echt | -1,90 / -1,86 | -1,72 / -1,72 | -1,16 / -1,22 |
| Onzekerheid van de voorspelling | ±0,88 | ±0,61 | ±0,53 |
| Trades met verwachte winst: aantal, voorspeld, echt | 25, +1,62, +12,71 | 180, +1,02, -4,07 | 355, +1,50, -2,86 |

Gemiddeld klopt de schatting opvallend goed: Harvey weet dat deze trades geld kosten. De uitzonderingen waar hij wél winst verwacht, verloren in validatie en eindtest. In de eindtest waren er 34 trades met "zekere" winst; die verloren gemiddeld 52 bp, vooral een teken dat het model buiten normale omstandigheden ontspoort. Het model kan dus slechte trades herkennen, geen goede.

## 6. Toekomsttest

- **v1** (24 ideeën en het bewegingsmodel) is ongewijzigd. De labcode heeft nog dezelfde controlecode.
- **v3** is apart bevroren, met als startdatum 4 januari 2027: (A) Ridge bij alarm, (B) alleen goud en zilver, (C) alleen mee met de laatste 30 minuten. B en C zijn achteraf gevonden en tellen dus enkel op nieuwe data.
- Oordeel pas bij 250, 500 en 1.000 trades, gecorrigeerd voor drie hypothesen en drie momenten. Bij puur toeval slaagt er bijna nooit iets.
- v3 draait niet live mee. De uitkomst wordt achteraf berekend uit nieuwe candles met `fase3/toekomst.py`. Wijzigt de code, dan weigert het programma te oordelen.
- Verwachting: 250 trades van A duurt ruim een jaar. Ik reken niet op een geslaagde uitslag.

## 7. Waarom geen structurele winst?

| Mogelijke oorzaak | Oordeel | Bewijs |
|---|---|---|
| Richting onbetrouwbaar | **Hoofdoorzaak** | 48,8% gehaald, 54,6% nodig; met perfecte richting zou een trade +18,6 bp opleveren |
| Kosten te hoog | **Medeoorzaak** | Ongeveer 1,9 bp per trade tegen +0,8 bp bruto. Dat bruto bedrag is zelf niet zeker boven nul (−0,5 tot +2,1) |
| Instap te laat | Deels | Bij een streng alarm bewoog het uur ervoor 1,37x normaal. Na het alarm komt 29% van de piek in 5 minuten en 69% in 15. De richting van vóór het alarm voorspelt die erna niet (50–52%) |
| Beweging te klein | Nee | Gemiddeld 20,5 bp, elf keer de kosten |
| Verkeerde uitgang | Nee | Zeven uitgangen getest, geen enkele positief in beide periodes |
| Model instabiel | Richting wel, beweging niet | AUC beweging 0,73–0,85 in elk halfjaar; richting 0,51–0,62 en de opbrengst wisselt van teken |
| Essentiële informatie ontbreekt | **Waarschijnlijk, niet bewezen** | Orderstroom, orderboek, beursvolume, live rentes en de nieuwsuitslag op de seconde zijn er niet |
| Bestaat er een bruikbaar voordeel? | **Ja voor beweging, niet gevonden voor winst** | Zie hieronder |

| Alarm | Markt | Momenten | Gem. beweging (bp) | Kosten (bp) | Nodig | Gehaald | Gehaald, gewogen naar grootte | Netto (bp) | Netto met perfecte richting |
|---|---|---|---|---|---|---|---|---|---|
| elk moment | alle | 189084 | 9,6 | 1,83 | 59,5% | 48,7% | 49,5% | -1,92 | +7,8 |
| alarm (top 10%) | alle | 19909 | 14,5 | 1,88 | 56,5% | 48,5% | 50,1% | -1,84 | +12,6 |
| streng alarm | alle | 4101 | 20,5 | 1,88 | 54,6% | 48,8% | 52,0% | -1,05 | +18,6 |
| streng alarm | XAUUSD | 807 | 20,8 | 1,65 | 54,0% | 47,3% | 52,6% | -0,55 | +19,1 |
| streng alarm | XAGUSD | 855 | 46,1 | 4,64 | 55,0% | 49,4% | 53,0% | -1,87 | +41,4 |
| streng alarm | EURUSD | 689 | 10,1 | 0,93 | 54,6% | 48,5% | 45,3% | -1,87 | +9,1 |
| streng alarm | GBPUSD | 680 | 14,2 | 0,96 | 53,4% | 47,8% | 50,6% | -0,79 | +13,2 |
| streng alarm | USDJPY | 1070 | 10,7 | 1,04 | 54,8% | 50,2% | 52,9% | -0,41 | +9,6 |
| streng + nieuws | alle | 3359 | 22,0 | 1,89 | 54,3% | 47,9% | 50,0% | -1,89 | +20,1 |

**Proeven met andere in- en uitstappen bij een streng alarm**

| Proef | Ontw. bruto | Ontw. netto | Val. bruto | Val. netto |
|---|---|---|---|---|
| 5 min wachten, dan meegaan | -2,02 | -4,04 | -0,52 | -2,12 |
| uitbraak naar beide kanten | +2,21 | +0,18 | +0,89 | -0,71 |
| uitgang: vasthouden tot 30 min | +1,11 | -0,92 | +0,29 | -1,30 |
| uitgang: stop 1x | +1,37 | -0,65 | -0,06 | -1,66 |
| uitgang: stop 1x, doel 1x | +0,13 | -1,89 | -0,37 | -1,96 |
| uitgang: stop 1x, doel 2x | +1,12 | -0,90 | +0,13 | -1,47 |
| uitgang: meelopende stop 1x | +1,27 | -0,76 | +0,32 | -1,28 |
| uitgang: vasthouden tot 60 min | +2,13 | +0,11 | +1,37 | -0,23 |
| uitgang: stop 1x, doel 3x, 60 min | +1,64 | -0,39 | +0,46 | -1,13 |

De uitbraak naar beide kanten is het enige idee dat de richting niet hoeft te raden. Bruto is het in beide periodes positief, maar na kosten +0,18 en −0,71 bp. Alle proeven vielen af, dus de eindtest bleef dicht.

**Stabiliteit per halfjaar**

| Halfjaar vanaf | AUC beweging | AUC richting | Trefkans bij streng alarm | Bruto (bp) |
|---|---|---|---|---|
| 2019-01-01 | 0,73 | 0,58 | 45,5% | -1,66 |
| 2019-07-01 | 0,76 | 0,61 | 49,0% | +0,42 |
| 2020-01-01 | 0,85 | 0,58 | 52,2% | +2,47 |
| 2020-07-01 | 0,81 | 0,61 | 50,0% | +1,44 |
| 2021-01-01 | 0,78 | 0,55 | 47,9% | +2,18 |
| 2021-07-01 | 0,77 | 0,53 | 45,2% | -0,25 |
| 2022-01-01 | 0,78 | 0,62 | 47,9% | -2,38 |
| 2022-07-01 | 0,77 | 0,59 | 49,0% | +5,77 |
| 2023-01-01 | 0,78 | 0,51 | 47,9% | -1,62 |
| 2023-07-01 | 0,74 | 0,53 | 48,6% | +0,01 |
| 2024-01-01 | 0,78 | 0,55 | 48,5% | +1,49 |
| 2024-07-01 | 0,82 | 0,57 | 50,3% | +2,28 |
| 2025-01-01 | 0,81 | 0,59 | 50,8% | +1,21 |
| 2025-07-01 | 0,78 | 0,60 | 47,9% | +1,01 |
| 2026-01-01 | 0,81 | 0,58 | 49,2% | +2,08 |
| 2026-07-01 | 0,78 | 0,57 | 45,4% | -1,58 |

## Wat dit betekent

- **Wat Harvey nu wél kan:** waarschuwen dat een markt gaat bewegen. Dat is bruikbaar als filter en voor risico: geen nieuwe positie of kleiner handelen vlak voor een verwachte klap. Of dat het resultaat van een andere strategie verbetert, is niet getest.
- **Wat ik zou laten:** nog meer patronen zoeken in dezelfde M5-candles. Na 250 handboektests, 3.500 eigen ideeën en deze fase is de kans groter dat we toeval vinden dan een voordeel.
- **Waar nog een opening zit:** nieuwe informatie in plaats van nieuwe formules. De gratis eerste stap is een actuele nieuwskalender, want die hielp aantoonbaar bij het herkennen van beweging. Niet voor richting.

## Niet getest en beperkingen

- Geen echte orderstroom, orderboek, beursvolume, Brent of live rentes.
- Spreads zijn recente gemiddelden uit Londense uren, teruggerekend naar 2019. Slippage (20% van de spread) en commissie (0,6 bp) zijn aannames. Op paniekdagen zijn de echte kosten hoger.
- Nieuws is bekend tot maart 2023. Latere trades staan als "onbekend".
- Twee meetmomenten in dezelfde beweging lijken op elkaar. Daarom zijn de intervallen op dagen berekend, niet op losse trades.

## Bijlage: kwartalen en maanden van het Ridge-model

Netto bp per trade, tussen haakjes het aantal trades.

**Kwartalen:** 2019Q1 +2,3 (39) · 2019Q2 +1,5 (18) · 2019Q3 +3,3 (15) · 2019Q4 +2,7 (51) · 2020Q1 +2,1 (146) · 2020Q2 -2,9 (48) · 2020Q3 +3,4 (42) · 2020Q4 +4,8 (56) · 2021Q1 -8,7 (12) · 2021Q2 +2,9 (20) · 2021Q3 +7,2 (11) · 2021Q4 +6,3 (16) · 2022Q1 -0,8 (28) · 2022Q2 -1,9 (37) · 2022Q3 +1,6 (59) · 2022Q4 -4,2 (42) · 2023Q1 +1,7 (50) · 2023Q2 -0,0 (18) · 2023Q3 -3,6 (33) · 2023Q4 +0,5 (53) · 2024Q1 -3,5 (29) · 2024Q2 -1,6 (20) · 2024Q3 -3,2 (49) · 2024Q4 -0,4 (25) · 2025Q1 +0,8 (24) · 2025Q2 +3,3 (53) · 2025Q3 +0,0 (37) · 2025Q4 -4,8 (77) · 2026Q1 +6,1 (249) · 2026Q2 +8,6 (65) · 2026Q3 -3,5 (46) · 2026Q4 +10,3 (59)

**Maanden:** 2019-01 +2,4 (10) · 2019-02 -1,3 (8) · 2019-03 +3,5 (21) · 2019-04 -5,6 (1) · 2019-05 +1,1 (11) · 2019-06 +3,6 (6) · 2019-07 +15,2 (2) · 2019-08 +5,2 (7) · 2019-09 -2,9 (6) · 2019-10 +2,4 (38) · 2019-11 -0,5 (5) · 2019-12 +6,2 (8) · 2020-01 -0,2 (4) · 2020-02 -7,6 (6) · 2020-03 +2,6 (136) · 2020-04 -0,3 (14) · 2020-05 -7,5 (12) · 2020-06 -2,1 (22) · 2020-07 +0,5 (12) · 2020-08 +3,3 (24) · 2020-09 +9,9 (6) · 2020-10 -1,5 (7) · 2020-11 +11,3 (21) · 2020-12 +1,5 (28) · 2021-01 -20,2 (2) · 2021-02 -11,3 (5) · 2021-03 -1,5 (5) · 2021-04 -0,8 (5) · 2021-05 -3,0 (5) · 2021-06 +7,8 (10) · 2021-07 +15,0 (5) · 2021-08 +0,8 (5) · 2021-09 +0,5 (1) · 2021-10 -1,7 (3) · 2021-11 +10,7 (6) · 2021-12 +5,9 (7) · 2022-01 +7,4 (2) · 2022-02 -5,7 (7) · 2022-03 +0,2 (19) · 2022-04 +1,0 (8) · 2022-05 -10,9 (10) · 2022-06 +1,5 (19) · 2022-07 +21,9 (10) · 2022-08 -0,7 (18) · 2022-09 -3,6 (31) · 2022-10 -3,6 (21) · 2022-11 -6,1 (11) · 2022-12 -3,4 (10) · 2023-01 +6,2 (13) · 2023-02 +4,3 (16) · 2023-03 -3,2 (21) · 2023-04 +4,3 (8) · 2023-05 +0,7 (6) · 2023-06 -9,9 (4) · 2023-07 -7,7 (14) · 2023-08 -1,4 (10) · 2023-09 +0,3 (9) · 2023-10 +15,4 (10) · 2023-11 -12,7 (8) · 2023-12 -0,8 (35) · 2024-01 -2,0 (16) · 2024-02 +0,3 (7) · 2024-03 -12,2 (6) · 2024-04 -17,0 (6) · 2024-05 +10,0 (6) · 2024-06 +1,3 (8) · 2024-07 -4,2 (10) · 2024-08 -5,7 (25) · 2024-09 +1,9 (14) · 2024-10 -0,1 (8) · 2024-11 -8,5 (6) · 2024-12 +3,8 (11) · 2025-01 -4,1 (13) · 2025-02 +8,4 (8) · 2025-03 +2,0 (3) · 2025-04 +6,1 (39) · 2025-05 -7,4 (11) · 2025-06 +5,6 (3) · 2025-07 +4,6 (12) · 2025-08 -6,0 (8) · 2025-09 -0,4 (17) · 2025-10 -1,1 (32) · 2025-11 -2,8 (8) · 2025-12 -8,5 (37) · 2026-01 +19,7 (62) · 2026-02 -4,2 (45) · 2026-03 +3,4 (142) · 2026-04 +3,2 (12) · 2026-05 +9,8 (26) · 2026-06 +9,9 (27) · 2026-07 -16,1 (12) · 2026-08 -5,4 (16) · 2026-09 +6,6 (18) · 2026-10 +18,9 (20) · 2026-11 +7,0 (31) · 2026-12 +1,0 (8)

Namaken: `python fase3/gemeen.py <map M5> <kalender>`, daarna `ridge.py`, `waarom.py`, `richting.py`, `gemist.py`, `nacheck.py`.
