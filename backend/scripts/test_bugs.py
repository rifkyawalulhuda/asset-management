"""Regression tests for the defects found in the project review.

Run:  python -m scripts.test_bugs

Each test names the defect it locks down. Like test_depreciation, everything
runs against a private in-memory SQLite database, never the application's own.
"""
import io
import sys
import tempfile
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import openpyxl
from fastapi import HTTPException
from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.acquisition_disposal import AcquisitionDisposal
from app.models.depreciation_monthly import DepreciationMonthly
from app.models.fixed_asset import FixedAsset
from app.models.planned_asset import PlannedAsset
from app.routers import assets as assets_api
from app.routers import forecast as forecast_api
from app.routers import summary as summary_api
from app.routers.import_excel import _load
from app.services import import_service
from app.services.import_service import build_plan, diff_plan

# Rollback snapshots must not litter the real directory when the tests run.
import_service.SNAPSHOT_DIR = tempfile.mkdtemp(prefix="bug-test-")

FAILURES = []


def check(name, condition, detail=""):
    if condition:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name} {detail}")
        FAILURES.append(name)


def eq(name, actual, expected):
    check(name, actual == expected, f"(expected {expected}, got {actual})")


def fresh_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def make_asset(ax, *, year_ref=2026, group="Vehicles", category="WH1", price=1_000_000,
               period=60, purchase_date=date(2024, 1, 1), dep_expense=0, active=True,
               no=None):
    return FixedAsset(
        asset_no=ax, fixed_asset_number_ax=ax, name=f"Asset {ax}", no=no,
        year_ref=year_ref, group_name=group, category=category,
        purchase_price=Decimal(str(price)), depreciation_period_total=period,
        purchase_date=purchase_date, dep_expense_current=Decimal(str(dep_expense)),
        acc_depreciation_curr=Decimal("0"), net_book_value_curr=Decimal(str(price)),
        is_active=active,
    )


# ── 1. forecast reports crash on a brand-new group/category ─────────────────

print("\nforecast with a planned asset in a group the register does not have")

db = fresh_db()
db.add(PlannedAsset(
    forecast_year=2027, name="New machine", group_name="NEW GROUP", category="NEW CAT",
    job="NEW JOB", purchase_price=Decimal("6000000"), depreciation_period_total=60,
    planned_purchase_month=1, planned_purchase_year=2027,
))
db.commit()

try:
    rows = forecast_api.forecast_by_group(
        forecast_year=2027, site_location=None, include_planned=True,
        group_by="group_name", db=db,
    )
    check("by-group does not raise KeyError", True)
    eq("by-group reports the planned purchase price",
       rows["NEW GROUP"]["planned_purchase_price"], 6_000_000.0)
    eq("by-group reports the planned net book value",
       rows["NEW GROUP"]["planned_net_book_value"], 4_800_000.0)
except KeyError as exc:
    check("by-group does not raise KeyError", False, f"(KeyError: {exc})")

try:
    rows = forecast_api.forecast_by_category(
        forecast_year=2027, site_location=None, include_planned=True, db=db,
    )
    check("by-category does not raise KeyError", True)
    eq("by-category reports the planned purchase price",
       rows["NEW CAT"]["planned_purchase_price"], 6_000_000.0)
except KeyError as exc:
    check("by-category does not raise KeyError", False, f"(KeyError: {exc})")

db.close()


# ── 2. deactivation impact must count every asset, not the first 50 ─────────

print("\ndeactivation impact covers every deactivated asset")

HEADER = [
    "No.", "Site/\nLocation", "Job", "Account", "Asset",
    "Fixed Asset Number", "Purchase Date", "Group", "Voucher",
    "Name of Fixed Asset", "Maker/Type/Location", "Capacity/Size/User",
    "Year", "Police", "Machine", "Chasis", "Quantity",
    "Valas", "Purchase Price", "Monthly Depreciation",
    "Depreciation Period", "Depreciation Period", "Depreciation Period",
    "Depreciation Period", "Depreciation Period",
    "Accumulated Depreciation", "Net Book Value",
    "Depreciation Expense", "Accumulated Depreciation", "Net Book Value",
    "Depreciation 2026 (monthly)",
]
SUB = [
    "", "", "", "", "No.", "AX", "", "", "", "", "", "", "", "No.", "No.", "No.",
    "", "", "", "", "total", "acc. 2025", "yearly", "until", "remain",
    "", "", "", "", "", "jan",
] + ["feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def workbook_with(group):
    """One row in `group`, enough for the parser to treat the group as covered."""
    wb = Workbook()
    sheet = wb.active
    sheet.title = "FA_2026"
    sheet.append(HEADER)
    sheet.append(SUB)
    # formula/legend row (the parser skips three rows after the header)
    sheet.append([""] * len(HEADER))
    values = [""] * (31 + 12)
    values[0] = 1
    values[4] = "NEW0001"
    values[5] = "NEW0001"
    values[6] = "2025-01-01"
    values[7] = group
    values[9] = "A new asset"
    values[18] = 1_000_000
    values[19] = 1_000_000 / 60
    values[20] = 60
    values[21] = 0
    values[22] = 1
    values[23] = 1
    values[24] = 59
    values[25] = 0
    values[26] = 1_000_000
    values[27] = 1_000_000 / 60
    values[28] = 1_000_000 / 60
    values[29] = 1_000_000 - 1_000_000 / 60
    for offset in range(12):
        values[30 + offset] = 1_000_000 / 60
    sheet.append(values)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


db = fresh_db()
# 60 assets the workbook will no longer mention, each with a known 2026 expense.
for index in range(60):
    db.add(make_asset(f"OLD{index:04d}", dep_expense=1000))
db.commit()

plan = build_plan(
    openpyxl.load_workbook(io.BytesIO(workbook_with("Vehicles").read()), data_only=True),
    "many.xlsx", "a" * 64,
)
summary = diff_plan(db, plan)
eq("all 60 assets are reported as deactivated", summary["assets"]["deactivated"], 60)
eq("impact sums every deactivated asset, not the 50 samples",
   summary.get("deactivation_impact"), 60_000.0)
eq("the sample list stays capped", len(summary["deactivate_samples"]), 50)
db.close()


# ── 3. prev/next navigation for an asset with no sheet row number ───────────

print("\nprev/next navigation works when the sheet row number is missing")

db = fresh_db()
first = make_asset("AAA0001", no=1)
middle = make_asset("AAA0002", no=None)
last = make_asset("AAA0003", no=3)
db.add_all([first, middle, last])
db.commit()

neighbors = assets_api.asset_neighbors("AAA0002", db=db)
eq("the asset with no row number still has a previous", neighbors["previous"], "AAA0001")
eq("the asset with no row number still has a next", neighbors["next"], "AAA0003")
db.close()


# ── 4. a duplicate AX number is a 409, not a 500 ────────────────────────────

print("\nsaving a duplicate AX number answers 409")

db = fresh_db()
db.add_all([make_asset("DUP0001"), make_asset("DUP0002")])
db.commit()

from app.schemas.fixed_asset import FixedAssetUpdate

try:
    assets_api.update_asset("DUP0002", FixedAssetUpdate(fixed_asset_number_ax="DUP0001"), db=db)
    check("duplicate AX is rejected", False, "(no error raised)")
except HTTPException as exc:
    eq("duplicate AX answers 409", exc.status_code, 409)
except Exception as exc:  # IntegrityError reaching the client as a 500
    check("duplicate AX is rejected", False, f"({type(exc).__name__}: {exc})")
db.close()


# ── 5. deleting an asset with movements is a 409, not a 500 ─────────────────

print("\ndeleting an asset that has movements answers 409")

db = fresh_db()
asset = make_asset("DEL0001")
db.add(asset)
db.flush()
db.add(AcquisitionDisposal(asset_id=asset.id, fixed_asset_no="DEL0001",
                           asset_name="Asset DEL0001", year_ref=2026))
db.commit()

try:
    assets_api.delete_asset("DEL0001", db)
    check("delete is refused", False, "(the asset was deleted)")
except HTTPException as exc:
    eq("delete answers 409", exc.status_code, 409)
    check("the asset is still there", db.query(FixedAsset).filter_by(
        fixed_asset_number_ax="DEL0001").count() == 1)
except Exception as exc:
    check("delete is refused", False, f"({type(exc).__name__}: {exc})")
db.close()


# ── 6. the empty-value bucket is spelled the same everywhere ────────────────

print("\nthe empty-value bucket uses one spelling")

db = fresh_db()
blank = make_asset("NUL0001")
blank.group_name = None
blank.category = None
db.add(blank)
db.commit()

by_group = summary_api.summary_by_group(year_ref=2026, site_location=None, db=db)
eq("by-group names the empty bucket UNKNOWN", list(by_group.keys()), ["UNKNOWN"])
by_category = summary_api.summary_by_category(year_ref=2026, site_location=None, db=db)
eq("by-category agrees", list(by_category.keys()), ["UNKNOWN"])
db.close()


# ── 7. an asset with no monthly rows still counts in the breakdowns ─────────

print("\nan asset without monthly rows still appears in by-group")

db = fresh_db()
with_rows = make_asset("HAS0001", dep_expense=1200)
without_rows = make_asset("NOR0001")
db.add_all([with_rows, without_rows])
db.flush()
db.add(DepreciationMonthly(asset_id=with_rows.id, year=2026, month=1, amount=Decimal("100")))
db.commit()

by_group = summary_api.summary_by_group(year_ref=2026, site_location=None, db=db)
totals = summary_api.summary_totals(year_ref=2026, site_location=None, db=db)
eq("by-group counts both assets", by_group["Vehicles"]["count"], 2)
eq("by-group purchase total matches the totals card",
   by_group["Vehicles"]["purchase_price"], totals["total_purchase_price"])
db.close()


# ── 8. a legacy .xls upload is refused with a clear message ─────────────────

print("\na legacy .xls upload is refused instead of failing inside openpyxl")

fake = SimpleNamespace(filename="register.xls", size=1024)
try:
    _load(fake, b"not really a workbook")
    check(".xls is refused", False, "(no error raised)")
except HTTPException as exc:
    eq(".xls answers 400", exc.status_code, 400)
    check(".xls message names the supported format", ".xlsx" in exc.detail)


# ── 9. a planned asset with an impossible month cannot crash a report ───────

print("\na planned asset with an invalid month is skipped, not fatal")

db = fresh_db()
broken = PlannedAsset(
    forecast_year=2027, name="Broken", group_name="Vehicles", category="WH1",
    job="AD_HO", purchase_price=Decimal("1000000"), depreciation_period_total=60,
    planned_purchase_month=13, planned_purchase_year=2027,
)
db.add(broken)
db.commit()

try:
    result = forecast_api.calc_planned_forecast(broken, 2027)
    eq("an impossible month yields no forecast", result, None)
except ValueError as exc:
    check("an impossible month is skipped", False, f"(ValueError: {exc})")
db.close()


# ── 10. an AX number that exists in two years resolves to the right row ─────

print("\nan AX number present in two years resolves to the asked-for year")

db = fresh_db()
old = make_asset("DUP0001", year_ref=2025, price=111)
new = make_asset("DUP0001", year_ref=2026, price=222)
db.add_all([old, new])
db.commit()

eq("without a year the newest register wins", assets_api.get_asset_by_key("DUP0001", db).year_ref, 2026)
eq("an explicit year wins", assets_api.get_asset_by_key("DUP0001", db, 2025).year_ref, 2025)
eq(
    "the asked-for row's data comes back",
    float(assets_api.get_asset_by_key("DUP0001", db, 2025).purchase_price),
    111.0,
)

# The list endpoint must not return the same asset twice when it spans years.
listing = assets_api.list_assets(page=1, size=100, db=db)
eq("an unqualified list returns one register only", listing.total, 1)
eq("the unqualified list is the newest register", listing.items[0].year_ref, 2026)
eq(
    "an explicit year lists that register",
    assets_api.list_assets(year_ref=2025, page=1, size=100, db=db).total,
    1,
)

# A schedule belongs to its register row, so the asked-for year must pick the
# matching asset row rather than the newest one carrying the same AX.
db.add_all([
    DepreciationMonthly(asset_id=old.id, year=2025, month=1, amount=Decimal("10")),
    DepreciationMonthly(asset_id=new.id, year=2026, month=1, amount=Decimal("20")),
])
db.commit()
rows = assets_api.get_asset_depreciation("DUP0001", year=2025, db=db)
eq("depreciation follows the asked-for year", float(rows[0].amount), 10.0)
db.close()


print()
if FAILURES:
    print(f"{len(FAILURES)} FAILED: {FAILURES}")
    sys.exit(1)
print("all checks passed")
