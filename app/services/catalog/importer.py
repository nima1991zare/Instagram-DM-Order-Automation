"""Bulk catalog import/export via Excel (.xlsx).

Template columns (row 1 = headers, data from row 2):
  name | aliases (comma separated) | price (Toman) | in_stock (1/0, بله/خیر) | description
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

from loguru import logger
from openpyxl import Workbook, load_workbook

from app.services.catalog.service import upsert_product
from app.utils.persian import digits_to_en, normalize

HEADERS = ["name", "aliases", "price", "in_stock", "description"]
SAMPLE_ROW = ["کیف چرم دست‌دوز", "کیف چرمی, کیف دوشی", 1250000, 1, "چرم طبیعی بزی، دوخت دست"]

_TRUTHY = {"1", "true", "yes", "y", "بله", "موجود", "دارد", "هست"}


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    errors: list[str] = field(default_factory=list)


def build_template_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "catalog"
    ws.append(HEADERS)
    ws.append(SAMPLE_ROW)
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 40
    ws.column_dimensions["C"].width = 15
    ws.column_dimensions["E"].width = 50
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _parse_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return normalize(str(value or "")) in _TRUTHY


def _parse_price(value) -> int:
    if isinstance(value, (int, float)):
        return int(value)
    cleaned = digits_to_en(str(value or "0")).replace(",", "").replace("\u066c", "").strip()
    return int(float(cleaned or "0"))


async def import_xlsx(content: bytes) -> ImportReport:
    report = ImportReport()
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.active
    rows = ws.iter_rows(min_row=2, values_only=True)
    for idx, row in enumerate(rows, start=2):
        if row is None or all(cell in (None, "") for cell in row):
            continue
        try:
            name = str(row[0] or "").strip()
            if not name:
                raise ValueError("empty name")
            aliases_raw = str(row[1] or "") if len(row) > 1 else ""
            aliases = [a.strip() for a in aliases_raw.replace("،", ",").split(",") if a.strip()]
            price = _parse_price(row[2] if len(row) > 2 else 0)
            in_stock = _parse_bool(row[3] if len(row) > 3 else 1)
            description = str(row[4]).strip() if len(row) > 4 and row[4] else None
            _, created = await upsert_product(
                name, aliases=aliases, price=price, in_stock=in_stock, description=description,
            )
            if created:
                report.created += 1
            else:
                report.updated += 1
        except Exception as exc:  # noqa: BLE001
            logger.warning("Import row {} failed: {}", idx, exc)
            report.errors.append(f"row {idx}: {exc}")
    return report
