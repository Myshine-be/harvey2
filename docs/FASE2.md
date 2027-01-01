# Harvey Lab fase 2: onderzoeksrapport

1 januari 2027 · alleen onderzoek, geen orders

## Het belangrijkste

- **Valse alarmen dalen van 92% naar 67%.** Dat komt vooral door een strengere drempel en daarnaast door de nieuwskalender. De prijs: Harvey ziet dan 31% van de grote bewegingen in plaats van 46 tot 52%.
- **Eén gezamenlijk model wint van de vijf specialisten.** Grote bewegingen ontstaan in alle markten op dezelfde manier, dus meer voorbeelden helpen meer dan specialisatie.
- **Er is nog steeds geen winstgevende strategie.** De richting is iets beter dan gokken te voorspellen, maar na kosten blijft er niets over dat in alle periodes standhoudt.
- **De oude validatieregel was onbetrouwbaar.** In een simulatie met 24 waardeloze ideeën kwam er in 91% van de gevallen minstens één door. Met de nieuwe regel is dat ongeveer 1%.

## Wat betekende die 0,74?

Het was een ROC-AUC: de kans dat Harvey een echte grote beweging een hogere score geeft dan een gewoon moment. Het is dus geen 74% goede voorspellingen. Omdat maar ongeveer 2% van de momenten een grote beweging is, zegt de **PR-AUC** meer. Gokken geeft daar 0,02.

"Groot" betekent vanaf nu: binnen de horizon beweegt de prijs meer dan 3 keer zo ver als op dat uur normaal is. In fase 1 was dat 4 keer, gemeten aan het einde van de 30 minuten. De cijfers zijn dus niet één op één vergelijkbaar.

## Welk model is het beste?

Horizon 30 minuten, vijf markten, elk half jaar opnieuw getraind op de 4 jaar ervoor. Elke cel: ROC-AUC / PR-AUC.

| Model | Specialist: ontwikkeling | validatie | eindtest | Gezamenlijk: ontwikkeling | validatie | eindtest |
|---|---|---|---|---|---|---|
| Alleen volatiliteit (simpelst) | 0,732 / 0,099 | 0,685 / 0,075 | 0,721 / 0,113 | 0,729 / 0,097 | 0,678 / 0,068 | 0,718 / 0,116 |
| Logistische regressie | 0,770 / 0,161 | 0,747 / 0,165 | 0,766 / 0,191 | 0,771 / 0,163 | 0,743 / 0,166 | 0,767 / 0,199 |
| Hidden Markov | 0,770 / 0,140 | 0,743 / 0,122 | 0,761 / 0,152 | 0,767 / 0,143 | 0,732 / 0,114 | 0,758 / 0,155 |
| Random forest | 0,773 / 0,123 | 0,757 / 0,111 | 0,777 / 0,147 | 0,780 / 0,159 | 0,756 / 0,158 | 0,786 / 0,195 |
| XGBoost | 0,777 / 0,160 | 0,769 / 0,166 | 0,787 / 0,201 | 0,790 / 0,174 | 0,774 / 0,188 | 0,800 / 0,225 |
| LightGBM | 0,774 / 0,155 | 0,772 / 0,170 | 0,789 / 0,205 | 0,790 / 0,174 | 0,777 / 0,185 | 0,802 / 0,226 |
| CatBoost | 0,779 / 0,163 | 0,765 / 0,172 | 0,787 / 0,211 | 0,786 / 0,175 | 0,762 / 0,186 | 0,794 / 0,227 |
| Neuraal netwerk | 0,658 / 0,052 | 0,647 / 0,052 | 0,641 / 0,052 | 0,772 / 0,164 | 0,743 / 0,170 | 0,770 / 0,208 |

Gekozen op de ontwikkelperiode: het gezamenlijke XGBoost-model. LightGBM en CatBoost zijn praktisch even goed. Het neurale netwerk had eerst een foute instelling (alleen gokken); dit zijn de cijfers na herstel. De specialist met een neuraal netwerk blijft zwak, waarschijnlijk door te weinig grote bewegingen per markt om van te leren.

### Specialist tegen gezamenlijk, per markt (XGBoost, PR-AUC)

| Markt | Ontw. specialist | Ontw. gezamenlijk | Val. specialist | Val. gezamenlijk | Eind specialist | Eind gezamenlijk |
|---|---|---|---|---|---|---|
| XAUUSD | 0,149 | 0,169 | 0,142 | 0,163 | 0,264 | 0,289 |
| XAGUSD | 0,193 | 0,231 | 0,147 | 0,151 | 0,198 | 0,238 |
| EURUSD | 0,174 | 0,174 | 0,140 | 0,151 | 0,159 | 0,174 |
| GBPUSD | 0,142 | 0,146 | 0,172 | 0,193 | 0,121 | 0,133 |
| USDJPY | 0,144 | 0,151 | 0,218 | 0,253 | 0,254 | 0,273 |

## Alle maatstaven, met nieuwskalender

Periode 2022 tot maart 2023, omdat de historische kalender daar stopt. De pijl toont het effect van de kalender.

| Horizon | Normale kans | ROC-AUC | PR-AUC | Precisie | Recall | F1 | Vals-positief | Brier / altijd gemiddelde |
|---|---|---|---|---|---|---|---|---|
| 5 min | 2,2% | 0,812 → 0,850 | 0,242 → 0,283 | 34,9% | 32,0% | 0,33 | 1,3% | 0,0181 / 0,0214 |
| 15 min | 2,1% | 0,811 → 0,847 | 0,236 → 0,263 | 32,7% | 31,1% | 0,32 | 1,3% | 0,0173 / 0,0202 |
| 30 min | 2,1% | 0,791 → 0,848 | 0,226 → 0,278 | 32,8% | 31,0% | 0,32 | 1,4% | 0,0175 / 0,0205 |
| 60 min | 2,2% | 0,746 → 0,787 | 0,170 → 0,225 | 31,6% | 26,2% | 0,29 | 1,3% | 0,0190 / 0,0213 |
| 120 min | 2,3% | 0,721 → 0,737 | 0,125 → 0,176 | 31,0% | 19,3% | 0,24 | 1,0% | 0,0204 / 0,0221 |

Bij de strenge drempel. Lager is beter bij vals-positief en Brier. Buiten de nieuwsmomenten blijft de ROC-AUC 0,82 met 29% precisie, dus het model herkent niet alleen nieuws. Vlak vóór zwaar nieuws is de kans op een grote beweging 11%, tegenover normaal ongeveer 2%.

### Kloppen de kansen?

| Groep (1 = laagste, 10 = hoogste) | Voorspelde kans | Werkelijk |
|---|---|---|
| 1 | 0,32% | 0,17% |
| 3 | 0,56% | 0,46% |
| 5 | 0,80% | 0,67% |
| 7 | 1,20% | 1,05% |
| 9 | 2,65% | 3,31% |
| 10 | 10,84% | 12,39% |

## Welke informatie helpt echt?

Het model opnieuw getraind zonder telkens één kenmerk. Hoe groter het verlies, hoe belangrijker.

| Kenmerk | Verlies in PR-AUC | 95%-interval | Voegt iets toe? |
|---|---|---|---|
| Aantal koerswijzigingen | +0,0182 | +0,0107 tot +0,0260 | ja |
| Volatiliteit | +0,0113 | +0,0025 tot +0,0189 | ja |
| Hoe rustig de laatste weken waren | +0,0095 | +0,0042 tot +0,0138 | ja |
| Range laatste uur | +0,0073 | +0,0045 tot +0,0102 | ja |
| Beweging laatste 5 min | +0,0030 | +0,0015 tot +0,0043 | ja |
| Tijd van de dag (2) | +0,0010 | +0,0004 tot +0,0016 | ja |
| Tijd van de dag (1) | +0,0007 | -0,0005 tot +0,0020 | niet aantoonbaar |
| Beweging laatste 60 min | +0,0002 | -0,0003 tot +0,0006 | niet aantoonbaar |
| Beweging laatste 30 min | +0,0002 | -0,0002 tot +0,0005 | niet aantoonbaar |
| Beweging laatste 15 min | +0,0001 | -0,0003 tot +0,0004 | niet aantoonbaar |
| Plaats in de dagrange | +0,0000 | -0,0004 tot +0,0005 | niet aantoonbaar |
| Beweging laatste 4 uur | -0,0000 | -0,0003 tot +0,0002 | niet aantoonbaar |
| Dollarbeweging 15 min | -0,0001 | -0,0006 tot +0,0005 | niet aantoonbaar |
| Spread | -0,0001 | -0,0018 tot +0,0016 | niet aantoonbaar |
| Dollarbeweging 60 min | -0,0001 | -0,0005 tot +0,0003 | niet aantoonbaar |

Het aantal koerswijzigingen, de volatiliteit, hoe rustig de laatste weken waren en de range van het laatste uur doen bijna al het werk. Spread en dollarbeweging voegen hier niets toe.

## Richting

Kans op een grote beweging omhoog, omlaag, en de richting áls er een grote beweging komt (0,50 is gokken; tussen haakjes het 95%-interval).

| Horizon | Periode | Omhoog | Omlaag | Richting |
|---|---|---|---|---|
| 30 min | ontwikkeling | 0,75 | 0,78 | 0,59 (0,56 tot 0,61) |
| 30 min | validatie | 0,74 | 0,75 | 0,56 (0,54 tot 0,59) |
| 30 min | eindtest | 0,76 | 0,78 | 0,58 (0,55 tot 0,60) |
| 60 min | ontwikkeling | 0,72 | 0,76 | 0,56 (0,52 tot 0,58) |
| 60 min | validatie | 0,69 | 0,71 | 0,55 (0,52 tot 0,59) |
| 60 min | eindtest | 0,71 | 0,74 | 0,56 (0,52 tot 0,59) |
| 120 min | ontwikkeling | 0,71 | 0,73 | 0,56 (0,53 tot 0,60) |
| 120 min | validatie | 0,67 | 0,68 | 0,56 (0,51 tot 0,60) |
| 120 min | eindtest | 0,66 | 0,71 | 0,57 (0,52 tot 0,61) |

Dit verband is klein maar keert in elke periode terug. Het is alleen nog geen winst: de vooraf vastgelegde proef (meegaan bij alarm als één kant 1,5 keer waarschijnlijker is) gaf +0,28 en +0,10 bp vóór kosten, en -1,91 en -1,97 bp na de echte kosten.

## Grootte en tegenbeweging

Gemiddelde fout van Harvey / van de simpele aanname "zoals normaal op dit uur".

| Horizon | Wat | Validatie | Eindtest | Samenhang |
|---|---|---|---|---|
| 30 min | grootte | 6,9 / 7,3 bp | 7,7 / 8,7 bp | 0,69 |
| 30 min | uitslag omhoog | 6,8 / 9,8 bp | 7,3 / 11,0 bp | 0,54 |
| 30 min | uitslag omlaag | 7,1 / 9,9 bp | 8,0 / 11,4 bp | 0,52 |
| 60 min | grootte | 9,9 / 10,4 bp | 11,1 / 12,3 bp | 0,68 |
| 60 min | uitslag omhoog | 9,7 / 13,9 bp | 10,2 / 15,6 bp | 0,53 |
| 60 min | uitslag omlaag | 10,1 / 14,1 bp | 11,4 / 16,2 bp | 0,52 |
| 120 min | grootte | 14,2 / 14,7 bp | 15,9 / 17,2 bp | 0,68 |
| 120 min | uitslag omhoog | 13,8 / 19,7 bp | 14,5 / 21,9 bp | 0,53 |
| 120 min | uitslag omlaag | 14,5 / 20,0 bp | 16,2 / 22,8 bp | 0,51 |

De verwachte tegenbeweging is de uitslag aan de andere kant dan de verwachte richting.

## Verwachte opbrengst na kosten

Alleen handelen als het verwachte rendement groter is dan de kosten. Basispunten per trade (aantal trades).

| Horizon | Model | Wanneer | Ontwikkeling | Validatie | Eindtest |
|---|---|---|---|---|---|
| 30 min | ridge | altijd | -0,42 (3226) | -0,44 (2685) | +0,30 (4950) |
| 30 min | ridge | alleen bij alarm | +2,16 (474) | -0,92 (361) | +3,17 (692) |
| 30 min | LightGBM | altijd | -0,89 (11256) | -1,03 (11266) | -0,93 (14535) |
| 30 min | LightGBM | alleen bij alarm | -1,41 (3437) | -1,59 (3244) | -0,77 (3886) |
| 60 min | ridge | altijd | -0,92 (4310) | -0,20 (3411) | +0,27 (6244) |
| 60 min | ridge | alleen bij alarm | -0,81 (627) | -1,14 (520) | -0,82 (814) |
| 60 min | LightGBM | altijd | -1,10 (11229) | -1,02 (10105) | -0,82 (13321) |
| 60 min | LightGBM | alleen bij alarm | -1,86 (2612) | -1,82 (2271) | -1,74 (2505) |
| 120 min | ridge | altijd | -0,89 (5082) | -0,61 (4522) | -0,27 (6502) |
| 120 min | ridge | alleen bij alarm | -0,45 (703) | -2,09 (730) | -0,47 (729) |
| 120 min | LightGBM | altijd | -1,42 (9407) | -1,42 (8074) | -1,12 (10595) |
| 120 min | LightGBM | alleen bij alarm | -1,58 (1549) | -1,42 (1312) | -2,22 (1340) |

Geen enkele variant is in alle drie de periodes positief.

## Echte kosten

175 handelsdagen echte ticks per markt, vanaf eind april 2026. De broker heeft zijn spreads eind november veranderd, daarom telt alleen de laatste zes weken. Op dit moment tijdens de Londense uren: EURUSD ongeveer 0,3 pip, GBPUSD 0,4, USDJPY 0,4, goud $0,15, zilver $0,007. Rond de rollover (17:00 New York) is de spread vele malen hoger.

**Correctie:** in het vorige verslag schreef ik dat de gemiddelde spread waarschijnlijk hoger ligt dan in de kerstweek. Dat klopt niet. De zomer en herfst waren juist goedkoper voor valuta. De demorekening rekent ook geen commissie; een echte rekening meestal wel. Ik tel daarom 0,6 basispunt commissie mee.

Kosten rond nieuws zijn nog DATA_MISSING: daarvoor moet Harvey eerst zelf metingen verzamelen.

## Strengere validatie

| Eis | Invulling |
|---|---|
| Vaste momenten | 30, 60, 120, 250 en 500 trades; elk moment wordt één keer bekeken |
| 30 trades | eerste evaluatie: kan verwerpen, nooit valideren |
| Veel ideeën tegelijk | Holm over alle bevroren ideeën, en de 5% foutkans verdeeld over de momenten |
| Trades die samenhangen | gerekend per handelsdag, met correctie voor opeenvolgende dagen |
| Onzekerheid | blokbootstrap per week |
| Kosten | ook winst bij 1,5 keer de kosten |
| Geluk | ook winst zonder de beste 5% van de trades |
| Regimes | positief in minstens twee derde van de marktomstandigheden |
| Monte Carlo | minder dan 10% kans op verlies |

Mijn eerste versie van deze toets liet nog 10,7% toeval door in plaats van 5%. De simulatie ontdekte dat en ik heb hem strenger gemaakt.

**Reken op geduld.** Zo groot is de kans dat een écht goed idee bewezen wordt (bij 24 ideeën tegelijk):

| Echt voordeel per trade | na 120 trades | na 250 | na 500 |
|---|---|---|---|
| 0,1R | 0% | 2% | 16% |
| 0,2R | 2% | 30% | 89% |
| 0,3R | 13% | 87% | 100% |
| 0,5R | 77% | 100% | 100% |

## Bevroren toekomsttest

Versie v1 legt ideeën, drempels, modellen en de vingerafdruk van de code vast. Wijzigen kan niet: het lab weigert een versie waarmee geknoeid is. Nieuwe ideeën krijgen een eigen versie. Het nachtelijk bedenken van honderden nieuwe ideeën staat uit zolang deze test loopt.

## Lerende criticus

Elke beslissing valt in één van vier soorten: goed geaccepteerd, verlies na acceptatie, terecht afgewezen of gemiste winst. Vanaf 300 beslissingen op 20 dagen zoekt de criticus verbanden. Een gevonden filter beslist nergens over mee; het wordt alleen gemeten op beslissingen van daarna.

## Wat nog ontbreekt

- Historische nieuwskalender na maart 2023. Het nieuwsmodel leert daarom op april 2019 tot maart 2023 en krijgt live de actuele kalender. Het kan verouderd zijn; het dagrapport vergelijkt het met de andere modellen.
- Echt beursvolume, orderboekdiepte en live rentes.
- Een bewijs op nieuwe data. Dat begint zodra de markt opengaat.
