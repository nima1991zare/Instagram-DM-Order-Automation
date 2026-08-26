"""Generate catalog_template.xlsx in the project root.

Run:  python -m scripts.make_template
(The same template is also downloadable from the Telegram bot: Catalog → Get template.)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.catalog.importer import build_template_bytes  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "catalog_template.xlsx"


def main() -> None:
    OUT.write_bytes(build_template_bytes())
    print(f"Template written: {OUT}")


if __name__ == "__main__":
    main()
