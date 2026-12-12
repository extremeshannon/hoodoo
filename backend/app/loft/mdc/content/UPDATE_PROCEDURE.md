# How the Maintenance Development Center is updated

This section is development documentation only. Nothing here activates the operational maintenance system.

## Where the master documentation lives

- **Authoritative source:** GitHub repository `extremeshannon/hoodoo`, folder `backend/app/loft/mdc/content/`.
- `docs/<DOC-ID>.json` — one file per checklist or requirements document (current revision).
- `archive/<DOC-ID>/rev-NNN.json` — frozen copies of earlier revisions (never edited).
- `adsb_library.json` — AD / service bulletin library entries.
- `manufacturers.json` — manufacturer inventory and research coverage.
- `project.json` — project overview, open decisions, outstanding requirements, project revision log.
- **Owner feedback, review statuses and approvals** are stored in the Hoodoo Forge database (tables `mdc_reviews`, `mdc_approvals`), append-only. They are entered on the website, not in files.
- **Dropbox** (`/Loft/Maintenance Development/`) holds Markdown exports for reading and sharing. Dropbox copies are never edited as the master.

## Permanent identifiers

- Document IDs (e.g. `ASC-MX-001`, `HHIO-RG-005`, `MDC-GR-001`) never change.
- Item IDs are `<DOC-ID>-<SECTION>-<NNN>`, e.g. `ASC-MX-001-B-004` = ASC-MX-001, section B, item 4.
- An item ID is never reused or renumbered. A new item gets the next unused number in its section, even if it is placed between existing items.
- A removed item moves to `removed_items` with the revision it was removed in and the reason. It is never deleted.
- A new section gets the next unused letter.

## How the owner asks for a change

Refer to the item ID. Examples:

- "ASC-MX-001-D-009: change to 'Drogue centerline length per UPT Man013 Rev 4'."
- "Remove ASC-MX-003-B-016."
- "Add to ASC-MX-002 section D: 'Snap gate opening and closing under load'."
- "Approve ASC-MX-001 rev 002." (Approvals are recorded by the owner on the website.)

You can also enter feedback on the website: every item, section and document has a **Review** button.

## How Claude applies a change (one revision per batch of changes)

1. If the document's current revision has already been published, copy `docs/<ID>.json` to `archive/<ID>/rev-<current>.json` first.
2. Increase `revision` by one (`001` → `002`), set `status` to `Working draft`, `approval` to `Not approved`.
3. Edit only the items asked for. Keep every other item ID unchanged.
4. Append to `history`: revision, date, who asked, summary, affected item IDs, previous requirement, revised requirement, reason, approval status.
5. Add a matching entry to `project.json` → `revisions` when the change affects several documents.
6. Validate: `python -m app.loft.mdc.validate` (checks JSON, unique IDs, no renumbering against the archive).
7. Commit, push, deploy, then verify the page on forge.hoodooak.com.
8. Re-export the Markdown copy to Dropbox.
9. Leave a **change made** note on every item, section or document that changed, saying what was done and that it is complete: `python -m app.loft.mdc.note <TARGET> "…"`. It shows in that item's thread (green), the Revision History log and search.
10. Fold the owner's pending additions (Add item / Add section) for that document into the JSON with the same IDs when making the revision.
11. Reply on the matching Loft Dev Center item (LFT-…) with what was done.

Approval is per revision. Publishing a new revision clears the approval shown for the document until the owner approves the new revision. Earlier approvals stay in the log.

## How ChatGPT contributes

ChatGPT cannot write to the repository directly. To avoid competing versions:

1. ChatGPT writes a **change request** in this format and the owner saves it in Dropbox `/Loft/Maintenance Development/00 Project Overview/Change Requests/` (or pastes it to Claude):

```
CHANGE REQUEST
Document: ASC-MX-001 (current rev 001)
Requested by: Shannon Jardine   Date: YYYY-MM-DD
Changes:
- CHANGE ASC-MX-001-D-009 FROM "Manufacturer-specified centerline calibration" TO "..." REASON: ...
- ADD to section D: "..." REASON: ...
- REMOVE ASC-MX-001-B-016 REASON: ...
References: (manufacturer document, number, revision, URL)
```

2. Claude applies it using the steps above and reports the new revision.
3. ChatGPT should work from the current Markdown export (Dropbox or the **Markdown** button on each page), never from an old copy.

## AD/SB research rules

- Use official manufacturer and regulatory sources. Keep the source URL.
- Never invent bulletin numbers, dates, applicability or required actions.
- `research_status` must say exactly what was checked: `Verified against …`, `Indexed from … (title/date only)`, or `Unverified`.
- Record the real regulatory basis. A manufacturer bulletin is not FAA-mandated unless an FAA AD says so.
