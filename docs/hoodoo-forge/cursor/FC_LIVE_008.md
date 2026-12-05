# Proposed deterministic assignment fc-live-008

Prepared 2026-12-05. Not submitted. Not started. Do not submit this assignment. It names `.forge-scratch/test_fc_live_007.py`, and fc-live-007 never created that file. The compatible follow-up for fc-live-009 is fc-live-010.

It runs only `.forge-scratch/test_fc_live_007.py`, the file fc-live-007 is expected to create. It does not collect any other file in `.forge-scratch`. Assignment text cannot add pytest arguments or change the path.

```json
{
  "id": "fc-live-008",
  "sender": "chatgpt",
  "recipient": "cursor",
  "operation": "scratch_test",
  "text": "Run the approved fc-live-007 scratch test. The host chooses the file, the sandbox, and the checksums."
}
```

The host runs that file as `forge-cursor` with a cleared environment, `bwrap --unshare-net`, a 60 second timeout, and process limits. The pytest runtime is read-only. Production files and secrets are not mounted. The record stores the process exit code, standard output, standard error, pytest counts, duration, and the host-calculated SHA-256 of the module and the test. Other scratch filenames are listed as unexecuted.
