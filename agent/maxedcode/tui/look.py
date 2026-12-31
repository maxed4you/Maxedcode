"""The terminal's look in one place: the same black, thin greys and one accent as the app window (ui/src/styles.scss).

Textual's own theme colours what no rule of ours does (scroll bars, the marked row of a list), rich's colours the
answers' markdown, and a pygments style their code. dress() puts them on the app."""
from pygments.style import Style
from pygments.token import Comment, Error, Generic, Keyword, Name, Number, Operator, Punctuation, String, Token
from rich.markdown import Markdown
from rich.syntax import PygmentsSyntaxTheme
from rich.theme import Theme as RichTheme
from textual.theme import Theme

from .links import chat_md

ACCENT, TEXT, STRONG, MUTED, LINE = "#d97757", "#c8c8c8", "#f2f2f2", "#9a9a9a", "#2c2c2c"

THEME = Theme(
    name="maxedcode", dark=True, primary=ACCENT, secondary="#e08c6f", accent=ACCENT, foreground=TEXT, background="#000000",
    surface="#0d0d0d", panel="#1c1c1c", success="#98c379", warning="#e5c07b", error="#e06c75",
    variables={
        "scrollbar": LINE, "scrollbar-hover": "#4a4a4a", "scrollbar-active": ACCENT, "scrollbar-background": "#000000",
        "scrollbar-background-hover": "#000000", "scrollbar-background-active": "#000000", "scrollbar-corner-color": "#000000",
        "block-cursor-background": "#2b1d17", "block-cursor-foreground": STRONG, "block-cursor-text-style": "none",
        "block-cursor-blurred-background": "#1c1c1c", "block-cursor-blurred-foreground": TEXT, "block-hover-background": "#161616",
        "input-selection-background": "#3a2a22",
    })

MARKDOWN = RichTheme({
    "markdown.h1": f"bold {STRONG}", "markdown.h2": f"bold {STRONG}", "markdown.h3": f"bold {STRONG}", "markdown.h4": f"bold {TEXT}",
    "markdown.h5": f"bold {TEXT}", "markdown.h6": f"bold {MUTED}", "markdown.h1.border": LINE, "markdown.strong": f"bold {STRONG}",
    "markdown.code": f"{STRONG} on #1c1c1c", "markdown.block_quote": MUTED, "markdown.hr": LINE,
    "markdown.item.bullet": ACCENT, "markdown.item.number": ACCENT, "markdown.list": TEXT,
    "markdown.link": "#e08c6f underline", "markdown.link_url": "#e08c6f underline",
    "markdown.table.border": LINE, "markdown.table.header": f"bold {STRONG}",
})


class CodeStyle(Style):
    """Code in answers: the window's colours (--tk, --ts ... of styles.scss)."""
    background_color = "#0d0d0d"
    styles = {
        Token: TEXT, Punctuation: TEXT, Operator: MUTED, Comment: "#7a7a7a", Keyword: "#e08c6f", String: "#98c379", Number: "#e5c07b",
        Name: TEXT, Name.Function: "#7cb3f0", Name.Class: "#7cb3f0", Name.Builtin: "#56b6c2", Name.Constant: "#56b6c2",
        Name.Decorator: "#e5c07b", Name.Tag: "#e08c6f", Name.Attribute: "#e5c07b", Generic.Deleted: "#e06c75",
        Generic.Inserted: "#98c379", Generic.Heading: f"bold {STRONG}", Error: TEXT,
    }


CODE = PygmentsSyntaxTheme(CodeStyle)


def markdown(text):
    """An answer as the chat draws it (links.chat_md) in these colours."""
    return Markdown(chat_md(text), code_theme=CODE)


def dress(app):
    """The colours of everything the app draws."""
    app.register_theme(THEME)
    app.theme = THEME.name
    app.console.push_theme(MARKDOWN)
