# Deployment acceptance procedure

## Existing installation conflict test

Passed on Ubuntu 24.04 with the experimental staging installer at
ef14d0f4902c673e249ca3e88afc8eed6b98380b. The dry run returned 1,
detected existing units, accounts, groups, runtime directory and competing
udev rules. The running renderer's PID and monotonic start timestamp
were unchanged. This is a negative test, not successful installation evidence.

## Clean-system acceptance (pending)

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

Automated activation and uninstall remain separate implementation tasks.
Do not claim hardware, sandbox or reboot acceptance until observed.
