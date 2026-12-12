# The work machine reruns the published `ubuntu.sh` at least once every 24 hours

`setup-autorun` checks about every 10 minutes and runs setup when no agent is working. From December 4 to 9, 2026, it counted threads that were waiting on a question as busy, so setup never ran ([ADR 0032](../../../docs/adr/0032-rerun-setup-while-wonderbase-threads-wait-on-a-question.md)).

## Proof

`proof` passes when all of these are true:

- The newest row in `~/.local/state/setup-autorun/runs.tsv` started in the last 24 hours and exited 0. `setup-autorun` writes a row when a run ends, so a run that hangs or is killed has none. Setup exits nonzero when a required step fails.
- That run used the `ubuntu.sh` on `main`, which is the published script, and `~/.local/bin/setup-autorun` is the runner inside it. A run that started before `main` last changed `ubuntu.sh`, or up to 10 minutes after, may have used the version before it.
- `setup-autorun.timer` is enabled and active.
- Wonderbase's state database can be read. When it can't, `setup-autorun` skips every check.

A missing, empty or malformed `runs.tsv` fails. On any failure, `proof` also prints the last 10 skipped checks and the Wonderbase runs that count as busy now. A run that has been busy for days is more likely stuck than working.

The user timer `keep-true-setup-autorun-runs` runs `proof` on the work machine every day at 10:00. It was installed by hand, so setup doesn't manage it. `tests/setup-autorun-contract.sh` covers `proof`.

## Allowed

- Read the journal, the setup logs, `runs.tsv` and Wonderbase's state database.
- Reinstall `~/.local/bin/setup-autorun` from the published `ubuntu.sh`.
- Open pull requests in this repository. It is public, so leave out thread titles and the machine's name ([public evidence rules](../../../docs/agents/public-evidence.md)).

## Ask first

- Merging any pull request.
- Running `ubuntu.sh` by hand.
- Interrupting or cancelling any Wonderbase thread or run.
- Changing Wonderbase.
- Changing `proof` or this file.
