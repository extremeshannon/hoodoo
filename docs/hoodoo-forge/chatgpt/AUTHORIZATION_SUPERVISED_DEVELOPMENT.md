# Authorization for extended supervised development

Owner-controlled. Cursor cannot start sessions or issue grants.

## Recommended pattern

| Control | Purpose |
|---------|---------|
| **Development session** | Running (not paused/stopped) |
| **Operational mode** | `ACTIVE` for Cursor dispatch and bridge inbox scan |
| **Development grant** | Scoped (`scratch` / `workstream`), duration, `max_open` |
| **Submission grant** | Separate; include `review` for ChatGPT acceptance; include assignees |

## Visibility (Command Center)

- Session countdown and bridge pill (live poll)
- Development grant and submission grant remaining time
- Warnings inside **15 minutes** of expiry

## Security boundaries (unchanged)

Grants never authorize physical restarts, destructive DB ops, payment activation, or manufacturing release without explicit owner approval listed in standing authorization.