"""/voice in the terminal: what is said goes into this session as if it was typed, the last answer is read aloud."""
import asyncio

from . import client, install, settings
from .languages import chosen, pack


async def command(app, arg):
    arg = arg.strip().lower()
    if arg in ("off", "stop") or not arg and getattr(app, "voice", None):
        app.voice = None
        got = await asyncio.to_thread(client.call, "detach", name="terminal")
        if arg == "stop":
            await asyncio.to_thread(client.stop)
        off = arg == "stop" or not got or got.get("ended")
        return await app.note("voice: off" if off else "voice: this session is no longer connected, it still listens for its name (/voice stop ends it)")
    if arg not in ("", "on"):
        return await app.note("Usage: /voice (talk to this session) | /voice off | /voice stop", "yellow")
    if not install.ready():
        await app.note(f"voice: first start, downloading about {install.need()} MB; everything runs on this computer …")
        try:
            await asyncio.to_thread(install.install)
        except (OSError, RuntimeError) as e:
            return await app.note(f"voice: {e}", "red")
    error = await asyncio.to_thread(client.start, session=True)
    got = None if error else await asyncio.to_thread(client.call, "attach", name="terminal")
    if error or not got or got.get("error"):
        return await app.note(f"voice: {error or (got or {}).get('error') or 'it does not answer'}", "red")
    app.voice = mark = object()
    app.voice_task = asyncio.create_task(listen(app, mark))      # not a Textual worker: Esc cancels those
    await asyncio.to_thread(client.call, "listen")
    cfg = settings()
    await app.note(f"voice: listening. Say \"{(cfg['word'] or pack(chosen(cfg))['names'][0]).split(',')[0]}\" or press {cfg['hotkey'] or 'the orb'}; /voice again turns it off")


async def listen(app, mark):
    at = -1
    while app.voice is mark:
        got = await asyncio.to_thread(client.events, at, 20, "terminal")
        if app.voice is not mark:
            return
        if got is None:
            app.voice = None
            return await app.note("voice: it was closed")
        at = got["next"]
        for ev in got["events"]:
            if ev["type"] == "command":
                await asyncio.to_thread(client.call, "turn", phase="start", prompt=ev["text"], steps=False)
                await app.on_prompt_submitted(None, queued=ev["text"])
            elif ev["type"] == "side" and not ev.get("passed"):
                await app.note(f"voice: {ev['text']} → {ev['answer']}")
            elif ev["type"] == "stop":
                app.action_cancel()
            elif ev["type"] == "attached" and ev.get("name") != "terminal":
                app.voice = None             # another window took it over
                await app.note("voice: moved to another window")


async def turn_over(app, text):
    """The turn's last answer, said aloud."""
    if getattr(app, "voice", None) is None:
        return
    if text.strip():
        await asyncio.to_thread(client.call, "turn", phase="message", text=text)
    await asyncio.to_thread(client.call, "turn", phase="end")
