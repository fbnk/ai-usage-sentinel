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
