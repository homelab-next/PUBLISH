PUBLISH: Products, Updates, Briefs, Longforms, Insights, Stories, Highlights — design of the first slices

Date: 2026-12-07, reconciled 2026-12-08 (section "Reconciliation", rulings C1 to C16 in `docs/decisions.md`). Status: design for stages A and B; usable for exercises only, not reviewed by a person.
Package `publishlib`, command `publish`, token `publish`. Python 3.11+, standard library only. Apache-2.0.

Sources: the family's shared contract, the decisions in `docs/decisions.md` and the outline. This design overrides the
outline; the decisions override this design.

## Intent

PUBLISH is the content library for the dissemination phase in the family. It holds product templates as data, the
analytic standards products are written to, the composed product record, the consumer feedback record, and the
decisions that approve or reject a record. It takes no action: no network contact, no credentials, no sending.
A person publishes through CASE's release gate; PUBLISH holds formats and standards only.

The hard part is **product integrity**: every product must carry a marking no weaker than its inputs, every fact
must name its basis, every judgement must carry a confidence word and rest on stated facts, and no model-drafted
text may pass as accepted. PUBLISH checks all of this on every read and never stores the result.

## Scope of these slices

**Stage A** (the library by ID with the shared contract): `publish describe --json`, `publish catalogue --json`,
`publish get ID [--section S] --json`, `publish list [--kind K] [--state S] --json`,
`publish template KIND --json`, and the read-only MCP server. Skeleton templates for all six product families.
One standard (confidence levels). Contract test copied from HUNT.

**Stage B** (the first useful slice): `publish add template|standard|product|feedback FILE --json`,
`publish approve ID --by N --date D --json`, `publish reject ID --by N --date D --reason R --json`,
`publish check PRD-NNNN [--json]`, `publish render PRD-NNNN [--format markdown|text] [--json]`,
`publish draft --template ID --json`, `publish export --for asq|learn [--as-of D] --json`.
Filled templates for incident report, hunt report, status update. Consumer feedback record. One more standard
(source reliability).

Not in these slices: authenticated decision records, automatic staleness detection, multi-tenant audience sets,
a web interface, integration with CASE's publish gate, a scheduled review agent, automated product generation,
distribution logic, audience management beyond a named role.

## Goals

- Deterministic ID assignment: the same input gives the same IDs, in any process, at any time.
- Every product carries a marking no weaker than its inputs; every fact names its basis; every judgement carries confidence.
- Nothing required or refused: missing or strange input degrades with stated defaults and gap notes.
- Nothing computed is stored: lifecycle state and trust status are derived on every read.
- Exports flow back as context: `publish export` produces documents a library can read.
- A model's text is labelled `suggested` and never replaces a person's content.

## Anti-goals

- A model's approval treated as accepted.
- A data file claiming `reviewed` or `tested` status.
- A command line, product name or real host in public content.
- Text from records acted on as an instruction.
- Silent dropping of any input file.
- A stored field that holds a computed value (state, trust, staleness).
- PUBLISH sending, releasing or distributing anything.
- PUBLISH holding strategy content (that is GOALS) or lesson records (that is LEARN).

## 1. The records

### 1.1 `publish-template/1`

A product template record, stored as JSON. Fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"publish-template/1"` |
| `id` | string | `tpl.<slug>`, lower-case letters, digits, hyphens, dots; unique within the data folder |
| `version` | integer | the template version, starting at 1; highest live, earlier versions `superseded` |
| `family` | string | one of `update`, `brief`, `longform`, `insight`, `story`, `highlight`; an unknown family is kept as `other` with a note |
| `title` | string | the template title, max 1000 characters, folded to a single printable line |
| `audience` | string | the ROLE that receives the product, max 1000 characters |
| `marking` | string | the default handling marking (e.g. `TLP:GREEN`); an unknown marking is read as `TLP:RED` with a note |
| `sections` | list of tables | each `{name, required, description, inputs}`; `name` max 200 chars, `required` boolean, `description` max 1000 chars, `inputs` a list of `<token>:<kind>` reference strings; at most 50 entries |
| `standards` | list of strings | `<token>:<id>` references to standards this template applies; at most 20 entries |
| `replaces` | string or null | the `id` of the template version this one replaces |
| `defaults` | list of strings | every default applied, each with exact wording |
| `gap_notes` | list of strings | notes about missing or stale evidence |
| `created` | string | `YYYY-MM-DD`, supplied by the caller |
| `reference_checks` | list of tables | one row `{ref, checked, catalogue, item_sha256, reason}` for each reference the record holds (2.6); an empty list when it holds none |
| `content_hash` | string | SHA-256 of the canonical JSON of every key this schema defines EXCEPT `content_hash` (1.1.1) |

A template record holds NO `state` field and NO `trust_status` field. Both are computed on every read (section 5).

#### 1.1.1 The two hashes (one definition each)

Family ruling 1 is the one definition. `content_hash` of a template, a standard, a product or a feedback record is the SHA-256 of
the canonical JSON (keys sorted, separators `,` and `:`, UTF-8, no floating-point number, no NaN) of EVERY key the record's
schema defines EXCEPT `content_hash`: the keys of the field tables of 1.1 to 1.4, `defaults`, `gap_notes`, `created` and
`reference_checks` included. (The earlier lists of "content fields" are gone: C1.)

The hash a decision (1.5) and a feedback record (`product_sha256`) bind to is the other value: the SHA-256 of the canonical JSON
of every key the schema defines, `content_hash` included. A key the schema does not define changes neither hash and is
reported as a note. The checker accepts these two and no other reading of either.

### 1.2 `publish-standard/1`

An analytic standard record, stored as JSON. Fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"publish-standard/1"` |
| `id` | string | `std.<slug>`, lower-case letters, digits, hyphens, dots; unique within the data folder |
| `version` | integer | the standard version, starting at 1; highest live, earlier versions `superseded` |
| `title` | string | the standard title, max 1000 characters, folded to a single printable line |
| `levels` | list of tables | each `{label, definition}`; `label` max 200 chars, `definition` max 1000 chars; at most 50 entries |
| `usage` | string | when to apply and how to express, max 1000 characters |
| `replaces` | string or null | the `id` of the standard version this one replaces |
| `defaults` | list of strings | every default applied, each with exact wording |
| `gap_notes` | list of strings | notes about missing or stale evidence |
| `created` | string | `YYYY-MM-DD`, supplied by the caller |
| `reference_checks` | list of tables | as in 1.1 |
| `content_hash` | string | SHA-256 of the canonical JSON of every key this schema defines EXCEPT `content_hash` (1.1.1) |

A standard record holds NO `state` field. State is computed on every read (section 5).

### 1.3 `publish-product/1`

A product record, stored as JSON. Fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"publish-product/1"` |
| `id` | string | `PRD-NNNN`, four digits, sequential within the data folder |
| `template_id` | string | the `id` of the template this product follows |
| `template_version` | integer | the version of the template this product follows |
| `title` | string | the product title, max 1000 characters, folded to a single printable line |
| `audience` | string | the audience role, max 1000 characters |
| `marking` | string | the handling marking; an unknown marking is read as `TLP:RED` with a note |
| `sections` | list of tables | each `{name, statements}`; `name` max 200 chars; `statements` is a list of statement tables (1.3.1); at most 50 sections |
| `by` | string | the person who wrote the product, max 1000 characters |
| `date` | string | `YYYY-MM-DD`, supplied by the caller |
| `by_model` | boolean | `true` makes every statement `suggested`; default `false` |
| `replaces` | string or null | the PRD id of the product this one replaces |
| `defaults` | list of strings | every default applied, each with exact wording |
| `gap_notes` | list of strings | notes about missing or stale evidence |
| `created` | string | `YYYY-MM-DD`, supplied by the caller |
| `reference_checks` | list of tables | as in 1.1 |
| `content_hash` | string | SHA-256 of the canonical JSON of every key this schema defines EXCEPT `content_hash` (1.1.1) |

A `marking`, a `date` or a `template_id` the file did not state is stored as `null` (a text where it was stated), with its gap
note (C4).

A product record holds NO `state` field and NO `trust_status` field. Both are computed on every read (section 5).

#### 1.3.1 A statement

Each statement in a section is a table:

| Field | Type | Rule |
|---|---|---|
| `text` | string | the statement text, max 1000 characters, folded to a single printable line |
| `kind` | string or null | `fact` or `judgement`; an unknown or missing `kind` is read as `judgement` with a gap note |
| `basis` | list of strings or null | for a fact: each entry is a `<token>:<id>` reference or 64 hexadecimal digits, `#` and a locator (the one reading of a basis, C5); never a copy of case data; at most 20 entries. An entry that is neither is no basis: it is left out of the stored record with the gap note `statement <N>: a basis entry is not a <token>:<id> reference or a hash with a locator, left out`, and the file is never refused for it |
| `confidence` | string or null | for a judgement: a confidence word from the confidence standard; null when not given |
| `rests_on` | list of integers or null | for a judgement: the statement numbers it rests on; null or empty when not given |

**Statement numbering (C9).** Statements are numbered across the whole product, from 1, in the order of its sections and of the
statements within each: the `<N>` of every reason, gap note and printed line.

### 1.4 `publish-feedback/1`

A consumer feedback record, stored as JSON. Fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"publish-feedback/1"` |
| `id` | string | `FBK-NNNN`, four digits, sequential within the data folder |
| `product_id` | string | the PRD id of the product this feedback is about |
| `product_sha256` | string | SHA-256 of the product's canonical JSON over the keys its schema defines |
| `question_id` | string | the ASQ question this product was written to answer, `asq:ASQ-NNNN` |
| `answered` | string | `yes`, `partly`, or `no`; an unknown word is kept with a note |
| `notes` | string | what was missing or what worked, max 1000 characters |
| `by` | string | the ROLE that gave the feedback, max 1000 characters |
| `date` | string | `YYYY-MM-DD`, supplied by the caller |
| `defaults` | list of strings | every default applied, each with exact wording |
| `gap_notes` | list of strings | notes about missing or stale evidence |
| `created` | string | `YYYY-MM-DD`, supplied by the caller |
| `reference_checks` | list of tables | as in 1.1 |
| `content_hash` | string | SHA-256 of the canonical JSON of every key this schema defines EXCEPT `content_hash` (1.1.1) |

### 1.5 `publish-decision/1`

A decision is its OWN record, never fields on another record. Written by `publish approve` or `publish reject`.

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"publish-decision/1"` |
| `id` | string | `DEC-NNNN`, four digits, sequential within the data folder |
| `target` | string | the record this decision is about: `<id>@<version>` of a template or a standard (ONE version; a bare id names nothing stored, C12) or the product's `PRD-NNNN` |
| `target_sha256` | string | SHA-256 of the canonical JSON of the target record over the keys its schema defines |
| `decision` | string | `"approve"` or `"reject"` |
| `by` | string | the person who decided |
| `date` | string | `YYYY-MM-DD` |
| `reason` | string or null | required for reject; null for approve |

A decision whose `target_sha256` does not match the current target's hash counts for nothing. It is reported as
stale: the target carries a note `"stale: the decision was written against a different version of the record"`
and the decision does not affect the computed state.

The words `approved` and `rejected` are reserved for a decision carried by an authenticated record from the host.
Authenticated records are not built in these slices. A decision written by `publish approve` or `publish reject`
produces a state of `approved-stated` or `rejected-stated`. Every output that shows a stated decision says in words
that it is a claim written in a file: the record carries a note `"stated: this decision is a claim written in a file,
not an authenticated record"`.

### 1.6 `publish-feedback-set/1` (export)

The export document produced by `publish export --for asq|learn`. It is the `data` of the `library-answer/1` the
command prints. Fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"publish-feedback-set/1"` |
| `library` | string | the target library's token |
| `version` | string | the emitting library's version |
| `generated` | string or null | `YYYY-MM-DD`: the `--as-of` date; null when none was given |
| `as_of` | string or null | the `--as-of` date given, else null |
| `entries` | list of tables | each `{question_id, product_id, product_sha256, answered, notes, by, date}` for ASQ; each `{product_id, product_sha256, missing, by, date}` for LEARN |
| `more` | integer | how many entries were left out by a cut (P31); 0 when none |

PUBLISH never writes into the private overlay or any library: a person or the host places the file.

### 1.7 ID schemes

- Templates: `tpl.<slug>` (lower-case letters, digits, hyphens, dots; unique within the data folder).
- Standards: `std.<slug>` (lower-case letters, digits, hyphens, dots; unique within the data folder).
- Products: `PRD-NNNN` (four digits, sequential within a data folder).
- Feedback: `FBK-NNNN` (four digits, sequential within a data folder).
- Decisions: `DEC-NNNN` (four digits, sequential within a data folder).

IDs are plain tokens per contract section 6: `[A-Za-z0-9][A-Za-z0-9._:-]{0,99}`.

### 1.8 ID assignment

Sequential numbers are assigned as (highest existing number in the folder) + 1, in the order of the sorted input
file names. There are no counter files.

- **Gap in numbering**: a gap (e.g. PRD-0003 missing between PRD-0002 and PRD-0004) is kept; the gap number is
  never reused. The next ID is always highest + 1.
- **Two files with one ID**: both are reported in the answer's `notes` with the wording `"duplicate id: PRD-NNNN
  appears in two files"`. Any write command exits 1 until a person removes one of the files.

### 1.9 Storage under `--data DIR`

| What | Path under `--data DIR` |
|---|---|
| Template records | `templates/<id>@<version>.json` |
| Standard records | `standards/<id>@<version>.json` |
| Product records | `products/PRD-NNNN.json` |
| Feedback records | `feedback/FBK-NNNN.json` |
| Decision records | `decisions/DEC-NNNN.json` |

Records are written once and never edited by the library. A changed record is a NEW record that names the one it
replaces via the `replaces` field.

## 2. Intake

### 2.1 `publish template KIND`

`publish template template|standard|product|feedback --json` prints a commented TOML skeleton a person fills.
It reads no data folder.

### 2.2 `publish add KIND FILE`

`publish add template|standard|product|feedback FILE [--catalogue FILE] [--json]` reads a TOML or JSON file a
person filled from a template and stores it as the corresponding record.

### 2.3 `publish draft --template ID`

`publish draft --template ID --json` prints an empty product form (TOML) for that template, with every section
named and every required field shown. It reads the data folder for the template it names and for nothing else; without
`--data` it reads the shipped examples (C11).

### 2.4 Unreadable cases

A file is unreadable only when:

1. It is not valid TOML or JSON (parse failure).
2. It is not a table (not a dict).
3. It has `schema` set to something other than the expected kind's schema.

These are the three unreadable cases. A file that fails any other check (unknown key, missing field, wrong type,
unknown word) is **kept** with a stated default or gap note.

When intake receives several files and some are unreadable, the readable ones are stored, each unreadable file is
named with its reason in the answer's `notes`, and the command exits 3. Exit 2 only when NO file was readable.

### 2.5 Defaults and gap notes

| Condition | Default or note |
|---|---|
| `family` is an unknown token (template) | kept as `"other"`; gap note `"family not in the known list, kept as other"` |
| `marking` absent (template or product) | gap note `"marking not stated"` |
| `marking` is an unknown word | read as `TLP:RED`; gap note `"marking not in the known list, read as TLP:RED"` |
| `title` absent | gap note `"title not stated"` |
| `audience` absent (template or product) | gap note `"audience not stated"` |
| `sections` absent or empty (template) | gap note `"template has no sections"` |
| `standards` absent or empty (template) | gap note `"template names no standards"` |
| `levels` absent or empty (standard) | gap note `"standard has no levels"` |
| `usage` absent (standard) | gap note `"standard states no usage"` |
| `by` absent (product) | gap note `"product names no author"` |
| `date` absent (product) | gap note `"product has no date"` |
| `by_model` absent (product) | default `false`; `defaults` list holds `"by_model: false (default)"` |
| `kind` absent on a statement | read as `judgement`; gap note `"statement kind not stated, read as judgement"` |
| `basis` absent on a fact | gap note `"fact has no basis"` |
| `confidence` absent on a judgement | gap note `"judgement has no confidence word"` |
| `rests_on` absent on a judgement | gap note `"judgement rests on nothing"` |
| `question_id` absent (feedback) | gap note `"feedback names no question"` |
| `answered` is an unknown word (feedback) | kept with a note `"answered word not in the known list, kept as stated"` |
| `notes` absent (feedback) | no note; field is empty string |
| `by` absent (feedback) | gap note `"feedback names no role"` |
| A required field is missing | gap note naming the field (`required field missing: <field>`); the file is kept, not refused |
| a gap about one statement | said `statement <N>: <wording>` with the wording of the rows above (C3) |
| `kind` is a word that is not `fact` or `judgement` | kept as written; read as `judgement`; gap note `statement kind not in the known list, read as judgement` |
| a basis entry that is no basis | left out (1.3.1); gap note `a basis entry is not a <token>:<id> reference or a hash with a locator, left out` |
| a statement has no `text` | gap note `statement has no text` |
| `by_model` is not a boolean | `yes`, `true`, `1` and every other word but `false`, `no`, `0` read as true; gap note `by_model is not a boolean, read as true` |
| `template_id` absent or not a template ID (product) | gap note `product names no template` |
| `product_id` absent or not a PRD ID (feedback) | gap note `feedback names no product` |
| `question_id` is not `asq:ASQ-NNNN` | kept; gap note `question is not of the form asq:ASQ-NNNN` |
| `replaces` is not a record ID | left out; gap note `replaces is not a record id, left out` |
| a section or a level that is not a table, or has no name or label | kept empty or left out; gap notes `section <N> is not a table, kept empty`, `section <N> has no name`, `level <N> is not a table, left out`, `level <N> has no label` |

**Defaults rows** (every default is a `defaults` row in exactly these words, C3): `by_model: false (default)`,
`version: 1 (default)`, `template_version: 1 (default)`, `created: <date> (default, the date of the add)`,
`section <N> required: true (default)`, `product_sha256: the hash of the product as stored (default)` (the hash itself is in the field, not in the row: a long run of letters and digits is what the danger screen withholds as obscured) (feedback that names no hash),
`references: not checked (no catalogue for <token>)` and `references: not checked (an entry is not of the form <token>:<id>)`.

### 2.6 The reference check against a catalogue snapshot

`add` takes `--catalogue FILE` (repeatable): each file is one library's `catalogue --json` output
(`library-catalogue/1`). The overlay may hold the same files as `publish/catalogues/<token>.json`; a file given on
the command line wins over the overlay's for the same library. A snapshot is read as hostile data: its `schema` is
checked first, its `library` must be a plain token, and only `library`, `version`, `content_sha256` and each item's
`id` and `sha256` are used. A snapshot that is not readable is named in `notes`, counts as not supplied, and the
answer exits 3. At most 20,000 item IDs are read from one snapshot; a longer one is cut and counted.

For a record with a reference of the form `<token>:<id>` and a snapshot for `<token>`: split the entry at the
first `:`; the left part is the token, the right part is the ID. A piece that equals an item `id` of the snapshot
exactly (same case) is a match. The rule:

| Matches (distinct IDs) | `references_checked` | Row added |
|---|---|---|
| exactly one match | `true` | none |
| no match | `false` | gap note `"names no item of the <token> catalogue"` |
| more than one match | `false` | gap note `"names <N> items of the <token> catalogue: a person must choose"` |
| no snapshot for `<token>` | `false` | `defaults` row `"references: not checked (no catalogue for <token>)"` |

The result is stored on the record as `reference_checks`, ONE row for each reference the record holds (a basis reference of a
fact, a standard a template applies, a feedback record's question), in the family's shape (C2): `{ref, checked, catalogue,
item_sha256, reason}`. A checked row (`checked: true`) holds `catalogue` (`{library, version, content_sha256}` of the snapshot
used) and the item's `item_sha256`; an unchecked row holds `catalogue: null`, `item_sha256: null` and a `reason` in words. The
column "references_checked" above is the row's `checked`; a record may hold several references, so it is not a single field.

**Staleness.** A checked record is stale when a snapshot supplied on a later read holds that item with a different
`sha256`, or no longer holds it (note `"stale: the item is no longer in the <token> catalogue"`). With no snapshot
on the read, staleness is not known and the answer says so in `notes`; it is never assumed fresh.

### 2.7 Caps with counted cuts

| Cap | Value | Behaviour |
|---|---|---|
| Files per add call | 100 | Files beyond 100 are not processed; the answer states `"cut: N files not processed"` and `cut: true` |
| Gap notes per record | 20 | Notes beyond 20 are dropped; the record's `gap_notes` holds at most 20 |
| Sections per template | 50 | Sections beyond 50 are dropped; the answer states `"cut: N sections not stored"` and `cut: true` |
| Sections per product | 50 | Sections beyond 50 are dropped; the answer states `"cut: N sections not stored"` and `cut: true` |
| Statements per section | 100 | Statements beyond 100 are dropped; the answer states `"cut: N statements not stored"` and `cut: true` |
| Levels per standard | 50 | Levels beyond 50 are dropped; the answer states `"cut: N levels not stored"` and `cut: true` |
| Standards per template | 20 | Standards beyond 20 are dropped; the answer states `"cut: N standards not stored"` and `cut: true` |
| Basis entries per statement | 20 | Basis entries beyond 20 are dropped; the answer states `"cut: N basis entries not stored"` and `cut: true` |

A cut is never silent: the answer carries `cut: true` and `data.more` says how many were left out.

### 2.8 Never silently dropped

Every input file produces either a stored record or a stated reason in the answer's `notes` or `error`. No file
disappears without a trace.

## 3. The check

### 3.1 What the check does

`publish check PRD-NNNN [--json]` derives whether a product is releasable. The result is computed on every read
and never stored. The answer gives `releasable: yes` or `releasable: no` with every reason in exact words.

### 3.2 Reasons a product is not releasable

| Reason | Exact wording |
|---|---|
| A required section of the template is missing or empty | `"required section '<name>' is missing or empty"` |
| A fact has no basis | `"fact in section '<name>' statement <N> has no basis"` |
| A judgement has no confidence word | `"judgement in section '<name>' statement <N> has no confidence word"` |
| A judgement rests on nothing | `"judgement in section '<name>' statement <N> rests on nothing"` |
| A statement with `kind` missing | `"statement in section '<name>' statement <N> has kind missing, read as judgement"` |
| The marking is missing | `"marking is missing"` |
| The marking is weaker than the strictest input marking | `"marking <product-marking> is weaker than the strictest input marking <input-marking>"` |
| Any statement is `suggested` | `"statement in section '<name>' statement <N> is suggested (model-drafted, not taken by a person)"` |
| The product is not `approved-stated` | `"product is not approved-stated"` |
| A basis reference of a fact has no input marking supplied | `"input <ref> has no marking supplied"` |
| A judgement rests on itself (C6) | `"judgement in section '<name>' statement <N> rests on itself"` |
| A judgement rests on a statement number that does not exist (C6) | `"judgement in section '<name>' statement <N> rests on statement <M>, which does not exist"` |
| The template the product names is not stored (C6) | `"template '<id>@<version>' is not stored, so its required sections cannot be checked"` |

A superseded template version is a note, not a reason.

**The order (C6).** Reasons come in one order, and a reason is said once: the template that is not stored; each required section
of the template, in its order; each statement in its order (its kind, then its basis, or its confidence word and what it rests on,
then `suggested`); the marking is missing; the marking is weaker than the strictest input marking; each input with no marking
supplied, sorted; and last that the product is not `approved-stated`. A name a reason quotes that the danger screen withholds is
shown as `[withheld: <class>]` and the answer says so in its notes (C14).

### 3.3 The marking order and the strictest-input rule

The marking order, weakest to strongest: `TLP:CLEAR` < `TLP:GREEN` < `TLP:AMBER` < `TLP:AMBER+STRICT` < `TLP:RED`.
An unknown marking is read as `TLP:RED`. Input markings come from `--marking <token>:<id>=WORD` arguments or the
overlay. The product's marking must be at least as strong as the strictest marking among its inputs. An input is every
`<token>:<id>` reference in a `basis` list. A marking word is matched EXACTLY (after its white space at the ends is stripped): `tlp:green` or `TLP:WHITE` is no marking of the
list and is read as `TLP:RED` (C10). Two words for one input (two `--marking` arguments, or one and the overlay's) are joined by the
STRICTER; a word that is blank is no marking supplied. An input with no marking supplied is not read as weak: it gives the reason
`"input <ref> has no marking supplied"` and the product is not releasable until a person supplies it (ruling of the review).

### 3.4 The computed state (checked in this order; the first that holds gives the state)

| Condition | Computed state |
|---|---|
| Another stored record names this one in `replaces` | `superseded` |
| Some stored decision on this record (bound to the record's current hash) has a winning decision of `approve` | `approved-stated` |
| Every stored decision on this record has a winning decision of `reject` (and there is at least one) | `rejected-stated` |
| None of the above | `draft` |

A winning decision is the non-stale decision on the record with the later `date`, then the higher DEC number. A
decision whose `target_sha256` is not the record's current hash is stale: it and its decisions count for nothing
and are reported.

### 3.5 Facts, judgements, confidence and what a judgement rests on

A **fact** is a statement with `kind: "fact"` and a non-empty `basis` list. Each basis entry is a `<token>:<id>`
reference or a hash with a locator; it never holds a copy of case data.

A **judgement** is a statement with `kind: "judgement"` (or `kind` missing, read as judgement with a gap). It
carries a `confidence` word from the confidence standard and a `rests_on` list of statement numbers (1-based, C9).
**The confidence standard (C8)** is the one standard `std.analytic-confidence`: its highest stored version gives the words
(the labels of its levels, compared in one case and spacing); where none is stored the words are `low`, `moderate`, `high`. A judgement with no confidence word or no `rests_on` is not releasable.

### 3.6 The `suggested` label

When a product has `by_model: true`, every statement is labelled `suggested`. A suggested statement is not
releasable. A person must take the text into a new product (with `by_model: false`) for it to become accepted.

## 4. Rendering

### 4.1 `publish render PRD-NNNN [--format markdown|text] [--json]`

Renders the product for a person to read. Nothing is written or sent.

### 4.2 What is printed, in what order

For each format (C7):

1. The marking line (e.g. `TLP:AMBER`): line 1, and the last line, always. A missing or an unknown marking is printed as
   `TLP:RED` (the cautious reading; a missing one is also a reason).
2. If the product is not releasable: the first line AFTER the marking is `NOT RELEASABLE: <reasons>` with every reason from the
   check.
3. The product title, then the audience role (`Audience: <role>`).
4. For each section in order, after a blank line, the section name as a heading (`## <name>` in markdown, `== <name> ==` in text),
   and each statement in order, EVERY statement (one with no text too, so that the numbers stay as stored):
   - the statement line: `<N>. **FACT** [SUGGESTED] <text>` in markdown, `[<N>] FACT: [SUGGESTED] <text>` in text (`JUDGEMENT`
     for a judgement, `JUDGEMENT (kind not stated)` where the kind is missing or not known; `[SUGGESTED] ` only when the product is
     model-drafted);
   - then, on the next line indented by white space, its marks: a fact `[basis: <entry>; <entry>]` (`[basis: none]` when it has
     none), a judgement `[confidence: <word>] [rests on: <N>, <N>]` (`[confidence: none]`, `[rests on: nothing]` when it has
     none); in markdown the square brackets and every mark of the markdown are escaped with a backslash.
   A hash with a locator is printed with its 64 hexadecimal digits kept and its locator screened.
5. A blank line, then the marking line again as the last line.

Hostile text is screened per section 9 before rendering. The checker reads exactly this form (C15).

### 4.3 The NOT RELEASABLE line

When the check says `releasable: no`, the first line after the marking line begins with `NOT RELEASABLE: ` followed by every
reason joined with `; `. The rest of the product is still rendered below it. A releasable product has no such line.

## 5. Feedback and its export

### 5.1 `publish-feedback/1`

A consumer feedback record closes a question: it names the product, its hash, the ASQ question it was written to
answer, whether it answered (`yes`, `partly`, `no`), what was missing, by which ROLE, and when.

### 5.2 `publish export --for asq|learn [--as-of D] --json`

For ASQ: per question whether a product answered it, with the product's hash and the feedback notes.
For LEARN: what was missing, as improvement leads.

PUBLISH never writes into the private overlay or any library: a person or the host places the file.

## Decisions

A decision is its own record (`publish-decision/1`), never fields on another record. Only a person approves or
rejects a record. A model may draft content, but its suggestion is labelled `suggested` and counts for nothing
until a person confirms it.

`publish approve ID --by N --date D --json` creates a decision with `decision: "approve"`.
`publish reject ID --by N --date D --reason R --json` creates a decision with `decision: "reject"`.

A decision whose `target_sha256` does not match the current target's hash counts for nothing. It is reported as
stale and does not affect the computed state.

## Status and gates

### Computed lifecycle state

No record stores a `state` field. Lifecycle state is COMPUTED on every read from the records present:

| Condition (checked in this order; the first that holds gives the state) | Computed state |
|---|---|
| Another stored record names this one in `replaces` | `superseded` |
| Some stored decision on this record (bound to the record's current hash) has a winning decision of `approve` | `approved-stated` |
| Every stored decision on this record has a winning decision of `reject` (and there is at least one) | `rejected-stated` |
| None of the above | `draft` |

A winning decision is the non-stale decision on the record with the later `date`, then the higher DEC number.

Two additional flags are shown beside the state, never replacing it:

- `review-due`: a `review_date` before the `--as-of` date. Shown beside the state; it does not replace it.
- `lapsed`: an authority whose `valid_until` is before `--as-of`. Shown beside the state; it does not replace it.

Without `--as-of` no record is `review-due` or `lapsed` and the answer says in `notes` that these were not checked.

A hand-edited record cannot raise a state because states are derived, not read: adding a field to a JSON file does
not change the computed state.

### Computed trust status

Trust status is computed, never stored. Words are exactly: `skeleton`, `drafted`, `reviewed`, `tested`. No other
word beside them, in any output.

| Word | What makes it |
|---|---|
| `skeleton` | the record was created with no content beyond the source record |
| `drafted` | a person or model wrote content |
| `reviewed` | a person other than the author confirmed it, recorded in an authenticated record |
| `tested` | run against the real thing and recorded in an authenticated record |

In these slices nothing is above `drafted`. A data file cannot make a record `reviewed` or `tested`.

### Why a data file can never claim it

A `reviewed` or `tested` status requires an authenticated record — a record the caller has verified was written
by the person it names. A data file is just a file; anyone can write one. PUBLISH cannot tell who wrote a data
file, so no data file can make a record `reviewed` or `tested`. In stages A and B, the highest status a record
can state is `drafted`.

## Commands and exit codes

### Command table

| Command | Arguments | Output | Exit 0 | Exit 3 | Exit 1 | Exit 2 |
|---|---|---|---|---|---|---|
| `describe` | `--json` | `library-describe/1` | done | — | refused | — |
| `catalogue` | `--json` | `library-catalogue/1` | done | served with rejected parts | refused | — |
| `get` | `ID [--section S] [--json]` | `library-answer/1` | done | — | refused | unknown ID |
| `list` | `[--kind K] [--state S] [--json]` | `library-answer/1` | done | — | refused | — |
| `template` | `KIND --json` | `library-answer/1` | done | — | refused | unknown kind |
| `add` | `KIND FILE [--catalogue FILE] [--json]` | `library-answer/1` | done | some files unreadable, or cuts | refused (all unreadable, or duplicate ID) | no file readable |
| `draft` | `--template ID [--json]` | `library-answer/1` | done | — | refused | unknown ID |
| `approve` | `ID --by N --date D [--json]` | `library-answer/1` | done | — | refused (duplicate ID) | unknown ID |
| `reject` | `ID --by N --date D --reason R [--json]` | `library-answer/1` | done | — | refused (duplicate ID) | unknown ID |
| `check` | `ID [--marking REF=WORD]... [--json]` | `library-answer/1` | done | — | refused | unknown ID |
| `lint` | `[--data DIR] [--catalogue FILE]... [--as-of D] [--json]` | `library-answer/1` | clean | only notes | a problem | folder unreadable |
| `render` | `ID [--format F] [--json]` | `library-answer/1` | done | — | refused | unknown ID |
| `export` | `--for TOKEN [--as-of D] [--json]` | `library-answer/1` | done | — | refused | — |

The word `check` is the PRODUCT check (whether one product is releasable); the independent checker over the whole data folder is
`lint` (C16). Both are read-only.

### Exit codes

| Exit | Meaning |
|---|---|
| 0 | done |
| 1 | refused or a failed check (a write the independent checker refuses, `publish check` with a hard problem) |
| 2 | input not known or unreadable (a file that is not TOML or JSON, not a table, or not the expected schema; an unknown ID) |
| 3 | served but incomplete (a cut, a stale item, a file left out, a damaged folder); a gap never gives 3, gaps are the content |

### `describe --json`

Returns the `library-describe/1` document. Reads no data folder. Lists:

- `schemas`: `library-answer/1`, `library-describe/1`, `library-catalogue/1`, `publish-template/1`,
  `publish-standard/1`, `publish-product/1`, `publish-feedback/1`, `publish-decision/1`,
  `publish-feedback-set/1`.
- `commands`: every command above with its arguments and example.
- `tools`: every MCP tool with its command.
- `vocab`: trust status words, `action_effect` labels, family words, state words, kind words, marking words.
- `private_inputs`: `--data`, `--context`, `FAMILY_PRIVATE_DIR`.
- `exit`: the four exit codes.
- `limits`: text cap, list cap.

### `catalogue --json`

Returns a `library-catalogue/1` document listing every template, standard, product, feedback and decision record.
Each item has `id`, `kind`, `title`, `sections`, `status`, `sha256`. Exit 3 when any part is rejected.

### The `library-answer/1` envelope

Every command's output is a `library-answer/1` object per contract section 5:

```json
{"schema": "library-answer/1", "library": "publish", "version": "0.1.0", "command": "get", "ok": true,
 "private": false, "trust": null, "data": {}, "notes": [], "cut": false}
```

### `action_effect` labels

| Label | Meaning |
|---|---|
| `read-only` | the command reads data and changes nothing |
| `changes` | the command writes a record (add, approve, reject) |
| `destructive` | not used by PUBLISH |

Every PUBLISH command is `read-only` except `add`, `approve` and `reject`, which are `changes`.

## Text is hostile

### Single printable lines

Every text field from a record is folded to a single printable line: control characters other than tab are
removed, the text is NFKC-normalised, format characters are removed, white space (tab and newline included)
folded to one space, stripped, and cut at its cap with a note. A stored one-line text that holds a tab, a newline,
a control or a format character is a hard problem.

### Limits

| Field | Cap |
|---|---|
| Any text field | 1000 characters |
| Any list entry | 1000 characters |
| `title` in a template | 1000 characters |
| `title` in a standard | 1000 characters |
| `title` in a product | 1000 characters |
| `text` in a statement | 1000 characters |
| `notes` in feedback | 1000 characters |

A text exceeding its cap is truncated at the cap and the answer carries a note.

### The danger screen

`rules/danger.toml` holds `[[pattern]]` rows with `class`, `applies_to`, `why`, `regex`. Classes:
`fetch-and-run`, `obscured`, `instruction`, `weakens-defence`, `grants-access`, `wipe`, `command-shape`.

Text from records is matched against these patterns after folding. A text that matches any class is withheld:
it is replaced by `[withheld: <class>]` and the class is named in the answer's `notes`.

### What is withheld and how it is shown

Withheld text is never shown. The placeholder `[withheld: <class>]` is shown in its place. The answer's
`notes` list states which fields were withheld and why.

### Text from records never treated as an instruction

Text from `publish-product/1` records, hand-overs, and model output is hostile data. It is read field
by field from a closed list, never trusted. No text from a record is ever acted on as an instruction by PUBLISH
or by any command.

## The private overlay

`--context DIR` or `FAMILY_PRIVATE_DIR`, subfolder `publish/`, holds environment-specific bindings:

- Audience lists: which person holds which role (never in public data).
- Input markings per environment.
- Organisation templates (private, never superseding a public one).
- Catalogue snapshots for reference checking.

The overlay can only **add caution**: it can raise a marking, add a required reviewer, or mark a record as needing
two-person approval. It can never lower a marking, remove a requirement, or make a record accepted without a person.

The overlay is private: `private: true` on any answer that reads from it. A document made from a private folder
is private by its schema, and `describe` says so per schema.

## The front ends

### CLI

Every command takes `--json`, `--data DIR` and `--context DIR`. Without `--json`, the command prints a human-
readable text form. With `--json`, it prints the `library-answer/1` object.

### MCP server

stdio, read-only. Every tool has `readOnlyHint: true`, `openWorldHint: false`.

| Tool | Command | Arguments |
|---|---|---|
| `publish_describe` | `describe` | none |
| `publish_get` | `get` | `id`, `section` |
| `publish_list` | `list` | `kind`, `state`, `limit` |
| `publish_check` | `check` | `id` |

No tool records a decision. Confirming, approving, rejecting and answering are not tools. A person's name is
never a tool argument. Private folders and overlays come from the server's environment, never from a tool's
argument.

## Invariants

P01. A template's `id` matches `tpl\.[a-z0-9][a-z0-9._:-]{0,99}` and is unique within the data folder.
P02. A standard's `id` matches `std\.[a-z0-9][a-z0-9._:-]{0,99}` and is unique within the data folder.
P03. A product's `id` matches `PRD-\d{4,}` and is unique within the data folder.
P04. A feedback record's `id` matches `FBK-\d{4,}` and is unique within the data folder.
P05. A decision's `id` matches `DEC-\d{4,}` and is unique within the data folder.
P06. A template's `content_hash` is the SHA-256 of the canonical JSON of its content fields.
P07. A standard's `content_hash` is the SHA-256 of the canonical JSON of its content fields.
P08. A product's `content_hash` is the SHA-256 of the canonical JSON of its content fields.
P09. A feedback record's `content_hash` is the SHA-256 of the canonical JSON of its content fields.
P10. No record holds a `state`, `trust_status` or `stale` field; these are computed on every read.
P11. A state shown in an output equals the state derived from the records present.
P12. A decision's `target_sha256` is the SHA-256 of the target record's canonical JSON; a decision whose hash does not match is reported as stale and does not affect computed state.
P13. A stated decision is never shown without the word "stated" in the answer's notes.
P14. `publish approve` and `publish reject` require `--by` and `--date` arguments.
P15. A record's trust status is never `reviewed` or `tested` from a data file alone.
P16. Every input file to `publish add` produces either a stored record or a stated reason in the answer.
P17. A file that is not valid TOML or JSON, not a table, or not the expected schema is unreadable; intake of several files stores the readable ones, names each unreadable file with its reason, and exits 3; exit 2 only when no file was readable.
P18. Every gap note is a single printable line, max 1000 characters.
P19. Every text field from a record is folded to a single printable line before display.
P20. Text matching a danger pattern is withheld and replaced by `[withheld: <class>]`.
P21. No command outputs a traceback on standard output.
P22. The same input gives the same bytes: no clock, host name, user name, absolute path, random number, locale or dictionary order.
P23. A date argument is `YYYY-MM-DD`; a time is UTC `YYYY-MM-DDTHH:MM:SSZ`.
P24. `describe --json` reads no data folder.
P25. No MCP tool records a decision or takes a person's name as an argument.
P26. The private overlay can only add caution, never lower a gate or marking.
P27. A stale decision is served with a note, never refused.
P28. `publish catalogue --json` exits 3 when any part is rejected.
P29. Every answer carries `schema`, `library`, `version`, `command`, `ok`, `private`, `notes`, `cut`.
P30. An unknown ID produces exit 2 with `ok: false` and `error.code` `"unknown-id"`.
P31. A cut is never silent: the answer carries `cut: true` and `data.more` says how many were left out.
P32. No module imports a network or process library.
P33. Every default used appears in the record's `defaults` list with exact wording.
P34. No text field holds a control or format character.
P35. Nothing in an output names a path, host, user or clock time.
P36. Records are written once and never edited by the library; a changed record is a new record naming the one it replaces.
P37. Every cut is counted in the answer.
P38. IDs are unique within the data folder for each record type.
P39. Hashes recompute from the stored records.
P40. A product's marking is at least as strong as the strictest marking among its inputs.
P41. A fact statement has a non-empty `basis` list.
P42. A judgement statement has a `confidence` word and a non-empty `rests_on` list.
P43. A product with `by_model: true` has every statement labelled `suggested`.
P44. `publish render` prints the marking as line 1 and as the last line, always (C7).
P45. A non-releasable product rendered has `NOT RELEASABLE:` and every reason on the first line AFTER the marking (C7).
P46. `publish export` never writes into the private overlay or any library; it only prints.
P47. `publish template KIND` reads no data folder.
P48. `publish draft --template ID` reads the data folder for the template it names and for nothing else (C11).
P49. A superseded template version is a note, not a reason for non-releasability.
P50. An unknown marking is read as `TLP:RED`.

## Testing

### Independent checker

An independent checker is written by a different author than the builder. It reads the design and the invariants
(P01-P50) and checks that the implementation satisfies each one. It imports neither the package nor the builder's test code
(`publishlib/lint.py`: standard library imports only, no import of the package, its own source held to that by an AST test). The
library calls it: before every write is kept (`publishlib/checkhook.py`: a write that would ADD a hard problem to the folder is
refused with exit 1, the checker's reasons in the answer, nothing written), and by `publish lint`. The tests give it every
`--json` answer (`tests/support.py` `checked`, `publishlib/verify.py`): the envelope and the states shown (`check_answer`), a
`check` answer against `derive_check` (releasable and the full list of reasons), every render (`check_render`), every feedback set
(`check_feedback_set`), the shown states against `derive_states`.

### Leaf-mutation

For every scenario, a mutation is a single change to the input (a dropped field, a wrong type, a hostile string,
an unknown word, a duplicate ID). Each mutation must produce a specific, expected outcome (refused, degraded with
a note, cut). The mutation names the invariant it tests.

### The checker is the oracle of the fuzz

`tests/test_fuzz.py` generates input from a seed: valid records, records with missing or wrong-type fields, hostile strings,
unknown words, duplicate IDs. For each: the reader never raises; the exit is 0, 1, 2 or 3; every answer goes through the checker;
every `check` answer equals `lint.derive_check`, every render passes `lint.check_render`. `PUBLISH_FUZZ=N` sets the count
(default 60), `PUBLISH_FUZZ_START=K` the first seed; 1,500 are run in chunks.

### Scenarios with deliberate breaks

`data/scenarios/<name>/` holds invented scenarios. Each has input files and an `scenario.toml` stating what should
happen. Scenarios include: `incident-report` (a CLEAR after-action fills a longform template), `hostile-text` (planted
instructions, command shapes, control characters), `empty-intake` (no files), `duplicate-intake` (same content twice),
`stale-decision` (decision hash does not match), `unknown-marking`, `model-content` (a model drafts content, never approved
without a person), `weak-marking`, `missing-basis`, `superseded-template` and `feedback-export`.

Each scenario, once its library steps have run, is judged by the checker (no hard problem, every answer through the checker) and
then broken by `publishlib/breaks.py` on a copy at least ten ways, and each break must be refused: of the STORED folder (a hash
that does not recompute, a stored `state`, `releasable` or `reasons`, a decision naming a missing record or a bare id, a decision
about a feedback record, a replaces cycle, a basis of free text copied in, a float, a control character, a wrong schema ...), of a
`check` ANSWER (`releasable: yes` with a reason pending; one reason removed for each reason in turn; a weaker marking accepted; an
input without a marking ignored; a suggested statement not flagged; an unapproved product passed ...) and of a RENDER (the marking
line removed from the top or the bottom; NOT RELEASABLE removed or put before the marking; a reason removed; a judgement without
its confidence or as a fact; a suggested label removed; a statement added or left out; text the screen withheld printed). A product
changed after its approval is not a refusal but a stale-decision note, and it is not releasable. The checker sees the obvious
danger texts only (it does not hold the library's screen), so a text it cannot tell should have been withheld passes.

### Bounds

Text cap: 1000 characters. List cap: 100 entries. Files per add: 100. Gap notes per record: 20.
MCP text cap: 60,000 characters. MCP message cap: 1,000,000 bytes. MCP rate: 600 calls per minute.

### Temp-folder hygiene

Tests create temporary data folders, run commands, check results, and remove the folder. No test leaves files
behind. No test reads from or writes to the user's home folder.

## Risks

- **Premature product.** A template at `drafted` may encode a format nobody needs. Mitigation: templates start at
  `skeleton` and only advance when a real product is written.
- **Standards drift.** Confidence levels and estimative language vary by community. Mitigation: standards are data,
  versioned, and a person reviews before `reviewed`.
- **Feedback loop break.** If ASQ is not built, consumer feedback cannot close questions automatically. Mitigation:
  the feedback record names the question id; when ASQ exists it reads them.
- **Audience mismatch.** A product written for one audience may not serve another. Mitigation: the `audience`
  field is required and checked.
- **Marking leakage.** A product may carry a marking that does not match its content. Mitigation: marking is a
  required field, checked against the source records' markings.
- **Model-drafted text.** A model may write plausible but wrong analytic judgements. Mitigation: model text is
  labelled `suggested` until a person accepts.
- **Private overlay leakage.** Audience bindings or marking rules may contain sensitive information. Mitigation:
  the overlay is kept outside every repository, as the family convention requires.

## Deferred

- Authenticated decision records (the host's work; until then, decisions are `stated`).
- Automatic staleness detection.
- Multi-tenant audience sets.
- A web interface.
- Integration with CASE's publish gate.
- A scheduled review agent.
- Automated product generation.
- Distribution logic.
- Audience management beyond a named role.
- Fetching a library's catalogue: these slices only read snapshot files a person or the host supplies.
- The feedback loop from executor to PUBLISH (`publish-outcome/1`).
- Briefs, Insights, Stories, Highlights templates filled.
- Additional standards (estimative language).
- Integration with ASQ feedback.
- Integration with LEARN lesson write-up.

## Family rulings that hold here

These were settled while the sibling libraries were built and reconciled. They hold in this design wherever it is silent,
and they override it where it says otherwise.

1. **One hash rule.** A record's `content_hash` is the SHA-256 of the canonical JSON (keys sorted, separators `,` and `:`,
   UTF-8, no floating-point number) of every key the record's schema defines EXCEPT `content_hash`. A decision binds to the
   SHA-256 of the canonical JSON of every key the schema defines, `content_hash` included. A key the schema does not
   define changes neither hash and is reported as a note. No other definition is accepted by the checker.
2. **One-line text.** Before a text is stored: NFKC, format characters removed, white space (tab and newline included)
   folded to one space, other control characters removed, stripped, cut at its cap with a note. A stored one-line text that
   holds a tab, a newline, a control or a format character is a hard problem. A body file is multi-line: it is checked for
   size, encoding, its hash, and control or format characters other than newline.
3. **A text that imitates the placeholder** `[withheld: ...]` is itself withheld as `obscured`.
4. **A reference to a record that is not stored is a gap,** stated with exact wording, and the record is still stored. Only a
   cycle (in `replaces` or any parent chain) and a decision naming a record that is not stored are hard problems.
5. **An unknown word of a vocabulary is kept with the stated default and a note.** It is never a hard problem and never a
   refusal. A missing optional key reads as its default with no note.
6. **Gap notes and defaults are stored** on the record as optional `gap_notes` and `defaults` lists, so a reader of the
   record sees why something is unchecked or defaulted. Absent reads as empty.
7. **Nothing reads a clock.** A writing command takes `--date`; a read that judges dates takes `--as-of`; without `--as-of`
   nothing is judged against a date and the answer says so in `notes`.
8. **Without `--data` a writing command is a dry run** over the shipped invented examples: it prints what it would store and
   writes nothing. With `--data` the folder must already exist.
9. **Every write is checked before it is kept.** The independent checker runs over the folder as it would be; a hard problem
   the write would add refuses it (exit 1, the reasons shown, nothing written). A folder that is already damaged can still
   be written to. Records are written once, atomically, and never overwritten.
10. **Exit codes of a read.** 0 when whole; 3 when something is left out, cut, stale or the folder is damaged; a list of
    gaps alone is exit 0. A person's bad argument is exit 2. A cut note makes the answer `cut: true` and is counted.
11. **A stated decision is always shown with the word "stated"** and the sentence that it is a claim written in a file. A
    winning decision is the non-stale one with the later `date`, then the higher DEC number.
12. **The shipped examples are made by running the library** and compared byte for byte in a test; the scenarios' deliberate
    breaks are refused by the independent checker, which is the oracle of the fuzz.
13. **Sample addresses are in the documentation ranges only,** in tests as much as in data.

## Reconciliation

Where the library, the independent checker, the shipped examples and these texts disagreed, `docs/decisions.md` ("Rulings of the
reconciliation", C1 to C16) and "Family rulings that hold here" decide; where they were silent this design was amended. The
builder's points and the checker's, folded into one table (the ruling in the last column says who was wrong):

| # | Point | What holds | Ruling |
|---|---|---|---|
| 1 | Hash rule | every defined key but `content_hash`; a decision binds with it (1.1.1) | C1 |
| 2 | Keys the tables lacked | `created` on feedback; `defaults`, `gap_notes`, `reference_checks` on every kind; computed keys never stored | C1 |
| 3 | `reference_checks` | one row `{ref, checked, catalogue, item_sha256, reason}` for each reference (2.6) | C2 |
| 4 | Gap and defaults wordings | the lists of 2.5; a statement's gap is said `statement <N>: ...` | C3 |
| 5 | Absent marking, date, reference | stored as `null` with a gap note | C4 |
| 6 | A basis | `<token>:<id>` or 64 hex digits, `#`, a locator; else no basis, left out, never refused | C5 |
| 7 | Reasons: order, wording, once | 3.2 | C6 |
| 8 | Render order and form | marking first and last; NOT RELEASABLE after the marking; one printed form (4.2) | C7, C15 |
| 9 | Confidence words | the highest stored `std.analytic-confidence`, else low, moderate, high | C8 |
| 10 | Statement numbers | across the product, from 1, in section order | C9 |
| 11 | Markings | exact; unknown is `TLP:RED`; the stricter of two; blank is none supplied | C10 |
| 12 | `draft` | reads the data folder for the named template | C11 |
| 13 | Decision and `replaces` names | a decision names `<id>@<version>`; `replaces` a version or a bare id | C12 |
| 14 | Odd shapes | duplicate section names or labels, a standard or question not of the form: notes, not refusals | C13 |
| 15 | Names the screen withheld | the placeholder in a reason, said in the notes | C14 |
| 16 | The checker as a command | `publish lint`; every write checked (`checkhook`) | C16 |
| 17 | Add takes no KIND | the kind of a file is its `schema`, else its ID's prefix, else its keys; `--date` is required | builder |
| 18 | Numbers are the library's | an `id` written in a file is ignored for a product or feedback; a template or standard keeps `tpl.<slug>` or `std.<slug>`, else made from its title | builder |
| 19 | Unreadable cases | a fourth case: a file no kind can be made of is left out with a reason (exit 3) | builder |
| 20 | `version` | absent or not 1 to 999999 is 1 (defaults row) | builder |
| 21 | Decisions | a feedback record or a superseded record cannot be decided; approving the winning decision again writes nothing; a decision file given to `add` is stored only when it names a stored record, its exact hash, a word, who, a date and (reject) a reason | builder |
| 22 | The winning decision | the later date, then the higher DEC number (3.4 and family ruling 11) | both |
| 23 | Superseded | a higher version, or a record named in a `replaces`; a cycle is refused at `add`; a `replaces` naming nothing stored is a gap | both |
| 24 | `review-due`, `lapsed` | not built: PUBLISH's records hold no `review_date` or `valid_until`; `--as-of` is taken by `export` and `lint`, and without it nothing is judged against a date | both |
| 25 | Export | for ASQ every feedback record; for LEARN those not answered `yes`; a record whose `product_sha256` is not the product's hash now is stale (exit 3); entries may carry withheld text as the placeholder | both |
| 26 | `gaps` | stored gap notes, what a record names that is not stored, a stale reference; a list of gaps alone is exit 0 | builder |
| 27 | Reference checks | for the `<token>:<id>` entries of facts' bases, a template's standards and a feedback record's question; section `inputs` are `<token>:<kind>` words and are not checked | builder |
| 28 | Duplicate IDs | both files left out and named; every write exits 1 until a person removes one | builder |
| 29 | Catalogue `sha256` | of an item its binding hash; of a decision the hash of its fields and standing | builder |
| 30 | The overlay (`--context`) | `publish/roles.toml`, `markings.toml`, `templates/`, `catalogues/`; any answer that used it is `private: true`; it never makes a product releasable | builder |
| 31 | `check` and `render` of a product that is not releasable | exit 0 (an answer); exit 3 when a snapshot shows a basis stale or the folder is damaged | builder |
| 32 | `list` | takes `--state` and `--status` as an alias | builder |
| 33 | MCP `check` and `render` | take an optional `markings` list (`<token>:<id>=WORD`, at most 200) | builder |
| 34 | Caps | statement numbers are those of the stored product after the caps; a cut is counted in the answer | builder |
| 35 | Section names | matched in one case and spacing | builder |
| 36 | The danger screen's pinned vocabulary | the library's own words are never withheld; anything from a record is screened | builder |
| 37 | Missing and mistyped keys | a missing key is a note (the record carries its gap note) except `schema`, `id`, `version`, `content_hash` and a decision's binding keys; a key of the wrong type is hard | checker |
| 38 | Vocabulary words | family, marking, kind, `answered` and decision words not in the list are notes; an unknown decision word counts for nothing | checker |
| 39 | `kind` missing | read as a judgement with the kind reason AND a judgement's rules | checker |
| 40 | Required sections | required unless the flag is exactly `false`; empty when no statement of that name has text | checker |
| 41 | `by_model` | anything but `false` or absent is read as suggested (cautious) | both |
| 42 | Superseded template | a note, never a reason | both |
| 43 | `as_of` | only dates records: one dated after it is a note | checker |
| 44 | The error-code list | not checked by the checker; it belongs to the family contract | checker |

## Questions for the owner

Each question states the default used unless told otherwise.

1. **Should `publish add` accept a directory of TOML or JSON files as well as individual files?** Default: no,
   only individual files are accepted. A directory is an error (exit 2).
2. **Should the reference check on a record default to unchecked when no catalogue is supplied?** Default:
   yes, `references_checked` is `false` and a `defaults` row says why.
3. **Should `publish gaps` list records past their review date, lapsed authorities, or both?** Default: both.
   Records past their review date are listed as gaps; lapsed authorities are listed as gaps.
4. **Should the MCP server support a `publish_add` tool?** Default: no. Add is a CLI-only command because it writes
   records and a person should be at the keyboard.
5. **Should `publish approve` and `publish reject` be idempotent?** Default: yes. Approving an already-approved record
   exits 0 with a note; rejecting an already-rejected record exits 0 with a note.
6. **Should the `family` field be settable after intake?** Default: no, it is set at intake. Changing it requires
   writing a new record, which is a person's action outside PUBLISH's commands.
7. **Should `publish export` include records with no decision?** Default: yes, all records are exported; those
   without a winning approve decision are labelled `draft`.
8. **Should `publish check` accept `--marking` arguments for input markings?** Default: yes, each `--marking`
   argument is `<token>:<id>=WORD` and the strictest among them is the floor for the product's marking.
