# PUBLISH: notes on the independent checker

The checker is `publishlib/lint.py`. It was written from `docs/decisions.md`, `docs/design.md` (its section "Family rulings that
hold here" overrides the rest) and `docs/outline.md` alone, and imports only the standard library. A problem is a hard break
(exit 1); a note is an open point, a stored gap or a stale reference (exit 3 when only notes).

## Checker: invariants and how each is checked

Key. R: over the stored records (`check_folder`, `derive_states`, `derive_check`). A: over an answer (`check_answer`).
D: over a render (`check_render`). F: over a feedback set (`check_feedback_set`). N: not checkable here, with why.

| P | How | Why / where |
|---|---|---|
| P01 template id | R | shape `tpl.<slug>`, file name `<id>@<version>.json` must agree with the record, no duplicate id and version |
| P02 standard id | R | the same for `std.<slug>` |
| P03 product id | R | `PRD-\d{4,}`, file name agrees, duplicates are hard; the sequence is not checked (a gap is kept, design 1.8) |
| P04 feedback id | R | `FBK-\d{4,}` |
| P05 decision id | R | `DEC-\d{4,}` |
| P06 to P09 hashes | R | family ruling 1: SHA-256 of the canonical JSON of every key the schema defines except `content_hash`; the older content-field lists of 1.1.1 are not accepted; a float anywhere makes the file unreadable |
| P10 no computed field | R | `state`, `trust_status`, `stale`, `releasable`, `reasons` as a key anywhere in a record is hard |
| P11 state shown = derived | A | every dict with an `id` (and a `version` for a template or standard) and a `state` or `status` word is compared with `derive_states` |
| P12 decision bound to a hash | R, A | a decision whose `target_sha256` is not the full hash of its stored target is a stale note; naming a record not stored, or a feedback or decision record, is hard (ruling 4); in an answer a shown stale decision needs a note saying "stale" |
| P13 "stated" shown | A | a decision shown, or a `-stated` state shown, needs the word "stated" in the answer's notes; the reserved words `approved`, `rejected` shown as a state are a problem |
| P14 `--by`, `--date` | R | a decision without `by` (non-blank) or `date` is hard; the command-line requirement itself is N (a command's arguments are not in a folder) |
| P15 trust never reviewed/tested | A | `trust_status` or `trust.status` of `reviewed`/`tested`, or a word outside the four, is a problem; records hold no trust field (P10) |
| P16 every input file yields a record or a reason | N | needs the intake files, which a stored folder does not keep |
| P17 unreadable cases and exits | N | intake behaviour and exit codes; the checker only reports unreadable stored files (`FILE`) |
| P18 gap notes one printable line, caps | R | a text over 1000 characters (200 for a section name or level label), more than 20 gap notes, 50 sections or levels, 100 statements, 20 basis entries or standards are hard |
| P19 one folded line | R | a control or format character is hard (ruling 2); a text that is not its own folded reading is a note |
| P20 danger screen | A, D | only the placeholder: `[withheld: <class>]` with a class of the design, and a note saying which field; a text that imitates the placeholder in a render is a problem. The patterns (`rules/danger.toml`) are not stored with the records: whether a text should have been withheld is N |
| P21 no traceback | A | the text "Traceback (most recent call last)" in an answer; standard error is N |
| P22 same input, same bytes | A, D | the part that is visible: no clock time, host, user or path in an answer or render; running twice is N |
| P23 dates | R, F | every stored date is a real `YYYY-MM-DD`; the feedback set's dates likewise; a clock time in an answer is a problem (P35); a command's date argument is N |
| P24, P47, P48 read no data folder | N | behaviour of a command, not a property of a result |
| P25 MCP tools | N | no MCP surface is seen |
| P26 overlay only adds caution | N | the overlay is not an input of the checker (decisions: private, outside the repository) |
| P27 stale decision served with a note | R, A | stale is a note in a folder (never hard); in an answer the note is required |
| P28 catalogue exit 3 | N | an exit code |
| P29 envelope | A | the eight keys, their types, `error` with `code` and `message` when `ok` is false, no `data` then |
| P30 unknown id | A | the error shape is checked; that the code is `unknown-id` and the exit is 2 are N (the list of codes is the family contract, not this design) |
| P31 cut counted | A | `cut: true` needs `data.more` >= 1 |
| P32 no network or process library | N for the library; the checker's own source is tested by AST (`tests/test_lint_independent.py`) | the library's modules are not read |
| P33 defaults and gap wording | R | gap notes of design 2.5 and 2.6 by exact wording; a missing expected gap, an unfounded gap, or an unknown wording is a note; a `by_model: false (default)` row on a product that is not `by_model: false` is hard |
| P34 no control or format character | R, A, D | records: hard; an answer: hard except line feeds in `data.text` or `data.rendered`; a render: hard except line feeds |
| P35 no path, host, user, clock time | A, D, F | the folder's own path, the working and temporary folders, a home-folder shape, the user and host names, a clock time |
| P36 written once; replaces | R | `replaces` shape by kind, itself or a cycle is hard, a record not stored is a note (ruling 4); "never edited" is N (one snapshot) |
| P37 cut counted | A | `data.more` without `cut` and a "cut:" note without `cut` are problems |
| P38 ids unique | R | two files with one id (or id and version) |
| P39 hashes recompute | R | the same as P06 to P09, and a decision's `target_sha256` (P12) |
| P40 marking at least the strictest input | derive | needs `markings`; the folder holds no input marking, so `check_folder` cannot judge it |
| P41 fact has a basis | derive, R | an empty basis is a reason in `derive_check` and a gap note in the record; an entry that is neither a reference nor a hash with a locator is hard |
| P42 judgement has confidence and rests_on | derive, R | reasons in `derive_check`; in the folder only a gap note, and a dangling or self `rests_on` as a note; `rests_on` entries that are not integers are hard |
| P43 by_model gives suggested | derive, D | a reason per statement; a render must label each statement `[SUGGESTED]` and no other |
| P44 render marking first and last | D | also the statement marks: confidence word, basis, rests-on, nothing invented, nothing dropped |
| P45 NOT RELEASABLE and every reason | D, A | the first line after the marking, every derived reason on it; a `check` answer's `releasable` and reasons equal the derived ones |
| P46 export prints only | F | the document's shape and every entry held by a stored feedback record; "never writes" is N |
| P49 superseded template is a note | derive, R | not a reason; a note on a product that follows one |
| P50 unknown marking read as TLP:RED | R, derive, D | a note in a record; read as `TLP:RED` in the check and the render |

## Checker: design points

Hard only where the decisions, the design or a family ruling clearly say so; the rest is a note.

1. **Two hash rules.** 1.1.1 lists content fields; family ruling 1 says every key the schema defines except `content_hash`.
   The ruling wins. Optional keys (`defaults`, `gap_notes`, `reference_checks`) count when present. A key the schema does not
   define changes neither hash and is a note. Feedback `product_sha256` and a decision's `target_sha256` use the other hash
   (every defined key, `content_hash` included); 1.4 says "over the keys its schema defines", read as the decision's hash.
2. **Naming a template or standard version.** A decision's `target` and a `replaces` are `<id>@<version>`; a bare id names the
   highest stored version (decision, with a note when there are several) or the other versions of that id (`replaces`).
   "Highest version live, earlier superseded" and "named in `replaces`" both make `superseded`.
3. **`reference_checks` row.** The design gives no shape. Read as `{ref, checked, item_sha256}`: unchecked means a null hash,
   checked a hex hash; against a supplied snapshot a changed or absent item is a stale note; with none supplied, a note says
   staleness is not known. A row for a reference the record does not hold is a note.
4. **Missing and mistyped keys.** Intake never refuses (2.4, 2.5), so a missing key is a note (the record carries its gap note),
   except `schema`, `id`, `version`, `content_hash` and a decision's `target`, `target_sha256`, `decision`, `by`, `date`, which
   are hard. A key of the wrong type is hard: a stored record has been normalised.
5. **Vocabulary words** (family, marking, kind, `answered`, decision word) are notes. An unknown decision word counts for
   nothing; an unknown marking is read as `TLP:RED`; an unknown `kind` is read as `judgement` and gets the "kind missing"
   reason too.
6. **`kind` missing.** "Read as a judgement, with a gap": the statement gets the kind reason and is also held to a judgement's
   rules (confidence word, rests on something). Both are listed.
7. **The confidence standard** is not named in the design. Read as `std.confidence`, its highest stored version; if it is not
   stored, `low`, `moderate`, `high`. A word counts when its folded, case-folded form is a label.
8. **Statement numbers** run across the product's sections (design 1.3.1) and are the `<N>` of every reason. Reasons the
   design gives no words for: `judgement in section '<name>' statement <N> rests on statement <M>, which does not exist`;
   `... rests on itself`; `template '<id>@<version>' is not stored`; `product '<id>' is not stored`. Reasons come in a fixed
   order: template, required sections, each statement in order, marking missing, weaker, inputs without a marking (sorted),
   not approved.
9. **Required sections.** A section is required unless its flag is exactly `false`. It is empty when no statement of that name
   has non-blank text. A missing template gives no section reasons.
10. **Markings.** A blank marking is missing. The strictest of the supplied input markings is compared; an unknown word is read
    as `TLP:RED` and printed so. An input with no marking never counts as weak and gives its own reason. A hash with a
    locator is not an input. Inputs are every reference in any statement's basis. `by_model` anything but `false`/absent is
    read as suggested (cautious).
11. **Basis entries.** The design says "a hash with a locator" without a form. Narrow heuristic: an entry is accepted when it
    has no white space and is either a `<token>:<id>` reference (`[a-z][a-z0-9]{1,15}:` then letters, digits, `.`, `_`, `:`,
    `@`, `-`) or 64 hex digits (optionally after `sha256:`) followed by `#`, `@` or `:` and a locator. Anything else is read as
    copied free text and is hard.
12. **State words** (3.4 versus ruling 11). The rows say "some decision wins approve" and "every decision wins reject"; read
    as one winner, the non-stale decision with the later `date`, then the higher DEC number (ruling 11). A stale decision
    counts for nothing.
13. **The check in a folder.** A fact without a basis, a judgement without a confidence word or `rests_on` are stored gaps, so
    `check_folder` expects the matching gap note and does not refuse; `derive_check` gives the reasons. A superseded template is
    a note in both (P49).
14. **Unstored references** (a product's template, a feedback's product, a `replaces`, a standard a template names) are gap
    notes (ruling 4); only a cycle (or replacing itself) and a decision naming nothing stored (or a feedback or decision
    record) are hard.
15. **`as_of`.** It only dates records: one dated after it is a note. Without it nothing is judged and no note is made. A date
    that is not a date is a note and is not used. No record in the design holds `review_date` or `valid_until`, so `review-due`
    and `lapsed` are not derived.
16. **Render.** The design gives the order, not the typography. Read: line one and the last line are the marking (markdown
    emphasis and bullets are stripped); a statement line is any line with a `[basis:`, `[confidence:`, `[rests on:` or
    `[SUGGESTED]` mark or whose text is a stored text; basis entries are separated by commas; a withheld text appears as
    `[withheld: <class>]` and matches any statement not yet matched; a product with a missing or unknown marking prints
    `TLP:RED`. A name is "a person's" when it is the `by` of another product or a decision and not the printed product's own.
17. **Answer.** A `check` answer is any dict with `releasable`; its product is the nearest `id`, `product_id` or `product`
    above it; `releasable` may be `yes`/`no` or a boolean. The extra rule "extra reasons the records do not derive" is a problem
    as well as a missing one. The error-code list is not checked (it belongs to the family contract).
18. **Feedback set.** `generated` must equal `as_of`; every entry must match a stored feedback record (for LEARN, `missing` is
    the record's `notes`); completeness is not required (an `--as-of` or a filter may leave records out).
19. **Contradictions seen.** The outline's template IDs (`UPD-001`) and boolean `answered` are overridden by decisions and design;
    1.1.1 versus ruling 1 (point 1); 4.2 puts NOT RELEASABLE after the marking, decisions say "first line after the marking",
    read the same. "Records are written once" (P36) cannot be seen in one snapshot. Gaps in `PRD-NNNN` numbering are kept.
