"""Equipment details, machine specs, photos and manuals.

Photos and manuals are kept in the manufacturing file store under equipment-media/<equipment id>/.
Photos are re-encoded as JPEG (longest side 2000 px) with a 480 px thumbnail, so phone pictures
don't make pages slow. Manuals must be PDF. Specs (needles, gauge, thread...) are stored as the
equipment's stated capabilities.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg.equipment_models import MfgEquipment, MfgEquipmentCapability

STATUSES = ("in_service", "out_of_service", "unknown")
SPECS = ("Machine type", "Needles", "Gauge", "Needle size", "Thread size")
SPEC_FIELDS = {"machine_type": "Machine type", "needles": "Needles", "gauge": "Gauge", "needle_size": "Needle size", "thread_size": "Thread size"}
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MAX_UPLOAD = 60 * 1024 * 1024


class EquipmentMediaError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _root() -> Path:
    from app.config import get_settings
    from app.mfg.storage import storage_root

    return storage_root(get_settings().mfg_storage_root)


def media_dir(eq: MfgEquipment) -> Path:
    return _root() / "equipment-media" / str(eq.id)


def safe_name(filename: str) -> str:
    base = Path(filename or "").name
    stem, ext = Path(base).stem, Path(base).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "", stem).strip(" .-")[:80] or "file"
    return f"{stem}{ext}"


def list_media(eq: MfgEquipment) -> dict[str, list[dict]]:
    d = media_dir(eq)
    photos, manuals = [], []
    if d.is_dir():
        for p in sorted(d.iterdir(), key=lambda x: x.name.lower()):
            if not p.is_file():
                continue
            base = f"/forge/equipment/{eq.code}/media/{p.name}"
            if p.suffix.lower() == ".jpg":
                photos.append({"name": p.name, "url": base, "thumb": f"{base}?thumb=1"})
            elif p.suffix.lower() == ".pdf":
                manuals.append({"name": p.name, "url": base, "size": f"{p.stat().st_size / 1048576:.1f} MB"})
    return {"photos": photos, "manuals": manuals}


def media_path(eq: MfgEquipment, name: str, thumb: bool = False) -> Path | None:
    clean = safe_name(name)
    if clean != name:
        return None
    p = media_dir(eq) / (".thumbs" if thumb else "") / name
    return p if p.is_file() else None


def save_media(eq: MfgEquipment, filename: str, data: bytes) -> str:
    """Store one photo or PDF manual. Returns the stored file name."""
    if not data:
        raise EquipmentMediaError("That file is empty")
    if len(data) > MAX_UPLOAD:
        raise EquipmentMediaError("Files must be under 60 MB")
    name = safe_name(filename)
    ext = Path(name).suffix.lower()
    d = media_dir(eq)
    (d / ".thumbs").mkdir(parents=True, exist_ok=True)
    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise EquipmentMediaError(f"{filename} is not a PDF")
        (d / name).write_bytes(data)
        return name
    if ext not in PHOTO_EXT:
        raise EquipmentMediaError(f"{filename}: only photos (JPG, PNG, WebP) and PDF manuals")
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise EquipmentMediaError(f"{filename} could not be read as a photo") from exc
    jpg = f"{Path(name).stem}.jpg"
    full = im.copy()
    full.thumbnail((2000, 2000))
    full.save(d / jpg, "JPEG", quality=85, optimize=True)
    im.thumbnail((480, 480))
    im.save(d / ".thumbs" / jpg, "JPEG", quality=80, optimize=True)
    return jpg


def delete_media(eq: MfgEquipment, name: str) -> None:
    p = media_path(eq, name)
    if p is None:
        raise EquipmentMediaError("File not found", 404)
    p.unlink()
    t = media_path(eq, name, thumb=True)
    if t is not None:
        t.unlink()


def first_photo_thumb(eq: MfgEquipment) -> str | None:
    photos = list_media(eq)["photos"]
    return photos[0]["thumb"] if photos else None


def specs(db: Session, eq: MfgEquipment) -> dict[str, str]:
    rows = db.scalars(select(MfgEquipmentCapability).where(MfgEquipmentCapability.equipment_id == eq.id)).all()
    return {r.name: (r.verified_value or r.stated_value or "") for r in rows}


def save_equipment(db: Session, code: str | None, data: dict) -> MfgEquipment:
    """Create (code None) or update equipment and its specs."""
    from app.mfg.equipment import CATEGORIES, EquipmentError, create_equipment

    status = data.get("status") or "unknown"
    if status not in STATUSES:
        raise EquipmentMediaError("Status is not configured")
    clean = {k: ((data.get(k) or "").strip() or None) for k in ("name", "manufacturer", "model", "serial_number", "department", "notes")}
    if code is None:
        try:
            eq = create_equipment(db, {**clean, "code": data.get("code"), "category": data.get("category")})
        except EquipmentError as exc:
            raise EquipmentMediaError(str(exc), exc.status_code) from exc
    else:
        eq = db.scalar(select(MfgEquipment).where(MfgEquipment.code == code))
        if eq is None:
            raise EquipmentMediaError("Equipment not found", 404)
        if data.get("category") not in CATEGORIES:
            raise EquipmentMediaError("Equipment category is not configured")
        if not clean["name"]:
            raise EquipmentMediaError("Equipment needs a name")
        eq.category = data["category"]
        for k, v in clean.items():
            setattr(eq, k, v)
    eq.status = status
    existing = {r.name: r for r in db.scalars(select(MfgEquipmentCapability).where(MfgEquipmentCapability.equipment_id == eq.id)).all()}
    for field, label in SPEC_FIELDS.items():
        value = (data.get(field) or "").strip()
        row = existing.get(label)
        if value and row is None:
            db.add(MfgEquipmentCapability(equipment_id=eq.id, name=label, stated_value=value))
        elif row is not None and not value:
            db.delete(row)
        elif row is not None:
            row.stated_value = value
    db.commit()
    return eq
