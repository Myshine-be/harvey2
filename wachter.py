"""Harvey WACHTER (30-12-2026) — apart programma dat over Harvey waakt.

Op 24-12-2026 om 17:52 bleef Harvey hangen in "MT5-verbinding weg, opnieuw verbinden..." en niemand merkte het:
het alarm zat in hetzelfde programma en hing dus mee. Daarom een eigen proces, gestart door copier.py.
Harvey schrijft elke ronde hartslag.json; is die te oud of is Harvey weg, dan stuurt de wachter een Telegram-bericht.
Hij herstart niets en plaatst geen orders. Staat de laptop uit of slaapt hij, dan kan ook de wachter niets melden;
na het wakker worden wel.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HARTSLAG = os.path.join(HERE, "hartslag.json")
MAX_STIL = 180          # seconden zonder hartslag -> alarm
HERHAAL = 6 * 3600      # zolang het duurt, elke 6 uur opnieuw


def klop(status="ok", bezig_s=0, pad=None, nu=None):
    """Hartslag schrijven. bezig_s: zo lang mag Harvey nu stil zijn (bv. de nachtelijke kluis-update)."""
    pad, nu = pad or HARTSLAG, nu or time.time()
    try:
        with open(pad + ".tmp", "w", encoding="utf-8") as f:
            json.dump(dict(t=nu, tot=nu + bezig_s, status=status, pid=os.getpid()), f)
        os.replace(pad + ".tmp", pad)
    except OSError:
        pass            # een hartslag mag Harvey nooit stilleggen


def leeft(pid):
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == 259
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class Wachter:
    def __init__(self, pid, meld, pad=None, leeft=leeft, start=None):
        self.pid, self.meld, self.pad, self.leeft = pid, meld, pad or HARTSLAG, leeft
        self.alarm = 0          # tijd van het laatste alarm (0 = alles goed)
        self.start = start or time.time()
        self.vorige = None      # vorige ronde; een groot gat = de laptop sliep
        self.coulance = 0

    def ronde(self, nu=None):
        """Eén controle. Geeft False als de wachter mag stoppen."""
        nu = nu or time.time()
        gat = nu - self.vorige if self.vorige else 0
        self.vorige = nu
        if gat > MAX_STIL:          # net wakker: geef Harvey twee minuten om weer op gang te komen
            self.coulance = nu + 120
            if gat > 1800:
                self.meld(f"😴 De laptop sliep {gat / 3600:.1f} uur. Al die tijd handelde Harvey niet.")
        try:
            with open(self.pad, encoding="utf-8") as f:
                h = json.load(f)
        except (OSError, ValueError):
            h = {}
        if h.get("pid") not in (None, self.pid):
            return False        # er draait een nieuwere Harvey met zijn eigen wachter
        if h.get("status") == "gestopt":
            self.meld("⏹ Harvey is gestopt. Hij handelt niet meer tot je hem opnieuw start.")
            return False
        if not self.leeft(self.pid):
            self.meld("🚨 Harvey is weggevallen (venster dicht of gecrasht). Hij handelt niet meer. "
                      "Kijk in MT5 of er nog een trade open staat; SL en TP blijven bij de broker actief.")
            return False
        stil = nu - max(h.get("t", self.start), h.get("tot", 0))
        if stil > MAX_STIL and nu < self.coulance:
            return True
        if stil > MAX_STIL and nu - self.alarm > HERHAAL:
            self.alarm = nu
            self.meld(f"🚨 Harvey hangt: al {stil / 60:.0f} minuten geen teken van leven (laatst: "
                      f"{h.get('status', 'onbekend')}). Hij opent en sluit nu niets zelf; SL en TP blijven bij de "
                      "broker actief. Kijk of MT5 open is en herstart Harvey.")
        elif stil <= MAX_STIL and self.alarm:
            self.alarm = 0
            self.meld("✅ Harvey geeft weer een teken van leven.")
        return True


def start_wachter(cfg):
    """Start de wachter los van dit venster. Geeft True als het lukte."""
    try:
        kw = dict(cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.name == "nt":     # geen venster, eigen groep: overleeft het sluiten van Harvey's venster
            kw["creationflags"] = 0x08000000 | 0x00000200
        else:
            kw["start_new_session"] = True
        subprocess.Popen([sys.executable, os.path.join(HERE, "wachter.py"), str(os.getpid()), cfg], **kw)
        return True
    except OSError:
        return False


def main():
    from notify import Notifier
    pid, cfg = int(sys.argv[1]), sys.argv[2]
    nb = Notifier(cfg_path=cfg, listen=False)

    def meld(tekst):            # rechtstreeks en met herkansing: dit bericht mag niet verloren gaan
        for wacht in (0, 10, 30, 60, 300):
            time.sleep(wacht)
            try:
                nb._api("sendMessage", chat_id=nb.chat_id, text=tekst)
                return
            except Exception:  # noqa: BLE001
                continue
    if not nb.enabled or not nb.chat_id:
        return
    w = Wachter(pid, meld)
    while w.ronde():
        time.sleep(30)


if __name__ == "__main__":
    main()
