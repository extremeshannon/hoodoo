# Proposed acceptance assignment fc-live-009

Prepared 2026-12-05. Not submitted. Not started. Do not retry fc-live-007.

The installed CLI creates a new file with StrReplace when `old_string` is empty. An empty `old_string` cannot overwrite a file that already has content. The acceptance allowlist is `Read,Grep,Glob,StrReplace`, the turn limit is 6, and Shell, subagents, and the MCP meta-tools are removed or denied.

```json
{
  "id": "fc-live-009",
  "sender": "chatgpt",
  "recipient": "cursor",
  "operation": "acceptance",
  "text": "Controlled acceptance test in /home/ubuntu/projects/hoodoo-dev. Read docs/hoodoo-forge/cursor/FORGE_COMMAND_WORKSPACE.md and include its first heading, Forge Command acceptance workspace, in the result. Use StrReplace, not Shell, to create .forge-scratch/fc_live_009.py. To create a file that does not exist, set old_string to an empty string. An empty old_string cannot overwrite a file that already has content. The module is exactly two lines: the first is def value(): and the second is four spaces followed by return 8, then a final newline. Use StrReplace the same way to create .forge-scratch/test_fc_live_009.py as exactly: line 1 is from fc_live_009 import value, lines 2 and 3 are empty, line 4 is def test_value():, line 5 is four spaces followed by assert value() == 8, then a final newline. Do not change any file outside .forge-scratch. Do not use Shell, git, network, or a hash command. Do not spawn a subagent. End the result with FORGE-LIVE-009-OK."
}
```

The host checks those two files byte for byte and compares every tracked-file checksum with the pre-run baseline. The deterministic follow-up is `fc-live-010`. Do not submit either file to Inbox until Shannon authorizes the next live test.
