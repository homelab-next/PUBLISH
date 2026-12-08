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
