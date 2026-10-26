"""Harvey 2.0 — pushmeldingen via je eigen Telegram-bot.

Instellen (eenmalig):
  1. Open in Telegram @BotFather, stuur /newbot en volg de stappen (of gebruik de token van je oude Harvey-bot).
  2. Plak de token in melding_config.txt achter bot_token=
  3. Stuur in Telegram één bericht (bv. /start) naar je bot. Harvey vindt je chat_id dan zelf en bewaart die.
Zonder token werkt Harvey gewoon verder, alleen zonder meldingen.
"""
import json
import logging
import os
import queue
import threading
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, "melding_config.txt")
log = logging.getLogger("kopieerbot")


def _read(path=None):
    path = path or CFG
    cfg = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg[k.strip()] = v.strip()
    return cfg


def _write_chat_id(chat_id, path=None):
    path = path or CFG
    lines = open(path, encoding="utf-8").read().splitlines() if os.path.exists(path) else []
    out, done = [], False
    for ln in lines:
        if ln.strip().startswith("chat_id"):
            out.append(f"chat_id={chat_id}")
            done = True
        else:
            out.append(ln)
    if not done:
        out.append(f"chat_id={chat_id}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


class Notifier:
    def __init__(self, token=None, chat_id=None, opener=None, cfg_path=None, listen=True):
        self.cfg_path = cfg_path or CFG
        cfg = _read(self.cfg_path)
        self.token = token if token is not None else cfg.get("bot_token", "")
        self.chat_id = chat_id if chat_id is not None else cfg.get("chat_id", "")
        self._open = opener or (lambda req: urllib.request.urlopen(req, timeout=10).read())
        self.q = queue.Queue()
        self.commands = queue.Queue()  # binnenkomende /commando's van Mo (verwerkt door de kopieerbot)
        self.enabled = len(self.token) > 20
        if not self.enabled:
            log.info(f"Geen bot_token in {os.path.basename(self.cfg_path)}: meldingen staan uit.")
            return
        threading.Thread(target=self._worker, daemon=True).start()
        if listen:  # 26-10-2026: twee Harvey's op één bot -> maar één mag /commando's ophalen
            threading.Thread(target=self._listen, daemon=True).start()

    def _api(self, method, **params):
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        data = urllib.parse.urlencode(params).encode() if params else None
        return json.loads(self._open(urllib.request.Request(url, data=data)))

    def _find_chat(self):
        try:
            upd = self._api("getUpdates").get("result", [])
            for u in reversed(upd):
                msg = u.get("message") or u.get("edited_message")
                if msg and msg.get("chat", {}).get("type") == "private":
                    self.chat_id = str(msg["chat"]["id"])
                    _write_chat_id(self.chat_id, self.cfg_path)
                    log.info("Meldingen: je chat met de bot is gevonden en bewaard.")
                    return True
        except Exception as e:
            log.warning(f"Meldingen: bot niet bereikbaar ({e})")
        return False

    def _listen(self):
        """Haalt elke 3 s nieuwe berichten aan de bot op; alleen /commando's uit JOUW chat worden doorgegeven."""
        offset = None
        try:  # oude berichten overslaan: begin na het laatste bestaande bericht
            upd = self._api("getUpdates", offset=-1).get("result", [])
            offset = upd[-1]["update_id"] + 1 if upd else None
        except Exception as e:
            log.warning(f"Commando's: bot niet bereikbaar ({e})")
        while True:
            try:
                params = {"timeout": 0}
                if offset is not None:
                    params["offset"] = offset
                for u in self._api("getUpdates", **params).get("result", []):
                    offset = u["update_id"] + 1
                    msg = u.get("message") or {}
                    text = (msg.get("text") or "").strip()
                    if not text.startswith("/"):
                        continue
                    if self.chat_id and str(msg.get("chat", {}).get("id")) != str(self.chat_id):
                        continue  # vreemde chat: negeren
                    self.commands.put(text)
            except Exception as e:
                log.debug(f"Commando's ophalen mislukt ({e})")
            time.sleep(3)

    def __call__(self, text):
        if self.enabled:
            self.q.put(text)

    def _worker(self):
        warned = False
        while True:
            text = self.q.get()
            if not self.chat_id and not self._find_chat():
                if not warned:
                    log.warning("Meldingen: stuur eerst /start naar je bot in Telegram.")
                    warned = True
                continue
            try:
                self._api("sendMessage", chat_id=self.chat_id, text=text, disable_web_page_preview="true")
            except Exception as e:
                log.warning(f"Melding niet verstuurd ({e})")
