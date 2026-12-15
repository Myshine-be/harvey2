# Harvey

Mo's tradingbot voor goud (XAUUSD) op MetaTrader 5. **Alleen demo.**

Harvey leest een Telegram-signaalgroep mee en kopieert elke goud-call automatisch op MT5: één positie per take-profit, met de stop-loss van de call, dagstop, 24-uurs timeout en Telegram-meldingen en -commando's.

- **Stand van zaken, testresultaten en open punten:** [`docs/HANDOVER.md`](docs/HANDOVER.md)
- **Werkafspraken voor ChatGPT/Codex en Claude:** [`AGENTS.md`](AGENTS.md)

## Starten (Windows, MT5 open en ingelogd op demo, Algo Trading AAN)
```
pip install MetaTrader5 telethon pandas numpy
START_HARVEY_BEIDE.bat      # SMC ANALYSIS GOLD + GOLD FX TRADER in één proces, één Telegram-login (aanrader)
START_KOPIEERBOT.bat        # alleen SMC ANALYSIS GOLD
START_HARVEY_ZELF.bat       # Harvey handelt ZELF (zelf.py, Flexx-zones H1), geen Telegram-groep nodig — demo-proef sinds 15-12-2026
```
Eerst invullen (staan niet in git): `telegram_config.txt` (api_id/api_hash van my.telegram.org) en `melding_config.txt` (bot-token). Gebruik de `*.example.txt`-sjablonen.

## Telegram-commando's
`/status` `/open` `/vandaag` `/score` `/pauze` `/hervat` `/sluitalles` `/versie` `/help`

## Tests
```
bash tests/run_all.sh      # alle tests met een nep-MT5, geen echte MT5 of Telegram nodig
python bewijs.py maak      # MANIFEST.json (vingerafdruk van de build) vóór elke uitrol
python tools/replay_ab.py OUD NIEUW live_log.jsonl live_log_goldfx.jsonl:goldfx   # A/B op echte berichten
```

## Veiligheid en bewijs (sinds 07-12-2026)
- **Build-vingerafdruk** bij elke start (log + Telegram + `/versie`), en controle dat de bestanden kloppen met `MANIFEST.json`.
- **Hartslag** elk half uur in het log; **stilte-alarm** als een groep 12 u niets stuurt terwijl de markt open is.
- **Engine-status** per groep in `/status`: KIJKT / IN TRADE / PAUZE / NIEUWSPAUZE / DAGSTOP, plus 30 dagen-cijfers.
- **ZIT UIT**: call met > 2,5% risico, of samen met de open trades > 6%, wordt overgeslagen.
- **Nieuwspauze**: geen nieuwe calls 30 min voor/na zwaar USD-nieuws (ForexFactory-kalender); overgeslagen calls worden gelogd.
- **Tijdmachine** (sinds 14-12-2026): bij elke gekopieerde call 10.000 replays van de volgende 24 u uit de eigen M5-koersen van goud → kans TP1/stop eerst en verwachte R in de melding. Alleen info (schaduwtest in `/score`), geen filter. Historische test: `python tools/tijdmachine_test.py berichten.json berichten_goldfx.json XAUUSD_M5.csv.gz`.
- **Controle-checklist** in elke melding: stop, risico %, totaal %, nieuws, ruimte tot dagstop, R:R.
- Ideeën en hun uitkomst: [`docs/IDEEEN.md`](docs/IDEEEN.md).
