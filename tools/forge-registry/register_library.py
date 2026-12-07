#!/usr/bin/env python3
"""One-time product library registration through the supported registry API.

Authenticates as the scoped registry identity (role mfg_registry). Never touches the database,
never grants itself anything, and stops on the first conflict.

  allocate     allocate the INTAKE-MFG permanent identifiers from the R004 request (idempotent)
  provisional  import the provisional, planned and asset records (append-only, idempotent)
  reconcile    compare the 83 register records with the registry and print the result
  receipts     write the production receipts (JSON and CSV) to --receipts-dir

--dry-run validates every payload offline and sends nothing.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# Workspace filing categories (stable production UUIDs). PWR follows the existing UPC product, which is filed under DOG.
CATEGORY_FOR_PREFIX = {
    "SKY": "fda201ee-ca56-46a8-b6fb-ef90083b06c7",
    "BAG": "91e4a2f4-e820-4c09-917a-f569ac6257d5",
    "PWR": "ad22aa7a-e6a3-4e9f-8926-0174fa144778",
    "PRT": "31ba63e1-39cb-46b3-9e74-636c7a2b97fb",
    "PRO": "31ba63e1-39cb-46b3-9e74-636c7a2b97fb",
}
INTAKE_FIELDS = ("contract", "intake_id", "name", "classification", "description", "family_key", "legacy_category_id",
                 "legacy_aliases", "work_state", "unresolved_issues")


class Stop(Exception):
    pass


class Api:
    def __init__(self, base: str, username: str, password: str):
        self.base = base.rstrip("/")
        self.token = self._login(username, password)

    def _call(self, method, path, body=None, form=None, auth=True):
        data, headers = None, {}
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if auth:
            headers["Authorization"] = "Bearer " + self.token
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=900) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def _login(self, username, password):
        status, raw = self._call("POST", "/api/auth/token", form={"username": username, "password": password}, auth=False)
        if status != 200:
            raise Stop(f"Sign-in failed ({status})")
        return json.loads(raw)["access_token"]

    def json(self, method, path, body=None):
        status, raw = self._call(method, path, body)
        return status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw.decode(errors="replace"))


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def intake_bodies(request, register_sha):
    bodies = []
    for item in request["allocate_now"]:
        if not item["intake_id"].startswith("INTAKE-MFG"):
            continue  # the apparel items are already allocated from their R003 request
        body = {key: item[key] for key in INTAKE_FIELDS if key in item and item[key] is not None}
        body["contract"] = "R001"
        body["legacy_category_id"] = CATEGORY_FOR_PREFIX[item["classification"]["category"]]
        body["description"] = f"Product library register R001 ({register_sha[:12]})."
        body.setdefault("work_state", "queued")
        bodies.append(body)
    return bodies


def provisional_bodies(request, register, permanent_by_intake):
    revision = int(str(register["revision"]).lstrip("R") or 1)
    items = []
    for row in request["provisional_visible"]:
        items.append((row["ref"], {"register_revision": revision, "record_class": row["registration_class"], "record": row}))
    for row in request["asset_not_product"]:
        family = row.get("attach_to", "").split(" ")[0]
        related = [permanent_by_intake[family]] if family in permanent_by_intake else []
        record = {**row, "related_permanent_ids": related}
        items.append((row["ref"], {"register_revision": revision, "record_class": "ASSET_NOT_PRODUCT", "record": record}))
    return items


def allocations(api):
    status, data = api.json("GET", "/api/mfg/registry/allocations")
    if status != 200:
        raise Stop(f"Could not read allocations ({status})")
    return data["allocations"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("allocate", "provisional", "reconcile", "receipts", "all"))
    parser.add_argument("--register", required=True)
    parser.add_argument("--request", required=True)
    parser.add_argument("--base-url", default="https://www.hoodooak.com")
    parser.add_argument("--username")
    parser.add_argument("--password-file")
    parser.add_argument("--receipts-dir")
    parser.add_argument("--environment", default="production")
    parser.add_argument("--commit", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    register, request = load(args.register), load(args.request)
    register_sha = request["register"]["sha256"]
    bodies = intake_bodies(request, register_sha)
    if args.dry_run:
        for body in bodies:
            print("allocate", body["intake_id"], body["classification"]["category"] + "/" + body["classification"]["product_type"])
        prov = provisional_bodies(request, register, {"INTAKE-APP-0001": "HF-APP-TSH-001"})
        print("provisional", len(prov), "records")
        Path("/tmp/register_library_plan.json").write_text(json.dumps({"allocate": bodies, "provisional": prov}))
        return 0

    password = Path(args.password_file).read_text().strip()
    api = Api(args.base_url, args.username, password)
    steps = ("allocate", "provisional", "reconcile", "receipts") if args.step == "all" else (args.step,)
    try:
        for step in steps:
            if step == "allocate":
                for body in bodies:
                    status, data = api.json("POST", "/api/mfg/registry/allocations", body)
                    if status != 200:
                        raise Stop(f"{body['intake_id']}: HTTP {status} {data}")
                    print("allocated", body["intake_id"], data["permanent_id"])
            elif step == "provisional":
                known = {row["intake_id"]: row["permanent_id"] for row in allocations(api)}
                for ref, body in provisional_bodies(request, register, known):
                    status, data = api.json("PUT", f"/api/mfg/registry/provisional/{ref}", body)
                    if status != 200:
                        raise Stop(f"{ref}: HTTP {status} {data}")
                    print("provisional", ref, "unchanged" if data.get("unchanged") else "imported")
            elif step == "reconcile":
                rows = allocations(api)
                _, prov = api.json("GET", "/api/mfg/registry/provisional")
                by_intake = {row["intake_id"]: row for row in rows}
                legacy = [r for r in register["records"] if r["registration_class"] == "ALREADY_REGISTERED"]
                permanent = [r for r in register["records"] if r["registration_class"] == "PERMANENT_ID"]
                shown = {r["intake_id"] for r in prov["records"]}
                other = [r for r in register["records"] if r["registration_class"] not in ("ALREADY_REGISTERED", "PERMANENT_ID")]
                print("legacy in registry:", sum(r["ref"] in by_intake for r in legacy), "of", len(legacy))
                print("permanent allocated:", sum(r["ref"] in by_intake for r in permanent), "of", len(permanent))
                print("provisional/planned/asset shown:", sum(r["ref"] in shown for r in other), "of", len(other))
                missing = [r["ref"] for r in legacy + permanent if r["ref"] not in by_intake] + [r["ref"] for r in other if r["ref"] not in shown]
                print("total source records:", len(register["records"]), "unreconciled:", missing)
            elif step == "receipts":
                rows = allocations(api)
                out = Path(args.receipts_dir)
                out.mkdir(parents=True, exist_ok=True)
                document = {"environment": args.environment, "website": args.base_url, "commit": args.commit,
                            "register_sha256": register_sha, "allocations": rows}
                (out / "product_id_allocation_production_R001.json").write_text(json.dumps(document, indent=1, default=str))
                with (out / "product_id_allocation_production_R001.csv").open("w", newline="") as handle:
                    writer = csv.writer(handle)
                    writer.writerow(("intake_id", "permanent_id", "product_id", "allocated_at", "environment"))
                    for row in rows:
                        writer.writerow((row["intake_id"], row["permanent_id"], row["product_id"], row.get("allocated_at"), args.environment))
                print("receipts written", len(rows))
    except Stop as exc:
        print("STOP:", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
