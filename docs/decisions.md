# PUBLISH: decisions

Date: 2026-12-08. These override the outline where they differ. The design (docs/design.md) is built on them.

- Package `publishlib`, command `publish`, token `publish`. Python standard library only. Apache-2.0. The library holds product formats and
  standards, checks a filled product against them and prints it. It SENDS NOTHING and releases nothing: CASE (the host) keeps the release gate.
- Records. Templates and standards are versioned, written once as `<id>@<version>` (integer version; highest live, earlier `superseded`):
  `publish-template/1` (ID `tpl.<slug>`): the product family (`update`, `brief`, `longform`, `insight`, `story`, `highlight`), the audience as a
  ROLE, a default handling marking, ordered sections (each: name, required or optional, what goes in it, which library record kinds feed it as
  `<token>:<kind>` words), and the standards it applies. `publish-standard/1` (ID `std.<slug>`): an ordered list of levels, each a label and a
  definition (shipped, in generic words: analytic confidence low/moderate/high; source reliability; information credibility; words of estimative
  probability with their bands), and where it must be used.
  `publish-product/1` (ID `PRD-NNNN`, highest plus one; a change is a NEW product naming the old one in `replaces`): the template `<id>@<version>` it
  follows, title, audience role, marking, and sections; each section is a list of STATEMENTS; a statement has `text`, `kind` (`fact` or `judgement`),
  for a fact a `basis` list (each a `<token>:<id>` reference or a hash with a locator: never a copy of case data), for a judgement a `confidence`
  word from the confidence standard and `rests_on` (the statement numbers it rests on); `by`, `date`, `by_model` (true makes every statement `suggested`).
  `publish-feedback/1` (ID `FBK-NNNN`): the product and its hash, the question it was written to answer as `asq:ASQ-NNNN`, `answered`
  (`yes`, `partly`, `no`), what was missing, by which ROLE, date. `publish-decision/1` (`DEC-NNNN`): a person approves or rejects ONE product (or
  one template or standard version), bound to its hash.
- The library's product is the CHECK, derived on every read and never stored: `publish check PRD-NNNN` gives per product `releasable: yes | no` with
  every reason in exact words. NOT releasable when: a required section of the template is missing or empty; a fact has no basis; a judgement has no
  confidence word of the standard or rests on nothing; a statement with `kind` missing (read as a judgement, with a gap);
  the marking is missing or WEAKER than the strictest marking among its inputs (order `TLP:CLEAR` < `TLP:GREEN` < `TLP:AMBER` < `TLP:AMBER+STRICT` <
  `TLP:RED`; an unknown marking is read as `TLP:RED`; input markings come from `--marking <token>:<id>=WORD` arguments or the overlay); any statement
  is `suggested` (model-drafted and not taken by a person in a new product); the product is not `approved-stated`. A superseded template version is
  a note, not a reason. State words: `draft`, `approved-stated`, `rejected-stated`, `superseded`.
- `publish render PRD-NNNN [--format markdown|text]` prints the product: marking first and last, facts and judgements visibly distinct, each
  judgement with its confidence, suggested text labelled, hostile text screened, a non-releasable product rendered only with a first line that says
  NOT RELEASABLE and why. Nothing is written or sent.
- Intake: `publish template KIND` prints a TOML form; `publish add FILE...` reads TOML or JSON as hostile input; `publish draft --template ID`
  prints an empty product form for that template. Only an unreadable file is turned away. References are checked against catalogue snapshots.
- Feedback flows back as files a person or the host places: `publish export --for asq|learn [--as-of D]` prints `publish-feedback-set/1`
  (for ASQ: per question whether a product answered it; for LEARN: what was missing, as improvement leads). Never written into another library.
- Shipped content is invented and generic: one template per product family plus longform templates for an incident report, a hunt report, an
  assessment report and a lessons write-up; four standards. No real names, organisations, incidents or indicators.
- The private overlay (the family's one private repository; only its `publish/` subfolder): audience lists, who holds a role, input markings,
  organisation templates (private, never superseding a public one): added caution only. Real products live in the owner's data folder.

## Ruling made while reviewing the design draft

- An input with no marking supplied makes the product not releasable until a person supplies it; it is never read as weak.

## Rulings of the reconciliation

Made 2026-12-08 when the library (stages A and B), the independent checker (`publishlib/lint.py`), the shipped examples and the
design were set side by side. The design is amended where these say so; `docs/notes.md` says who was wrong in each and
`docs/design.md` ("Reconciliation") folds the builder's points and the checker's into one table. Each has a test in
`tests/test_rulings.py` (`Reconciliation`, c1 to c16).

- C1. `created` (feedback) and `reference_checks` (every kind) are schema keys: in the field tables, defined, hashed. The hash is every defined key but `content_hash` (family ruling 1); the design's lists of "content fields" are gone. The checker and the design were wrong.
- C2. `reference_checks` is one row `{ref, checked, catalogue, item_sha256, reason}` for each reference a record holds (the family's shape, LOADOUT R2; the key is `ref`). A checked row holds the snapshot it was made against and the item's hash; an unchecked row holds neither and says why. The checker was wrong (it read `{ref, checked, item_sha256}`).
- C3. The gap notes and the defaults rows are the lists of design 2.5; a gap about one statement is said `statement <N>: <wording>`. The design was silent and the checker was wrong to note them.
- C4. A marking, a date or a reference the file did not state is stored as `null` with its gap note. The checker was wrong to call it a wrong type.
- C5. A basis entry is a `<token>:<id>` reference or 64 hexadecimal digits, `#` and a locator; anything else (a bare hash, a hash with `sha256:`, free text) is no basis: the fact has no basis (a reason), the entry is left out of the stored record with a gap note, and nothing honest is refused. The library was wrong to store such an entry and to accept `sha256:`; the checker was wrong to call it a hard problem at intake (it stays hard in a STORED record, which the library never writes).
- C6. Reasons come in one order, each said once (design 3.2); the three the table lacked have one wording each: `judgement in section '<name>' statement <N> rests on itself`, `... rests on statement <M>, which does not exist`, and `template '<id>@<version>' is not stored, so its required sections cannot be checked` (the library's and the checker's wordings were each half right). The library's order (marking first) and the checker's (inputs unsorted, or the template first) are replaced by the table's.
- C7. The marking line is line 1 and the last line, always; `NOT RELEASABLE: <reasons>` is the first line AFTER the marking. P44 and P45 say so. A missing or an unknown marking is printed as `TLP:RED`. The builder was wrong (NOT RELEASABLE before the marking; `[marking missing]`); decisions.md's "marking first and last" and "a first line that says NOT RELEASABLE" are both kept.
- C8. The confidence words are the labels of the highest stored version of `std.analytic-confidence`; where none is stored, `low`, `moderate`, `high`. The checker was wrong (it read `std.confidence`, which no example holds).
- C9. Statements are numbered across the whole product, from 1, in section order (both agreed).
- C10. A marking word is matched exactly (white space at the ends stripped); unknown is read as `TLP:RED`; an overlay marking and a `--marking` word for one input are joined by the stricter; a blank word is no marking supplied. The library was wrong to read a blank word as `TLP:RED`; the checker was wrong to fold case and spacing.
- C11. `publish draft` reads the data folder for the template it names and for nothing else. The design's P48 was wrong.
- C12. A decision's `target` is `<id>@<version>` of a template or a standard, or `PRD-NNNN`: a bare id names nothing stored. On the command line `approve tpl.x` means the highest live version, and the decision stored names that version. `replaces` is `<id>@<version>` (that version) or a bare id (every other stored version of it); a product names a PRD ID. The checker was wrong to read a bare id in a decision as the highest version.
- C13. Two sections of one template with one name, two levels with one label, a template standard or a feedback question that is not of the form, are notes. The checker was wrong to call them hard problems (nothing honest is refused).
- C14. A name a reason quotes that the danger screen withholds is shown as `[withheld: <class>]`, and the `check` and `render` answers say so in `notes`. The library did not say so in `check`; the checker compares a reason that holds the placeholder with the reason it derives, modulo that placeholder.
- C15. The printed form of a statement (design 4.2) is the library's: `N. **FACT** text` or `[N] FACT: text`, then on an indented line its marks, entries separated by `; `, `[basis: none]`, `[confidence: none]`, `[rests on: nothing]`; every statement is printed, one with no text too; a hash with a locator keeps its hash and has its locator screened. The checker was wrong to look for the marks on the text's own line and for one comma-separated form, and the library was wrong to withhold a whole hash with a locator as `obscured`.
- C16. The independent checker is wired in: every write is checked before it is kept (family ruling 9; `publishlib/checkhook.py`), and `publish lint [--data DIR] [--catalogue FILE]... [--as-of D] [--json]` runs it over a folder (exit 0 clean, 3 only notes, 1 a problem, 2 unreadable). `check` stays the product check. The checker reads the user and host names only to find them in an output; `tests/test_rulings.py` r13 does not hold that one read against `lint.py`.
- C17. A decision on a product also binds the template the product follows: `template_sha256` is the binding hash of the stored template it names (null where it is not stored, and null in a decision on a template or a standard). The key is optional in `publish-decision/1` (a reader that does not know it sees an unknown key), so the format keeps its version; but a decision on a product without the key is an older decision and counts for nothing (stale: a new decision is needed), as does one whose `template_sha256` is not the template's hash now. So editing a stored template makes the approvals of the products that follow it stale. A record longer than the read caps for the lists the check depends on (sections, statements, basis, rests_on) is refused at `add`, and a stored one is never judged: `check` says it cannot be judged.
