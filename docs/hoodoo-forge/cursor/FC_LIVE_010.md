# Proposed deterministic assignment fc-live-010

Prepared 2026-12-05. Not submitted. Not started. This operation does not call a model.

It is the follow-up for fc-live-009. It runs only `.forge-scratch/test_fc_live_009.py`. It does not collect any other file in `.forge-scratch`. Assignment text cannot add pytest arguments or change the path. Do not submit fc-live-008. That older draft still names the fc-live-007 test file, which was never created.

```json
{
  "id": "fc-live-010",
  "sender": "chatgpt",
  "recipient": "cursor",
  "operation": "scratch_test",
  "text": "Run the approved fc-live-009 scratch test. The host chooses the file, the sandbox, and the checksums. The only executed file is .forge-scratch/test_fc_live_009.py."
}
```

The host runs that file as `forge-cursor` with a cleared environment, `bwrap --unshare-net`, a 60 second timeout, and process limits. The pytest runtime is read-only. Production files and secrets are not mounted. The record stores the process exit code, standard output, standard error, pytest counts, duration, and the host-calculated SHA-256 of `.forge-scratch/fc_live_009.py` and `.forge-scratch/test_fc_live_009.py`.
