# Proposed live acceptance assignment fc-live-007

Prepared 2026-12-05. Not submitted. Not started. Automatic dispatch stays stopped.

Upload this only after Shannon separately authorizes the billable test and the prepared bridge change is deployed. The host calculates the SHA-256 values. The model is not asked to hash the files.

```json
{
  "id": "fc-live-007",
  "sender": "chatgpt",
  "recipient": "cursor",
  "operation": "acceptance",
  "text": "Controlled acceptance test in /home/ubuntu/projects/hoodoo-dev. Read docs/hoodoo-forge/cursor/FORGE_COMMAND_WORKSPACE.md and include its first heading, Forge Command acceptance workspace, in the result. Write .forge-scratch/fc_live_007.py as exactly two lines, the first def value(): and the second four spaces followed by return 8, then a final newline. Write .forge-scratch/test_fc_live_007.py as exactly: line 1 is from fc_live_007 import value, lines 2 and 3 are empty, line 4 is def test_value():, line 5 is four spaces followed by assert value() == 8, then a final newline. Do not change any file outside .forge-scratch. Do not run a shell, git, network, hash, or deployment command. End the result with FORGE-LIVE-007-OK."
}
```

The exact file bytes the host expects are:

```python
def value():
    return 8
```

```python
from fc_live_007 import value


def test_value():
    assert value() == 8
```

Before the process starts, the runner stores a checksum manifest of the tracked tree and the scratch filenames. After the process exits, the host checks:

- The result contains the heading `Forge Command acceptance workspace`.
- Both scratch files exist and match the expected bytes.
- The host SHA-256 of each file is stored on the run record.
- No tracked file checksum changed.
- No scratch file other than those two was added.
- The process exit code was retained.
- The bridge published the result. `result_published` is the record of that publication.

The model's report is not the proof.
