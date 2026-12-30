"""How the calls of one reply run (terminal, headless and subagents alike).

A reply may hold the edits and the check of them: one model step instead of two. The order stays the model's own;
neighbouring reads run together; and once an edit has failed, the commands after it do not run: they would check code
that was not changed. Other edits still run (each file on its own), and so do reads."""
from ..shelltool import NAME as SHELL_TOOL

EDITS = {"edit_file", "write_file", "patch", "apply_diff"}
COMMANDS = {SHELL_TOOL, "py_run"}
_FAILED = ("Error", "Tool error", "The user rejected", "Interrupted")


def groups(parallel):
    """[True, True, False, True] -> [[0, 1], [2], [3]]: the calls that may run together, in the order given."""
    out = []
    for i, safe in enumerate(parallel):
        if safe and out and parallel[out[-1][-1]]:
            out[-1].append(i)
        else:
            out.append([i])
    return out


class Barrier:
    def __init__(self):
        self.failed = ""        # the first edit of this reply that did not land

    def skip(self, name):
        """The result of a call that must not run any more, or None."""
        if not self.failed or name not in COMMANDS:
            return None
        return (f"Not executed: {self.failed} failed earlier in this reply, so this command would have run on unchanged "
                "code. Fix that edit and send it again together with this command.")

    def done(self, name, args, out):
        if name in EDITS and not self.failed and str(out or "").lstrip().startswith(_FAILED):
            path = str((args or {}).get("path") or "").replace("\\", "/").rsplit("/", 1)[-1]
            self.failed = name + (f" of {path}" if path else "")
