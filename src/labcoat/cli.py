from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import uvicorn

from . import annotations as annotations_module
from .app import create_app
from .models import EXIT_INVALID, EXIT_OK, EXIT_UNAVAILABLE, PREREGISTERED_CLASSES
from .store import LabcoatStore, LabcoatUnavailableError, LabcoatValidationError


def _version() -> str:
    """Version of the code actually running.

    A neighbouring pyproject.toml wins over installed metadata: for an editable
    install the metadata records the version at install time and never updates,
    so it reports stale numbers for the very setup where the code is live. A
    wheel install has no pyproject beside it and falls through to metadata.
    """
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    if pyproject.is_file():
        try:
            import tomllib

            return tomllib.loads(pyproject.read_text())["project"]["version"]
        except Exception:  # noqa: BLE001 - fall through to metadata
            pass
    try:
        from importlib.metadata import version

        return version("labcoat")
    except Exception:  # noqa: BLE001
        return "unknown"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="labcoat")
    parser.add_argument("-V", "--version", action="version", version=f"labcoat {_version()}")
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
            print(f"Validated {len(store.experiments)} note(s).")
            # Reported here so that "validated" means the same thing from this
            # command and from the vendored validate.py. Advisory in both: see
            # preregistration.py for why it cannot be a failure.
            for note in store.experiments:
                if note.experiment_class not in PREREGISTERED_CLASSES:
                    continue
                if store.preregistration.get(note.id) is False:
                    print(
                        f"warning: {note.id}: pre-registration unproven; its hypothesis "
                        "and its result are not separated in git history"
                    )
            for warning in store.warnings:
                print(f"warning: {warning}")
            return EXIT_OK

        if args.command == "export":
            store = LabcoatStore.load(args.repository)
            output = Path(args.output)
            output.write_text(
                json.dumps(store.export().model_dump(mode="json", by_alias=True), indent=2)
                + "\n"
            )
            print(output)
            return EXIT_OK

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
            return EXIT_INVALID if (args.open and blocking) else EXIT_OK

        if args.command == "serve":
            # There is no authentication, and the API reads any file under the
            # repository root, writes annotations, and can spawn an editor
            # process. Loopback is the only safe default; anything else is a
            # deliberate choice that should be visible.
            if args.host not in {"127.0.0.1", "::1", "localhost"}:
                print(
                    f"warning: serving on {args.host} exposes this repository to the network.\n"
                    "         Labcoat has no authentication: any client that can reach this\n"
                    "         port can read every file under the repository root, write\n"
                    "         annotations, and trigger an editor launch on this machine.\n"
                    "         For a remote host, keep the loopback default and forward the\n"
                    "         port instead:  ssh -N -L 8765:127.0.0.1:8765 <host>",
                    file=sys.stderr,
                )
            uvicorn.run(
                create_app(
                    args.repository,
                    poll_interval=args.poll_interval,
                    reload_debounce=args.reload_debounce,
                ),
                host=args.host,
                port=args.port,
            )
            return EXIT_OK
    # Order matters: the unavailable case is a subclass. Reporting "could not
    # check" for notes that were read and found wrong is the inversion this
    # command used to ship -- the vendored validate.py always answered 1 here.
    except LabcoatUnavailableError as exc:
        print(f"error: {exc}")
        return EXIT_UNAVAILABLE
    except LabcoatValidationError as exc:
        print(f"error: {exc}")
        return EXIT_INVALID
    return EXIT_UNAVAILABLE


if __name__ == "__main__":
    raise SystemExit(main())
