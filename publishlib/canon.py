"""The canonical JSON and the hash of a value (contract part 9). A pure part: no clock, no environment, no file."""

import hashlib
import json


def _no_float(value):
    if isinstance(value, float):
        raise ValueError("a floating-point number cannot be hashed")
    if isinstance(value, dict):
        for inner in value.values():
            _no_float(inner)
    elif isinstance(value, (list, tuple)):
        for inner in value:
            _no_float(inner)


def canonical(value):
    """The bytes a hash is of: keys sorted, separators `,` and `:`, UTF-8, no floating-point number (ValueError)."""
    _no_float(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def dumps(value):
    """A document or an answer as it is printed: ASCII only, so that no locale changes the bytes."""
    return json.dumps(value, sort_keys=True, indent=1, ensure_ascii=True, allow_nan=False) + "\n"
