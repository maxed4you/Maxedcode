"""A temporary chat of the app window (the ghost), seen from its turn: nothing of the chat is written down.

Between two turns an ordinary chat lives in its session file. A temporary one lives only in the memory of the window's
server (webapp/ghosts.py): it goes into the turn with the message, on stdin, and every save comes back as a line on
stdout that the server keeps to itself. AGENT_GHOST names the chat's own folder for what tools cannot do without
(a long output, a log, a copy for /undo, temporary files): config.WORK. The server deletes it when the chat is closed.

No imports from maxedcode: config reads this before everything else.
"""
import json
import os

FOLDER = os.environ.get("AGENT_GHOST") or ""
ON = bool(FOLDER)
# One more line of <env>. It is part of the chat's own prefix, after the system turn all chats share.
NOTE = ("Temporary chat: the user wants no trace of it. Do not save anything about it to memory or notes, and create files only "
        "when asked.\n") if ON else ""
CHAT = {}                # the chat as the server keeps it: a session file's fields, {} before the first turn
_TOLD = [False]          # this process got the chat from the server, so it gives it back (a maxedcode it starts does not)


def read(text):
    """What came on stdin -> the prompt. A temporary chat's turn gets {"prompt", "chat"}."""
    if not ON:
        return text
    try:
        data = json.loads(text)
        prompt = data["prompt"]
    except (ValueError, KeyError, TypeError):
        return text
    CHAT.update(data.get("chat") or {})
    _TOLD[0] = True
    return str(prompt)


def keep(chat):
    """Saves the chat: back to the server, in one line."""
    if _TOLD[0]:
        print(json.dumps({"type": "ghost", "chat": chat}, ensure_ascii=False), flush=True)
