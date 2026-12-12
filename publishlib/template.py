"""`publish template KIND`: a commented TOML skeleton a person fills in (design 2.1), reading no data folder; and
`publish draft --template ID`: an empty product form for one template, with every section of it named (design 2.3)."""

import json

from . import text
from .model import (CONFIDENCE_STANDARD, DECISION, DECISION_KEYS, FAMILIES, KEYS, MARKINGS, RECORD_KINDS, SCHEMAS, TEMPLATE,
                    PRODUCT)

KINDS = (*RECORD_KINDS, "decision")
MARK = "  ".join(MARKINGS)

COMMENT = {
    TEMPLATE: "A product format as data: the family, who it is for (a ROLE), a default marking and ordered sections. "
              "inputs are <token>:<kind> words, for example hunt:finding.",
    "standard": "An analytic standard: an ordered list of levels, each a label and a definition, and where to use it.",
    PRODUCT: "A product written to a template. Each statement is a fact (with a basis) or a judgement (with a confidence "
             "word of the standard and the statement numbers it rests on). Make `draft --template ID` for a form with every "
             "section named.",
    "feedback": "What a consumer said about a product: whether it answered the question it was written to answer.",
    "decision": "A person's decision on ONE record, bound to its hash. `add` stores it as a stated decision only when it names "
                "a stored record and its exact hash (see `publish hash`-style output in `get`: the sha256 of a record).",
}
BODY = {
    TEMPLATE: f'''id = "tpl.<slug>"                  # slug: [a-z0-9][a-z0-9-]{{0,59}}
version = 1                       # a change is a NEW version
family = "update"                 # {", ".join(FAMILIES)}
title = ""
audience = ""                     # a ROLE, never a person
marking = "TLP:AMBER"             # {MARK}
standards = []                    # each "<token>:<id>", for example "publish:{CONFIDENCE_STANDARD}"
# replaces = "tpl.<slug>@<version>"

[[sections]]
name = "Summary"
required = true
description = ""
inputs = []                       # each "<token>:<kind>"''',
    "standard": '''id = "std.<slug>"
version = 1
title = ""
usage = ""                        # when to apply it and how to express it
# replaces = "std.<slug>@<version>"

[[levels]]
label = ""
definition = ""''',
    PRODUCT: '''template_id = "tpl.<slug>"
template_version = 1
title = ""
audience = ""                     # a ROLE
marking = "TLP:AMBER"             # never weaker than the strictest marking of its inputs
by = ""                           # who wrote it
date = "YYYY-MM-DD"
by_model = false                  # true: every statement is only suggested until a person takes it into a new product
# replaces = "PRD-NNNN"

[[sections]]
name = "Summary"

[[sections.statements]]
kind = "fact"                     # fact or judgement
text = ""
basis = []                        # a fact: each "<token>:<id>", or a sha256 and a locator "<64 hex digits>#where"
# confidence = "moderate"         # a judgement: a word of the confidence standard
# rests_on = [1]                  # a judgement: the numbers of the statements it rests on (1-based, in order)''',
    "feedback": '''product_id = "PRD-NNNN"
# product_sha256 = ""             # the product's hash; left out, it is the product as stored
question_id = "asq:ASQ-NNNN"
answered = "yes"                  # yes, partly or no
notes = ""                        # what was missing or what worked
by = ""                           # a ROLE
date = "YYYY-MM-DD"''',
    "decision": '''target = "PRD-NNNN"               # or "tpl.<slug>@<version>", "std.<slug>@<version>"
target_sha256 = ""                # the sha256 of the record as it is stored
# template_sha256 = ""            # for a PRD: the sha256 of the template it follows, as stored (a decision without it counts for nothing)
decision = "approve"              # approve or reject
by = ""
date = "YYYY-MM-DD"
# reason = ""                     # required for a reject''',
}


def build(kind):
    """The TOML text of a template for a kind, or None where the kind is not one of the five."""
    if kind not in KINDS:
        return None
    schema = DECISION if kind == "decision" else SCHEMAS[kind]
    lines = [f"# {schema}: a {kind}. {COMMENT[kind]}",
             "# Fill it in and hand it to `publish add`. Nothing is required: what is missing is kept with a stated gap.",
             f'schema = "{schema}"', BODY[kind]]
    return "\n".join(lines) + "\n"


def _q(value, cap=1000):
    """A screened one-line text as a TOML string."""
    return json.dumps(text.shown(value, cap)[0], ensure_ascii=True)


def draft(template):
    """The TOML text of an empty product form for a template record, every section named and every required one marked."""
    f = template.fields
    lines = [f"# {template.rid}: an empty product. Fill each section; a required section with no statement makes the product "
             "not releasable.",
             f'schema = "{SCHEMAS[PRODUCT]}"', f'template_id = "{template.id}"', f"template_version = {template.version}",
             f"title = {_q('')}", f"audience = {_q(f['audience'])}", f"marking = {_q(f['marking'] or '')}",
             f"by = {_q('')}", 'date = "YYYY-MM-DD"', "by_model = false"]
    for section in f["sections"]:
        lines += ["", "[[sections]]", f"name = {_q(section['name'], 200)}",
                  f"# {'required' if section['required'] else 'optional'}: " + (text.shown(section["description"])[0] or "(no description)")]
        if section["inputs"]:
            lines.append("# fed by: " + ", ".join(text.shown(i, 200)[0] for i in section["inputs"]))
        lines += ["", "[[sections.statements]]", 'kind = "fact"', "text = \"\"", "basis = []",
                  "# a judgement: kind = \"judgement\", confidence = \"<word>\", rests_on = [<statement numbers>]"]
    return "\n".join(lines) + "\n"
