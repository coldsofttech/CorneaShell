#!/usr/bin/env python3
"""Copy the TypeScript types into the Python package.

``packages/cornea-client/cornea.d.ts`` is the one source: it is published in the npm package and
shipped inside the wheel as ``cornea/core/cornea.d.ts``, so a TypeScript project can use it without
npm. This script refreshes the copy; CI runs it and fails if the committed copy differs.

Usage: uv run python scripts/gen_types.py
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "packages" / "cornea-client" / "cornea.d.ts"
COPY = ROOT / "src" / "cornea" / "core" / "cornea.d.ts"


def main() -> None:
    shutil.copyfile(SOURCE, COPY)
    print(f"Types copied to: {COPY}")


if __name__ == "__main__":
    main()
