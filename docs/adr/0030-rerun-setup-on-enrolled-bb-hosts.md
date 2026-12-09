# Rerun setup on bb hosts enrolled in another server

[ADR 0027](0027-rerun-setup-when-bb-is-idle.md) installed `setup-autorun` only on the bb server host, and [ADR 0029](0029-rerun-setup-when-agent-servers-are-idle.md) added Wonderbase hosts. A host that runs bb threads for a server on another machine got neither. Its dotfiles and setup then changed only when someone ran setup by hand. In December 2026, arcane ran threads for beegent's server with dotfiles 39 commits behind. A Pi setting that dotfiles had removed a week earlier was still in place, and a Fable thread compacted at 150K tokens instead of 1M.

`ubuntu.sh` now installs the timer when `HEADLESS=1` and `AGENT_IDE` includes bb, with `BB_SERVER` unset or 0, the same as on a Wonderbase host.

## Checking the right server

Such a host has `bb` on PATH but no local server, so `bb thread list` fails and the ADR 0027 check skips every time. Installing the timer alone would have changed nothing.

The bb host daemon keeps one data directory per enrolled server in `~/.bb-machines/<server>/`, with that server's URL in `config.json` and this host's ID in `host-id`. When any such directory exists, the runner asks each server about this host only: `BB_DATA_DIR=<dir> bb thread list --host <host-id>`. It no longer asks a local server. Threads that run on other hosts don't hold up this host's run, because setup here doesn't restart the bb server or the host daemon. It only replaces the agent CLIs and dotfiles that this host's threads use.

`bb thread list --host` returns an empty list for a host ID the server doesn't know, which would look idle. So the runner first confirms the ID with `bb machine show <host-id>`. If a server can't be reached, or a `host-id` is unreadable, empty or unknown, the check skips without recording an attempt, as in ADR 0027.

An enrolled host also skips when `sudo -n true` fails. Without passwordless sudo, every run would fail its sudo steps, and the setup log watcher would open a diagnostic thread each hour. The server host and Wonderbase hosts keep their ADR 0027 behaviour.

## Consequences

- A host that both runs its own bb server and is enrolled in another one would have its local threads go unchecked. No host is set up that way.
- The idle check counts only agent threads. It doesn't notice a person using the desktop. A run can overwrite dotfile edits that haven't been committed and upgrade packages while a person is logged in, as it already does on the server host.
- macOS hosts that run bb threads (`mac.sh`) still have no rerun. [ADR 0031](0031-rerun-setup-on-macos-bb-hosts.md) adds one.
