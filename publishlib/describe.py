"""What PUBLISH emits, as library-describe/1: its schemas, commands, tools and words. It reads no data folder, so it is public and
the same wherever it is asked.

Only the commands that are built are listed: the contract test runs every example. `tools` lists the seven tools of the read-only
MCP server: none of them writes, and none takes a person's name.
"""

from . import __version__, contract
from .answer import SECTIONS
from .model import (ANSWERED, CONTRACT, DECISION, DECISION_WORDS, FAMILIES, FEEDBACK_SET, FORMATS, FOR_WORDS, KEYS, KIND_WORDS,
                    LIBRARIES, LIST_CAP, MARKINGS, RECORD_KINDS, ROWS_CAP, SCHEMAS, STANDINGS, STATES, TEXT_CAP, TOKEN)

STATUS = (
    ("skeleton", "none", "a record with no title and no content of its own: nothing beyond what every record has"),
    ("drafted", "draft", "a person or a model wrote content; nobody else has confirmed it"),
    ("reviewed", "checked", "a person other than the author confirmed it, in an authenticated record from the host"),
    ("tested", "proven", "run against the real thing and recorded in an authenticated record from the host"),
)

SCHEMA_RULES = {
    contract.CATALOGUE: {"private": True, "hash": {"field": "content_sha256", "without": ["content_sha256", "taken"]}},
    contract.DESCRIBE: {"private": False, "hash": None},
    # "private" here is of the schema; each answer says its own
    contract.ANSWER: {"private": False, "hash": None, "maps": ["trust.status", "data.items[].status"]},
    **{schema: {"private": True, "form": "json", "hash": {"field": "content_hash", "without": ["content_hash"]}}
       for schema in SCHEMAS.values()},
    DECISION: {"private": True, "form": "json", "hash": None},
    FEEDBACK_SET: {"private": True, "form": "json", "hash": None},
}

EX = "publishlib/data/inbox"
COMMANDS = (
    {"name": "describe", "emits": contract.DESCRIBE, "arguments": [], "action_effect": "read-only",
     "example": ["describe", "--json"]},
    {"name": "catalogue", "emits": contract.CATALOGUE, "arguments": [], "action_effect": "read-only",
     "example": ["catalogue", "--json"]},
    {"name": "get", "emits": contract.ANSWER, "arguments": ["id", "section", "catalogue"], "action_effect": "read-only",
     "example": ["get", "PRD-0001", "--json"], "unknown": ["get", "PRD-9999", "--json"]},
    {"name": "list", "emits": contract.ANSWER, "arguments": ["kind", "state", "query", "limit", "catalogue"],
     "action_effect": "read-only", "example": ["list", "--kind", "product", "--json"]},
    {"name": "gaps", "emits": contract.ANSWER, "arguments": ["limit", "catalogue"], "action_effect": "read-only",
     "example": ["gaps", "--json"]},
    {"name": "template", "emits": contract.ANSWER, "arguments": ["kind"], "action_effect": "read-only",
     "example": ["template", "product", "--json"], "unknown": ["template", "no-such-kind", "--json"]},
    {"name": "draft", "emits": contract.ANSWER, "arguments": ["template"], "action_effect": "read-only",
     "example": ["draft", "--template", "tpl.status-update", "--json"],
     "unknown": ["draft", "--template", "tpl.no-such-template", "--json"]},
    {"name": "check", "emits": contract.ANSWER, "arguments": ["id", "marking", "catalogue"], "action_effect": "read-only",
     "example": ["check", "PRD-0001", "--marking", "hunt:HNT-0001=TLP:AMBER", "--marking", "clear:INC-0001=TLP:GREEN", "--json"],
     "unknown": ["check", "PRD-9999", "--json"]},
    {"name": "lint", "emits": contract.ANSWER, "arguments": ["catalogue", "as-of"], "action_effect": "read-only",
     "example": ["lint", "--catalogue", "publishlib/data/catalogues/hunt-example.json", "--as-of", "2026-12-01", "--json"]},
    {"name": "render", "emits": contract.ANSWER, "arguments": ["id", "format", "marking", "catalogue"],
     "action_effect": "read-only",
     "example": ["render", "PRD-0001", "--format", "text", "--marking", "hunt:HNT-0001=TLP:AMBER", "--marking",
                 "clear:INC-0001=TLP:GREEN", "--json"], "unknown": ["render", "PRD-9999", "--json"]},
    {"name": "export", "emits": contract.ANSWER, "arguments": ["for", "as-of", "catalogue"], "action_effect": "read-only",
     "example": ["export", "--for", "asq", "--as-of", "2026-12-01", "--json"]},
    {"name": "scenarios", "emits": contract.ANSWER, "arguments": [], "action_effect": "read-only",
     "example": ["scenarios", "--json"]},
    # without --data these write nothing: they say what they would do (the example reads the shipped examples)
    {"name": "add", "emits": contract.ANSWER, "arguments": ["files", "catalogue", "date"], "action_effect": "changes",
     "example": ["add", f"{EX}/product-weekly-status.toml", "--date", "2026-01-02", "--json"]},
    # a decision is a claim written in a file: `approved-stated` / `rejected-stated`; no MCP tool writes one
    {"name": "approve", "emits": contract.ANSWER, "arguments": ["id", "by", "date"], "action_effect": "changes",
     "example": ["approve", "PRD-0002", "--by", "B. Reviewer", "--date", "2026-03-12", "--json"]},
    {"name": "reject", "emits": contract.ANSWER, "arguments": ["id", "by", "date", "reason"], "action_effect": "changes",
     "example": ["reject", "PRD-0002", "--by", "B. Reviewer", "--date", "2026-03-12", "--reason",
                 "The basis is too thin.", "--json"]},
)

# the MCP server's tools, each with the command it answers as (a find is a list with a query)
TOOLS = (("describe", "describe"), ("find", "list"), ("gaps", "gaps"), ("get", "get"), ("list", "list"), ("check", "check"),
         ("render", "render"))


def build():
    return {
        "schema": contract.DESCRIBE, "contract": CONTRACT,
        "library": TOKEN, "version": __version__,
        "title": "Product templates, analytic standards, products, feedback and decisions: records, checks and prints; "
                 "nothing is sent or released",
        "schemas": {name: dict(rule) for name, rule in SCHEMA_RULES.items()},
        "commands": [dict(command) for command in COMMANDS],
        "tools": [{"name": f"{TOKEN}_{name}", "command": command} for name, command in TOOLS],
        "vocab": {
            "status": [{"word": word, "tier": tier, "means": means} for word, tier, means in STATUS],
            "status_scope": None,
            "states": list(STATES),
            "standings": list(STANDINGS),
            "decisions": list(DECISION_WORDS),
            "sections": {kind: list(names) for kind, names in SECTIONS.items()},
            "kinds": [*RECORD_KINDS, "decision"],
            "families": list(FAMILIES),
            "statement_kinds": list(KIND_WORDS),
            "markings": list(MARKINGS),
            "answered": list(ANSWERED),
            "formats": list(FORMATS),
            "export_for": list(FOR_WORDS),
            "releasable": ["yes", "no"],
            # `changes` writes a record under --data; nothing is sent and nothing changes a system
            "action_effect": ["read-only", "changes"],
            "libraries": list(LIBRARIES),
        },
        "common_arguments": ["json", "data", "context"],
        "private_inputs": ["--data", "--context", "FAMILY_PRIVATE_DIR"],
        # the private overlay: only its publish/ folder is read, only to add caution; an answer that read it is private
        "overlay": {"folder": "publish", "files": ["publish/catalogues/<token>.json", "publish/roles.toml",
                                                   "publish/markings.toml", "publish/templates/"],
                    "adds": "caution only: who holds a role, input markings (the stricter of the two is used), private templates "
                            "(always drafts), snapshots to compare with",
                    "private": True},
        "exit": {"0": "done", "1": "refused or a failed check", "2": "input it does not know or cannot read",
                 "3": "served, incomplete"},
        "limits": {"text": TEXT_CAP, "list": LIST_CAP, "rows": ROWS_CAP, "mcp_text": 60_000, "files_per_add": 100,
                   "gap_notes": 20, "sections": 50, "statements_per_section": 100, "basis_entries": 20, "levels": 50,
                   "standards": 20, "snapshot_items": 20_000, "record_bytes": 1 << 20},
    }
