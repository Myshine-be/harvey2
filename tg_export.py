"""Harvey 2.0 — Telegram-geschiedenis exporteren voor een eerlijke audit van een signaalgroep.

Leest ALLE berichten van één groep (alleen lezen, Harvey stuurt nooit iets) en bewaart ze met
exact tijdstip en bewerkingsdatum. Elke call wordt daarna nagerekend tegen de echte goudkoersen uit MT5.

Eerste keer: Telegram vraagt je telefoonnummer en een inlogcode (komt in je Telegram-app).
De inlog wordt bewaard in harvey_telegram.session — deel dat bestand met niemand.
"""
import json
import os
import sys
import unicodedata
from datetime import datetime, timezone

from telethon.sync import TelegramClient

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "telegram")
CFG = os.path.join(HERE, "telegram_config.txt")
GROUP = sys.argv[1] if len(sys.argv) > 1 else "SMC ANALYSIS GOLD"


def read_cfg():
    cfg = {}
    with open(CFG, encoding="utf-8") as f:
        for line in f:
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    if not cfg.get("api_id", "").isdigit() or len(cfg.get("api_hash", "")) < 20:
        raise SystemExit("Vul eerst api_id en api_hash in telegram_config.txt in (zie my.telegram.org).")
    return int(cfg["api_id"]), cfg["api_hash"]


def norm(name):
    """Sierletters (bv. vette Unicode-letters in kanaalnamen) omzetten naar gewone letters."""
    return " ".join(unicodedata.normalize("NFKC", name or "").lower().split())


def main():
    api_id, api_hash = read_cfg()
    os.makedirs(OUT, exist_ok=True)
    with TelegramClient(os.path.join(HERE, "harvey_telegram"), api_id, api_hash) as client:
        target, names = None, []
        for d in client.iter_dialogs():
            names.append(d.name or "")
            if norm(GROUP) in norm(d.name):
                target = d
                break
        if target is None:
            words = norm(GROUP).split()
            close = [n for n in names if any(w in norm(n) for w in words)]
            print(f"Geen groep gevonden met '{GROUP}' in de naam. Lijkt hierop:")
            for n in close[:20]:
                print("   -", n)
            raise SystemExit(1)
        print(f"Groep gevonden: {target.name} — berichten ophalen...")
        msgs = []
        for m in client.iter_messages(target.entity, limit=None):
            msgs.append(dict(
                id=m.id,
                date=m.date.astimezone(timezone.utc).isoformat(),
                edit_date=m.edit_date.astimezone(timezone.utc).isoformat() if m.edit_date else None,
                text=m.message or "",
                photo=bool(m.photo),
                reply_to=m.reply_to.reply_to_msg_id if m.reply_to else None,
                views=m.views,
            ))
        msgs.reverse()
        with open(os.path.join(OUT, "berichten.json"), "w", encoding="utf-8") as f:
            json.dump(dict(group=target.name, exported=datetime.now(timezone.utc).isoformat(), messages=msgs),
                      f, ensure_ascii=False, indent=1)
        print(f"  {len(msgs)} berichten opgeslagen ({msgs[0]['date'][:10] if msgs else '-'} -> "
              f"{msgs[-1]['date'][:10] if msgs else '-'})")

    print("\nKlaar. Zeg tegen Claude dat het klaar is.")


if __name__ == "__main__":
    main()
