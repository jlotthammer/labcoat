from __future__ import annotations

import argparse
import json
from pathlib import Path

import uvicorn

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
