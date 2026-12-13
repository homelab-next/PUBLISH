# PUBLISH

PUBLISH (Products, Updates, Briefs, Longforms, Insights, Stories, Highlights) holds product formats and analytic standards,
checks a product somebody filled in against them, and prints it.

Apache-2.0. Python 3.11 or later, standard library only. Package `publishlib`.

**PUBLISH sends nothing and releases nothing.** It contacts no system and writes only its own records under `--data DIR`.
`releasable: yes` is a check of form and of a stated approval, not a check of truth. `approved-stated` is a claim written in a
file, not an authenticated record; the host (CASE, a person) keeps the release gate.

## Status

Status: Usable for exercises only: it has not been reviewed by a person.

- **Built:** the five records (templates, standards, products, feedback, decisions); `draft`, `add`, stated `approve` and `reject`;
  THE CHECK (`check`), `render`, `export --for asq|learn`; reference checks against catalogue snapshots; the private overlay;
  the read-only MCP server; an independent checker (`lint`) that runs before every write is kept; invented examples,
  scenarios and a seeded fuzz.
- **Not built:** authenticated decisions, sending, distribution, audience management beyond a role name, a web interface,
  automatic staleness handling, `review-due` and `lapsed` flags.

## Try it

There is no installed script: run each command from a checkout as `python3 -m publishlib ...`. Without `--data`, the invented
examples are read, and `add`, `approve` and `reject` are a dry run.

```sh
python3 -m publishlib describe --json
python3 -m publishlib list --kind product
python3 -m publishlib check PRD-0001   # releasable: no, and every reason (no marking supplied for its inputs)
python3 -m publishlib check PRD-0001 --marking hunt:HNT-0001=TLP:AMBER --marking clear:INC-0001=TLP:GREEN   # releasable: yes
python3 -m publishlib render PRD-0002 --format markdown   # NOT RELEASABLE, with every reason, above the text
python3 -m publishlib lint   # exit 3: only notes
python3 -m publishlib get PRD-9999   # exit 2: unknown ID
```

Exit codes: 0 done; 3 served with something left out, cut, stale or odd; 1 refused; 2 an argument or input it does not know or
cannot read. A gap alone is exit 0; `releasable: no` is an answer, so exit 0.

## Commands

| Command | What it does |
|---|---|
| `describe`, `catalogue` | the library's commands; what it holds, for other libraries |
| `get`, `list`, `gaps` | read one record, search records, list what is missing |
| `template`, `draft` | a TOML template for a record kind; a product form from a template |
| `check` | says `releasable: yes` or `no` and every reason |
| `render` | print a product, with its marking first and last, as markdown or text |
| `export` | feedback records, for ASQ or LEARN |
| `lint` | the independent checker over the data folder (`check` is the product check, so the folder check is `lint`) |
| `scenarios` | the invented end-to-end runs |
| `add` | read TOML or JSON hand-ins into records |
| `approve`, `reject` | record a person's stated decision |

Every command above `add` only reads. A write goes only into `--data DIR`, and the checker runs over the folder first.

## What it does not do

No network contact, no credentials, no sending and no change to any system. It prints a product and a person or the host
releases it.

## Where it sits

PUBLISH is the products library of the family. See
[the family page](https://github.com/homelab-next/HUB/blob/main/docs/family.md).

## Read more

- `docs/usage.md`: the check and its reasons, every command with its options, rendering, the independent checker, the MCP server and the records
- `docs/design.md`, `docs/decisions.md` (overrides the design), `docs/outline.md`, `docs/notes.md`: the design, its rulings, the first outline and the settled points
- `docs/context.md`: the private overlay
- `docs/contract.md`: the family's shared library contract
- `docs/testing.md`: the tests

Tests: `python3 -m unittest discover -t . -s tests`

Before a push: `tools/check` (the privacy scan, the copies, the suite).
Pre-push hook: `tools/install-prepush-hook.sh`.
