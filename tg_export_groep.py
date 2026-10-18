"""Harvey 2.0 — geschiedenis van EEN ANDERE groep exporteren, terwijl de kopieerbot gewoon blijft draaien.

    python tg_export_groep.py "GOLD FX TRADER" goldfx

- Gebruikt een KOPIE van je Telegram-inlog (harvey_export.session), zodat de draaiende kopieerbot niet gestoord wordt.
- Schrijft naar telegram/berichten_<kort>.json (de export van SMC ANALYSIS GOLD blijft onaangeroerd).
- Alleen lezen: Harvey stuurt nooit iets.
"""
import json
import os
import shutil
import sys
from datetime import datetime, timezone

from telethon.sync import TelegramClient

from tg_export import HERE, OUT, norm, read_cfg

GROUP = sys.argv[1]
SHORT = sys.argv[2]


def main():
    api_id, api_hash = read_cfg()
    os.makedirs(OUT, exist_ok=True)
    src, dst = os.path.join(HERE, "harvey_telegram.session"), os.path.join(HERE, "harvey_export.session")
    shutil.copyfile(src, dst)
    with TelegramClient(os.path.join(HERE, "harvey_export"), api_id, api_hash) as client:
        target, names = None, []
        for d in client.iter_dialogs():
            names.append(d.name or "")
            if norm(GROUP) in norm(d.name):
                target = d
                break
        if target is None:
            print(f"Geen groep gevonden met '{GROUP}' in de naam. Lijkt hierop:")
            for n in [n for n in names if any(w in norm(n) for w in norm(GROUP).split())][:20]:
                print("   -", n)
            raise SystemExit(1)
        print(f"Groep gevonden: {target.name} — berichten ophalen...")
        msgs = []
        for m in client.iter_messages(target.entity, limit=None):
            fwd = getattr(m, "fwd_from", None)
            msgs.append(dict(
                id=m.id,
                date=m.date.astimezone(timezone.utc).isoformat(),
                edit_date=m.edit_date.astimezone(timezone.utc).isoformat() if m.edit_date else None,
                text=m.message or "",
                photo=bool(m.photo),
                reply_to=m.reply_to.reply_to_msg_id if m.reply_to else None,
                views=m.views,
                fwd_date=fwd.date.astimezone(timezone.utc).isoformat() if fwd and getattr(fwd, "date", None) else None,
            ))
        msgs.reverse()
        path = os.path.join(OUT, f"berichten_{SHORT}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dict(group=target.name, exported=datetime.now(timezone.utc).isoformat(), messages=msgs),
                      f, ensure_ascii=False, indent=1)
        print(f"  {len(msgs)} berichten opgeslagen in {os.path.basename(path)} "
              f"({msgs[0]['date'][:10] if msgs else '-'} -> {msgs[-1]['date'][:10] if msgs else '-'})")
    print("\nKlaar. Je mag dit venster sluiten. Harvey's kopieerbot draait gewoon verder.")


if __name__ == "__main__":
    main()
