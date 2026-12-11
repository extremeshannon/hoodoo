"""Owner setup status. Counts come from stored records. No completion percentage is invented."""

from __future__ import annotations

import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.business_models import MfgInventoryItem
from app.mfg.commerce_models import MfgListing, MfgStoreSettings
from app.mfg.configurator_models import MfgConfigAsset
from app.mfg.costing_models import MfgBom, MfgCostSnapshot
from app.mfg.equipment_models import MfgEquipment, MfgInstruction
from app.mfg.models import (
    MfgBackupRun,
    MfgBrandingCustomer,
    MfgMaterial,
    MfgPattern,
    MfgProduct,
    MfgProductRelease,
    MfgProductRequirement,
    MfgProviderConnection,
    MfgStorageLocation,
    MfgSupplier,
    MfgThreadColor,
)
from app.mfg.report_models import MfgReportJob
from app.mfg.work_order_models import MfgInspection, MfgWorkCenter


def _stripe_status(db: Session) -> str:
    """not_configured | test_mode | live (see app/payments_stripe.py)."""
    from app.payments_stripe import status_summary

    return status_summary(db)


def _count(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def _section(key: str, title: str, count: int, href: str, next_action: str, depends_on: list[str]) -> dict:
    return {
        "key": key,
        "title": title,
        "count": count,
        "state": "recorded" if count else "not_configured",
        "href": href,
        "next_action": next_action if count == 0 else "Review the recorded rows.",
        "depends_on": depends_on,
    }


def implementation_center(db: Session) -> dict:
    requirements = {
        status: int(total)
        for status, total in db.execute(
            select(MfgProductRequirement.status, func.count()).group_by(MfgProductRequirement.status)
        ).all()
    }
    settings = db.get(MfgStoreSettings, 1)
    verified = db.scalar(
        select(MfgBackupRun.recovery_point)
        .where(MfgBackupRun.kind == "verify", MfgBackupRun.verified.is_(True))
        .order_by(MfgBackupRun.finished_at.desc())
    )
    connections = [
        {"purpose": row.purpose, "status": row.status, "has_error": bool(row.last_error)}
        for row in db.scalars(select(MfgProviderConnection).order_by(MfgProviderConnection.purpose)).all()
    ]
    sections = [
        _section("locations", "Storage locations", _count(db, MfgStorageLocation), "#locations", "Add the real storage locations.", []),
        _section("equipment", "Equipment", _count(db, MfgEquipment), "#equipment", "Add the machines that are actually in the shop.", ["locations"]),
        _section("suppliers", "Suppliers", _count(db, MfgSupplier), "#suppliers", "Add the suppliers Hoodoo buys from.", []),
        _section("materials", "Materials", _count(db, MfgMaterial), "#materials", "Add fabric and hardware records.", ["suppliers"]),
        _section("thread", "Thread", _count(db, MfgThreadColor), "#thread", "Add the thread colors that are stocked or specified.", []),
        _section("inventory", "Opening inventory", _count(db, MfgInventoryItem), "#inventory", "Receive or enter opening stock. Do not copy the shop inventory.", ["materials", "locations"]),
        _section("branding", "Customers", _count(db, MfgBrandingCustomer), "#branding", "Add customers. Saving a customer creates its Dropbox folder.", []),
        _section("products", "Manufacturing products", _count(db, MfgProduct), "#products", "Open each product and complete its existing development checklist.", []),
        _section("patterns", "Patterns", _count(db, MfgPattern), "#patterns", "Attach approved pattern files to the products.", ["products"]),
        _section("instructions", "Manufacturing instructions", _count(db, MfgInstruction), "#equipment", "Write instructions from the approved product revision.", ["products"]),
        _section("boms", "Bills of materials", _count(db, MfgBom), "#bom", "Create a BOM from the approved materials.", ["materials", "products"]),
        _section("costing", "Cost snapshots", _count(db, MfgCostSnapshot), "#bom", "Calculate cost after labor and machine rates exist.", ["boms"]),
        _section("quality", "Quality inspections", _count(db, MfgInspection), "#production", "Inspection rows are created from production orders. No tolerances were invented.", ["products"]),
        _section("releases", "Product releases", _count(db, MfgProductRelease), "#products", "Approve a release only after the checklist is actually complete.", ["products", "patterns", "boms"]),
        _section("configurator", "Configurator assets", _count(db, MfgConfigAsset), "#configurator", "Associate exported garment files. No garment model was invented.", ["products"]),
        _section("listings", "Store listings", _count(db, MfgListing), "#store", "Create a draft listing. Publishing still requires explicit approval.", ["products"]),
        _section("work_centers", "Work centers", _count(db, MfgWorkCenter), "#production", "Add work centers only for stations that exist.", ["equipment"]),
    ]
    return {
        "sections": sections,
        "recorded_sections": sum(1 for row in sections if row["state"] == "recorded"),
        "applicable_sections": len(sections),
        "checklist": {
            "source": "existing product development requirements",
            "by_status": requirements,
            "href": "#products",
        },
        "services": {
            "public_storefront": bool(settings and settings.public_storefront),
            "live_payments_enabled": bool(settings and settings.live_payments_enabled),
            "email_delivery": settings.email_delivery if settings else "not_configured",
            "stripe": _stripe_status(db),
            "carrier_billing": "not_configured",
            "dropbox": connections,
            "scheduled_jobs_enabled": int(db.scalar(select(func.count()).select_from(MfgReportJob).where(MfgReportJob.enabled.is_(True))) or 0),
            "latest_verified_backup": verified,
            "recovery_key_offline_copies": "unconfirmed",
        },
        "shop": __import__("app.mfg.shop", fromlist=["shop_summary"]).shop_summary(db),
    }
