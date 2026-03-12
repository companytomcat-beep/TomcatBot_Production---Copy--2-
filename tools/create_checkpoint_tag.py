"""Create a rollback-safe git checkpoint tag.

Default mode is dry-run for safety.
"""

from __future__ import annotations

import argparse
import subprocess
from datetime import datetime, timezone


def _run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or res.stdout.strip() or "command failed")
    return (res.stdout or "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Create git checkpoint tag")
    parser.add_argument("--name", default="", help="Optional tag name override")
    parser.add_argument("--message", default="checkpoint before major change", help="Tag message")
    parser.add_argument("--apply", action="store_true", help="Actually create tag (default is dry-run)")
    args = parser.parse_args()

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    tag = args.name.strip() or f"checkpoint_{timestamp}"

    _run(["git", "rev-parse", "--is-inside-work-tree"])
    head = _run(["git", "rev-parse", "--short", "HEAD"])
    print(f"HEAD: {head}")
    print(f"TAG:  {tag}")
    print(f"MSG:  {args.message}")

    if not args.apply:
        print("Dry-run mode. Use --apply to create tag.")
        return 0

    _run(["git", "tag", "-a", tag, "-m", args.message])
    print(f"Tag created: {tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

