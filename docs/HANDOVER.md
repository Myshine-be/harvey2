# Harvey — overdracht (stand van 18 oktober 2026, aangevuld 7 december 2026)

> **Update 7 december 2026**
> - Sinds 26-10 leest Harvey beide groepen (SMC ANALYSIS GOLD, magic 202611, en GOLD FX TRADER, magic 202612) op hetzelfde demo-account, 0,01 lot per deel. Sinds 28-10 gebeurt dat in **één proces met één Telegram-login** (`START_HARVEY_BEIDE.bat` → `python copier.py harvey1 goldfx`).
> - Harvey stond **stil van 28-10 tot 07-12**: Telegram trok de login in (oorzaak: een gekopieerde sessie, zie les 9 in AGENTS.md). Mo moet opnieuw inloggen.
> - Op 07-12 kwamen er bewijs- en veiligheidsfuncties bij: build-vingerafdruk + MANIFEST, hartslag, stilte-alarm, engine-status, ZIT UIT, nieuwspauze, en een A/B-replay op echte berichten (zie README). Bij de A/B op 405 echte berichten gaf de nieuwe build 0 verschillen met de laptopversie van 28-10.
> - Ideeën en hun uitkomst: `docs/IDEEEN.md`. Lessen: `AGENTS.md`.

Geschreven door Claude voor ChatGPT/Codex, zodat we vanaf hetzelfde punt verder werken.
Alles hieronder is gebeurd tussen 9 en 18 oktober 2026, samen met Mo.

---

## 1. Wie, wat, waarom

- **Mo** (België, Nederlandstalig, ontwikkelaar/ondernemer, werkt voltijds). Wil een bot die **zelfstandig** trades en stop-losses zet, zodat hij er niet naar moet kijken.
- **Doel van Mo:** winstgevend traden in forex/goud/edelmetalen, en "beter worden dan Flexx" (een trader die Mo persoonlijk kent, sinds aug 2023; deelt zijn methode alleen via een betaalde cursus).
- **Afspraak tussen Mo en Claude:** we blijven werken tot Harvey winstgevend is, **maar** niemand noemt Harvey winstgevend zonder bewijs op ongeziene data.
- **Platform:** MetaTrader 5 (MT5), broker MetaQuotes-Demo, demo-account **113887651**, start €3.000, hefboom 1:10. Python-API `MetaTrader5` op Windows.
- Mo wil **geen futures** en geen crypto in Harvey (crypto = apart project "Marvin" op Bitvavo, niet in deze repo).

## 2. Wat Harvey NU is

Harvey is een **kopieerbot**: hij leest een Telegram-signaalgroep mee (via Mo's eigen Telegram-account, Telethon) en kopieert elke goud-call automatisch op MT5-demo.

### Harvey 1 (draait live sinds 11 okt op Mo's laptop)
- Groep: **"SMC ANALYSIS GOLD"** (±790 abonnees, posten goud-calls met entry, stop-loss en TP1..TP5).
- Per call: **één positie van 0,01 lot per TP** (max 5 delen), elk met de SL van de call en zijn eigen TP.
- Delen waarvan de TP bij instap al voorbij is, worden niet geopend. Prijs al voorbij SL → call overslaan.
- **Geen break-even** meer (sinds 13 okt, zie §5): de stop van de groep blijft staan.
- Na 24 uur: rest van de call sluiten. Max 3 calls tegelijk. **Dagstop −5%**, alleen op Harvey's eigen trades (magic 202611).
- Dubbel geposte/doorgestuurde calls binnen 3 uur worden één keer gekopieerd. Harvey volgt de **eerste** versie (latere bewerkingen worden enkel gelogd).
- Elk nieuw/bewerkt/gewist bericht wordt met tijdstempel gelogd in `telegram/live_log.jsonl` → de groep kan het verleden niet meer opsmukken.
- **VIP-calls** (doorgestuurd uit hun betaalde kanaal, vorm `#GOLD_SELL NOW 4188/4191 … STOP LOSS : 4198`): worden **niet** gekopieerd, alleen gelogd met de leeftijd van de originele post (test, zie §5).
- **Pushmeldingen + commando's** via Mo's eigen Telegram-bot: `/status /open /vandaag /score /pauze /hervat /sluitalles (+ "ja") /help`.

### Harvey 2 (gebouwd 14 okt, nog NIET gestart)
- Zelfde code, start met `python copier.py goldfx` (`START_HARVEY2.bat`), instellingen in `instance_goldfx.txt`.
- Groep **"GOLD FX TRADER"**, **0,02 lot per deel**, magic **202612**, tweede demo-account (€5.000, 1:100), eigen bestanden/bot.
- Nog te doen door Mo: tweede MT5 (of desktop-pc), eigen Telegram-bot-token, accountnummer invullen in `instance_goldfx.txt`.
- Mo wil Harvey 2 op zijn **desktop** draaien (laptop niet overbelasten). Let op: op een tweede computer **nieuw inloggen** op Telegram, de sessie van de laptop niet kopiëren (zelfde sessie op twee IP's kan Telegram blokkeren). In `copier.py` probeert Harvey 2 nu de sessie van Harvey 1 te kopiëren als hij er zelf geen heeft → **aanpassen voor de desktop** (zie §7).

## 3. Bestanden

| Bestand | Wat |
|---|---|
| `copier.py` | De kopieerbot (Harvey 1 en 2). Klasse `Copier`: `on_new/on_edit/on_delete` (Telegram), `_execute` (orders), `tick()` (beheer elke 3 s), `handle_command()` (Telegram-commando's). `configure(name)` laadt `instance_<name>.txt`. |
| `notify.py` | Telegram-bot: meldingen (wachtrij in thread) + `/commando's` ophalen (`getUpdates`, alleen Mo's chat). |
| `audit_signals.py` | Lezer voor SMC-calls (`parse`) + audit van de groepsgeschiedenis tegen M5-goudkoersen. |
| `audit_goldfx.py` | Lezer + audit voor GOLD FX TRADER (7 berichtvormen). |
| `be_varianten.py` | Test van 4 break-even-regels op 399 SMC-calls. |
| `vip_test.py` | Evalueert later de gelogde VIP-calls (na ≥30 verse). |
| `scoreboard.py` | Scorebord uit MT5-deals (ook via `/score`). |
| `tg_export.py`, `tg_export_groep.py` | Telegram-geschiedenis exporteren (2e gebruikt kopie van de sessie). |
| `instance_harvey1.txt`, `instance_goldfx.txt` | MT5-pad + accountnummer per Harvey (geen wachtwoorden!). |
| `*.example.txt` | Sjablonen voor `melding_config*.txt` (bot-token) en `telegram_config.txt` (api_id/hash). Echte bestanden staan alleen op de laptop. |
| `*.bat` | Starters voor Windows. |
| `backtest.py strategy.py risk.py data.py live.py selftest.py config.yaml` | Eerste Harvey 2.0: H4-trendvolger met backtest/walk-forward/Monte Carlo (gezakt, zie §5; `docs/README_h4_framework.md`). |
| `tsmom.py index_trend.py smc.py research2.py research/dip_tp_test.py` | Strategietests (allemaal gezakt). |
| `tests/` | 88 tests met nep-MT5: `bash tests/run_all.sh`. |

Op de laptop staan daarnaast (niet in git): `data_m5/XAUUSD_M5.csv.gz` (goud M5 2015-01..2026-10), `data/`, `data_extra/` (27 markten D1), `telegram/berichten*.json` (exports), `copier_state*.json`, logboeken.

### Technische details die tijd kosten als je ze niet weet
- MetaQuotes-servertijd = **New York-tijd + 7 uur**.
- Kanaalnamen en berichten gebruiken **Unicode-sierletters** (𝐒𝐌𝐂…): altijd `unicodedata.normalize("NFKC", …)`.
- Goud: MT5's tick_value is onbetrouwbaar → euro via `contract_size × prijsverschil / EURUSD`.
- MT5 gaf eerst maar 9 maanden M5: Tools > Opties > Grafieken > Max bars = Unlimited.
- `MetaTrader5`-calls alleen vanuit één draad: commando's worden in de beheerlus verwerkt.
- Met twee MT5's op één pc: `initialize(path=…)` + accountcontrole (`login=` in instance-bestand), anders verbindt een bot met de verkeerde terminal.

## 4. Live resultaten Harvey 1 (12–15 okt, demo, 0,01 lot per deel)

| Datum | Call | € | R |
|---|---|---|---|
| 12 okt | BUY 4204 | +0,97 | +0,02 |
| 12 okt | BUY 4183 | +1,24 | +0,02 |
| 13 okt | SELL 4180 | +1,78 | +0,04 |
| 13 okt | SELL 4192 | +5,67 | +0,11 |
| 14 okt | SELL 4163 (TP2–5) | +22,50 | +0,44 |
| 15 okt | SELL 4145 | **−47,59** | −1,00 |
| 15 okt | SELL 4161 (TP2–5) | +19,75 | +0,36 |
| 15 okt | SELL 4144 | **−55,92** | −1,00 |
| 15 okt | SELL 4157 | +39,85 | +0,81 |
| **Totaal (9 calls)** | 7 winst-calls | **−11,75** | gem **−0,02R** |

- **De groep wiste 4 van de 9 calls die Harvey kopieerde** (2 winnaars, **beide verliezers**). Daarom lijkt de groep "altijd te winnen".
- Bij de −55,92: de groep meldde "TP1 HIT" op hun broker (Exness, XAUUSDm, iets andere koersen); op MetaQuotes kwam de koers net niet tot TP1, daarna volle stop.
- Harvey stond stil van 15 okt 23:05 tot 16 okt 10:31 (MT5-verbinding weg, zie §7) → calls gemist.
- **Beslisregel (vooraf):** na ≥100 afgesloten calls: gemiddeld > 0R met t ≥ 2 → kandidaat voor echt geld. Nu 9/100.

## 5. Alles wat getest is (en de uitkomst)

Werkwijze: regels vooraf vastleggen, kosten mee, walk-forward of kluis. **Bijna alles is gezakt.**

### Eigen strategieën op MT5-data (€3.000, alle kosten)
- **A** H4 Donchian-breakout + EMA200 + ATR-trailing, 6 markten 2014–26: +0,6%/jaar, walk-forward −14,7% → **gezakt**.
- **B** 12-maanden momentum, 6 markten: Sharpe 0,02 → **gezakt**. **C** zelfde op 23–25 markten: Sharpe 0,19, 2e helft vlak → **gezakt**.
- **D** Faber 10-maandenregel S&P500+DAX: 2,9%/jaar tegen kopen-en-houden 8,1% → **gezakt**.
- **E** mechanische SMC (Azië-range sweep + break of structure, "stijl Flexx") op goud M5 2015–26: 1.001 trades, −0,10R, PF 0,82 → **gezakt** (ook DAX/Dow/EURUSD/GBPUSD negatief).
- **F** opening range breakout Dow/DAX: −0,05R → **gezakt**. **G** maandwissel-effect: niet beter dan toeval → **gezakt**.
- **Dip kopen + klein vast doel** (18 okt, n.a.v. screenshots van een trader met alleen winnende 1-lot-trades), goud M5 2015–26, 18 varianten:
  - zonder stop: 99,5–100% winnende trades, maar trades tot 3,3 jaar open, zwevend −22% / −29%; hefboom 1 ≈ kopen-en-houden of slechter; **hefboom 10 of 30: rekening leeg in elke variant**;
  - met stop: elke variant verliest na kosten → **niet bouwen**.

### Signaalgroepen (audit van de geschiedenis)
- **SMC ANALYSIS GOLD:** 5.062 berichten, **35% van de bericht-ID's gewist**, 352/406 calls achteraf bewerkt. 399 calls nagerekend op M5:
  - alles op TP1: 0,00R; delen + BE na TP1: +0,12R (t 3,2); delen, vaste stop: **+0,19R**.
  - Rode vlag: slechts 6% raakt de volle stop (onwaarschijnlijk) → verliezers gewist. Daarom live test.
- **Break-even-test** (399 calls, vooraf vastgelegd): geen BE +0,189R > BE na TP2 +0,160R > BE na TP1 +0,120R > BE op geposte prijs +0,104R → **BREAKEVEN = False** gekozen.
- **GOLD FX TRADER:** 5.179 berichten, 21% gewist, 218/224 calls bewerkt; 220 calls: delen/vaste stop **+0,18R** (t 4,7), 66% winst-calls; volle stop maar 3% (zelfde rode vlag). Overlap met SMC klein (19/129 calls zelfde richting binnen 1u).
- **DIGITAL ASSET CLUB (crypto):** 99,5% van de berichten gewist → niet bruikbaar.
- **VIP-calls van SMC:** geen historiek → alleen vooruit test: na ≥30 verse (≤5 min oud) VIP-calls `vip_test.py` draaien; kopiëren alleen bij > 0R met t ≥ 2. Stand: 3 gelogd (2 vers).

### Hefboom en geldbeheer (berekend voor Mo)
- 0,01 lot goud ≈ 1 oz ≈ €3.600 positie; onderpand ≈ €358 bij 1:10, ≈ €180 bij 1:20 (EU-retail max goud), ≈ €36 bij 1:100.
- Volle stop van een SMC-call (5 delen × 0,01) ≈ €50 (≈1,7% van €3.000). 0,02 lot → ≈ €100.
- 750× hefboom of 0,30 lot per deel (zoals de groepen tonen) = bankroet bij de eerste verliezer op een klein account.
- Met €100–150 kan je bij een EU-broker geen enkel deel van 0,01 lot goud openen.

## 6. Belangrijke context voor echt geld (Belgie)
- FSMA-reglement (2016): brokers mogen in België geen CFD's/forex met hefboom aan consumenten **aanbieden**. Op **eigen initiatief** een account openen valt volgens de FSMA-FAQ niet onder het verbod; de consument wordt niet gestraft. Veel brokers weigeren Belgen toch; offshore-entiteiten (bv. Exness) = geen EU-bescherming.
- Advies aan Mo: EU-gereguleerde broker (CySEC/BaFin/AFM), MT5, check FSMA-waarschuwingslijst. Minimaal ~€500–1.000 (liever €2.500–3.000 voor ~2% risico per call). Geen beleggingsadvies.
- Eerst de ~100 calls op demo.

## 7. Open punten / volgende stappen
1. **Bug (prioriteit):** in `run()`/`beheer()` roept `cp.connect()` bij een verbroken MT5-verbinding `SystemExit` op als `initialize` mislukt. `SystemExit` wordt niet opgevangen door `except Exception` → de beheertaak sterft stil terwijl Telegram blijft draaien. Oplossing: in de beheerlus elke minuut opnieuw proberen, `SystemExit`/fouten opvangen, en Mo via Telegram waarschuwen als MT5 > 5 min weg is. Mo moet dit nog goedkeuren.
2. Mo's laptop slaapstand → "Nooit" (anders mist Harvey nachtcalls; veel calls komen 03:00–06:00 Belgische tijd).
3. Harvey 2 op de desktop: sessie-kopie uitschakelen (alleen kopiëren als het bronbestand bestaat; op desktop eerste keer interactief inloggen), `mt5_path` = standaard MT5-pad, eigen bot-token, accountnummer.
4. Na ≥30 verse VIP-calls: `DATA_INTRADAY.bat` (verse goud-M5) + `python vip_test.py`.
5. Scorebord na ~100 calls → beslissing echt geld (zie §6).
6. Ideeën van Mo die al gezakt zijn niet opnieuw voorstellen zonder nieuwe reden: range-trading, dubbele bodem, dip-kopen zonder stop, strategie-wisselaar, hoge hefboom.

## 8. Lessen (fouten die we al maakten)
- Bestanden naar de laptop: 2× kwam een oude versie aan → altijd md5 controleren na overzetten.
- Unicode-sierletters → NFKC.
- Risicoregel moet naar de eigen trades kijken (magic), niet naar de hele account (Mo's handmatige trades blokkeerden Harvey).
- In de beheerlus eerst sluitende acties, dan verwerken (anders loopt de status een ronde achter).
- Tests altijd in een lege map (oude state-bestanden geven valse fouten).
- Regex met optioneel TP-nummer: "TP 3545" werd 545 → `\d(?!\d)`.
- Hergebruikte scripts achter `if __name__ == "__main__"`.
- Op afstand herstarten: `open_application("Terminal")` opent een nieuw PowerShell-venster als het bot-venster geminimaliseerd is.
- Niets wijzigen aan een draaiende Harvey zonder expliciete vraag van Mo.

## Harvey Lab fase 3 (1 januari 2027)
Volledig verslag: `docs/FASE3.md`. Kort: beweging is voorspelbaar, richting niet genoeg (48,8% gehaald, 54,6% nodig). Geen voordeel na kosten gevonden. De winst van Ridge komt van vijf dagen.
- Code in `fase3/`, los van het lab. **Labbestanden van v1 en de bestanden onder `CODE` in `fase3/toekomst.py` niet wijzigen**: dan vervalt de toekomsttest. `tests/test_fase3.py` bewaakt dat.
- v3 (drie hypothesen) beoordelen: `F3TMP=<lege map> python fase3/toekomst.py <map met nieuwe M5> <kalender.csv>`. Zonder lege map leest het de oude tabel.
- Ticks van de broker verversen op de laptop: `FASE3_TIKKEN.bat`.
