from __future__ import annotations

import argparse
import json
from pathlib import Path

import uvicorn

from . import annotations as annotations_module
from .app import create_app
from .store import LabcoatStore, LabcoatValidationError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="labcoat")
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="Validate Labcoat notes and lineage")
    validate.add_argument("repository", nargs="?", default=".")

    export = sub.add_parser("export", help="Export normalized Labcoat JSON")
    export.add_argument("repository", nargs="?", default=".")
    export.add_argument("-o", "--output", default="labcoat.json")

    notes = sub.add_parser(
        "annotations",
        help="Report human annotations on experiments (does not parse notes)",
    )
    notes.add_argument("repository", nargs="?", default=".")
    notes.add_argument("--experiment", help="Limit to one experiment id")
    notes.add_argument(
        "--open",
        action="store_true",
        help="Exit 1 when unanswered or unreadable annotations exist",
    )
    notes.add_argument("--format", choices=("text", "json"), default="text")

    serve = sub.add_parser("serve", help="Run the local Labcoat web interface")
    serve.add_argument("repository", nargs="?", default=".")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--poll-interval", type=float, default=0.35, help="Seconds between note-tree checks")
    serve.add_argument("--reload-debounce", type=float, default=0.12, help="Seconds to wait for atomic/editor saves to settle")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "validate":
            store = LabcoatStore.load(args.repository)
            print(f"Validated {len(store.experiments)} experiments")
            if store.warnings:
                for warning in store.warnings:
                    print(f"warning: {warning}")
            return 0

        if args.command == "export":
            store = LabcoatStore.load(args.repository)
            output = Path(args.output)
            output.write_text(
                json.dumps(store.export().model_dump(mode="json", by_alias=True), indent=2)
                + "\n"
            )
            print(output)
            return 0

        if args.command == "annotations":
            # Reads one directory only. Never loads the note store: this runs on
            # every agent turn through a hook, and parsing every note in the
            # repository to look at annotations would put that on the hot path.
            if args.experiment:
                entries = (
                    annotations_module.read_experiment(args.repository, args.experiment),
                )
            else:
                entries = annotations_module.read_all(args.repository)
            blocking = tuple(e for e in entries if e.blocks_completion)
            if args.format == "json":
                print(
                    json.dumps(
                        {
                            "blocking": bool(blocking),
                            "experiments": [e.as_payload() for e in entries],
                        },
                        indent=2,
                    )
                )
            else:
                rendered = annotations_module.render_text(entries)
                if rendered:
                    print(rendered)
            return 1 if (args.open and blocking) else 0

        if args.command == "serve":
            uvicorn.run(
                create_app(
                    args.repository,
                    poll_interval=args.poll_interval,
                    reload_debounce=args.reload_debounce,
                ),
                host=args.host,
                port=args.port,
            )
            return 0
    except LabcoatValidationError as exc:
        print(f"error: {exc}")
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
