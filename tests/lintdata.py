"""A clean data folder built by hand from the design, for the checker's tests. It calls no publishlib module: the canonical
JSON, the hashes and the record shapes are stated again here, so it and the checker are two readings of the design.

`records()` returns {"templates": {key: record}, "standards": ..., "products": ..., "feedback": ..., "decisions": ...}
(a template or standard is keyed `<id>@<version>`); `write(folder, records)` stores them where the design says;
`tmp(testcase)` is the suite's one helper (tests/support.py `tmp`), which removes the folder by its exact path.
All content is invented and generic; people are roles."""
import copy
import hashlib
import json
import os

from .support import tmp as _tmp

TEMPLATE_KEYS = ("schema", "id", "version", "family", "title", "audience", "marking", "sections", "standards", "replaces",
                 "defaults", "gap_notes", "created", "content_hash", "reference_checks")
STANDARD_KEYS = ("schema", "id", "version", "title", "levels", "usage", "replaces", "defaults", "gap_notes", "created",
                 "content_hash", "reference_checks")
PRODUCT_KEYS = ("schema", "id", "template_id", "template_version", "title", "audience", "marking", "sections", "by", "date",
                "by_model", "replaces", "defaults", "gap_notes", "created", "content_hash", "reference_checks")
FEEDBACK_KEYS = ("schema", "id", "product_id", "product_sha256", "question_id", "answered", "notes", "by", "date",
                 "defaults", "gap_notes", "created", "content_hash", "reference_checks")
DECISION_KEYS = ("schema", "id", "target", "target_sha256", "template_sha256", "decision", "by", "date", "reason")
KEYS = {"templates": TEMPLATE_KEYS, "standards": STANDARD_KEYS, "products": PRODUCT_KEYS, "feedback": FEEDBACK_KEYS,
        "decisions": DECISION_KEYS}

NOT_APPROVED = "product is not approved-stated"
BY_MODEL_DEFAULT = "by_model: false (default)"


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha(value):
    return hashlib.sha256(canon(value).encode("utf-8")).hexdigest()


def content_hash(sub, rec):
    """Family ruling 1: every key the schema defines, content_hash left out."""
    return sha({k: rec[k] for k in KEYS[sub] if k in rec and k != "content_hash"})


def full_hash(sub, rec):
    """What a decision or a feedback record binds to: every key the schema defines, content_hash included."""
    return sha({k: rec[k] for k in KEYS[sub] if k in rec})


def rehash(sub, rec):
    rec["content_hash"] = content_hash(sub, rec)
    return rec


# ---- temporary folders: the suite's one helper (tests/support.py), removed by exact path ---------------------------------

def tmp(testcase):
    return str(_tmp(testcase))


# ---- builders --------------------------------------------------------------------------------------------------------

def section(name, required=True, description="", inputs=()):
    return {"name": name, "required": required, "description": description or f"What goes in {name.lower()}.",
            "inputs": list(inputs)}


def template(slug, version, family, sections, *, title=None, audience="Operations lead (role)", marking="TLP:GREEN",
             standards=("publish:std.analytic-confidence",), replaces=None, created="2026-11-01"):
    rec = {"schema": "publish-template/1", "id": f"tpl.{slug}", "version": version, "family": family,
           "title": title or f"Template {slug}", "audience": audience, "marking": marking, "sections": sections,
           "standards": list(standards), "replaces": replaces, "defaults": [], "gap_notes": [], "created": created}
    return rehash("templates", rec)


def standard(slug, version, levels, *, title=None, usage="Use one word of the list for each judgement.", replaces=None,
             created="2026-11-01"):
    rec = {"schema": "publish-standard/1", "id": f"std.{slug}", "version": version, "title": title or f"Standard {slug}",
           "levels": [{"label": a, "definition": b} for a, b in levels], "usage": usage, "replaces": replaces,
           "defaults": [], "gap_notes": [], "created": created}
    return rehash("standards", rec)


def fact(text, basis):
    return {"text": text, "kind": "fact", "basis": list(basis), "confidence": None, "rests_on": None}


def judge(text, confidence, rests_on):
    return {"text": text, "kind": "judgement", "basis": None, "confidence": confidence, "rests_on": list(rests_on)}


def product(n, tpl, sections, *, marking="TLP:AMBER", by_model=False, replaces=None, title=None,
            audience="Operations lead (role)", by="role: analyst", date="2026-11-20", defaults=None, gaps=(),
            checks=None):
    rec = {"schema": "publish-product/1", "id": f"PRD-{n:04d}", "template_id": tpl["id"],
           "template_version": tpl["version"], "title": title or f"Product {n}", "audience": audience,
           "marking": marking, "sections": [{"name": a, "statements": list(b)} for a, b in sections], "by": by,
           "date": date, "by_model": by_model, "replaces": replaces,
           "defaults": [BY_MODEL_DEFAULT] if defaults is None else list(defaults), "gap_notes": list(gaps),
           "created": date}
    if checks is not None:
        rec["reference_checks"] = checks
    return rehash("products", rec)


def feedback(n, prod, answered, notes, *, question=1, by="role: reader", date="2026-12-01", gaps=()):
    rec = {"schema": "publish-feedback/1", "id": f"FBK-{n:04d}", "product_id": prod["id"],
           "product_sha256": full_hash("products", prod), "question_id": f"asq:ASQ-{question:04d}",
           "answered": answered, "notes": notes, "by": by, "date": date, "defaults": [], "gap_notes": list(gaps),
           "created": date}
    return rehash("feedback", rec)


def decision(n, sub, target, word, *, by="role: approver", date="2026-12-02", reason=None, tpl=None, bound=True):
    """`target` is the stored record; a template or standard is named `<id>@<version>`. A decision on a product binds the template it
    follows (`tpl`, the stored template record) too; `bound=False` makes an older decision, with no such key."""
    name = f"{target['id']}@{target['version']}" if sub in ("templates", "standards") else target["id"]
    out = {"schema": "publish-decision/1", "id": f"DEC-{n:04d}", "target": name,
           "target_sha256": full_hash(sub, target), "decision": word, "by": by, "date": date, "reason": reason}
    if bound and sub == "products":
        tpl = tpl if tpl is not None else _TEMPLATES.get(f"{target['template_id']}@{target['template_version']}")
        out["template_sha256"] = full_hash("templates", tpl) if tpl is not None else None
    return out


def key_of(sub, rec):
    return f"{rec['id']}@{rec['version']}" if sub in ("templates", "standards") else rec["id"]


_TEMPLATES = {}        # the templates put so far, by `<id>@<version>`: what a decision on a product binds


def put(recs, sub, rec):
    if sub == "templates":
        _TEMPLATES[f"{rec['id']}@{rec['version']}"] = rec
    recs[sub][key_of(sub, rec)] = rec
    return rec


# ---- the clean folder ------------------------------------------------------------------------------------------------

CONF = [("low", "Little support; a different reading is as likely."), ("moderate", "Some support; a fair reading."),
        ("high", "Strong support; a different reading is unlikely.")]
GAP_NO_BASIS = "fact has no basis"
GAP_NO_CONF = "judgement has no confidence word"
GAP_NO_RESTS = "judgement rests on nothing"
GAP_NO_KIND = "statement kind not stated, read as judgement"
GAP_NO_MARKING = "marking not stated"
INPUT_REF = "clear:CLR-0001"


def row(ref, sha=None, library="clear"):
    """A reference_checks row (ruling R2): checked against a snapshot of `library` when `sha` is given, else unchecked."""
    if sha is None:
        return {"ref": ref, "checked": False, "catalogue": None, "item_sha256": None, "reason": f"no catalogue for {library}"}
    return {"ref": ref, "checked": True, "item_sha256": sha, "reason": None,
            "catalogue": {"library": library, "version": "0.1.0", "content_sha256": "c" * 64}}
HASHLOC = "a" * 64 + "#row-3"


def records():
    recs = {k: {} for k in KEYS}
    for slug, levels in (("analytic-confidence", CONF),
                         ("source-reliability", [("reliable", "Has been right before."), ("unproven", "No record yet."),
                                                 ("doubtful", "Has been wrong before.")]),
                         ("information-credibility", [("confirmed", "Seen by two independent routes."),
                                                      ("probable", "Fits what is known."),
                                                      ("doubtful", "Does not fit what is known.")]),
                         ("estimative-probability", [("unlikely", "Under a quarter."), ("even", "About half."),
                                                     ("likely", "Over three quarters.")])):
        put(recs, "standards", standard(slug, 1, levels))
    s = lambda name, req=True, inputs=(): section(name, req, inputs=inputs)
    upd1 = put(recs, "templates", template("status-update", 1, "update", [s("Situation")]))
    upd2 = put(recs, "templates", template("status-update", 2, "update",
                                           [s("Situation", inputs=("harden:measure",)), s("Next steps", False)],
                                           replaces="tpl.status-update@1"))
    put(recs, "templates", template("decision-brief", 1, "brief", [s("Decision needed"), s("Options"),
                                                                   s("Recommendation", False)], marking="TLP:AMBER"))
    inc = put(recs, "templates", template("incident-report", 1, "longform",
                                          [s("Summary"), s("Timeline", inputs=("clear:after-action",)), s("Impact"),
                                           s("Lessons", False)]))
    put(recs, "templates", template("hunt-report", 1, "longform", [s("Summary"), s("Findings", inputs=("hunt:finding",)),
                                                                   s("Gaps", False)]))
    put(recs, "templates", template("assessment-report", 1, "longform", [s("Summary"), s("Results"), s("Gaps", False)]))
    put(recs, "templates", template("lessons-writeup", 1, "longform", [s("Summary"), s("Lessons"),
                                                                       s("Proposed changes", False)]))
    put(recs, "templates", template("insight", 1, "insight", [s("Judgement"), s("Basis")]))
    put(recs, "templates", template("story", 1, "story", [s("Timeline")]))
    put(recs, "templates", template("highlight", 1, "highlight", [s("Highlights")]))
    _ = upd1

    f1 = fact("One service segment was out for a short time.", [INPUT_REF])
    f2 = fact("A gateway rule was set wrongly.", [INPUT_REF, HASHLOC])
    # PRD-0001: releasable once approved
    p1 = put(recs, "products", product(
        1, upd2, [("Situation", [f1, f2, judge("The outage is unlikely to recur.", "moderate", [1, 2])]),
                  ("Next steps", [judge("Review the rule set weekly.", "high", [3])])], title="Status of one segment"))
    # PRD-0002: required section missing; rejected
    p2 = put(recs, "products", product(2, inc, [("Summary", [fact("One thing happened.", [INPUT_REF])]),
                                                ("Timeline", [])], title="Incident draft"))
    # PRD-0003: a fact with no basis
    p3 = put(recs, "products", product(3, upd2, [("Situation", [fact("A claim stands alone.", [])])],
                                       gaps=[GAP_NO_BASIS], title="A fact without a basis"))
    # PRD-0004: a judgement with no confidence word and resting on nothing
    p4 = put(recs, "products", product(4, upd2, [("Situation", [{"text": "Things will be fine.", "kind": "judgement",
                                                                 "basis": None, "confidence": None, "rests_on": []}])],
                                       gaps=[GAP_NO_CONF, GAP_NO_RESTS], title="A bare judgement"))
    # PRD-0005: drafted by a model: every statement suggested
    p5 = put(recs, "products", product(5, upd2, [("Situation", [fact("A model wrote this line.", [INPUT_REF])])],
                                       by_model=True, title="Model draft", by="role: drafting model",
                                       defaults=[]))
    # PRD-0006 replaced by PRD-0007
    p6 = put(recs, "products", product(6, upd2, [("Situation", [fact("The first wording.", [INPUT_REF])])],
                                       title="First wording"))
    p7 = put(recs, "products", product(7, upd2, [("Situation", [fact("The second wording.", [INPUT_REF])])],
                                       replaces="PRD-0006", title="Second wording", marking="TLP:AMBER+STRICT"))
    # PRD-0008: kind missing
    p8 = put(recs, "products", product(8, upd2, [("Situation", [fact("A base line.", [INPUT_REF]),
                                                                {"text": "No kind is given.", "kind": None,
                                                                 "basis": None, "confidence": "low", "rests_on": [1]}])],
                                       gaps=[GAP_NO_KIND], title="Kind missing"))
    # PRD-0009: marking weaker than its input
    p9 = put(recs, "products", product(9, upd2, [("Situation", [fact("A weakly marked line.", [INPUT_REF])])],
                                       marking="TLP:CLEAR", title="Weak marking"))
    # PRD-0010: marking missing
    put(recs, "products", product(10, upd2, [("Situation", [fact("An unmarked line.", [INPUT_REF])])], marking="",
                                  gaps=[GAP_NO_MARKING], title="No marking"))
    # PRD-0011: a reference check row, not checked (no catalogue)
    put(recs, "products", product(
        11, upd2, [("Situation", [fact("A line with a reference row.", [INPUT_REF])])], title="Reference row",
        defaults=[BY_MODEL_DEFAULT, "references: not checked (no catalogue for clear)"],
        checks=[row(INPUT_REF)]))

    put(recs, "feedback", feedback(1, p1, "yes", "It answered the question."))
    put(recs, "feedback", feedback(2, p2, "partly", "The timeline was missing.", question=2, by="role: duty officer"))

    d = lambda *a, **k: put(recs, "decisions", decision(*a, **k))
    d(1, "templates", upd2, "approve", date="2026-11-10")
    d(2, "standards", recs["standards"]["std.analytic-confidence@1"], "approve", date="2026-11-10")
    d(3, "products", p1, "approve", date="2026-12-02")
    d(4, "products", p2, "reject", date="2026-12-02", reason="A required section is empty.")
    d(5, "products", p6, "approve", date="2026-12-03")
    d(6, "products", p7, "approve", date="2026-12-04")
    d(7, "products", p5, "reject", date="2026-12-04", reason="Model text is not taken as it is.")
    d(8, "products", p8, "approve", date="2026-12-04")
    d(9, "products", p9, "approve", date="2026-12-04")
    d(10, "products", p3, "approve", date="2026-12-04")
    d(11, "products", p4, "approve", date="2026-12-04")
    d(12, "templates", inc, "approve", date="2026-11-12")
    return recs


MARKINGS = {INPUT_REF: "TLP:GREEN"}


def write(folder, recs):
    os.makedirs(folder, exist_ok=True)
    for sub, items in recs.items():
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
        for key, rec in items.items():
            with open(os.path.join(folder, sub, key + ".json"), "w", encoding="utf-8") as fh:
                json.dump(rec, fh, indent=1, sort_keys=True, ensure_ascii=False)


def clean(folder):
    recs = records()
    write(folder, recs)
    return recs


def snapshot(library="clear", items=None, version="0.1.0"):
    """A library-catalogue/1 document."""
    items = items if items is not None else {INPUT_REF.split(":")[1]: sha("item " + INPUT_REF)}
    return {"schema": "library-catalogue/1", "library": library, "version": version, "content_sha256": sha("cat " + library),
            "vocab": {}, "items": [{"id": k, "kind": "record", "title": "t", "sections": [], "status": None, "sha256": v}
                                   for k, v in items.items()]}


def write_snapshot(path, doc=None):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc or snapshot(), fh, sort_keys=True)


def mutated(recs, sub, key, change, rehash_after=True):
    """A deep copy of the records with `change(record)` applied to one of them (and its content hash made again)."""
    out = copy.deepcopy(recs)
    change(out[sub][key])
    if rehash_after and "content_hash" in out[sub][key]:
        rehash(sub, out[sub][key])
    return out
