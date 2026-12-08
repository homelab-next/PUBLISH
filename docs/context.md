# The private overlay (context)

`--context DIR`, or the folder the environment variable FAMILY_PRIVATE_DIR names, is the family's one private folder. PUBLISH reads
only its `publish/` subfolder, as hostile data, and only to ADD caution. An answer that used it is `private: true`. Nothing in it is
ever written to by PUBLISH, and none of it belongs in a public repository.

| File | What it holds | What it can do |
|---|---|---|
| `publish/roles.toml` | `[roles]`, then `"<role>" = ["Name", ...]`: who holds a role | shown beside a product whose audience is that role; nothing else |
| `publish/markings.toml` | `[markings]`, then `"<token>:<id>" = "TLP:AMBER"`: the marking of an input | supplies an input's marking; joined with a `--marking` word by the STRICTER of the two, so it can only make the required marking of a product stricter. A word that is not a marking is read as `TLP:RED` |
| `publish/templates/` | private templates (the same JSON files as the data folder's `templates/`) | usable by a product; always a draft; never used in place of a stored template of the same ID; never supersedes anything (its `replaces` is ignored); cannot be decided |
| `publish/catalogues/<token>.json` | one library's `catalogue --json` snapshot | used for the reference check and for staleness when the command line names none for that library |

Not in it, and never read: anything outside `publish/`; a link (not followed); a file larger than its limit; a name that is not usable
(each is a note naming the file inside `publish/`, never a path of the machine). A private folder that cannot be read is a note and the
answer exits 3. The overlay never lowers a marking, removes a requirement, sets a state, a trust word or a decision, or makes a
product releasable: only the stored records, the hashes, the markings and a person's stated decision do.

Real products, audience lists and input markings belong in the owner's data folder and private folder, never in the repository. A
test that needs a private-looking value builds it from parts.
