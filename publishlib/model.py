"""The constants of the design: tokens, words, caps, the four record kinds and what each stores."""

TOKEN = "publish"
CONTRACT = 1

# the family tokens; a reference that names another is kept as written, never refused
LIBRARIES = ("hunt", "clear", "harden", "assess", "strat2task", "path", "case", "learn", "asq", "loadout", "goals",
             "plans", "publish", "detect", "dissect", "scripts")

FAMILIES = ("update", "brief", "longform", "insight", "story", "highlight")
OTHER = "other"
# the order of the markings, weakest first (design 3.3)
MARKINGS = ("TLP:CLEAR", "TLP:GREEN", "TLP:AMBER", "TLP:AMBER+STRICT", "TLP:RED")
STRICTEST = MARKINGS[-1]
KIND_WORDS = ("fact", "judgement")
ANSWERED = ("yes", "partly", "no")
STATES = ("superseded", "approved-stated", "rejected-stated", "draft")
STANDINGS = ("counts", "outweighed", "stale", "superseded", "orphan", "unrecognised")
DECISION_WORDS = ("approve", "reject")
TRUST_WORDS = ("skeleton", "drafted", "reviewed", "tested")
FORMATS = ("markdown", "text")
FOR_WORDS = ("asq", "learn")
CONFIDENCE_STANDARD = "std.analytic-confidence"
# the words of the shipped confidence standard, used only where the folder holds no stored version of it
CONFIDENCE_FALLBACK = ("low", "moderate", "high")

TEXT_CAP = 1000
NAME_CAP = 200
LIST_CAP = 100
SECTIONS_CAP = 50
STATEMENTS_CAP = 100
LEVELS_CAP = 50
STANDARDS_CAP = 20
BASIS_CAP = 20
INPUTS_CAP = 20
RESTS_CAP = 100
GAP_NOTES_CAP = 20
DEFAULTS_CAP = 100
ROWS_CAP = 200
NOTE_CAP = 20
FILE_BYTES = 1 << 20
SNAPSHOT_BYTES = 16 << 20
SNAPSHOT_IDS_CAP = 20_000
FILES_CAP = 10_000
INTAKE_FILES_CAP = 100
VERSION_MAX = 999_999
MARKING_ARGS_CAP = 200

NOTES = {
    "stated": "stated: this decision is a claim written in a file, not an authenticated record",
    "stale": "stale: the decision was written against a different version of the record",
}

TEMPLATE, STANDARD, PRODUCT, FEEDBACK, DECISION_KIND = "template", "standard", "product", "feedback", "decision"
RECORD_KINDS = (TEMPLATE, STANDARD, PRODUCT, FEEDBACK)
SCHEMAS = {TEMPLATE: "publish-template/1", STANDARD: "publish-standard/1", PRODUCT: "publish-product/1",
           FEEDBACK: "publish-feedback/1"}
DECISION = "publish-decision/1"
FEEDBACK_SET = "publish-feedback-set/1"
PREFIX = {TEMPLATE: "tpl", STANDARD: "std"}
NUMBERED = {PRODUCT: "PRD", FEEDBACK: "FBK"}
FOLDER = {TEMPLATE: "templates", STANDARD: "standards", PRODUCT: "products", FEEDBACK: "feedback"}
VERSIONED = (TEMPLATE, STANDARD)

# the keys each kind's schema defines, in the order they are shown; the hash is over exactly these (family ruling 1)
KEYS = {
    TEMPLATE: ("schema", "id", "version", "family", "title", "audience", "marking", "sections", "standards", "replaces",
               "defaults", "gap_notes", "created", "reference_checks", "content_hash"),
    STANDARD: ("schema", "id", "version", "title", "levels", "usage", "replaces", "defaults", "gap_notes", "created",
               "reference_checks", "content_hash"),
    PRODUCT: ("schema", "id", "template_id", "template_version", "title", "audience", "marking", "sections", "by", "date",
              "by_model", "replaces", "defaults", "gap_notes", "created", "reference_checks", "content_hash"),
    FEEDBACK: ("schema", "id", "product_id", "product_sha256", "question_id", "answered", "notes", "by", "date", "defaults",
               "gap_notes", "created", "reference_checks", "content_hash"),
}
# `template_sha256` is the binding hash of the template a PRODUCT follows, as stored when it was decided on (null for a decision on a template
# or a standard, and where the template is not stored); a decision on a product without the key is an older one and counts for nothing
DECISION_KEYS = ("schema", "id", "target", "target_sha256", "template_sha256", "decision", "by", "date", "reason")

# the exact wordings (design 2.5, 2.6, 3.2); `{}` holes are filled with screened text
GAP = {
    "family": "family not in the known list, kept as other",
    "marking_absent": "marking not stated",
    "marking_unknown": "marking not in the known list, read as TLP:RED",
    "title": "title not stated",
    "audience": "audience not stated",
    "no_sections": "template has no sections",
    "no_standards": "template names no standards",
    "no_levels": "standard has no levels",
    "no_usage": "standard states no usage",
    "no_author": "product names no author",
    "no_date": "product has no date",
    "kind_missing": "statement kind not stated, read as judgement",
    "no_basis": "fact has no basis",
    "no_confidence": "judgement has no confidence word",
    "no_rests": "judgement rests on nothing",
    "no_question": "feedback names no question",
    "answered": "answered word not in the known list, kept as stated",
    "no_role": "feedback names no role",
    "field": "required field missing: {f}",
    "cut_text": "cut: {f} is longer than {cap} characters",
    "no_template": "product names no template",
    "no_product": "feedback names no product",
    "kind_unknown": "statement kind not in the known list, read as judgement",
    "bad_basis": "a basis entry is not a <token>:<id> reference or a hash with a locator, left out",
    "bad_question": "question is not of the form asq:ASQ-NNNN",
}
DEFAULT_ROWS = {
    "by_model": "by_model: false (default)",
    "version": "version: 1 (default)",
    "template_version": "template_version: 1 (default)",
    "created": "created: {d} (default, the date of the add)",
    "required": "section {n} required: true (default)",
}
REF_GAP = {"none": "names no item of the {t} catalogue",
           "many": "names {n} items of the {t} catalogue: a person must choose"}
REF_DEFAULT = {"no_snapshot": "references: not checked (no catalogue for {t})",
               "no_reference": "references: not checked (an entry is not of the form <token>:<id>)"}
REF_REASON = {"no_snapshot": "no catalogue for {t}", "no_reference": "an entry is not of the form <token>:<id>"}
