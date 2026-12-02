"""Restore values that an earlier import erased by treating a blank cell as a deletion.

Before the "a blank cell keeps the stored value" rule, an empty workbook cell
overwrote the stored value with NULL. Import run #10 (Fixed Asset_202610.xlsx,
2026-12-02) wiped two fields that way:

    purchase_date           VEH000740 .. VEH000744   (2025-01-01)
    acc_depreciation_prev   SYS000007

The pre-import snapshot written by that run still holds the values, so they are
copied back. Only fields that are NULL now and non-empty in the snapshot are
touched; anything edited in the application since the import is left alone.

    python -m scripts.restore_blank_wiped            # dry run
    python -m scripts.restore_blank_wiped --confirm
"""
import json
import sys
from pathlib import Path

from app.database import SessionLocal
from app.models.fixed_asset import FixedAsset

SNAPSHOT = Path(__file__).resolve().parent.parent / "import_snapshots" / "import_20261202_115552.json"

SKIP = {"id", "created_at", "updated_at", "last_seen_at"}
# Only the fields a blank cell must never clear. The schedule's opening balance
# (acc_depreciation_prev) is deliberately left out: the import blanks it when
# depreciation restarts, and the normaliser derives it from the accumulated months.
FIELDS = ["purchase_date"]


def main(confirm: bool) -> int:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    # One snapshot row per asset of the imported year. Keyed on (ax, year) because
    # the same AX number exists in more than one year.
    saved = {
        (row["fixed_asset_number_ax"], int(row["year_ref"])): row
        for row in snapshot["assets"]
        if row.get("fixed_asset_number_ax") and row.get("year_ref")
    }

    db = SessionLocal()
    restored = 0
    try:
        for asset in db.query(FixedAsset).all():
            if not asset.fixed_asset_number_ax or not asset.year_ref:
                continue
            before = saved.get((asset.fixed_asset_number_ax, int(asset.year_ref)))
            if not before:
                continue
            for field in FIELDS:
                old = before.get(field)
                if old in (None, ""):
                    continue
                current = getattr(asset, field)
                if current not in (None, ""):
                    continue
                print(f"{asset.fixed_asset_number_ax}.{field}: {current!r} -> {old!r}")
                setattr(asset, field, old)
                restored += 1
        if confirm:
            db.commit()
            print(f"\nrestored {restored} value(s)")
        else:
            db.rollback()
            print(f"\ndry run: {restored} value(s) would be restored (pass --confirm to write)")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main("--confirm" in sys.argv[1:]))
