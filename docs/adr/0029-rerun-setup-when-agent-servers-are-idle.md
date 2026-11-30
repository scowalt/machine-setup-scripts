# Rerun setup when every agent server is idle

[ADR 0027](0027-rerun-setup-when-bb-is-idle.md) reran setup only while no bb thread was running, and only a `BB_SERVER=1` host installed the timer. A work machine with `AGENT_IDE=wonderbase` runs its agents in Wonderbase instead. Setup skips bb there, so the rerun was never installed or updated. With bb uninstalled, the runner that was already installed failed to list bb threads and skipped every check, so setup never reran.

`setup-autorun` now checks each agent server it finds on the host. Every server it finds must be idle before setup runs:

- **bb**, when `bb` is on PATH: the same check as ADR 0027.
- **Wonderbase**, when its state database exists (`$T3CODE_HOME/userdata/statev2.sqlite`, `~/.t3` by default, or `SETUP_AUTORUN_WONDERBASE_DB`): no run in `orchestration_v2_projection_runs` may be `queued`, `preparing`, `starting`, `running` or `waiting`. These are the statuses Wonderbase's own recovery index treats as active. `waiting` is a run stopped on a question to the user. Its provider process is still alive, so a setup run would interrupt it.

If a server is present but can't be read, or the runner finds neither server, the check skips. It records no attempt, the same as when bb can't be queried. `ubuntu.sh` installs the timer when `HEADLESS=1` and `AGENT_IDE` includes `wonderbase`. It also still installs the timer on a bb server host as before.

## Why read the database

The `t3` CLI lists one project's threads at a time and has no command to list projects. Reading the projection table read-only (`mode=ro`) through Python's `sqlite3` module gets the whole host in one query, and needs no package that setup doesn't already install. The cost is a dependency on a Wonderbase table name. If Wonderbase renames that table, the query fails and the check skips, so setup stops rerunning. It never runs while agents are busy.

## Consequences

- One stuck `running` or `waiting` run blocks reruns until it ends, the same as a stuck bb thread under ADR 0027. `journalctl --user -u setup-autorun` shows the count.
- Setup doesn't manage the Wonderbase server, so a setup run doesn't restart it. The idle check still applies, because setup replaces agent CLIs and dotfiles that running threads use.
- ADR 0027's other rules still apply: the hourly rerun, recording the attempt before the run, the lock, and replacing files by rename.
