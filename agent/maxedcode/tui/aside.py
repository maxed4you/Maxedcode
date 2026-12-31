"""A side question (/btw) and its answer: a panel between the chat and the input.

It takes a part of the screen, not all of it: the turn goes on in the chat above, the input below stays usable. The
answer is drawn as the chat draws one: the reasoning while the model thinks, folded once the answer starts."""
from contextlib import suppress

from rich.text import Text
from textual.containers import Vertical
from textual.widgets import Collapsible

from .look import ACCENT, MUTED, STRONG, markdown
from .widgets import Chat, Chrome, SelStatic


class SideAnswer(Vertical):
    """One side question. Who answers it writes `status`, `think` and `text` and calls show()."""

    def __init__(self, q):
        super().__init__(classes="side-answer")
        self.q, self.think, self.text = q, "", ""
        self.status = "Thinking…"     # shown until the first token; a /btw asked mid-step waits for the step
        self.request = None           # the asyncio task that answers it
        self.done = self.closed = False
        self._folded = False          # the reasoning was folded when the answer began: only once, a click may open it

    def compose(self):
        self.border_title = Text(f" btw · {' '.join(self.q.split())} ", style=f"bold {ACCENT}")
        self.border_subtitle = Text.assemble((" not saved to history · ", MUTED), ("shift+PgUp/PgDn", f"bold {STRONG}"),
                                             (" scroll · ", MUTED), ("esc", f"bold {STRONG}"), (" close ", MUTED))
        self._box = Chat(classes="side-scroll")
        self._box.can_focus = False   # the keyboard stays with the input
        with self._box:
            self._status = Chrome("", classes="side-status")
            yield self._status
            self._inner = SelStatic("")
            self._reasoning = Collapsible(self._inner, title="✻ Reasoning", collapsed=False)
            self._reasoning.display = False
            yield self._reasoning
            self._answer = SelStatic("")      # selectable: the answer can be copied with the mouse, as in the chat
            self._answer.display = False
            yield self._answer

    def on_mount(self):
        self.show()

    def show(self):
        with suppress(Exception):             # not on the screen yet, or closed already
            think, text = self.think.strip(), self.text.strip()
            self._status.display = not think and not text
            self._status.update(Text(self.status, style=f"italic {MUTED}"))
            self._reasoning.display = bool(think)
            self._inner.update(Text(think, style="italic"))
            self._answer.display = bool(text)
            if text:
                self._answer.update(markdown(text))
                if think and not self._folded:
                    self._folded = self._reasoning.collapsed = True
            self._box.stick()

    def scroll_page(self, up):
        if up:
            self._box.follow = False
            self._box.scroll_page_up(animate=False)
        else:
            self._box.scroll_page_down(animate=False)
