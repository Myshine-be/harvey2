import os
import sys, json, time, queue
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import notify as N
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
calls = []
UPD = [[{"update_id": 5, "message": {"chat": {"id": 42, "type": "private"}, "text": "/oud"}}],   # offset=-1
       [{"update_id": 6, "message": {"chat": {"id": 42, "type": "private"}, "text": "/status"}},
        {"update_id": 7, "message": {"chat": {"id": 99, "type": "private"}, "text": "/sluitalles ja"}},
        {"update_id": 8, "message": {"chat": {"id": 42, "type": "private"}, "text": "hallo"}}]]
def opener(req):
    url = req.full_url; data = req.data.decode() if req.data else ""
    calls.append((url.split("/")[-1], data))
    if url.endswith("getUpdates"):
        return json.dumps({"result": UPD.pop(0) if UPD else []}).encode()
    return json.dumps({"ok": True}).encode()
n = N.Notifier(token="x" * 30, chat_id="42", opener=opener)
time.sleep(4.5)
got = []
while not n.commands.empty(): got.append(n.commands.get())
ok(f"alleen /status van Mo's chat doorgegeven ({got})", got == ["/status"])
ok("oud commando van voor de start genegeerd", "/oud" not in got)
ok("vreemde chat genegeerd (/sluitalles ja van iemand anders)", "/sluitalles ja" not in got)
ok("offset meegegeven (geen dubbele verwerking)", any("offset=7" in d or "offset=9" in d for u, d in calls if u == "getUpdates"))
print("ALLES OK")
