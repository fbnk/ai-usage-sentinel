# System-wide Stream Deck deployment

Experimental staging installer. Automated activation is not implemented. Guarded staged-file removal is available. Do not use on a production host before the target-system acceptance tests.

## Account model

The existing dedicated collector account, ai-sentinel, owns its private
state and credentials. The optional renderer runs as ai-streamdeck, with
primary group ai-usage-streamdeck and supplementary group ai-usage-display.

The exporter runs as ai-sentinel with effective group ai-usage-display.
Its runtime directory must be owned by ai-sentinel:ai-usage-display with
mode 0750; exported files use mode 0640. The renderer must not be able to
write to this directory or read private collector state.

The accounts.conf template is intended for systemd-sysusers. Before applying
it, the installer must validate existing accounts and groups, including
the collector identity, renderer primary group, non-login shell, home,
supplementary memberships and unexpected members of the dedicated groups.
Existing incompatible identities must cause an abort, not automatic changes.
The template alone does not enforce these preconditions.

The installer must record which resources it creates. Uninstallation must
not delete pre-existing accounts, groups, credentials or collector data.
Account removal is not part of this template.

No deployment to a live system is performed by adding these files. The explicit staging command below provisions the dedicated renderer identities.

## USB permissions

The supplied 70-ai-usage-sentinel-streamdeck.rules template targets only
USB vendor/product ID 0fd9:00a5, tested with the 15-key Scissor Keys device.
Both USB device nodes and associated hidraw nodes receive group
ai-usage-streamdeck and mode 0660. No serial number or physical port is
hardcoded. Other product IDs are not enabled by this template.

The installer must validate the dedicated group before installing the rule,
check for conflicting existing rules, and reload udev rules. Reconnecting
the device applies the new rules without a broad system-wide trigger.
Existing conflicting rules must not be silently replaced.

Effective permissions depend on the complete host udev configuration,
including other rules and ACLs. The template is not an exclusive-access
guarantee. Verify actual device ownership, mode and ACLs after reconnect,
and verify access as the renderer account. Do not remove unrelated host
rules or ACLs automatically. The renderer service also needs a separate
systemd device policy; udev permissions do not override that policy.

Staging and guarded removal passed disposable Ubuntu CI. Independent Dell hardware testing demonstrated functional USB access; post-removal hardware-rule ACL behavior and target-host permission verification remain outstanding.

## Service templates

These units assume a system-wide collector installation under
/opt/ai-usage-sentinel, with HOME=/var/lib/ai-usage-sentinel and the
default collector snapshot location. The installer must validate these
assumptions, the installed entry points and the root-owned configuration
before enabling services. Non-default collector paths are not supported
by these templates without adaptation.

The exporter timer runs every 15 seconds (with one second timer accuracy).
The exporter has a read-only system filesystem except its managed runtime
directory and private temporary directory. The default Codex credential
directory is masked. The renderer cannot access the collector home and
has a read-only system filesystem and private temporary directory.
Both services use private network namespaces and restricted socket families.
This does not constitute isolation from every possible local Unix socket.

The renderer deliberately does not use PrivateDevices because it requires
physical USB access. DevicePolicy=closed allows USB and hidraw character
device classes; the udev group permissions provide the narrower device
identity restriction. The device policy alone is not model-specific.
The installer must verify effective device access and absence of unexpected
group memberships or ACL grants. AF_NETLINK is retained for local device
discovery. Compatibility with the actual HID backend under this sandbox
must be verified on each target host. See the [Dell acceptance record](acceptance.md)
for the observed behavior and its limits.

The timer does not require the collector to be running: missing data is
represented as unknown, and failed exports retain the previous file.
The renderer can start before the first export and retries missing USB
devices internally. systemd restarts failed renderer processes after ten
seconds. No collector service is installed or modified by these templates.

Validate the units on the target system before enabling them. Independent Dell hardware, sandbox and reboot observations are recorded in
[acceptance.md](acceptance.md) at `e9205e4`, with explicit limitations.
They do not replace target-host hardware, sandbox, reboot and permission checks.

## Installation transaction (development)

The default mode and `--dry-run` do not write files, create accounts, reload
udev or start services. Preflight rejects existing destination files, units,
drop-ins, dedicated renderer identities, journal and runtime directory.
It requires a running systemd, the existing system-wide collector installation,
both installed entry points, trusted deployment sources and root-owned,
non-group/world-writable destination directories. Potential matching udev rules
are reported conservatively; this is not exhaustive detection of all rules.
Do not weaken the checks or delete existing resources just to get a pass.

Before running either mode, review the exact checkout and place it in a trusted,
root-owned directory hierarchy, including all Python modules and templates.
Never run a user-writable checkout as root. The installer expects existing
`/etc/ai-usage-sentinel` and `/etc/sysusers.d` directories; if absent, review
and provision them independently as root before rerunning preflight.

From that trusted checkout:

```sh
sudo python3 -B deploy/systemd/streamdeck/install.py --dry-run
```

A successful dry-run is not a hardware or sandbox test. After review, the
experimental `--apply` mode acquires an exclusive installer lock, rechecks
preflight, writes the fixed set of files without replacing existing entries,
provisions dedicated accounts, verifies account memberships and systemd units,
and reloads systemd and udev. It does **not** enable or start any units or
trigger USB devices. The device must be reconnected and its effective
permissions and sandbox compatibility verified separately.

```sh
sudo python3 deploy/systemd/streamdeck/install.py --apply
```

The durable journal at `/var/lib/ai-usage-sentinel-streamdeck-install.jsonl`
records intended operations, newly created inode identities, completed file
digests and modes, account provisioning and rollback outcomes. Completed files
are removed conservatively during a live failure if their inode, mode, link
count and content still match. Accounts and groups are deliberately never
removed automatically, even if created by this invocation. Partial writes,
interrupted journal records and ambiguous ownership require manual review.
A failed or interrupted installation may leave accounts, files, a journal
and changed manager/rule caches. Do not rerun or delete the journal blindly;
review all residual resources and existing host configuration. No automatic
crash replay, upgrade, or service activation is provided. See acceptance.md for guarded staged-file removal.

Disposable Ubuntu CI exercises real staging, systemd export and guarded removal. The separate Dell hardware acceptance reported functional PASS with limitations; target-host device permissions, sandbox and reboot still require verification. The offline tests exercise exclusive
file creation, journal ordering, conservative rollback and mocked staging
without creating host accounts or changing host services.

The entire venv must be root-owned and not group/world writable, including
packages, modules, metadata, executables and directories. System site-packages
must be disabled. The supported Ubuntu venv uses `home = /usr/bin` in its
root pyvenv.cfg, with no duplicate settings or interpreter-side pyvenv.cfg.
Internal venv links and trusted system Python interpreter
links are supported; external package links are rejected. The operator must
also trust the OS Python standard library, native libraries, installed package
contents and any import hooks or .pth files. Ownership checks are not a package
integrity audit. No permissions are automatically repaired.
