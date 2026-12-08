"""PUBLISH's records as a library-catalogue/1 snapshot, for another library to match against: one item per stored record (its ID is
`<id>@<version>` for a template or a standard, `PRD-NNNN` or `FBK-NNNN`) and per decision, with its title, its sections, its trust
word and a hash of the record. It holds the same lines `get` shows, so it is private as the data folder is. Nothing in it comes
from the clock or the machine: the same data folder gives the same bytes.
"""

from . import __version__, contract
from .canon import sha256
from .model import TOKEN


def build(library):
    """(the snapshot, whether the folder held anything odd)."""
    items = []
    for record in [*library.records(), *(library.store.decisions[d] for d in sorted(library.store.decisions))]:
        item = library.item(record)
        names = [s["name"] for s in item.fields["sections"]] if item.kind in ("template", "product") else []
        items.append({"id": item.id, "kind": item.kind, "title": item.title, "sections": names,
                      "status": item.status, "state": item.state, "sha256": item.sha256})
    found = {"schema": contract.CATALOGUE, "library": TOKEN, "version": __version__, "items": items, "vocab": {}}
    found["content_sha256"] = sha256(found)
    return found, library.incomplete()
