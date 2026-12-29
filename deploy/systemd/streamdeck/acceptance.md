# Deployment acceptance procedure

## Existing installation conflict test

Passed on Ubuntu 24.04 with the experimental staging installer at
ef14d0f4902c673e249ca3e88afc8eed6b98380b. The dry run returned 1,
detected existing units, accounts, groups, runtime directory and competing
udev rules. The running renderer's PID and monotonic start timestamp
were unchanged. This is a negative test, not successful installation evidence.

## Clean-system acceptance (hosted CI passed; physical tests pending)

Use a disposable Ubuntu 24.04 VM with systemd and a VM snapshot before
testing. Do not reuse a production collector or its credentials.

1. Provision the documented dedicated collector identity and root-owned
   installation hierarchy. Install the exact candidate with its streamdeck
   extra. Use synthetic valid collector state, not provider credentials.
2. Provision the required root-owned configuration directories if absent.
   Inspect competing udev rules; do not remove host rules to bypass checks.
3. Run the installer dry run from a reviewed root-owned checkout.
   Require exit 0 and no account, target-file or journal creation.
4. Run --apply. Require a staged journal, correct file ownership and
   permissions, expected account memberships, successful unit verification,
   and no enabled or running extension units.
5. Repeat --apply. Require refusal without changes.
6. Start the exporter manually. Verify the projected JSON against the
   synthetic source and verify the renderer can read but cannot write it.
   Verify the renderer cannot read the private source or credential directory.
7. Start the timer and renderer. Verify missing-device retry without a
   process restart. Verify effective sandbox properties and logs.
8. With a supported USB device passed through exclusively to the VM,
   verify effective USB and hidraw permissions, rendering, controls,
   disconnect/reconnect and recovery after reboot with units enabled.
9. Test malformed source, stale data and interrupted staging in separate
   VM snapshots. Record residual resources and journal entries.
10. Restore the VM snapshot. This is test cleanup, not an uninstall test.

Guarded staged removal passed hosted Ubuntu CI at 976120b (run 52577460768). Automated activation remains unimplemented. Steps involving physical USB, reboot and interrupted VM snapshots remain pending.
Do not claim hardware, sandbox or reboot acceptance until observed.

## Guarded staged removal and recovery

Execute only from a trusted root-owned checkout, with non-writable
root-owned ancestors. Use `sudo python3 -B uninstall.py` in this
directory for the read-only journal plan. Explicit `--apply` requires
all three units to be inactive and disabled (or static). It removes
only the six unchanged staged files identified by the installation
journal, not accounts, groups, dependencies, runtime data, collector
state, credentials or unrelated files. It does not stop or disable units.

Preserve both /var/lib/ai-usage-sentinel-streamdeck-install.jsonl and
/var/lib/ai-usage-sentinel-streamdeck-removal.jsonl. An existing removal
journal deliberately blocks another apply, even if the previous
attempt stopped during preflight. Do not delete it to bypass the guard.
Review the actual remaining files, recorded inode/digest/mode,
remove_intent and removed events, and manager reload status.
An intent without completion is ambiguous after interruption.
A reload failure requires manual manager-state review; do not assume
that removing files has unloaded their definitions or revoked existing
USB device permissions. No automatic recovery or account deletion is
provided. Reinstallation requires separate operator review.

This is not an atomic transaction. Root-owned directories and the
shared installer lock exclude ordinary unprivileged writers and
cooperating installers, not independent privileged processes.
The operator must exclude concurrent root changes and service activation
throughout removal. A residual check-to-unlink race remains.

## Regression and Quality Gate IV checklist

- Offline Python matrix and rendering tests at the exact candidate SHA.
- Disposable Ubuntu deployment, synthetic export, permission boundaries,
  inactive staging, guarded removal and preservation checks.
- Journal parser and deterministic failure injection, including real
  durable result files (system commands and removal failures simulated).
- Independent review of privilege boundaries, path ownership, recovery,
  provider isolation, configuration and USB reconnect behavior.
- Physical USB service sandbox and reboot acceptance remain separate;
  do not claim that hosted CI validates them.
