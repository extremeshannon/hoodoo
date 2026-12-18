"""Load the Ultimate Dog Bag build directions (HF-PWR-BAG-001), from Shannon's "Ultimate Dog Bags.docx" Version 4.

  python -m app.mfg.seeds.udb_directions IMAGE_DIR
  python -m app.mfg.seeds.udb_directions --original-set     (2026-12-18: Original = 2 same-size bags)

IMAGE_DIR holds the diagrams embedded in the doc (image1.jpeg ... image12.jpeg). Images already stored
for the product (same sha256) are reused; new ones are stored by content address in MFG_STORAGE_ROOT.
Idempotent: a variant or instruction that already exists is left alone. Only obvious typos were fixed;
every measurement is as written. Steps the doc leaves blank are stored as pending ("to be written").
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

from sqlalchemy import select

from app.database import SessionLocal
import app.models  # noqa: F401  (register every table)
from app.mfg.equipment_models import (
    MfgInstruction,
    MfgInstructionCutItem,
    MfgInstructionImage,
    MfgInstructionRevision,
    MfgInstructionStep,
)
from app.mfg.models import (
    MfgFile,
    MfgFileCategory,
    MfgFileVersion,
    MfgProduct,
    MfgProductAudit,
    MfgProductFile,
    MfgProductOption,
    MfgProductOptionValue,
    MfgProductVariant,
    MfgVariantOptionValue,
)

PRODUCT = "HF-PWR-BAG-001"
SOURCE = "Ultimate Dog Bags.docx, Version 4"

VARIANTS = [
    # option value code, label, sku, description, active
    ("OG", "UDB Original", "HF-PWR-BAG-001-OG", "UDB Original: sold as a set of 2 bags", True),
    ("XL", "UDB XL", "HF-PWR-BAG-001-XL", "UDB XL: one bag", True),
    ("PUP", "UDB Puppy", "HF-PWR-BAG-001-PUP", "UDB Puppy: coming soon", False),
]

IN = '"'

# ---------------------------------------------------------------- UDB XL
XL_CUT = [
    ("Webbing", "3", '2" x 29"', "Webbing (bottom long side)", None, False),
    ("Webbing", "2", '2" x 13"', "Webbing", None, False),
    ("Webbing", "2", '2" x 60"', "Webbing", None, False),
    ("Webbing", "2", '2" x 60"', "Webbing", "This line appears twice in the directions.", False),
    ("Webbing", "3", '2" x 60"', "Webbing", 'Mark 1 side at 9". Note: mark a center mark on all webbing except these.', False),
    ("Webbing", None, '2" x 47"', "Webbing (belly band)", None, False),
    ("Vinyl", "1", '15" x 15"', "Vinyl (bottom)", None, False),
    ("Vinyl", "4", '15" x 29"', "Vinyl (panels)", None, False),
    ("Vinyl", "1", '9" x 7"', "Pocket", None, False),
    ("Vinyl", "1", '3" x 13"', "Ultimate Dog Bag embroidered vinyl for top", 'Maybe 4" x 13"', False),
    ("Velcro", "5", '2" x 13"', "Velcro pile (bottom of bag)", None, False),
    ("Velcro", "2", '2" x 13"', "Velcro hook (top of bag)", None, False),
    ("Velcro", "2", '2" x 16"', "Velcro pile (top side of bag)", None, False),
    ("Velcro", "1", '1" x 8"', "Velcro pile (bag side of pocket)", None, False),
    ("Velcro", "1", '1" x 8"', "Velcro hook (pocket)", None, False),
    ("Miscellaneous", "6", '2"', "Buckles", None, False),
    ("Miscellaneous", None, "Size TBD", "Sew-on reflective tape", None, True),
    ("Miscellaneous", "1", '2" x 3/4"', "Pink tape for pocket tab", None, False),
    ("Miscellaneous", "4", "Size TBD", "Spandex (sleeves)", None, True),
]

# (section, group heading, depth, text, pending)
XL_STEPS = [
    ("Components", None, 0, "Take 4 pieces of spandex to serge and sew together. Turn right side out.", False),
    ("Components", None, 0, "Mark the belly band per the diagram (Belly Band).", False),
    ("Components", "Pocket", 0, 'Fold over 1/2" of each side and sew up.', False),
    ("Components", "Pocket", 0, 'Glue 2" x 3/4" pink tape folded on pocket inside top center.', False),
    ("Components", "Pocket", 0, 'Sew on 1" Velcro to top on inside of the pocket over pink tape.', False),
    ("Components", "Pocket", 0, "Sew to belly band on marks.", False),
    ("Components", None, 0, "Diagram: Belly Band (not in the directions yet).", True),

    ("Bottom", "Inside bottom piece", 0, "Take bottom piece, mark center on all sides.", False),
    ("Bottom", "Inside bottom piece", 0, 'Mark 1" from front and back, inside of bag side.', False),
    ("Bottom", "Inside bottom piece", 0, 'Glue on the 5 pieces of webbing 13" long.', False),
    ("Bottom", "Inside bottom piece", 1, "Center first.", False),
    ("Bottom", "Inside bottom piece", 1, 'Front and back pieces 1" from edge, centered.', False),
    ("Bottom", "Inside bottom piece", 1, "Split the difference for the last 2.", False),
    ("Bottom", "Outside bottom piece", 0, 'Glue in place the long webbing 2" x 60".', False),
    ("Bottom", "Outside bottom piece", 1, '9" hangs past front. Align 9" mark to edge.', False),
    ("Bottom", "Outside bottom piece", 1, "2.5 inches from sides.", False),
    ("Bottom", "Outside bottom piece", 0, 'Glue on the 3 longer base pieces 2" x 27", align center mark.', False),
    ("Bottom", "Outside bottom piece", 0, "Glue on the 2 shorter pieces.", False),
    ("Bottom", "Outside bottom piece", 0, 'Glue on 5 2" x 13" Velcro pile. Align edge.', False),
    ("Bottom", "Sew", 0, "Sew around Velcro twice, reinforcing.", False),
    ("Bottom", "Sew", 0, "Box stitch on front and back webbing on the long piece of webbing (refer to picture for stitches).", False),

    ("Side", None, 0, 'Glue Velcro pile piece 2" x 17" inside top of bag.', False),
    ("Side", None, 0, "Sew Velcro.", False),
    ("Side", None, 0, '3 pieces 2" x 10" side webbing pieces.', False),
    ("Side", None, 0, "Wrap around belly band on marks and glue.", False),
    ("Side", None, 0, 'After all 3 are glued on, sew down starting with the middle, 5.5" from bottom of bag on center marks.', False),
    ("Side", None, 0, "Sew down the other 2.", False),

    ("Front", "Inside of bag", 0, 'Glue Velcro hook piece on to 2" x 14" piece of webbing.', False),
    ("Front", "Inside of bag", 0, "Sew down the middle of Velcro to attach to webbing.", False),
    ("Front", "Inside of bag", 0, "Glue the piece to the top on the bag inside.", False),
    ("Front", "Inside of bag", 0, 'Glue embroidered vinyl piece to center of 2" x 30" webbing.', False),
    ("Front", "Inside of bag", 1, "Glue to center of top front of bag.", False),
    ("Front", "Inside of bag", 0, 'Sew around Velcro (attaching both sides of top of bag) staying back 1" from edge of Velcro sides.', False),
    ("Front", "Inside of bag", 0, 'Glue on 2" x 10" webbing.', False),
    ("Front", "Inside of bag", 1, '5.5" from bottom in center of bag, inside the bag.', False),
    ("Front", "Inside of bag", 0, 'Sew on 1" x 8" Velcro to front of bag.', False),
    ("Front", "Inside of bag", 1, "6.5 inches from bottom in center.", False),
    ("Front", "Inside of bag", 0, "Sew on external pocket.", False),
    ("Front", "Inside of bag", 1, "Center of bag, align with bottom of front bag piece and attach to the Velcro.", False),
    ("Front", "Inside of bag", 1, "Sew up sides.", False),
    ("Front", "Inside of bag", 0, "Glue front webbing on to belly band in the marked locations. Keep the webbing straight.", False),
    ("Front", "Inside of bag", 1, "Fold webbing around belly band.", False),
    ("Front", "Inside of bag", 0, 'Glue or hold in place belly band 5.5" from bottom and align center mark on belly band.', False),
    ("Front", "Inside of bag", 1, "Sew 2 box stitches, one on each webbing coming from bottom.", False),

    ("Back", None, 0, 'Glue Velcro hook piece on to 2" x 14" piece of webbing.', False),
    ("Back", None, 0, "Sew down the middle of Velcro to attach to webbing.", False),
    ("Back", None, 0, "Glue the piece to the top on the bag inside.", False),
    ("Back", None, 0, 'Glue embroidered vinyl piece to center of 2" x 30" webbing.', False),
    ("Back", None, 1, "Glue to center of top front of bag.", False),
    ("Back", None, 1, 'Sew around Velcro staying back 1" from edge of Velcro sides.', False),
    ("Back", None, 0, 'Glue on 2" x 10" webbing.', False),
    ("Back", None, 1, '5.5" from bottom in center of bag, inside the bag.', False),
    ("Back", None, 0, 'Wrap belly band 5.5" from bottom and put center mark in center.', False),
    ("Back", None, 1, "Bring long webbing up to marks on belly band and glue down both.", False),
    ("Back", None, 1, "Sew box stitch to hold permanently in place.", False),

    ("Bag Finish", None, 0, "Sew side panels on to the bottom in the correct position. Outside of bag should be touching. Double needle seam goes on the inside.", False),
    ("Bag Finish", None, 1, "Front to front.", False),
    ("Bag Finish", None, 1, "Left to left.", False),
    ("Bag Finish", None, 1, "Back to back.", False),
    ("Bag Finish", None, 1, "Right to right.", False),
    ("Bag Finish", None, 0, "3 tacks per side. Diagram has locations.", False),
    ("Bag Finish", None, 0, "Take 2 finished sleeves and slide over bottom back webbing.", False),
    ("Bag Finish", None, 0, "Put male buckle on, making sure the friction adapter works.", False),
    ("Bag Finish", None, 0, 'Roll fold 1/2" and sew back and forth making 3 passes.', False),
    ("Bag Finish", "Sides of panels", 0, "Sew from the top down on each side panel. This way the top matches exactly.", False),
    ("Bag Finish", "Sides of panels", 0, "Bag will be inside out. Tack 3 places per side; see diagram for locations.", False),
    ("Bag Finish", "Sides of panels", 0, "Take Velcro from side panels and glue onto adjoining panel. Sew down. This is to strengthen the seam at the top.", False),
    ("Bag Finish", "Top of bag", 0, "Take back of bag webbing and attach to front of bag webbing, tail going towards bag. Sew box stitch.", False),
    ("Bag Finish", "Top of bag", 1, "Make sure when bag is fully opened the webbing is taut, so it does not put pressure on the seams.", False),
    ("Bag Finish", "Top of bag", 0, "Slide sleeve over front webbing.", False),
    ("Bag Finish", "Top of bag", 0, "Put male buckle on, making sure the friction adapter works.", False),
    ("Bag Finish", "Top of bag", 0, 'Roll fold 1/2" and sew back and forth making 3 passes.', False),
    ("Bag Finish", None, 0, "Diagram: Bag Finish (not in the directions yet).", True),
]

XL_IMAGES = [("Bottom", "image9.jpeg", "UDB-XL-Bottom (directions v4).jpg"),
             ("Side", "image10.jpeg", "UDB-XL-Side (directions v4).jpg"),
             ("Front", "image11.jpeg", "UDB-XL-Front (directions v4).jpg"),
             ("Back", "image12.jpeg", "UDB-XL-Back (directions v4).jpg")]

XL_NOTES = """One bag. From {src}.
To confirm (the directions disagree with themselves):
- Cut list: 3 x 2" x 29" webbing (bottom long side), but the Bottom step glues 3 longer base pieces 2" x 27".
- Cut list: 2 x 2" x 13" webbing, but the Bottom step glues 5 pieces 13" long (Ultimate Dog Bags2.docx says 7 x 2" x 13").
- Cut list lists "2 x 2" x 60" webbing" twice, plus 3 x 2" x 60" marked at 9".
- Cut list: 2 x 2" x 16" Velcro pile (top side of bag), but the Side step uses a 2" x 17" Velcro pile piece.
- Front and Back steps use 2" x 14", 2" x 30" and 2" x 10" webbing that is not in the cut list.
- Back step "Glue to center of top front of bag" (on the back panel): should it say top back?
- Panels cut 15" x 29", but the diagrams show the panels 27" tall.
- Pocket 9" x 7" in the cut list; the diagram (and Ultimate Dog Bags2.docx) show 7.5".
- Embroidered top vinyl 3" x 13", maybe 4" x 13".
- Sizes still TBD: reflective tape, spandex for the 4 sleeves.
- Diagrams for Belly Band and Bag Finish are not in the directions yet.
- Read as typos: "packet" = pocket, "Glue of hold" = glue or hold.""".format(src=SOURCE)

# ---------------------------------------------------------------- UDB Original (2-bag set)
OG_CUT = [
    ("Webbing", None, None, "Webbing: sizes to be written", None, True),
    ("Vinyl", "1", '3" x 13"', "Ultimate Dog Bag embroidered vinyl for top", None, False),
    ("Velcro", None, None, "Velcro pile: size to be written", None, True),
    ("Parts", "6", '2"', "Buckles", None, False),
    ("Parts", None, None, "Sew-on reflective tape (size to be written)", None, True),
    ("Parts", "1", '2" x 3/4"', "Pink tape for pocket tab", None, False),
]

OG_STEPS = [
    ("Bottom", "Inside of bag", 0, "Mark center each side of bottom piece.", False),
    ("Bottom", "Inside of bag", 0, 'Glue on 3 pieces 2" x 14".', False),
    ("Bottom", "Inside of bag", 1, '1" from back and front of bag, center pieces.', False),
    ("Bottom", "Inside of bag", 1, "Glue the middle one on centered.", False),
    ("Side", "Inside of bag", 0, "To be written.", True),
    ("Side", "Outside of bag", 0, "To be written.", True),
    ("Front", "Inside of bag", 0, "To be written.", True),
    ("Front", "Outside of bag", 0, "To be written.", True),
    ("Back", "Inside of bag", 0, "To be written.", True),
    ("Back", "Outside of bag", 0, "To be written.", True),
]

OG_IMAGES = [("Bottom", "image1.jpeg", None), ("Side", "image2.jpeg", None),
             ("Front", "image3.jpeg", None), ("Back", "image4.jpeg", None)]

OG_NOTES = """Sold as a set of 2 bags. From {src}, where UDB Original is still marked "coming soon".
Only the Bottom (inside) steps are written; Side, Front and Back show only diagrams so far. The cut list is
partial: webbing and Velcro sizes are blank. The directions do not say whether the cut list is for one bag
or for the 2-bag set: confirm before cutting a set.""".format(src=SOURCE)

# ---------------------------------------------------------------- UDB Puppy (coming soon)
PUP_CUT = [("Webbing", None, None, "Cut list to be written", None, True)]
PUP_STEPS = [(s, None, 0, "To be written.", True) for s in ("Bottom", "Side", "Front", "Back")]
PUP_IMAGES = [("Bottom", "image5.jpeg", None), ("Side", "image6.jpeg", None),
              ("Front", "image7.jpeg", None), ("Back", "image8.jpeg", None)]
PUP_NOTES = "Coming soon. {src} has diagrams only; the cut list placeholder is copied from another bag.".format(src=SOURCE)

INSTRUCTIONS = [
    ("XL", "HF-PWR-BAG-001-XL-BD", "UDB XL build directions", XL_NOTES, XL_CUT, XL_STEPS, XL_IMAGES),
    ("OG", "HF-PWR-BAG-001-OG-BD", "UDB Original (2-bag set) build directions", OG_NOTES, OG_CUT, OG_STEPS, OG_IMAGES),
    ("PUP", "HF-PWR-BAG-001-PUP-BD", "UDB Puppy build directions (coming soon)", PUP_NOTES, PUP_CUT, PUP_STEPS, PUP_IMAGES),
]


def _store_image(db, product, path: Path, title: str | None, actor_id) -> MfgFileVersion:
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    root = Path(os.environ.get("MFG_STORAGE_ROOT", "/var/lib/hoodoo/mfg")).resolve()
    key = f"{digest[:2]}/{digest}"
    dest = root / key
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.is_file():
        # Same bytes as the stored version (sha256 key): kept locally so the diagram never waits on Dropbox.
        dest.write_bytes(payload)
        os.chmod(dest, 0o640)
    existing = db.scalar(select(MfgFileVersion).where(MfgFileVersion.sha256 == digest).order_by(MfgFileVersion.uploaded_at))
    if existing is not None:
        return existing
    category = db.scalar(select(MfgFileCategory).where(MfgFileCategory.code == "raster"))
    name = title or path.name
    file_row = MfgFile(category_id=category.id, title=name, description="Build directions diagram (" + SOURCE + ")", created_by=actor_id)
    db.add(file_row)
    db.flush()
    version = MfgFileVersion(file_id=file_row.id, version_number=1, revision_label="1", status="draft", file_role="reference",
                             original_filename=name, storage_key=key, mime_type="image/jpeg", byte_size=len(payload),
                             sha256=digest, uploaded_by=actor_id, notes="Embedded in " + SOURCE)
    db.add(version)
    db.flush()
    if db.scalar(select(MfgProductFile).where(MfgProductFile.product_id == product.id, MfgProductFile.file_id == file_row.id)) is None:
        db.add(MfgProductFile(product_id=product.id, file_id=file_row.id, role="instruction"))
    return version


def run(image_dir: str) -> None:
    images = Path(image_dir)
    with SessionLocal() as db:
        product = db.scalar(select(MfgProduct).where(MfgProduct.code == PRODUCT))
        if product is None:
            sys.exit(f"{PRODUCT} not found")
        actor = db.execute(select(app.models.User.id).where(app.models.User.email == "admin@hoodooak.com")).scalar()
        # option + variants
        option = db.scalar(select(MfgProductOption).where(MfgProductOption.product_id == product.id, MfgProductOption.code == "MODEL"))
        if option is None:
            option = MfgProductOption(product_id=product.id, code="MODEL", name="Model", sort_order=1)
            db.add(option)
            db.flush()
        variants = {}
        for i, (code, label, sku, desc, active) in enumerate(VARIANTS, start=1):
            value = db.scalar(select(MfgProductOptionValue).where(MfgProductOptionValue.option_id == option.id, MfgProductOptionValue.code == code))
            if value is None:
                value = MfgProductOptionValue(option_id=option.id, code=code, label=label, sort_order=i)
                db.add(value)
                db.flush()
            variant = db.scalar(select(MfgProductVariant).where(MfgProductVariant.sku == sku))
            if variant is None:
                variant = MfgProductVariant(product_id=product.id, sku=sku, description=desc, active=active, combination_key=f"MODEL={code}")
                db.add(variant)
                db.flush()
                db.add(MfgVariantOptionValue(variant_id=variant.id, option_id=option.id, option_value_id=value.id))
                db.add(MfgProductAudit(product_id=product.id, actor_id=actor, action="variant_created", detail={"sku": sku, "source": SOURCE}))
                print("variant", sku)
            variants[code] = variant
        # instructions
        for vcode, code, name, notes, cut, steps, imgs in INSTRUCTIONS:
            if db.scalar(select(MfgInstruction).where(MfgInstruction.code == code)) is not None:
                print("exists", code)
                continue
            ins = MfgInstruction(code=code, name=name, kind="assembly", product_id=product.id, variant_id=variants[vcode].id, notes=notes)
            db.add(ins)
            db.flush()
            rev = MfgInstructionRevision(instruction_id=ins.id, revision=1, status="draft")
            db.add(rev)
            db.flush()
            for pos, (cat, qty, size, desc, note, pending) in enumerate(cut, start=1):
                db.add(MfgInstructionCutItem(revision_id=rev.id, position=pos, category=cat, quantity=qty, size=size, description=desc, note=note, pending=pending))
            for pos, (section, group, depth, body, pending) in enumerate(steps, start=1):
                db.add(MfgInstructionStep(revision_id=rev.id, position=pos, title=section, body=body, section=section, group_label=group, depth=depth, pending=pending))
            for pos, (section, filename, title) in enumerate(imgs, start=1):
                version = _store_image(db, product, images / filename, title, actor)
                db.add(MfgInstructionImage(revision_id=rev.id, section=section, position=1, file_version_id=version.id, caption="Diagram: " + section))
            db.add(MfgProductAudit(product_id=product.id, actor_id=actor, action="build_directions_loaded", detail={"instruction": code, "source": SOURCE}))
            print("loaded", code, len(cut), "cut lines,", len(steps), "steps,", len(imgs), "diagrams")
        db.commit()


# ---------------------------------------------------------------- 2026-12-18 update: Original = 2 bags, same size
# Shannon: "both bags same size just straps are different". Body parts are per bag (x2 for the set);
# straps are listed per bag (Bag 1 / Bag 2), sizes not in the directions yet.
OG_SET_CUT = [
    # category, qty, size, description, note, pending, applies_to
    ("Webbing", "3", '2" x 14"', "Webbing (inside bottom)", "From the Bottom step.", False, None),
    ("Webbing", None, None, "Other body webbing: sizes to be written", None, True, None),
    ("Straps: Bag 1", None, None, "Strap webbing for bag 1: sizes to be written", "The two bags differ only in their straps.", True, "Bag 1"),
    ("Straps: Bag 2", None, None, "Strap webbing for bag 2: sizes to be written", "The two bags differ only in their straps.", True, "Bag 2"),
    ("Vinyl", "1", '3" x 13"', "Ultimate Dog Bag embroidered vinyl for top", None, False, None),
    ("Velcro", None, None, "Velcro pile: size to be written", None, True, None),
    ("Parts", "6", '2"', "Buckles", "Buckles sit on the straps: confirm the count is the same for both bags.", False, None),
    ("Parts", None, None, "Sew-on reflective tape (size to be written)", None, True, None),
    ("Parts", "1", '2" x 3/4"', "Pink tape for pocket tab", None, False, None),
]

OG_SET_NOTES = """Sold as a set of 2 bags. Both bags are the same size; only the straps are different (Shannon, 2026-12-18).
Quantities below are per bag; the per-set column doubles them, except strap lines, which belong to one bag.
From {src}, where UDB Original is still marked "coming soon". Only the Bottom (inside) steps are written; Side,
Front and Back show only diagrams so far. Still to be written: body webbing and Velcro sizes, and the strap
webbing for each bag.""".format(src=SOURCE)


def update_original_set() -> None:
    with SessionLocal() as db:
        ins = db.scalar(select(MfgInstruction).where(MfgInstruction.code == "HF-PWR-BAG-001-OG-BD"))
        if ins is None:
            sys.exit("HF-PWR-BAG-001-OG-BD not found")
        if ins.units_per_set:
            print("already a set of", ins.units_per_set)
            return
        rev = db.scalar(select(MfgInstructionRevision).where(MfgInstructionRevision.instruction_id == ins.id).order_by(MfgInstructionRevision.revision.desc()))
        if rev.status != "draft":
            sys.exit("Original directions are approved; open a new revision first")
        for row in db.scalars(select(MfgInstructionCutItem).where(MfgInstructionCutItem.revision_id == rev.id)).all():
            db.delete(row)
        db.flush()
        for pos, (cat, qty, size, desc, note, pending, applies) in enumerate(OG_SET_CUT, start=1):
            db.add(MfgInstructionCutItem(revision_id=rev.id, position=pos, category=cat, quantity=qty, size=size, description=desc, note=note, pending=pending, applies_to=applies))
        ins.units_per_set = 2
        ins.notes = OG_SET_NOTES
        actor = db.execute(select(app.models.User.id).where(app.models.User.email == "admin@hoodooak.com")).scalar()
        db.add(MfgProductAudit(product_id=ins.product_id, actor_id=actor, action="build_directions_updated",
                               detail={"instruction": ins.code, "change": "2-bag set: per-bag and per-set quantities, straps per bag"}))
        db.commit()
        print("updated", ins.code, len(OG_SET_CUT), "cut lines, 2 per set")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--original-set":
        update_original_set()
    else:
        run(sys.argv[1] if len(sys.argv) > 1 else "/tmp/udb-images")
