#!/usr/bin/env python3
"""Generate a collision-resistant Labcoat experiment ID."""

from __future__ import annotations

import argparse
import datetime as dt
import secrets


def new_experiment_id(date: str | None = None) -> str:
    day = date or dt.date.today().isoformat()
    return f"{day}-{secrets.token_hex(4)}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", help="YYYY-MM-DD; defaults to today")
    args = parser.parse_args()

    if args.date:
        dt.date.fromisoformat(args.date)

    print(new_experiment_id(args.date))


if __name__ == "__main__":
    main()
