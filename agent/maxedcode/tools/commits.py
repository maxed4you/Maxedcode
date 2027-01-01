"""What cannot be taken back: a press on the screen (computer) or on a page (browser) that sends, pays, posts or deletes.

The user is asked before it in every mode, Auto too. What a press does is the model's to say, whatever the language: no list
of words would know "Оплатить", "Senden" and a paper plane alike. It is demanded of every press and not offered: live on Muse
Glimmer (2027-01-02) an optional mark was never given, a demanded one was right in 6 tasks of 6.

computer and browser have the same three functions: check(a) (also demands the mark), commits(a) (is there a marked press),
asked(a) (what the person who is asked sees: told = the steps, mark = the name of what is pressed).
"""
import re

WHY = "sends, pays, posts or deletes something, and that cannot be taken back"
KEYS = re.compile(r"(^|[\s+])(enter|return|delete|del)(\s|$)", re.I)
REJECTED = "The user rejected the action. Do not retry it; ask what to do instead or continue without it."
# live on Muse: saving a note was marked too, and the user would be asked for nothing
NOT_IT = "saving, searching, opening, choosing, a draft and putting into a basket are not that"
NOBODY = (f"Error: NOT run, nothing of this call: this {WHY}, and there is nobody here to ask. "
          "Do the steps before it, then tell the user what is left for them to press. Do not try it another way.")


def truth(v):
    return str(v).strip().lower() in ("1", "true", "yes")


def presses(do, a):
    """A step that can set something off for good: a click, Enter or Delete, a submit."""
    if do == "click":
        return a.get("button") not in ("right", "middle")
    return do == "key" and bool(KEYS.search(str(a.get("keys")))) or do == "type" and truth(a.get("submit"))


def unsaid(a):
    return a.get("irreversible") in (None, "")


def demand(what):
    return (f"Error: nothing was pressed: {what} does not say irreversible. Send it again with irreversible=true when this very press "
            "sends, posts, pays, orders or deletes something (the user is asked then), with irreversible=false when it does not "
            f"({NOT_IT}). "
            "Every click, Enter, Delete and submit says it.")
