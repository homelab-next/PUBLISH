# PUBLISH: notes from the build

## Design points settled while building

Where the design is silent, contradicts itself or cannot be built as written, the cautious reading was built, and each such point is
listed here. The family rulings at the end of `docs/design.md` and the rulings R1 to R19 of the sibling LOADOUT were applied wherever
the same question arises (one hash rule, one-line text, the placeholder rule, a reference to a record that is not stored is a gap,
unknown words kept with a note, gap notes, defaults and `reference_checks` rows stored on the record, computed keys never stored,
nothing reads a clock, a dry run without `--data`, every write passes the checker hook, exit codes of a read, "stated", examples made
by running the library, documentation ranges only).

1. **The hash rule** is family ruling 1, not design 1.1.1 (which names a list of "content fields"): `content_hash` is over every key
   the schema defines except `content_hash`; a decision and a feedback record bind to the hash with `content_hash` included
   (`product_sha256` is that hash of the product). A key the schema does not define changes neither hash and is a note.
2. **Keys the design's tables do not list but its rulings and tests need:** `gap_notes`, `defaults` and `reference_checks` on every
   record kind (ruling 6, LOADOUT R2: one row `{ref, checked, catalogue, item_sha256, reason}` per reference); `created` on a feedback
   record. They are schema keys: defined, hashed.
3. **`add` takes `--date`** (ruling 7: a writing command takes the date; nothing reads a clock) and no KIND word (the task's
   `add FILE...`; design 2.2 says `add KIND FILE`): the kind of a file is its `schema`, else the prefix of its `id`, else what its
   keys say (`template_id` a product, `product_id` feedback, `levels` a standard, `family` a template, `sections` a product).
   A file none of that names is left out with a reason (exit 3, a fourth case beside design 2.4's three: it cannot be stored).
4. **Numbers are the library's.** A product or a feedback record gets the next `PRD-NNNN` or `FBK-NNNN` in the order of the sorted
   file names; an `id` written in the file is ignored (design 1.8). A template or a standard keeps its `tpl.<slug>` or `std.<slug>`
   ID; one that is not of the form is made from its title (`id not stated, made from the title: ...`) or from a hash of the file.
   `version` absent or not a whole number from 1 to 999999 is 1 (defaults row `version: 1 (default)`).
5. **`draft --template ID` reads the data folder** (the template named, and nothing else): design P48 says it reads none, but an
   empty form "with every section named" cannot be made without the template. Without `--data` it reads the shipped examples.
   `template KIND` reads no folder; its kinds are `template`, `standard`, `product`, `feedback` and `decision`.
6. **Rendering order.** Design 4.2 (marking line first, then NOT RELEASABLE) and 4.3 and P45 (the output BEGINS with NOT RELEASABLE)
   disagree. Built: a product that is not releasable begins with `NOT RELEASABLE: <every reason joined by "; ">`, then its marking
   line; a releasable one begins with its marking; both end with the marking line. A missing marking prints `[marking missing]`; an
   unknown one prints as the `TLP:RED` it is read as. `render` takes `--marking` and `--catalogue` (releasability depends on them).
7. **Reasons the design's table lacks.** A judgement resting on a statement number that does not exist, or on itself, has its own
   wording (`judgement in section '<name>' statement <N> rests on statement <M>, which does not exist`; `... rests on itself`).
   A template that is not stored gives `the template is not stored, so its required sections cannot be checked` (a gap too).
   A confidence word that is not a word of the standard is read as no confidence word (same reason). Every reason is said once.
   The order: marking missing, inputs with no marking, marking against the strictest input marking, required sections, each
   statement in order (kind, then basis or confidence, then rests on, then suggested), and last the approval.
8. **Which standard gives the confidence words:** the highest live stored version of `std.analytic-confidence`; where the folder
   holds none, the shipped words `low`, `moderate`, `high`. The design says "the confidence standard" and a template's standards
   are `<token>:<id>` references that no snapshot need resolve. Words are compared in one case and spacing.
9. **A basis entry** is `<token>:<id>` (token: lower-case letters and digits, 2 to 16, then the ID's characters) or a hash with a
   locator: 64 hex digits (optionally after `sha256:`), `#`, and a locator. A bare hash and free text are NOT a basis (the fact has
   none); the bare hash is noted. Only `<token>:<id>` entries are inputs. A basis written on a judgement is kept and its references
   are inputs too (design 3.3: "every `<token>:<id>` in a basis list").
10. **Markings** are compared exactly (no case or spacing is guessed): anything else is read as `TLP:RED`, stored as `TLP:RED` with
    the note `marking not in the known list, read as TLP:RED`. Two `--marking` words for one input, or one from the command line and
    one from the overlay, are joined by the STRICTER (so an overlay can only raise the floor). A marking given for something that is
    no input is a note. A marking argument that is not `<token>:<id>=WORD` is exit 2.
11. **Defaults for odd input:** `required` absent or not a boolean is `true` (defaults row per section); `by_model` absent is false
    (row), a string `yes/true/1` or any other non-false value is read as TRUE (cautious) with a gap note; a `kind` that is not
    `fact`/`judgement` is kept as written, read as a judgement, with the same reason as a missing one. A section with no name, a
    statement with no text, a level with no label get a gap note. A product's `template_version` absent is 1 (row).
12. **Decisions:** `target` is `<id>@<version>` for a template or a standard and `PRD-NNNN` for a product; a feedback record cannot
    be decided (exit 2); a superseded record cannot be decided (exit 1); a private template cannot be decided. Approving what is
    already the winning decision is not written again (design Q5). A decision file given to `add` is stored only on LOADOUT R11's
    rule (a stored record, its exact hash, a word, who, a date, a reason for a reject).
13. **States.** Superseded: a higher version of a template or a standard, or a record named in another's `replaces` (LOADOUT R4:
    `<id>@<version>` or every stored version of `<id>` but itself and later ones; a product names a PRD ID). A cycle is refused at
    `add`. A `replaces` that names a record that is not stored is a gap (ruling 4), said by `gaps`, not a note that makes a read exit 3.
    A feedback record has no state (`null`). The winning decision is the later date, then the higher DEC number (design 3.4 says
    "some approve" and "every reject", which cannot both hold; ruling 11 decides it).
14. **`review-due` and `lapsed`** (design "Computed lifecycle state") name fields PUBLISH's records do not have (`review_date`,
    `valid_until`); they are not built. `--as-of` is taken by `export` only: feedback dated after it is left out and counted (exit 3);
    without it nothing is judged against a date and the answer says so.
15. **Export.** For ASQ every feedback record (all words of `answered`); for LEARN those that did not answer fully
    (`answered` is not `yes`), `missing` being the notes. A feedback record whose `product_sha256` is not the product's hash now is
    stale (note, exit 3). `product_sha256` left out of a feedback file is the product's hash when that product is stored when the
    file is read (defaults row), so the product comes first in an `add` call or an earlier one. Export prints only.
16. **`gaps`** lists the gap notes stored on a record, what a record names that is not stored (a template, a standard of the
    library, a replaced product, a feedback record's product) and a stale reference; a list of gaps is exit 0, a stale one 3.
17. **Reference checks** are made for the `<token>:<id>` entries of facts' bases, a template's standards and a feedback record's
    question (`asq:ASQ-NNNN`). A template section's `inputs` are `<token>:<kind>` words, not item IDs: they are not checked.
18. **Duplicate IDs.** Two files holding one record ID (or one `<id>@<version>`) are both left out and named; every write exits 1
    until a person removes one; a read of that ID is `rejected` (exit 1).
19. **The catalogue's `sha256`** of an item is the record's binding hash; of a decision, the hash of its fields and standing.
20. **Overlay (`--context`).** `publish/roles.toml` (`[roles]`, shown beside a product whose audience matches), `publish/markings.toml`
    (`[markings]` `"<token>:<id>" = "WORD"`), `publish/templates/` (private templates: drafts, never used in place of a stored
    template of the same ID, never superseding, no decisions) and `publish/catalogues/`. A link is not followed. Any answer that used
    an overlay is `private: true`; the overlay never makes a product releasable.
21. **The checker.** `publishlib/lint.py` is another author's work and is not here; `publishlib/checkhook.py` returns `[]`, is called
    once per real write with the folder as it would be and would refuse (exit 1) on a non-empty answer. The scenarios therefore do not
    call a checker and carry no deliberate breaks; the fuzz's oracle (`tests/oracle.py`) restates the check from the raw files.
22. **`check` and `render` of a product that is not releasable are exit 0** (an answer, not a failure); exit 3 when a snapshot
    shows a basis stale, a snapshot could not be read or the folder is damaged.
23. **`list` takes `--state`** (the design) and `--status` as an alias; MCP `publish_list` takes `state`. `list` shows the trust
    word under `status` and the state under `state`.
24. **MCP `publish_check` and `publish_render`** take an optional `markings` list (`<token>:<id>=WORD`, at most 200): a marking is
    not a person's name. Without it, only the overlay's markings are known to the server.
25. **Statement numbers** are those of the stored product, after the caps (50 sections, 100 statements each); a cut is counted in
    the answer of `add` and a gap note names the statement a gap belongs to (`statement 3: fact has no basis`).
26. **Section names** of a product and its template are matched in one case and spacing (the one-line reading, then lower case).
27. **The danger screen's pinned vocabulary** (never withheld) is the library's own words: the family tokens, the markings, the
    states and kinds, the schema names and its fixed wordings; anything from a record is screened.
