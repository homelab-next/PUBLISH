"""The publish command: describe the library, list what it holds, get one record or one part of it, list the gaps, write the
catalogue, print a template or an empty product form, CHECK a product, RENDER it, export the feedback, store records (add) and write
a person's stated decision on a record (approve, reject).

With --json a command prints one library-answer/1 (or the catalogue or describe document) and nothing else; a command line that
cannot be read is then answered with the error unknown-argument. Without --json it prints a text form. Only add, approve and
reject write, and only their own records under --data; nothing is sent, released, run or fetched. Without --data a writing command
is a dry run over the shipped invented examples.

Exit 0 done; 3 served with something left out or odd; 1 refused or a failed check; 2 input it does not know or cannot read.
"""

import argparse
import os
import sys
import traceback

from . import act, catalogue, checkcmd, context, contract, describe, intake, serve, snapshot, store, template
from .canon import dumps
from .model import FORMATS, FOR_WORDS, TOKEN

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "examples")
COMMANDS = ("describe", "catalogue", "get", "list", "gaps", "template", "draft", "check", "lint", "render", "export", "scenarios",
            "add", "approve", "reject")
WRITES = ("add", "approve", "reject")


class Unreadable(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def __init__(self, **kw):
        super().__init__(allow_abbrev=False, **kw)

    def error(self, message):
        raise Unreadable(message)


def parser():
    top = Parser(prog=TOKEN, description="Product templates, standards, products, feedback and decisions: records, checks and "
                                         "prints only; nothing here sends or releases anything.")
    common = Parser(add_help=False)
    common.add_argument("--json", action="store_true", help="print the library-answer/1 document")
    common.add_argument("--data", help="a data folder of stored records; without it the invented examples are read")
    common.add_argument("--context", help="the private folder; only its publish/ folder is read (else FAMILY_PRIVATE_DIR)")
    snaps = Parser(add_help=False)
    snaps.add_argument("--catalogue", action="append", default=[], metavar="FILE",
                       help="one library's catalogue --json output (library-catalogue/1); repeatable")
    marks = Parser(add_help=False)
    marks.add_argument("--marking", action="append", default=[], metavar="TOKEN:ID=WORD",
                       help="the marking of an input, for example hunt:HNT-0001=TLP:AMBER; repeatable")
    sub = top.add_subparsers(dest="command", parser_class=Parser, required=True)
    sub.add_parser("describe", parents=[common], help="what the library emits")
    sub.add_parser("catalogue", parents=[common], help="the records as a library-catalogue/1 document")
    one = sub.add_parser("get", parents=[common, snaps], help="one record, or one section of it")
    one.add_argument("id")
    one.add_argument("--section")
    many = sub.add_parser("list", parents=[common, snaps], help="records and decisions")
    many.add_argument("--kind")
    many.add_argument("--state", "--status", dest="state", help="a state (draft, approved-stated, ...) or a trust word")
    many.add_argument("--query")
    many.add_argument("--limit")
    gap = sub.add_parser("gaps", parents=[common, snaps], help="records with a gap")
    gap.add_argument("--limit")
    sub.add_parser("template", parents=[common], help="a TOML template for a kind of record").add_argument("kind")
    sub.add_parser("draft", parents=[common], help="an empty product form for a template").add_argument("--template", required=True)
    sub.add_parser("check", parents=[common, snaps, marks], help="whether a product is releasable, with every reason"
                   ).add_argument("id")
    lin = sub.add_parser("lint", parents=[common, snaps], help="the independent checker over the data folder (not the product "
                                                               "check, which is `check`)")
    lin.add_argument("--as-of", help="YYYY-MM-DD: a record dated after it is noted")
    ren = sub.add_parser("render", parents=[common, snaps, marks], help="print a product for a person to read")
    ren.add_argument("id")
    ren.add_argument("--format", default="markdown", help=" or ".join(FORMATS))
    exp = sub.add_parser("export", parents=[common, snaps], help="the feedback as publish-feedback-set/1")
    exp.add_argument("--for", dest="target", required=True, help=" or ".join(FOR_WORDS))
    exp.add_argument("--as-of", help="YYYY-MM-DD: feedback dated after it is left out")
    only = Parser(add_help=False)
    only.add_argument("--json", action="store_true", help="print the library-answer/1 document")
    sub.add_parser("scenarios", parents=[only], help="run the invented end-to-end scenarios")
    add = sub.add_parser("add", parents=[common, snaps], help="store TOML or JSON records from files (needs --data)")
    add.add_argument("files", nargs="*", metavar="FILE")
    add.add_argument("--date", required=True, help="YYYY-MM-DD: nothing here reads a clock")
    for word in ("approve", "reject"):
        dec = sub.add_parser(word, parents=[common], help=f"write a stated {word} decision on a record (needs --data)")
        dec.add_argument("id")
        dec.add_argument("--by", required=True, help="who decides: a typed name proves nothing, so it is only stated")
        dec.add_argument("--date", required=True, help="YYYY-MM-DD: nothing here reads a clock")
        dec.add_argument("--reason", required=word == "reject", help="why")
    return top


def _limit(value):
    if value is None:
        return None
    return int(value) if value.isascii() and value.isdigit() else value


def text_of(document):
    """An answer as the text form: the status line first, then the notes, then what it says."""
    data = document["data"]
    if document["command"] in ("check", "lint"):
        return "\n".join([data["text"]] + [f"note: {note}" for note in document["notes"]]) + "\n"
    head = document["trust"]["line"] if document.get("trust") else "status: none"
    out = [head] + [f"note: {note}" for note in document["notes"]]
    if "text" in data:
        out.append(data["text"])
    elif "items" in data and document["command"] == "gaps":
        out += [f"{row['id']}  {row['state']}  {row['title']}" for row in data["items"]]
        out += [f"  {g}" for row in data["items"] for g in row["gaps"]]
        out.append(f"total: {data['total']}" + (f", {data['more']} more not shown" if data["more"] else ""))
    elif "items" in data:
        out += [f"{row['id']}  {row['kind']}  {row['state'] or row.get('standing')}  {row['status']}  {row['title']}"
                for row in data["items"]]
        out.append(f"total: {data['total']}" + (f", {data['more']} more not shown" if data["more"] else ""))
    elif data.get("schema") == "publish-feedback-set/1":
        out += [f"{e.get('question_id', '')}  {e['product_id']}  {e.get('answered', '')}  {e['date']}" for e in data["entries"]]
        out.append(f"entries: {len(data['entries'])}")
    return "\n".join(out) + "\n"


def _emit(out):
    sys.stdout.flush()
    sys.stdout.buffer.write(out.encode("utf-8"))
    sys.stdout.buffer.flush()


def _fail(command, code, message, as_json, private=False, nearest=()):
    document = contract.failure(command, code, message, nearest=nearest, private=private)
    if as_json:
        _emit(dumps(document))
    else:
        print(f"{TOKEN}: {message}", file=sys.stderr)
    return contract.exit_of(document)


def _print(document, as_json):
    if as_json:
        _emit(dumps(document))
    elif document.get("ok") is False:
        for said in [document["error"]["message"], *document["error"].get("problems", [])]:
            print(f"{TOKEN}: {said}", file=sys.stderr)
    elif document.get("command") == "render":
        # the printed product is the output, marking first (or NOT RELEASABLE first); the notes go to standard error
        _emit(document["data"]["text"])
        for note in document["notes"]:
            print(f"{TOKEN}: note: {note}", file=sys.stderr)
    else:
        _emit(text_of(document))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    try:
        args = parser().parse_args(argv)
    except Unreadable:
        # the message repeats no value the caller typed
        made_out = next((word for word in argv if word in COMMANDS), "unknown")
        return _fail(made_out, "unknown-argument", f"the command line cannot be read: see {TOKEN} --help", as_json)
    except SystemExit as stop:      # --help
        return stop.code or 0
    command, as_json = args.command, args.json
    try:
        if command == "describe":
            _emit(dumps(describe.build()) if as_json else _describe_text(describe.build()))
            return 0
        if command == "template":
            body = template.build(args.kind)
            if body is None:
                return _fail(command, "unknown-id", f"unknown kind {serve.text.safe_id(args.kind)}; the kinds are: "
                             + ", ".join(template.KINDS), as_json, nearest=list(template.KINDS))
            if as_json:
                _emit(dumps(contract.answer("template", {"kind": args.kind, "text": body, "more": 0})))
            else:
                _emit(body)
            return 0
        if command == "scenarios":
            from . import scenarios
            document, code = scenarios.answer(scenarios.run_all())
            _print(document, as_json)
            return code
        if command == "lint":
            document, code = checkcmd.run(args.data if args.data is not None else DATA, list(args.catalogue), args.as_of,
                                          args.data is not None)
            _print(document, as_json)
            return code
        overlay = context.load(context.resolve(args.context, os.environ))
        private = args.data is not None or overlay.used
        try:
            library = serve.Library(args.data if args.data is not None else DATA, private, overlay)
        except store.DataFolderError as error:
            return _fail(command, "bad-input", str(error), as_json, private)
        extra = list(overlay.notes)
        if command == "catalogue":
            document, incomplete = catalogue.build(library)
            _emit(dumps(document) if as_json else "".join(f"{row['id']}  {row['kind']}  {row['status']}  {row['title']}\n"
                                                          for row in document["items"]))
            for note in library.folder_notes() + extra:
                print(f"{TOKEN}: note: {note}", file=sys.stderr)
            return 3 if incomplete or overlay.problem else 0
        if command == "draft":
            return _draft(library, args.template, as_json, extra, overlay)
        snaps = snapshot.load(getattr(args, "catalogue", []) or [])
        overlay.add_snapshots(snaps)
        if command in WRITES:
            if command == "add":
                document, code = intake.run_add(library, args.data, args.files, args.date, snaps)
            else:
                document, code = act.run_decide(library, args.data, command, args.id, args.by, args.date,
                                                getattr(args, "reason", None))
            if document["ok"]:
                contract.add_notes(document, extra)
                code = 3 if code == 0 and overlay.problem else code
            _print(document, as_json)
            return code
        arguments = {"id": getattr(args, "id", None), "section": getattr(args, "section", None),
                     "kind": getattr(args, "kind", None), "state": getattr(args, "state", None),
                     "query": getattr(args, "query", None), "limit": _limit(getattr(args, "limit", None)),
                     "markings": getattr(args, "marking", None), "format": getattr(args, "format", None),
                     "target": getattr(args, "target", None), "as_of": getattr(args, "as_of", None)}
        document, code = serve.run(library, command, snaps=snaps, **arguments)
        if document.get("ok", True) and document.get("schema") == contract.ANSWER:
            contract.add_notes(document, extra)
            code = 3 if code == 0 and overlay.problem else code
        _print(document, as_json)
        return code
    except BrokenPipeError:
        return 0
    except Exception:
        # whatever it is, no traceback reaches standard output: the detail is on standard error only
        traceback.print_exc(file=sys.stderr)
        return _fail(command, "internal", "an internal fault; the detail is on standard error", as_json)


def _draft(library, ident, as_json, extra, overlay):
    """`draft --template ID`: an empty product form for a stored template (the highest version of an ID, or `<id>@<version>`)."""
    try:
        found = serve.find(library, ident)
        if not hasattr(found, "kind") or found.kind != "template":
            raise serve.Refusal("unknown-id", f"{serve.text.safe_id(ident)} is not a template (tpl.<slug>)",
                                library.nearest(ident))
    except serve.Refusal as refusal:
        return _fail("draft", refusal.code, str(refusal), as_json, library.private, refusal.nearest)
    body = template.draft(found)
    notes = list(dict.fromkeys(library.folder_notes() + extra))
    if library.derived.superseded(found.rid):
        notes.append(f"{found.rid} is superseded by {', '.join(library.derived.replaced_by[found.rid])}: a newer version may suit")
    if as_json:
        _emit(dumps(contract.answer("draft", {"template": found.rid, "text": body, "more": 0}, notes=notes,
                                    private=library.private)))
    else:
        _emit(body)
    return 3 if library.incomplete() or overlay.problem else 0


def _describe_text(found):
    lines = [f"{found['library']} {found['version']}: {found['title']}", "commands:"]
    lines += [f"  {' '.join(command['example'])}" for command in found["commands"]]
    return "\n".join(lines) + "\n"
