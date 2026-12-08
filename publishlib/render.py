"""`publish render`: a product printed for a person to read (design 4). A pure part: it gets what it prints and writes nothing.

The order: the marking line, then (for a product that is not releasable) NOT RELEASABLE and every reason, the title, the audience
and each section with its statements; the marking line again at the end. A releasable product begins with its marking line; one
that is not begins with NOT RELEASABLE, so the first thing a reader meets is that it must not go out (design P45 over P44: where
both cannot hold the cautious one wins, and the marking is the second line). Facts and judgements are printed apart: a fact with
its basis, a judgement with its confidence word and the statement numbers it rests on; a suggested statement is labelled
[SUGGESTED]. Every text from a record comes in already screened (the placeholder `[withheld: <class>]` for a text the danger screen
holds back). The same records give the same bytes: nothing here reads a clock, a path or the order of a dictionary.
"""

import re

from . import markings
from .model import NAME_CAP

PLACEHOLDER = re.compile(r"\[withheld: [a-z-]+\]")
_ESCAPE = re.compile(r"([\\`*_\[\]<>#|~])")


def _md(value):
    """A screened text as it is put in a Markdown line: its marks are escaped, a placeholder is left as it is."""
    if PLACEHOLDER.fullmatch(value):
        return value
    return _ESCAPE.sub(r"\\\1", value)


def marking_line(f):
    given = f["marking"]
    if not isinstance(given, str) or not given.strip():
        return "[marking missing]"
    return markings.read(given.strip())


def build(f, result, fmt, shown):
    """The text of the product `f` (its stored fields) as `fmt` (`markdown` or `text`): lines joined by line feeds."""
    md = fmt == "markdown"
    esc = _md if md else (lambda value: value)

    def line(value, label, cap=1000):
        return shown.line(value, label, cap)

    marking = marking_line(f)
    out = []
    if not result.releasable:
        out.append("NOT RELEASABLE: " + "; ".join(result.reasons))
    out.append(f"**{marking}**" if md else marking)
    title = line(f["title"], "the title of the product") or "(no title)"
    out.append(("# " + esc(title)) if md else title)
    audience = line(f["audience"], "the audience of the product") or "(not stated)"
    out.append(f"Audience: {esc(audience)}")
    number = 0
    for section in f["sections"]:
        out.append("")
        name = line(section["name"], "the name of a section", NAME_CAP) or "(no name)"
        out.append(("## " + esc(name)) if md else f"== {name} ==")
        for st in section["statements"]:
            number += 1
            label = f"statement {number}"
            kind = st["kind"] if st["kind"] in ("fact", "judgement") else None
            word = "FACT" if kind == "fact" else "JUDGEMENT" if kind == "judgement" else "JUDGEMENT (kind not stated)"
            said = esc(line(st["text"], label))
            suggested = "[SUGGESTED] " if f["by_model"] else ""
            out.append(f"{number}. **{word}** {suggested}{said}" if md else f"[{number}] {word}: {suggested}{said}")
            pad = "   " if md else "    "
            if kind == "fact":
                basis = "; ".join(esc(line(b, label)) for b in st["basis"] or [])
                out.append(f"{pad}[basis: {basis or 'none'}]" if not md else f"{pad}\\[basis: {basis or 'none'}\\]")
            else:
                confidence = esc(line(st["confidence"], label, NAME_CAP)) if st["confidence"] else "none"
                rests = ", ".join(str(n) for n in st["rests_on"] or []) or "nothing"
                out.append(f"{pad}[confidence: {confidence}] [rests on: {rests}]" if not md
                           else f"{pad}\\[confidence: {confidence}\\] \\[rests on: {rests}\\]")
    out.append("")
    out.append(f"**{marking}**" if md else marking)
    return "\n".join(out) + "\n"
