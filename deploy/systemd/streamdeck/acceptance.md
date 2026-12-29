# Deployment acceptance procedure

## Existing installation conflict test

Passed on Ubuntu 24.04 with the experimental staging installer at
ef14d0f4902c673e249ca3e88afc8eed6b98380b. The dry run returned 1,
detected existing units, accounts, groups, runtime directory and competing
udev rules. The running renderer's PID and monotonic start timestamp
were unchanged. This is a negative test, not successful installation evidence.

## Clean-system acceptance procedure (hosted CI passed)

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

Guarded staged removal passed hosted Ubuntu CI at 76c94a7 ([deployment run 52587535330](https://github.com/fbnk/ai-usage-sentinel/actions/runs/52587535330)). The corresponding [offline run 52587535328](https://github.com/fbnk/ai-usage-sentinel/actions/runs/52587535328) passed, including 52 rendering/integration tests without skips. These results apply to that exact code revision, not future changes. Automated activation remains unimplemented. Hosted CI does not establish physical USB or reboot behavior. Separate Dell hardware observations are recorded below; the complete disposable VM procedure, including interrupted VM snapshots, is not established by those observations.
Do not claim hardware, sandbox or reboot acceptance beyond the observed evidence.

## Existing installation and upgrade boundary

No in-place upgrade is supported. Do not replace an existing collector virtual
environment, service, account or udev rule to satisfy staging preflight.
Use an isolated test host or disposable VM with exclusive USB passthrough.
After hardware testing, stop the test services, return the device to its
original host and verify the original installation. VM snapshot restoration
is the fallback for test-host cleanup. A production migration requires a
separate reviewed procedure and explicit approval.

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


## Reproducible guarded-uninstall verification (no Dell or lab02)

The deployment workflow .github/workflows/deployment.yml is the isolated
end-to-end path. It provisions a disposable Ubuntu 24.04 GitHub-hosted
runner, creates only synthetic collector state, stages the extension, and
runs guarded removal against the six journal-owned files. It preserves and
checksums the synthetic collector snapshot, foreign test file, install
journal, /etc/passwd and /etc/group. It also verifies modified-file refusal,
successful removal, the durable removed_all record and refusal of a second
apply. The runner is discarded after the job. No Dell, lab02, real provider
credentials or physical USB device are involved.

Two evidence classes must remain distinct:

1. **Simulated/offline unit tests:** python -m unittest discover -s tests -p 'test_streamdeck_uninstall.py' -v. These mock systemctl/udev commands
   and filesystem ownership checks where required. They exercise journal
   parsing, conflict detection, failure journaling and conservative removal
   decisions. They do not prove that systemd loaded/unloaded units or that
   udev accepted a rules reload.
2. **Real systemd deployment test:** run the GitHub Actions
   Stream Deck deployment workflow on its disposable Ubuntu 24.04
   runner. The workflow uses the runner's actual systemd, systemd-sysusers,
   systemd-analyze and udev control commands; it stages actual unit files,
   starts/stops actual services and timer, then invokes the real uninstall
   command. This verifies host-manager interaction in that disposable
   environment, but it does not test physical USB, a Dell-specific sandbox,
   reboot persistence or another host's local rules.

For a local reproduction, use a disposable Ubuntu 24.04 VM with a snapshot
and no production credentials. Follow the workflow's provisioning and
verification steps; never substitute lab02 or the Dell. Snapshot restoration
is cleanup, not evidence that guarded uninstall succeeded. Keep the install
and removal journals as test artifacts until the result has been reviewed.


## Independent Dell hardware acceptance (revision e9205e4)

The independent hardware review reported functional PASS with explicit limits.
The checkout matched e9205e4 exactly.

- Supervisor PID 6891 remained stable through worker PIDs 6897, 7012, 7286
  and 7422; NRestarts=0. Page 2 at 65% was observed after manual wake.
- Journal timestamps 21:44:54 to 21:47:15 show a 141-second retry/reconnect
  window. This is not a direct measurement of USB absence. It is sufficient
  evidence against the original 60-second long-probe concern; a 300-second
  absence was not demonstrated.
- Dark-state behavior is supported by the operator sequence and earlier
  automated tests, but was not independently timed/measured in this review.
- Stop observations were 54 ms with three PIDs gone, and 37 ms with
  MainPID=0 / empty or removed cgroup. USB absence at the exact stop instant
  is not conclusive because the device logo observation is ambiguous.
  Automated stop during retry backoff passed.
- Reboot recovery observed MainPID 712 / worker 900, PrivateNetwork=yes,
  autostart and page 1 at 35%.
- A temporary runtime symlink was not installer-conformant. At the regular
  runtime path, check_runtime passed, DropInPaths was empty, and reconnect
  worker PIDs 3711 then 3717 to 3821 remained stable with NRestarts=0.
- Rollback to the previous virtual environment passed pip check and remained
  disabled. No Dell uninstall was performed.
- lab02 remained stable; its V8.2 checksum was unchanged.
- Physical verification of hardware-rule ACL behavior after removal remains
  outstanding.

The guarded uninstall was independently verified earlier in deployment run
52607236211, job 162788030806, on a disposable Ubuntu runner using real
systemd[1]. A modified file was refused; all 6/6 staged files were removed;
the durable removed_all event was recorded; a second apply was blocked.
Checksums for the foreign file, collector snapshot, install journal,
/etc/passwd and /etc/group remained unchanged. This proves that runner's
systemd/removal path, not Dell-specific USB ACL behavior.

The 300-second USB absence claim, independently measured dark-state interval,
conclusive USB absence at stop, Dell uninstall, and post-removal hardware-rule
ACL behavior are not established by this acceptance record.


## OSS dashboard photo session (revision 9a1a476)

On 29 December 2026, the Dell test host checked out the exact revision
`9a1a476767528b699effc6a09997f3d766d27afd`. A separate root-owned runtime
was installed at the regular venv path; pip check and check_runtime passed.
The 15-key Stream Deck displayed the standard dashboard and both pages of
the supplied multipage configuration using validated synthetic display JSON.
No provider credentials or provider requests were needed for the session.

The [photographs and digital previews](../../../integrations/streamdeck/README.md#dashboard-gallery)
document the dashboard appearance. The photographs used temporary network-isolated
systemd services, not the complete deployment-unit sandbox, and are not an
independent repeat of the physical service, reconnect, reboot or removal tests.
The earlier `e9205e4` acceptance limits remain unchanged.

After the photo session the temporary services were stopped, the previous
Dell runtime was restored (pip check passed), and the regular test units
remained inactive. The device was returned to the existing lab02 installation;
its private renderer checksum was unchanged, both services were active, and
MainPID and NRestarts were stable during a 15-second observation. No production
migration or Dell uninstall was performed.
