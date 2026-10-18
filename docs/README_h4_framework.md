# Harvey 2.0

H4-trendvolger voor MT5: EURUSD, GBPUSD, USDJPY, AUDUSD, goud, zilver.
Afgesteld op €3.000, hefboom 1:10, demo.

## De strategie in 5 regels
1. **Entry long:** H4-close breekt vers boven het hoogste high van 55 bars én staat boven EMA200. Short = spiegelbeeld.
2. **Stop:** 3× ATR(20) vanaf entry, daarna chandelier-trailing (alleen strakker). Geen take-profit.
3. **Grootte:** elke trade riskeert 0,5% van equity (~€15). Is de kleinste lot al te groot → trade overslaan.
4. **Portfolio:** max 3% totaal open risico, max 2 trades in dezelfde valutarichting, max 50% margin.
5. **Noodremmen:** -2% op een dag → stop voor die dag. -15% vanaf top → volledig stop.

## Stappen (Windows-pc met MT5 open en ingelogd op je demo)
```
pip install MetaTrader5 pandas numpy pyyaml
python selftest.py            # bewijst dat de code werkt (synthetische data)
python data.py                # haalt echte H4-historiek + broker-specs op
python backtest.py --data data   # ECHTE test, rapport in reports/report.txt
```
**Alleen als het verdict "KLAAR VOOR DEMO" zegt:**
```
python live.py                # draait op demo, laat de pc aan staan
```
Zet in MT5 de knop **Algo Trading** aan. Logboek: `harvey.log`.

## Hoe je het rapport leest
- **Walk-forward**: optimaliseert op 24 maanden, test blind op de 6 maanden erna. Dit is het belangrijkste getal, niet de basisbacktest.
- **Gevoeligheid**: alle 9 combinaties moeten ongeveer goed zijn. Eén uitschieter = toeval.
- **Monte Carlo**: realistische slechtste drawdown en verliesreeks. Reken erop.
- Faalt een check → niet live. Niet zelf parameters bijdraaien tot het wel lukt: dat is precies hoe Harvey 1 overfit raakte.

## Verwachtingen
- Winrate ~40%. Reeksen van 10+ verliezers en maanden zonder groei zijn normaal.
- Winst komt van een paar grote trends per jaar.
- Goud/zilver worden bij €3k vaak overgeslagen (0,01 lot is al te groot voor €15 risico). Dat is bewust.
- Demo minstens 4–8 weken; vergelijk demo-trades met wat de backtest over dezelfde periode zou doen.

## Instellingen
Alles staat in `config.yaml`. Broker-suffix (bv. `EURUSD.r`)? Pas `broker:` aan.
Echt geld kan pas met `allow_live: true` — doe dat pas na een geslaagde demo.
Na een -15%-stop: zet in `state.json` `"halted": false` om verder te gaan (bewust handwerk).
