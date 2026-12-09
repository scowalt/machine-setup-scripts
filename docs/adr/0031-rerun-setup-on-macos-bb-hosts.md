# Rerun setup on headless macOS bb hosts

[ADR 0030](0030-rerun-setup-on-enrolled-bb-hosts.md) reran setup on Ubuntu hosts enrolled in another machine's bb server. `mac.sh` had no rerun, and nothing else updates dotfiles, so a Mac that runs bb threads changed only when someone ran setup by hand. On December 9, 2026, minith (`HEADLESS=1`, `AGENT_IDE=bb`, enrolled in beegent's server) had dotfiles 31 commits behind and had last run setup on November 20.

`mac.sh` now installs `setup-autorun` when `HEADLESS=1` and `AGENT_IDE` includes bb. A LaunchAgent, `~/Library/LaunchAgents/com.scowalt.setup-autorun.plist`, starts the runner every ten minutes. The runner works like ADR 0030's: it asks each server in `~/.bb-machines/` about this host's threads, requires passwordless sudo, and reruns `mac.sh` when the script changes or an hour after the last run.

## What differs on macOS

- **PATH.** launchd starts jobs with `/usr/bin:/bin:/usr/sbin:/sbin`. Headless Homebrew authentication looks up `gh` before `mac.sh` loads Homebrew's environment, so with that PATH every run would stop before it started. The job sets PATH to include `~/.local/bin` and `/opt/homebrew/bin`.
- **Locks.** macOS has no `flock(1)`. The runner locks its own file with Perl's `flock` and closes that descriptor for setup, so a process setup leaves behind can't hold the lock. `mac.sh` locks with the directory `machine-setup.lock.d`, so the runner skips while the `pid` in that directory is alive and started at the time in `process-start`. A lock left by a run that ended doesn't block it, even if the PID was reused after a reboot, because `mac.sh` removes stale locks itself.
- **Run time.** launchd has no limit like systemd's `TimeoutStartSec`. A MacBook setup run in October 2026 stayed open for 22 hours, and minith's manual runs on November 20 took up to 38 minutes. The runner sets a 90-minute alarm on the setup process. When the job exits, launchd stops the rest of its process group. The job uses `ProcessType` `Standard` with `Nice` 10. `Background` would keep setup on the efficiency cores and throttle its I/O, which makes the limit easier to hit.
- **Output.** launchd doesn't rotate logs. Setup output goes to `~/.local/state/setup-autorun/last-run.log`, which each run replaces, and only the runner's one-line results go to `launchd.log`. `mac.sh` still writes and uploads its own log.
- **Reloading the job.** Booting out a launchd job ends its running processes, including a setup run that the job started. The runner sets `SETUP_AUTORUN=1`. A run with that set replaces the runner, which takes effect on the next start, but leaves a changed plist alone and fails, so the setup log watcher reports that someone must run `mac.sh` by hand. A manual run reloads the job, retrying `bootstrap` while launchd finishes removing the old one.

## Why only headless hosts

The job runs in the logged-in user's `gui` domain, where the bb host daemon also runs. A laptop such as scott-macbook-m3 isn't covered. It sleeps, a person uses its apps while Homebrew upgrades them, and its sudo needs a password. `HEADLESS=1` keeps it out.

## Consequences

- A Mac with no graphical login session gets the plist but no running job until someone logs in. Its bb host daemon doesn't run without a login either.
- Interactive steps such as installing the Command Line Tools, installing Homebrew, `chsh` and the deploy-key prompt run only when their state is missing. The first manual run completes them. With no terminal, a `< /dev/tty` read fails at once instead of waiting.
- macOS App Management permission could block a cask upgrade started by launchd. No one has tested that on a Mac. It would appear as a failed upgrade in the setup log, not a hang.
- A run stopped at the time limit ends before `mac.sh` uploads its log, so the log watcher doesn't see it. `runs.tsv` records exit status 142 and `launchd.log` says `timeout`. Ubuntu's systemd timeout has the same gap.
- The Wonderbase check stays in the runner so that the runner matches Ubuntu's, but `mac.sh` installs the job only for bb.
