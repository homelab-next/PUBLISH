# Using PUBLISH

The full reference, moved from the README. The commands are run from a checkout as `python3 -m publishlib ...`; in the prose `publish` stands for that.

## Status in full

**PUBLISH sends nothing and releases nothing.** It holds product formats and analytic standards, checks a product somebody filled in
against them, and prints it. It contacts no system and writes only its own records under `--data DIR`. `releasable: yes` is a
check of form and of a stated approval, not a check of truth; `approved-stated` is a claim written in a file, not an
authenticated record; the host (CASE, a person) keeps the release gate.

Status: Usable for exercises only: it has not been reviewed by a
person. PUBLISH sends nothing.

- **Built:** records `publish-template/1`, `publish-standard/1`, `publish-product/1`, `publish-feedback/1`, `publish-decision/1`;
  `template` and `draft` forms; `add` (TOML or JSON as hostile input); `approve` and `reject` (stated); THE CHECK (`check`, derived on
  every read and never stored); `render` (markdown or text); `feedback` records and `export --for asq|learn`; `get`, `list`, `gaps`,
  `catalogue`, `describe`; reference checks against `--catalogue` snapshots; the read-only MCP server; the private overlay; shipped
  invented examples made by running the library; scenarios with deliberate breaks; a seeded fuzz; the independent checker
  (`publishlib/lint.py`, another author's work), run before every write is kept and by `publish lint`.
- **Not built:** authenticated decisions, sending, distribution, audience management beyond a role name, a web
  interface, automatic staleness handling, `review-due` and `lapsed` flags.

Python 3.11 or later, standard library only. Licence: Apache-2.0. Design: `docs/design.md` (the decisions in `docs/decisions.md`
override it); what was settled while building: `docs/notes.md`.

## The check

`publish check PRD-NNNN` says `releasable: yes` or `no` and EVERY reason, in the design's words:

```sh
python3 -m publishlib check PRD-0001 --marking hunt:HNT-0001=TLP:AMBER --marking clear:INC-0001=TLP:GREEN
python3 -m publishlib check PRD-0001                       # no marking supplied for its inputs: not releasable until a person gives them
python3 -m publishlib check PRD-0002 --json
python3 -m publishlib check PRD-0004 --marking hunt:HNT-0001=TLP:AMBER --marking hunt:HNT-0002=TLP:GREEN
```

The reasons come in one order: the template that is not stored, the required sections, each statement in order, the marking, the
marking against the strictest input, the inputs with no marking (sorted), and last the approval. A reason is said once.

A product is not releasable when: a required section of its template is missing or empty; a fact has no basis; a judgement has no
confidence word of the standard, or rests on nothing, on itself or on a statement that does not exist; a statement has no `kind`
(read as a judgement with a gap); the marking is missing or weaker than the strictest input marking (`TLP:CLEAR` < `TLP:GREEN` <
`TLP:AMBER` < `TLP:AMBER+STRICT` < `TLP:RED`; a word that is not one of them is read as `TLP:RED`); an input has no marking
supplied; a statement is `suggested` (model-drafted, not taken by a person in a new product); or the product is not
`approved-stated`. Inputs are the `<token>:<id>` references in the basis of facts; their markings come from `--marking
<token>:<id>=WORD` and the private overlay (the stricter of the two).

## Commands

There is no installed script: every command is run from a checkout as `python3 -m publishlib ...`; in the prose `publish` stands for that.

```sh
python3 -m publishlib describe --json
python3 -m publishlib catalogue --json
python3 -m publishlib list --kind product
python3 -m publishlib list --state approved-stated
python3 -m publishlib get PRD-0001
python3 -m publishlib get PRD-0001 --section statements
python3 -m publishlib gaps
python3 -m publishlib template product
python3 -m publishlib draft --template tpl.status-update
python3 -m publishlib render PRD-0001 --format text --marking hunt:HNT-0001=TLP:AMBER --marking clear:INC-0001=TLP:GREEN
python3 -m publishlib render PRD-0002 --format markdown
python3 -m publishlib export --for asq --as-of 2026-12-01
python3 -m publishlib export --for learn
python3 -m publishlib add publishlib/data/inbox/product-weekly-status.toml --date 2026-01-02
python3 -m publishlib approve PRD-0002 --by "B. Reviewer" --date 2026-03-12
python3 -m publishlib reject PRD-0002 --by "B. Reviewer" --date 2026-03-12 --reason "The basis is too thin."
python3 -m publishlib scenarios
python3 -m publishlib lint                                 # exit 3: the independent checker over the folder; only notes (`check` is the product check)
python3 -m publishlib get PRD-9999                         # exit 2: unknown ID
```

Without `--data` the commands read the shipped invented examples, and `add`, `approve` and `reject` are a dry run: they say what
they would store and write nothing. With `--data DIR` (the folder must exist) they store records there, once and whole, never over
another. `--context DIR` (or the environment variable FAMILY_PRIVATE_DIR) names the private folder; only its `publish/` subfolder is
read, to add caution (see `docs/context.md`). Every command takes `--json` and then prints one `library-answer/1` (the shared
contract is `docs/contract.md`).

Exit codes: 0 done; 3 served with something left out, cut, stale or odd; 1 refused; 2 an argument or input it does not know or cannot
read. A gap alone is exit 0; `releasable: no` is an answer, so exit 0.

### Rendering

`publish render` prints the marking first and last, facts and judgements visibly distinct (a fact with its basis; a judgement with
its confidence and the statements it rests on), suggested text labelled `[SUGGESTED]`, and every text through the danger screen
(`[withheld: <class>]`). The marking is always the first and the last line (a missing or unknown marking is printed as `TLP:RED`). A
product that is not releasable is printed only with the first line after the marking saying `NOT RELEASABLE: <every reason>`.
Nothing is written or sent, and the same records give the same bytes.

### The independent checker

`publish lint [--data DIR] [--catalogue FILE]... [--as-of D] [--json]` runs `publishlib/lint.py`, written by another author from the
design alone, over the data folder: exit 0 clean, 3 only notes, 1 a problem, 2 the folder cannot be read. The word `check` is the
product check, so the folder check is `lint`. Every write (`add`, `approve`, `reject` with `--data`) is checked before it is kept: a
hard problem the write would ADD refuses it (exit 1, the checker's reasons shown, nothing written). The shipped examples lint
clean with their five catalogue snapshots (exit 3: four notes, the deliberate `rests on` gaps of PRD-0010 and the superseded
template PRD-0007 follows):
`publish lint --catalogue publishlib/data/catalogues/hunt-example.json` (and `clear`, `assess`, `learn`, `harden`).

### The MCP server

`python3 -m publishlib.mcp [--data DIR]` is a read-only stdio server with seven tools: `publish_describe`, `publish_get`,
`publish_list`, `publish_find`, `publish_gaps`, `publish_check` and `publish_render`. No tool records anything or takes a person's
name; the private folder comes from the server's environment.

### Records

A change to a record is a NEW record naming the old one in `replaces`. Templates and standards are written as
`<id>@<version>` (the highest live, earlier ones `superseded`); products are `PRD-NNNN`; feedback `FBK-NNNN`; decisions `DEC-NNNN`
bound to the hash of the record they decide. State (`draft`, `approved-stated`, `rejected-stated`, `superseded`), trust and the
check are derived on every read; no record stores them.

Shipped examples (`publishlib/data/examples`) are made by running the library (`python3 -m tests.make_examples`) and compared byte
for byte by a test; the hand-in files are in `publishlib/data/inbox`. Everything in them is invented.
