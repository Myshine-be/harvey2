# Harvey

Mo's tradingbot voor goud (XAUUSD) op MetaTrader 5. **Alleen demo.**

Harvey leest een Telegram-signaalgroep mee en kopieert elke goud-call automatisch op MT5: één positie per take-profit, met de stop-loss van de call, dagstop, 24-uurs timeout en Telegram-meldingen en -commando's.

- **Stand van zaken, testresultaten en open punten:** [`docs/HANDOVER.md`](docs/HANDOVER.md)
- **Werkafspraken voor ChatGPT/Codex en Claude:** [`AGENTS.md`](AGENTS.md)

## Starten (Windows, MT5 open en ingelogd op demo, Algo Trading AAN)
```
pip install MetaTrader5 telethon pandas numpy
START_KOPIEERBOT.bat        # Harvey 1: SMC ANALYSIS GOLD, 0,01 lot per deel
START_HARVEY2.bat           # Harvey 2: GOLD FX TRADER, 0,02 lot per deel (instance_goldfx.txt)
```
Eerst invullen (staan niet in git): `telegram_config.txt` (api_id/api_hash van my.telegram.org) en `melding_config.txt` (bot-token). Gebruik de `*.example.txt`-sjablonen.

## Telegram-commando's
`/status` `/open` `/vandaag` `/score` `/pauze` `/hervat` `/sluitalles` `/help`

## Tests
```
bash tests/run_all.sh      # 88 tests met een nep-MT5, geen echte MT5 of Telegram nodig
```
