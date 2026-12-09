# Rerun setup on bb hosts enrolled in another server

[ADR 0027](0027-rerun-setup-when-bb-is-idle.md) installed `setup-autorun` only on the bb server host, and [ADR 0029](0029-rerun-setup-when-agent-servers-are-idle.md) added Wonderbase hosts. A host that runs bb threads for a server on another machine got neither. Its dotfiles and setup then changed only when someone ran setup by hand. In December 2026, arcane ran threads for beegent's server with dotfiles 39 commits behind. A Pi setting that dotfiles had removed a week earlier was still in place, and a Fable thread compacted at 150K tokens instead of 1M.

`ubuntu.sh` now installs the timer when `HEADLESS=1` and `AGENT_IDE` includes bb, with `BB_SERVER` unset or 0, the same as on a Wonderbase host.

## Checking the right server

Such a host has `bb` on PATH but no local server, so `bb thread list` fails and the ADR 0027 check skips every time. Installing the timer alone would have changed nothing.

The bb host daemon keeps one data directory per enrolled server in `~/.bb-machines/<server>/`, with that server's URL in `config.json` and this host's ID in `host-id`. When any such directory exists, the runner asks each server about this host only: `BB_DATA_DIR=<dir> bb thread list --host <host-id>`. It no longer asks a local server. Threads that run on other hosts don't hold up this host's run, because setup here doesn't restart the bb server or the host daemon. It only replaces the agent CLIs and dotfiles that this host's threads use.

If a server can't be reached or a `host-id` is empty, the check skips without recording an attempt, as in ADR 0027.

## Consequences

- A host that both runs its own bb server and is enrolled in another one would have its local threads go unchecked. No host is set up that way.
- The idle check counts only agent threads. It doesn't notice a person using the desktop. A run can overwrite dotfile edits that haven't been committed and upgrade packages while a person is logged in, as it already does on the server host.
- Unattended runs need passwordless sudo, as in ADR 0027. Without it, sudo steps fail every hour and the setup log watcher opens a diagnostic thread for each failed run.
- macOS hosts that run bb threads (`mac.sh`) still have no rerun.
