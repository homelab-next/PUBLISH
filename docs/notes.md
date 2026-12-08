# PUBLISH: notes from the build and the reconciliation

## Who was wrong (rulings C1 to C16 of docs/decisions.md)

The library and the checker were written apart, one from the design as the builder read it and one from the design alone. Set side by side
they disagreed in sixteen places; the rulings in `docs/decisions.md` say what holds and each has a test (`tests/test_rulings.py`,
`Reconciliation`). Who was wrong: the checker in C1 (keys), C2 (the row shape), C3 (wordings), C4 (null), C8 (the standard's ID), C12
(a bare id), C13 (hard where nothing honest is refused), C15 (the printed form it looked for); the library in C5 (it stored free text
and `sha256:`), C7 (NOT RELEASABLE before the marking), C10 (a blank word read as `TLP:RED`), C14 (no note for a withheld name), C15
(it withheld a whole hash); both in C6 (each half right on the wordings and the order); the design in C1, C2, C11 (P48) and where it
was silent (C3, C9). The builder's 27 points and the checker's 19 points are folded into ONE table in `docs/design.md`
("Reconciliation"); the points are no longer listed twice.

Also settled while wiring the checker in: the `view` of `lint.check_folder` (the folder as it would be) lets `checkhook` check a write
before it is kept; every `--json` answer in the tests goes through `publishlib/verify.py`; the fuzz's oracle is the checker (`tests/oracle.py`
is gone); a `check` answer's reasons are compared with `lint.reasons_match`, which lets a name the screen withheld be the placeholder;
the checker holds the few obvious danger patterns (instruction, fetch-and-run) so a text it sees printed that the screen should have
withheld is refused, and it cannot see a text the library's other patterns would withhold.

## The independent checker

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
| P20 danger screen | A, D | the placeholder, and the few obvious patterns (instruction, fetch-and-run) a text shown must not match: `[withheld: <class>]` with a class of the design, and a note saying which field; a text that imitates the placeholder in a render is a problem. The patterns (`rules/danger.toml`) are not stored with the records: whether a text should have been withheld is N |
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

