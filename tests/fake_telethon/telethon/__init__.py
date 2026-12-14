"""Nep-Telethon voor tests van run(): vaste chatlijst, handlers worden bewaard, geen netwerk."""
import asyncio, types
HANDLERS = []
DIALOGS = [("𝐒𝐌𝐂 𝐀𝐍𝐀𝐋𝐘𝐒𝐈𝐒 𝐆𝐎𝐋𝐃", "smc"), ("𝐆𝐎𝐋𝐃 𝐅𝐗 𝐓𝐑𝐀𝐃𝐄𝐑", "gfx"), ("Iets anders", "x")]
LOOPTIJD = [1.0]
class _Ev:
    def __init__(self, chats=None): self.chats = chats
class events:
    class NewMessage(_Ev): kind = "new"
    class MessageEdited(_Ev): kind = "edit"
    class MessageDeleted(_Ev): kind = "del"
class TelegramClient:
    def __init__(self, session, api_id, api_hash): self.session = session
    async def start(self): pass
    async def iter_dialogs(self):
        for n, e in DIALOGS:
            yield types.SimpleNamespace(name=n, entity=e)
    def on(self, ev):
        def deco(fn): HANDLERS.append((type(ev).kind, ev.chats, fn)); return fn
        return deco
    async def run_until_disconnected(self):
        await asyncio.sleep(LOOPTIJD[0])
