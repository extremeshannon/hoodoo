"""Versioned folder templates. Names live here so the API and the migration share one source."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Connection

Node = tuple[str, bool, tuple["Node", ...]]


def _children(*nodes: Node) -> tuple[Node, ...]:
    return nodes


def _dir(name: str, *children: Node, required: bool = True) -> Node:
    return (name, required, children)


BRANDING: tuple[Node, ...] = _children(
    _dir("01 - Artwork", _dir("Original Customer Files"), _dir("Vector Artwork"), _dir("Raster Artwork"), _dir("Logos"), _dir("Brand Guidelines"), _dir("Fonts"), _dir("Approved Artwork")),
    _dir("02 - Embroidery", _dir("Native Design Files"), _dir("Machine Stitch Files"), _dir("Thread Color Charts"), _dir("Placement Guides"), _dir("Test Sewouts"), _dir("Approved Designs")),
    _dir("03 - Screen Printing", _dir("Master Designs"), _dir("Color Separations"), _dir("Film Positives"), _dir("Ink Specifications"), _dir("Placement Guides")),
    _dir("04 - Dye Sublimation", _dir("Master Artwork"), _dir("Print Files"), _dir("Color Profiles"), _dir("Panel Artwork"), _dir("Production Layouts")),
    _dir("05 - CLO3D", _dir("Projects"), _dir("Patterns"), _dir("Textures"), _dir("Avatars"), _dir("3D Exports"), _dir("Renders")),
    _dir("06 - Laser Cutting & Engraving"),
    _dir("07 - Embossing & Patches"),
    _dir("08 - Products"),
    _dir("09 - Approvals"),
    _dir("10 - Orders & Projects"),
    _dir("11 - Photography"),
    _dir("99 - Archive"),
)

PRODUCT: tuple[Node, ...] = _children(
    _dir("01 - Product Specifications", _dir("Measurements", required=False), _dir("Construction Notes", required=False)),
    _dir("02 - Artwork & Branding", _dir("Original Artwork"), _dir("Native Design Files"), _dir("Approved Artwork"), _dir("99 - Historical Revisions", required=False)),
    _dir("03 - CLO3D", _dir("Project Files"), _dir("Exports"), _dir("99 - Historical Revisions", required=False)),
    _dir("04 - Patterns", _dir("Master Patterns"), _dir("Graded Patterns"), _dir("99 - Historical Revisions", required=False)),
    _dir("05 - Cutting", _dir("Markers"), _dir("Cut Files"), _dir("99 - Historical Revisions", required=False)),
    _dir("06 - Embroidery", _dir("Machine Production Files"), _dir("Thread Charts"), _dir("Placement Specifications"), _dir("99 - Historical Revisions", required=False)),
    _dir("07 - Screen Printing", _dir("Separations"), _dir("Machine Production Files"), _dir("Placement Specifications"), _dir("99 - Historical Revisions", required=False)),
    _dir("08 - Dye Sublimation", _dir("Print Files"), _dir("Placement Specifications"), _dir("99 - Historical Revisions", required=False)),
    _dir("09 - Embossing & Engraving", _dir("Machine Production Files"), _dir("Placement Specifications"), _dir("99 - Historical Revisions", required=False)),
    _dir("10 - Materials & Components", _dir("Fabric"), _dir("Thread"), _dir("Hardware"), _dir("99 - Historical Revisions", required=False)),
    _dir("11 - Manufacturing Instructions"),
    _dir("12 - Variants", required=False),
    _dir("13 - Equipment & Settings"),
    _dir("14 - Quality Control"),
    _dir("15 - Packaging"),
    _dir("16 - Photography & Marketing"),
    _dir("17 - Costing & Pricing"),
    _dir("18 - Research & Development", required=False),
    _dir("19 - Approved Releases"),
    _dir("99 - Archive"),
)

APPAREL_PRODUCT_MASTER: tuple[Node, ...] = _children(
    _dir("00_Product Specification"),
    _dir("01_Sizing and Grading"),
    _dir("02_Patterns"),
    _dir("03_CLO3D", _dir("Project Files"), _dir("Exports")),
    _dir("04_Artwork"),
    _dir("07_Cutting"),
    _dir("10_Website Assets"),
    _dir("13_Validation"),
)

MASTER: tuple[Node, ...] = _children(
    _dir("01 - Branding"),
    _dir("02 - Products"),
    _dir("03 - Material Library"),
    _dir("04 - Design Library"),
    _dir("05 - Equipment"),
    _dir("06 - Production"),
    _dir("07 - Business"),
    _dir("08 - Marketing"),
    _dir("09 - Templates"),
    _dir("10 - Incoming Files"),
    _dir("99 - Archive"),
)

TEMPLATES = {
    "master": ("Manufacturing root", MASTER),
    "branding_customer": ("Branding customer", BRANDING),
    "product": ("Manufacturing product", PRODUCT),
}


def flattened(nodes: tuple[Node, ...], prefix: str = "") -> list[tuple[str, bool]]:
    rows: list[tuple[str, bool]] = []
    for name, required, children in nodes:
        path = f"{prefix}/{name}" if prefix else name
        rows.append((path, required))
        rows.extend(flattened(children, path))
    return rows


def seed_templates(connection: Connection) -> None:
    for code, (title, nodes) in TEMPLATES.items():
        template_id = connection.execute(
            text(
                """
                INSERT INTO mfg_folder_templates (code, name, version, status)
                VALUES (:code, :name, 1, 'published')
                RETURNING id
                """
            ),
            {"code": code, "name": title},
        ).scalar_one()
        parent_ids: dict[str, object] = {"": None}
        for sort, (path, required) in enumerate(flattened(nodes), start=1):
            parent_path, _, name = path.rpartition("/")
            restricted = name == "17 - Costing & Pricing" or name == "07 - Business"
            protected = name == "19 - Approved Releases"
            directory_id = connection.execute(
                text(
                    """
                    INSERT INTO mfg_folder_template_dirs
                        (template_id, parent_id, name, sort_order, required, cost_restricted, protected_release)
                    VALUES
                        (:template_id, :parent_id, :name, :sort_order, :required, :cost_restricted, :protected_release)
                    RETURNING id
                    """
                ),
                {
                    "template_id": template_id,
                    "parent_id": parent_ids.get(parent_path),
                    "name": name,
                    "sort_order": sort,
                    "required": required,
                    "cost_restricted": restricted,
                    "protected_release": protected,
                },
            ).scalar_one()
            parent_ids[path] = directory_id
