# Testing PUBLISH

Run everything: `python3 -m unittest discover -t . -s tests` (about 40 seconds; Python 3.11 or later, standard library only).
Set `PYTHONDONTWRITEBYTECODE=1` to keep the working copy clean.

| File | What it holds |
|---|---|
| `tests/test_markings.py`, `tests/test_check.py` | the marking order and the reason table of design 3.2, over fields held in memory (written before the code) |
| `tests/test_intake.py`, `tests/test_decisions.py` | `add`: ids, hashes, the stated defaults and gap notes of 2.5, the unreadable cases, caps, references; decisions and derived states |
| `tests/test_render.py`, `tests/test_cli_read.py` | `check` and `render` over stored records; `get`, `list`, `gaps`, `catalogue`, `export`, the forms, the arguments |
| `tests/test_context.py`, `tests/test_mcp.py` | the private overlay (caution only, `private: true`); the read-only server |
| `tests/test_examples.py`, `tests/test_scenarios.py` | the shipped examples made by running the library and compared byte for byte; eleven end-to-end scenarios |
| `tests/test_fuzz.py` | the seeded fuzz; the independent checker is its oracle |
| `tests/test_lint*.py`, `tests/lintdata.py` | the checker over a folder written by hand from the design alone: every invariant fires on its wrong folder, every leaf of a record is mutated, an answer, a render and a feedback set are judged |
| `tests/test_checker_breaks.py` | the deliberate breaks of `publishlib/breaks.py` (stored folder, `check` answer, render), each refused by the checker, per scenario; the shipped examples lint clean |
| `tests/test_rulings.py` | the family rulings and the rulings of the reconciliation (C1 to C16), one test each |
| `tests/test_bounds.py` | the caps, in size and in time |
| `tests/test_contract.py`, `tests/contract_shapes.json` | the family's contract test, copied; the shapes only grow |
| `tests/test_docs.py` | every README command runs; the first screen says what it must |
| `tests/test_privacy.py`, `tests/test_tmp_hygiene.py` | no private data anywhere, no trailer in the history; ONE guard that reads the code: only `tests/support.py` makes or removes a temporary folder |

## The fuzz

`PUBLISH_FUZZ=N` is how many seeds (default 60, about 15 seconds) and `PUBLISH_FUZZ_START=K` the first. For every seed, in temporary
folders, hostile templates, standards, products (wrong types, hostile strings, odd markings, replaces cycles, files that are not
JSON), `add`, `approve`, then `check` and `render` with random and odd `--marking` arguments, and the reads. It asserts: no traceback,
no internal fault, never exit 1 for honest or odd input, the envelope of the contract on every answer, the same seed the same bytes
in another folder, every answer goes through the independent checker (`tests/support.py` `checked`, `publishlib/verify.py`),
**every `check` answer equals `lint.derive_check`** (releasable and the full list of reasons: the checker is the oracle, `tests/oracle.py`
is gone), every render passes `lint.check_render`, every feedback set `lint.check_feedback_set`, a render never prints a text the
danger screen withholds, a product that is not releasable has NOT RELEASABLE as the first line after the marking, and an odd marking
argument is exit 2 or read as the strictest marking. Run a
large count in chunks:

    for k in 0 200 400 600 800 1000 1200 1400; do PUBLISH_FUZZ=200 PUBLISH_FUZZ_START=$k python3 -m unittest tests.test_fuzz; done

Each run prints the share of exit codes and of checks (`yes`/`no`/withheld texts) it drove.

A recorded run, seeds 0 to 1599 in eight chunks of 200, no failure: of 40,920 commands exit 0 was 80.8 percent, exit 2 15.6 percent
(the four deliberately odd `--marking` arguments of each seed, which are a person's bad argument), exit 3 3.6 percent (a hand-in file
left out or a cut), exit 1 none; of 3,880 checks 3,185 said `no` and 695 said `yes` (each `yes` agreed with the oracle), and 9,032
withheld texts were all kept out of the renders.

## Temporary folders

Every test makes its folders through `tests/support.tmp` (the one helper of the suite; `tests/lintdata.py` calls it too; a folder is made by
`mkdtemp`, in `TMPDIR` else `/dev/shm`) and removes exactly those paths when the test ends; `tests/test_tmp_hygiene.py` reads the code for any other way and runs
a slice of the suite with `TMPDIR` set to an empty folder, expecting it empty after. `tests/test_contract.py` is the family's file
and removes what it makes itself.

## The shipped examples

`python3 -m tests.make_examples --ship` rebuilds `publishlib/data/examples` by running the library over the hand-in files in
`publishlib/data/inbox` and the snapshots in `publishlib/data/catalogues`. A test builds it again and compares every byte.
