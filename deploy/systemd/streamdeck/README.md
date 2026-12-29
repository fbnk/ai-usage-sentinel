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
