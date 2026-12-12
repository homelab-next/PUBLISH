"""`publish render`: a product printed for a person to read (design 4). A pure part: it gets what it prints and writes nothing.

The order (ruling R7): the marking line is line 1 and the last line, always; a product that is not releasable has NOT RELEASABLE
and every reason as the first line AFTER the marking; then the title, the audience and each section with its statements. Facts and judgements are printed apart: a fact with
its basis, a judgement with its confidence word and the statement numbers it rests on; a suggested statement is labelled
[SUGGESTED]. Every text from a record comes in already screened (the placeholder `[withheld: <class>]` for a text the danger screen
holds back). The same records give the same bytes: nothing here reads a clock, a path or the order of a dictionary.
"""

import re

from . import markings
from .model import NAME_CAP

PLACEHOLDER = re.compile(r"\[withheld: [a-z-]+\]")
_ESCAPE = re.compile(r"([\\`*_\[\]<>#|~@])")
_WWW = re.compile(r"(?i)(www)\.")           # a bare `www.` host is a link in the common Markdown renderers (an autolink)


def _md(value):
    """A screened text as it is put in a Markdown line: its marks are escaped, a placeholder is left as it is."""
    if PLACEHOLDER.fullmatch(value):
        return value
    return _WWW.sub(r"\1\\.", _ESCAPE.sub(r"\\\1", value))


def marking_line(f):
    """The marking line: the marking as it is read (an unknown or a missing marking is read as TLP:RED: the cautious reading;
    a missing one is also a reason, said on the NOT RELEASABLE line)."""
    given = f["marking"]
    return markings.read(given.strip() if isinstance(given, str) else None)


def build(f, result, fmt, shown):
    """The text of the product `f` (its stored fields) as `fmt` (`markdown` or `text`): lines joined by line feeds."""
    md = fmt == "markdown"
    esc = _md if md else (lambda value: value)

    def line(value, label, cap=1000):
        return shown.line(value, label, cap)

    def basis_line(entry, label):
        """A basis entry as printed: a hash with a locator keeps its hash (64 hex digits, nothing to screen) and screens its
        locator, which is free text; a reference is screened as any text."""
        digest, hash_mark, locator = entry.partition("#")
        if hash_mark and len(digest) == 64:
            return digest + "#" + line(locator, label)
        return line(entry, label)

    marking = marking_line(f)
    out = [f"**{marking}**" if md else marking]
    if not result.releasable:
        out.append("NOT RELEASABLE: " + "; ".join(result.reasons))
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
                basis = "; ".join(esc(basis_line(b, label)) for b in st["basis"] or [])
                out.append(f"{pad}[basis: {basis or 'none'}]" if not md else f"{pad}\\[basis: {basis or 'none'}\\]")
            else:
                confidence = esc(line(st["confidence"], label, NAME_CAP)) if st["confidence"] else "none"
                rests = ", ".join(str(n) for n in st["rests_on"] or []) or "nothing"
                out.append(f"{pad}[confidence: {confidence}] [rests on: {rests}]" if not md
                           else f"{pad}\\[confidence: {confidence}\\] \\[rests on: {rests}\\]")
    out.append("")
    out.append(f"**{marking}**" if md else marking)
    return "\n".join(out) + "\n"
