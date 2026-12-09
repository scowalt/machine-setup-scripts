# Rerun setup while Wonderbase threads wait on a question

[ADR 0029](0029-rerun-setup-when-agent-servers-are-idle.md) skipped setup while any Wonderbase run was `queued`, `preparing`, `starting`, `running` or `waiting`. It assumed a run that asks the user a question becomes `waiting`. Current Wonderbase never stores `waiting` for that. When Claude calls `AskUserQuestion`, Wonderbase adds a pending `user_input` runtime request and leaves the run `running` until someone answers. The question has no timeout. Wonderbase works out "needs input" when it reads the thread (`threadNeedsYou` in wonderbase-app's `packages/contracts/src/workNeedsYou.ts`), so this is how Wonderbase is meant to work, not a bug in it.

On December 9, 2026, the work machine had 34 runs that ADR 0029 counted as busy: 28 `running` and 6 `queued`. 24 of the running runs were stopped on a question, the oldest since December 7, and their Claude transcripts ended at that question. Of the queued runs, 4 were held for a person and 2 waited behind a question. Only 4 runs were working. The count had not reached zero since December 4, so setup didn't run for five days.

## The check

A Wonderbase run now counts as busy when:

- it is `preparing`, `starting`, `running` or `waiting`, and it has no pending runtime request that a person must answer; or
- it is `queued`, nobody holds it (`queueHeld`), and no other run on its thread is active, so it can start now.

A request a person must answer is one that is `pending`, is not `auth_refresh` or `dynamic_tool_call` (Wonderbase answers those itself), and does not have `responseCapability.type` `message` (the run keeps working past that kind). The query links each request to its run through its provider turn and run attempt. These rules are Wonderbase's own: `canStartQueuedRun` for queued runs, and `threadNeedsYou` for requests.

## Why a run waiting on a question can't be harmed

Setup doesn't restart Wonderbase or stop agent processes. It installs new versions of agent CLIs, runtimes and dotfiles next to the old ones. A Claude process stopped on a question isn't running commands. It and its MCP servers keep the binaries they already loaded. When the user answers, the next command uses the new tools, the same as if setup had run between two turns.

## Consequences

- A background command that a thread started before it asked its question can still be running while setup runs. Wonderbase's record of pending background tasks can't tell us, because Claude reports a finished task only after the question is answered. On December 9 every such record for a run stopped on a question was for a command that had already exited.
- An answer that arrives during a setup run resumes the thread during setup. A new message sent to an idle thread has the same race, which ADR 0029 already accepted.
- The query now depends on four Wonderbase tables instead of one. If any changes, the query fails and the check skips, so setup stops rerunning. It never runs while an agent is working.
