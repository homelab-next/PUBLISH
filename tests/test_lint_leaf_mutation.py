"""Every leaf of every record of the clean folder, changed, mistyped and deleted one at a time, must be refused or noted by
the checker, or change a derived result (a state, or the derived check of a product), or sit on the short allow-list below
with its reason."""
import copy
import json
import os
import unittest

from publishlib import lint
from . import lintdata as L


def leaves(value, path=()):
    """Every path to a leaf: a scalar, an empty container, or any entry (a key or a list item) that can be deleted."""
    if isinstance(value, dict) and value:
        for k in sorted(value):
            yield from leaves(value[k], path + (k,))
    elif isinstance(value, list) and value:
        for i in range(len(value)):
            yield from leaves(value[i], path + (i,))
    else:
        yield path


def get(rec, path):
    for p in path:
        rec = rec[p]
    return rec


def new_value(old):
    if isinstance(old, bool):
        return not old
    if isinstance(old, int):
        return old + 1
    if isinstance(old, str):
        return old + "~"
    if old is None:
        return "x"
    return ["x"] if isinstance(old, dict) else {"x": 1}


def wrong_type(old):
    if isinstance(old, str):
        return 7
    if isinstance(old, bool):
        return "true"
    if isinstance(old, int):
        return "1"
    if old is None:
        return 5
    return "x"


def apply(rec, path, how):
    parent = get(rec, path[:-1])
    last = path[-1]
    if how == "delete":
        del parent[last]
        return
    old = parent[last]
    parent[last] = new_value(old) if how == "change" else wrong_type(old)


def allowed(sub, path, how, rec):
    """The allow-list: a decision's `by` and `reason` are a person's own words, no other record says what they were."""
    pat = ".".join("*" if isinstance(p, int) else p for p in path)
    if sub == "decisions" and pat in ("by", "reason") and how == "change":
        return "a person's name or free reason: no other record says what it was"
    return None


def derived(path, markings):
    fold = lint._Folder(path)
    out = {"states": lint.derive_states(path)}
    for pid in fold.keys("product"):
        out[pid] = lint.derive_check(path, pid, markings)
    return out


class LeafMutation(unittest.TestCase):
    def test_every_leaf_is_covered_or_allow_listed(self):
        work = L.tmp(self)
        folder = os.path.join(work, "f")
        recs = L.clean(folder)
        snap = os.path.join(work, "s.json")
        L.write_snapshot(snap)
        self.assertEqual(lint.check_folder(folder, [snap]), ([], []))
        base = derived(folder, L.MARKINGS)
        missed, tried, used, by_derived = [], 0, {}, 0
        for sub, items in recs.items():
            for key, rec in items.items():
                target = os.path.join(folder, sub, key + ".json")
                for path in leaves(rec):
                    for how in ("change", "type", "delete"):
                        mutant = copy.deepcopy(rec)
                        try:
                            apply(mutant, path, how)
                        except (KeyError, IndexError):
                            continue
                        with open(target, "w", encoding="utf-8") as fh:
                            json.dump(mutant, fh, sort_keys=True)
                        tried += 1
                        if lint.check_folder(folder, [snap]) != ([], []):
                            continue
                        if derived(folder, L.MARKINGS) != base:
                            by_derived += 1
                            continue
                        why = allowed(sub, path, how, rec)
                        if why:
                            used[why] = used.get(why, 0) + 1
                        else:
                            missed.append((sub, key, ".".join(map(str, path)), how))
                with open(target, "w", encoding="utf-8") as fh:
                    json.dump(rec, fh, sort_keys=True)
        self.assertGreater(tried, 1000)
        self.assertEqual(missed, [])
        self.assertLessEqual(len(used), 3, "the allow-list is short")
        self.assertEqual(by_derived, 0, "every mutation of a stored leaf is refused or noted outright")

    def test_the_allow_listed_leaves_really_are_undetectable(self):
        # a listed leaf the checker in fact catches would hide a gap in the list's reasons: pin them
        work = L.tmp(self)
        folder = os.path.join(work, "f")
        recs = L.clean(folder)
        rec = recs["decisions"]["DEC-0004"]
        for field in ("by", "reason"):
            with open(os.path.join(folder, "decisions", "DEC-0004.json"), "w", encoding="utf-8") as fh:
                json.dump(dict(rec, **{field: rec[field] + "~"}), fh)
            self.assertEqual(lint.check_folder(folder), ([], []), field)


if __name__ == "__main__":
    unittest.main()
