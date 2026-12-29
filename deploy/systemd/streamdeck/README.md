# System-wide Stream Deck deployment

Work in progress. These templates are not a complete installer.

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

No deployment to a live system is performed by adding these files.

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

These templates have not yet been installed or tested as a complete
public deployment.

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
must be tested.

The timer does not require the collector to be running: missing data is
represented as unknown, and failed exports retain the previous file.
The renderer can start before the first export and retries missing USB
devices internally. systemd restarts failed renderer processes after ten
seconds. No collector service is installed or modified by these templates.

Validate the units on the target system before enabling them. Hardware,
sandbox, reboot and permission tests remain pending.

## Installation transaction (development)

The installer remains read-only. Transaction primitives record a durable
JSON-lines journal with intent, created inode and completed content digest.
Completed files can be removed conservatively during a live rollback if
their identity and content still match. Partial writes, interrupted journal
records and ambiguous ownership require manual review; no automatic crash
replay is provided yet. Account creation, service activation and their
recovery are not wired up. Existing accounts must never be deleted by
automatic rollback. The eventual installer must serialize operations,
validate trusted sources and fixed destinations, and report residual
resources. Do not invoke the primitives directly on a live host.
