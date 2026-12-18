# Linux systemd user service

Experimental deployment, validated on Ubuntu Server 24.04 with systemd 255. Use a dedicated unprivileged account for continuous operation where possible; avoid accounts with Docker, LXD or administrative privileges. No root collector is required.

## Install

From the repository checkout, as the intended service user:

```sh
umask 077
BASE="$HOME/.local/share/ai-usage-sentinel"
mkdir -p "$BASE" "$HOME/.config/systemd/user"
python3 -m venv "$BASE/venv"
"$BASE/venv/bin/python" -m pip install --no-deps .
install -m 600 deploy/systemd/ai-usage-sentinel.service \
  "$HOME/.config/systemd/user/ai-usage-sentinel.service"
systemctl --user daemon-reload
```

On Ubuntu, the matching python3-venv package may be needed. Install Codex separately from its official distribution. The unit PATH includes ~/.local/bin, /usr/local/bin, /usr/bin and /bin; adjust a local override if needed. Authenticate Codex as this same user, not root. Verify `codex login status` and restrict access to Codex credentials and local state. Exclude credentials from unintended backups.

## Smoke test

```sh
systemd-analyze --user verify "$HOME/.config/systemd/user/ai-usage-sentinel.service"
systemctl --user start ai-usage-sentinel.service
systemctl --user status ai-usage-sentinel.service
"$HOME/.local/share/ai-usage-sentinel/venv/bin/ai-usage-sentinel" status
journalctl --user -u ai-usage-sentinel.service --since "5 minutes ago"
systemctl --user stop ai-usage-sentinel.service
```

Allow at least one poll interval before assessing the result. The unit limits CPU to half a core, memory to 768 MiB and tasks to 128. It uses a private temporary directory and journal output. No inbound listener is required. A non-root user service is not a complete security sandbox.

## Continuous operation (optional)

Only after local validation, use `systemctl --user enable --now ai-usage-sentinel.service`. Operation after logout may require administrator-approved `loginctl enable-linger USER`; this affects the entire user manager, not just this service. Review other user services first. Do not enable lingering automatically.

For custom configuration use a local systemd drop-in replacing ExecStart with the same executable and explicit --config/--state arguments. Use absolute paths or systemd %h expansion, and use matching arguments for CLI status.

Stop and disable with `systemctl --user disable --now ai-usage-sentinel.service`. Remove the installed unit and any project-specific overrides, then daemon-reload if uninstalling. Restore the previous lingering setting only if it was changed for this deployment. Preserve or delete local state intentionally; do not remove shared Codex credentials as part of uninstall.

Persistent authentication renewal and multi-day reliability remain unverified. See the [test report](../../docs/proof-of-concept.md).
