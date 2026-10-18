# Werkafspraken voor AI-assistenten (ChatGPT/Codex én Claude)

Deze repository wordt bewerkt door **twee AI's**: ChatGPT/Codex en Claude. Mo (eigenaar) beslist.
Lees **eerst `docs/HANDOVER.md`**: daar staat wat Harvey is, wat al getest is en wat er misliep.

## Taal en toon
- Mo schrijft Nederlands (België). Antwoord in het Nederlands, eenvoudig en eerlijk.
- Mo werkt voltijds en gebruikt dit om op afstand te volgen: concrete stappen, geen jargon zonder uitleg.

## Harde regels (niet onderhandelbaar)
1. **Nooit beweren dat iets winstgevend is zonder bewijs op ongeziene data.**
   - Nieuwe strategie: regels VOORAF vastleggen (in de docstring, met datum), ontwikkelen op 2015–2022,
     pas daarna één keer testen op 2023–nu ("de kluis"). Niet bijschaven na het zien van de kluis.
   - Een signaalgroep: alleen live meelezen bewijst iets (groepen wissen verliezers; zie HANDOVER).
   - Kosten (spread, commissie, swap) altijd meerekenen.
2. **Alleen demo.** `copier.py` weigert een echt account (`allow_live=False`). Dat slot niet weghalen zonder expliciete toestemming van Mo.
3. **Geen geheimen in de repo**: geen bot-tokens, Telegram api_id/api_hash, `.session`-bestanden, wachtwoorden, accountgegevens.
   Gebruik de `*.example.txt`-sjablonen. `.gitignore` niet afzwakken.
4. **Niets aan een draaiende Harvey veranderen zonder dat Mo erom vraagt.** "Wat ga je nu doen?" is geen toestemming.
5. **Geen stop-loss weghalen, geen martingale/grid/averaging-down, geen hefboom verhogen** om resultaten mooier te maken.
6. **Minimale impact**: bestaande bestanden aanpassen, niet herschrijven. Elke wijziging klein en uitlegbaar.

## Werkwijze met git
- Werk op een **eigen branch** (`chatgpt/<onderwerp>` of `claude/<onderwerp>`), nooit rechtstreeks op `main`.
- Open een **pull request** met: wat, waarom, hoe getest, risico's. De andere AI reviewt; **Mo merget**.
- **Alle tests moeten slagen** vóór een PR: `bash tests/run_all.sh` (nep-MT5, geen echte MT5 nodig).
- Nieuwe functie = nieuwe test in `tests/` (gebruik `tests/mock_mt5/MetaTrader5.py`).
- Raak je `copier.py` aan: test zowel Harvey 1 (standaard) als Harvey 2 (`instance_goldfx.txt`).

## Laptop van Mo
- Harvey draait op Windows in `C:\Users\alibo\Documents\harvey2` (zelfde platte mapindeling als deze repo).
- Na een merge moet de nieuwe code naar de laptop en moet de kopieerbot **herstarten** (alleen als er geen open trades zijn).
- Controleer na overzetten de bestanden (md5) — er zijn eerder oude versies op de laptop terechtgekomen.
