# CLAUDE.md

This file provides guidance to AI coding agents working with code in this repository.

## Repository Overview

This repository contains idempotent machine setup scripts for automating the configuration of fresh development environments across different operating systems. The scripts are designed to be run multiple times safely and install a consistent set of development tools.

## Agent skills

### Issue tracker

Track issues and specs in GitHub Issues for scowalt/machine-setup-scripts.
Before creating, reading, or updating tickets, read `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage roles.
Before triaging, read `docs/agents/triage-labels.md`.

### Domain docs

Single-context: root `GLOSSARY.md` and `docs/adr/`.
Before exploring domain behavior, read `docs/agents/domain.md`.

## Documentation boundaries

Domain vocabulary lives in [GLOSSARY.md](GLOSSARY.md). Skills now read and write only `GLOSSARY.md` / `GLOSSARY-MAP.md`. For older domain documents, migrate with `git mv CONTEXT.md GLOSSARY.md` and, if present, `git mv CONTEXT-MAP.md GLOSSARY-MAP.md`; likewise use `git mv CONTEXT-FORMAT.md GLOSSARY-FORMAT.md` for a convention-specific format helper.

Keep `README.md` a short, first-person introduction for humans: Scott's motivation, representative capabilities, compact commands for all six platforms, and the opinionated-script/interruption warning. Prefer a few hundred words; it is not an operator manual, exhaustive inventory, implementation spec, or change log. Routine tool changes belong in code and behavioral tests, not new README sections or prose-enforcing assertions.

Record only consequential, non-obvious trade-offs in concise [ADRs](docs/adr/), grounded in existing evidence; discard repetitive mechanics rather than relocating the README into replacement manuals. Preserve incident/research records and their uncertainty. When removing documentation, repair active agent pointers to current code, contracts, or decision records rather than leaving references to vanished sections.

Before publishing machine investigations, log excerpts or incident records, follow [public evidence boundaries](docs/agents/public-evidence.md). Public records retain technical findings with synthetic role labels; exact machine inventory and evidence-location mappings stay private.

## BB integration policy

For BB server maintenance, machine preparation and plugin refresh, follow [ADR 0022](docs/adr/0022-delegate-bb-trust-to-native-tools.md): trust the configured BB installation and native tools, remove setup-added identity/security gates, and prefer substantially simpler functional integration. This supersedes BB-specific trust mandates in older instructions, plans, decisions and tests, including the generic verification rules below. Preserve management scope, credentials/data, operational failure reporting and the audited fixture/no-live-rollout boundaries. Other tools' security policies are unchanged.

## File verification

Outside the BB exception above, existing Unix regular-file group write is accepted across setup verification under [ADR 0018](docs/adr/0018-accept-existing-file-group-write.md). This supersedes narrower file group-write restrictions below and in older decisions: accept the group-write bit without chmod, group-exclusivity proofs or component allowlists. Preserve independent ownership, world-write, confidentiality, type/link, content and snapshot checks; keep new private files private. Directory and native Windows ACL policies are unchanged. The [file-gate inventory and validation](docs/research/2026-10-23-file-group-write-verification.md) identify affected helpers and regressions.

## Directory trust

Outside the BB exception above, before changing directory permissions, ancestor checks, mixed file/directory validators or permission repair, read [ADR 0012](docs/adr/0012-accept-account-owned-ordinary-directories.md) and the [active-gate inventory](docs/research/2026-10-07-directory-trust-integration.md). Eligible real ordinary directories owned by the configured non-root account accept existing group write across all Unix components and authorized ancestors, without directory privacy proofs or permission normalization. Preserve world/foreign/root-system, file, link, artifact and identity safeguards. Accepted-mode/UID/GID changes still invalidate snapshots. Explicit Pi profile/direct credential boundaries and private transactions remain distinct from ordinary config/service/data ancestors. Native Windows ACL policy is unchanged. Existing service-account group-access tampering is an accepted risk, not proof of isolation or new lifecycle authority.

## Ordinary setup and fixture containment

The non-disruptive default is rolled back: all six ordinary entry points provision/update without a maintenance switch and can interrupt ongoing work. Preserve pre-existing recovery/platform gates and component-scoped deferrals; trust gates follow the BB exception above and other components' existing policies. Keep data-only dotenv policy in `lib/setup-policy.{bash,ps1}` and regenerate with `tools/embed-setup-policy.py`; literal credentials and controlled unsupported-syntax failures remain required. For scheduling/default/log-path changes, read [the rollback scope and evidence](docs/research/2026-09-30-setup-rollback.md). The earlier non-disruptive plan is historical, not current policy. Never run live setup to validate development changes.

For any behavioral fixture execution or source-loader change, read `docs/research/2026-09-29-fixture-execution-audit.md` and the linked incident record first. Use its sanitized `env -i` runner with explicit existing tools, mandatory kernel filter/self-test, private stdio/roots and sequential suites. Definitions-only imports and mocks precede intentional helper/caller execution; never source or evaluate a stripped whole setup file. Copy native fixture runtimes rather than link writable prefixes to real installations. If containment/preflight fails or a real effect appears, stop and report—no uncontained fallback. Run the setup-default and extraction/containment contracts plus the audited affected matrix. Keep incident uncertainty, optional skips and native-platform/continuity limitations explicit; passing offline fixtures is not rollout evidence.

## Key Scripts

- **mac.sh** - macOS setup using Homebrew. For CLT/bootstrap or caller changes, read [the operation-results decision](docs/adr/0007-use-operation-results-instead-of-clt-compatibility-gates.md), `install_xcode_cli_tools`, `run_setup_tasks` and `tests/test_macos_clt.py`. Attempt ordinary work without a compiler/SDK compatibility gate or automatic repair of existing CLT; preserve first-time bootstrap and existing toolchain selection. Actual operation and required-result failures stay nonzero through unrelated work, reboot reporting and log finalization; retain ownership, credential and transaction safeguards. Run CLT, Homebrew-result, reliability, reboot, weekly and affected caller contracts through the audited contained runner. Native Apple behavior requires separately authorized Mac evidence; never run live updates to validate a change.
- **macOS headless Homebrew authentication** - Before changing credential gating or probe supervision, read [the macOS workstation wait evidence and agreed boundaries](docs/research/2026-10-13-macos-workstation-homebrew-keychain-wait.md) and `tests/test_macos_headless_homebrew.py`. Validate through the audited runner; native Keychain/GUI behavior requires separate rollout evidence.
- **bb on headed machines** - BB installation is manual because the owner uses a custom desktop fork, except on macOS: `install_desktop_forks` in `mac.sh` installs the owner's `scowalt/bb` and `scowalt/omacal` forks on Apple Silicon unless exact `HEADLESS=1` is effective. It fills an empty slot only, installing nothing when `/Applications` or `~/Applications` already has an entry of that name, and never replaces, repairs, discovers, verifies or updates a copy because both applications update themselves. The retired verified installer stays retired on all six platforms, and Ubuntu, Bazzite, Pi, WSL and Windows add no desktop installer. Preparation and Ubuntu server installers skip before inspecting or mutating BB unless exact `HEADLESS=1` is effective. Preserve existing desktop/CLI/server copies, services, credentials, links, menu entries and recovery state without desktop discovery, validation, cleanup or migration. Independent local-server plugin refresh remains managed under the BB integration policy above. Before changing this boundary, read [the macOS fork decision](docs/adr/0023-install-owner-desktop-forks-on-headed-macs.md), [the owner-management decision](docs/adr/0017-leave-bb-desktop-owner-managed.md), `tests/test_desktop_forks.py` and `tests/test_bb_desktop{,_callers,_preservation}.py`. Run `bash tests/bb-desktop-contract.sh`, `bash tests/desktop-forks-contract.sh` and affected BB/headless/reliability caller contracts through the audited contained runner; never execute BB, OmaCal or live setup for validation.
- **Ubuntu bb server** - Exact `HEADLESS=1` plus `BB_SERVER=1` opts native Ubuntu into a stable independent bb main server; no hostname allowlist. The package is the owner fork's latest `bb-app` release under [ADR 0024](docs/adr/0024-install-bb-app-from-the-owner-fork.md). Unset/0 preserves installation/lifecycle state; local plugin refresh remains independent. Apply the BB integration policy above when simplifying `setup_bb_server`, `bb_unit_preflight`, `bb_config_merge_native`, `bb_write_bb_guard` and `bb_restore_bb_services` in `ubuntu.sh`. Preserve provider credentials, npm policy, bb data, existing environment/TMPDIR customizations, native configuration precedence and unrelated routes. Keep stopped updates, native config locks and readiness-gated foreground Serve at the saved endpoint. Ordinary maintenance restarts automatically and checks readiness; retirement inventories and manual startup checkpoints are not prerequisites. Preserve best-effort service restoration without erasing failures, plugin-refresh readiness deferral and final logging. Run the BB server, diagnostics and affected caller contracts through the audited sequential runner, replacing superseded security-refusal assertions with functional coverage. Native boot, browser/WebSocket, execution and provider readiness remain separate rollout evidence.
- **Idle-agent setup rerun** - `BB_SERVER=1`, or `HEADLESS=1` with `AGENT_IDE` including `wonderbase` or bb, installs `setup-autorun`, a user timer that reruns the published `ubuntu.sh` whenever no bb thread or Wonderbase run is active. On a host enrolled in another machine's bb server, it asks each server in `~/.bb-machines/` about this host's threads ([ADR 0027](docs/adr/0027-rerun-setup-when-bb-is-idle.md), [ADR 0029](docs/adr/0029-rerun-setup-when-agent-servers-are-idle.md), [ADR 0030](docs/adr/0030-rerun-setup-on-enrolled-bb-hosts.md)). A Wonderbase run waiting on a question to the user, or queued behind one, is not active ([ADR 0032](docs/adr/0032-rerun-setup-while-wonderbase-threads-wait-on-a-question.md)). `setup_autorun_file` in `ubuntu.sh` embeds the runner and units. On macOS, `HEADLESS=1` with bb in `AGENT_IDE` installs the same check as a LaunchAgent that reruns `mac.sh` ([ADR 0031](docs/adr/0031-rerun-setup-on-macos-bb-hosts.md)); `setup_autorun_file` in `mac.sh` embeds its runner and plist. A daily check on the work machine opens a repair thread when setup stops rerunning there ([outcome](.agents/outcomes/setup-autorun-runs/OUTCOME.md)); its `proof` reads `runs.tsv` and the runner embedded in `ubuntu.sh`, and copies the runner's Wonderbase query, so change them together. Run `bash tests/setup-autorun-contract.sh` through the audited runner.
- **Setup log watcher** - The bb server host runs bb automation `auto_kskfy0--uso` (project `proj_cb6sbrbmxg`), which polls the setup-log collector and opens diagnostic threads. Its files live in scowalt/mission-control `ops/setup-log-watch`: the automation runs `run.sh`, which extracts `origin/main` of the `~/Code` checkout into `~/.local/share/setup-log-watch/src/ops/setup-log-watch/` (`watcher.py`, `config.json`) on every tick. The dedupe state stays at `~/.local/state/machine-setup-log-watch/state.sqlite3`; never recreate it, or threads repeat. After a successful `HEADLESS=1 BB_SERVER=1` run, `check_setup_log_watcher` only warns, per missing piece: the files, the state, config paths (`secrets_cli`, `bb_fallback`, `heartbeat_cli`, `skill`) and the enabled automation. It never installs, copies or reads a secret. To move the watcher, clone scowalt/mission-control to `~/Code` on the new host, install the alerts heartbeat script at the `heartbeat_cli` path (`~/srv/bin/alerts-heartbeat`), copy the state directory (700 dir, 600 file) and follow `ops/setup-log-watch` there for the secrets wrapper and config paths. Its fixtures are in `tests/bb-server-contract.sh`.
- **BB machine preparation** - Exact `HEADLESS=1` enables a separate setup-owned npm copy of the owner fork's latest `bb-app` release ([ADR 0024](docs/adr/0024-install-bb-app-from-the-owner-fork.md)) for later manual enrollment on supported native personal/work machines. Windows/WSL keep their early headless rejection and leave BB installation manual. Keep shared helpers identical. Apply the BB integration policy above; preserve existing server/enrollment state and services even without `BB_SERVER=1`, and defer known roles without claiming readiness. Keep preparation independent of Pi gates, pin effective npm config paths before changing prefix, preserve native policy precedence and shared Node, and aggregate failures. Converge setup's separate copy without changing unrelated services/projects or shadowing unmanaged commands. No BB lifecycle, pairing, provider auth or Tailscale commands in this path. Run `bash tests/bb-machine-preparation-contract.sh` plus affected BB server, reliability, runtime and headless contracts with temporary extracted fixtures only. For role/enrollment changes, read [the preparation decision](docs/adr/0003-separate-bb-preparation-from-enrollment.md), `setup_bb_machine` and its helpers in `ubuntu.sh`, and the upstream [enrollment instructions](https://github.com/get-bb/bb/blob/main/docs/multiple-devices.md).
- **BB plugin refresh** - Use a thin integration around native `bb plugin update --all --yes` under the BB integration policy above. Before changing caller behavior, consult `docs/plans/2026-10-01-bb-plugin-refresh.md` for retained operation scope and `docs/research/2026-10-09-bb-plugin-refresh-045-contract.md` for historical native-CLI evidence, not superseded trust requirements. Accept native CLI exit semantics, including zero-exit skips/rollbacks; report command completion rather than verified plugin readiness. Keep local-server targeting, functional availability/readiness, bounded execution and failure aggregation through log finalization. Keep shared helpers and standalone embeddings synchronized using `tools/embed-bb-plugin-refresh.py`, updating the embedding layout if simplification removes the Python helper. Refresh remains independent of Pi/preparation and Ubuntu lifecycle opt-out; stopped/safe-mode deferrals never erase failures or start BB. Native BB owns source selection, pins, disabled state and rollback; setup never edits plugin stores. Run functional refresh and affected caller contracts through mandatory audited containment with inert external effects. Native execution is separately authorized rollout work.
- **ubuntu.sh** - Ubuntu Linux setup with user management
- **win.ps1** - Windows setup using WinGet and PowerShell
- **wsl.sh** - Windows Subsystem for Linux setup
- **pi.sh** - Raspberry Pi specific setup with ARM optimizations
- **bazzite.sh** - Bazzite OS setup using Homebrew (Lenovo Legion Go)

## Common Development Tasks

### Running Setup Scripts Locally

These commands provision/update normally and can interrupt active work. Arrange an appropriate window before running them. Never run live setup to validate a code change.

```bash
# macOS
./mac.sh

# Ubuntu/WSL/Pi/Bazzite
sudo ./ubuntu.sh  # or ./wsl.sh, ./pi.sh, ./bazzite.sh

# Windows (PowerShell as Administrator)
./win.ps1
```

### Remote Execution

Scripts are hosted at `https://scripts.scowalt.com/setup/` for remote execution via curl/wget as shown in [README's Run it section](README.md#run-it).

### Repository Management

Use `git` and `gh` CLI tools to manage this repository:

- `gh pr create` - Create pull requests via GitHub CLI
- `gh pr merge` - Merge pull requests

## Investigating Setup Logs

Use `https://logs.scowalt.com` as the canonical source for setup logs, even when the requested file is absent locally.
Read access requires an `Authorization: Bearer <token>` header. An unauthenticated `401` does not prove that the collector is broken.

1. Retrieve `SETUP_LOG_AUTH_TOKEN` from Infisical project `mission-control` (`83fd3cf7-115f-4199-9e19-44a03303e676`), environment `dev`. On the bb server host the `infisical` wrapper on PATH supplies the token, so no login is needed.
2. List uploads with authenticated `GET /logs`, or list one machine with `GET /logs/:hostname`.
3. Retrieve candidates with authenticated `GET /logs/:hostname/:filename`.
4. Match the requested local filename against the `Logging to` or `Run log saved to` line inside each candidate.

Collector filenames use UTC upload timestamps, not local run filenames. Allow for timezone differences when selecting candidates.

Use this pattern to list logs without putting the token in process arguments or shell traces:

```bash
(
    set +x
    set -o pipefail
    token=$(infisical secrets get SETUP_LOG_AUTH_TOKEN --projectId 83fd3cf7-115f-4199-9e19-44a03303e676 --env dev --plain --silent) || exit 1
    [[ -n "${token}" ]] || exit 1
    printf 'Authorization: Bearer %s\n' "${token}" |
        curl --fail --silent --show-error --max-time 20 --header @- 'https://logs.scowalt.com/logs'
)
```

Keep the token out of output, files, commits, and chat. Redact secrets before displaying downloaded log content.
If access still fails, report whether Infisical retrieval or the authenticated HTTP request failed, including the status without credentials.
Try this authenticated path before asking the user to attach a log. Do not remove authentication, rotate secrets, or redeploy the collector to fix an omitted request token.

## Architecture and Patterns

### Script Structure

All scripts follow a consistent pattern:

1. Color function definitions (cyan/green/yellow/red output)
2. SSH key verification with GitHub
3. Tool installation checks (idempotent)
4. Package manager setup
5. Individual tool installations
6. Configuration steps (dotfiles, shell setup)

### Key Design Principles

- **Idempotency**: Scripts check for existing installations before proceeding
- **Error Handling**: Failed installations are logged but don't stop execution
- **Homebrew results**: macOS command failures, failed verification, unresolved unpinned updates and trust-skipped work must reach the final nonzero result without bypassing log finalization. Preserve user pins; tmux cleanup owns only setup's temporary pin. Run `bash tests/setup-reliability-contract.sh` and `python3 tests/test_homebrew_results.py` for changes.
- **Inbound SSH**: Tailscale SSH is the only inbound login path. Do not enable macOS Remote Login or distribute `authorized_keys`. On macOS, keep an installed Tailscale formula daemon, because the GUI app cannot serve Tailscale SSH.
- **User Feedback**: Color-coded output for status messages
- **Platform-Specific**: Each script optimized for its target OS
- **Dotfile Management**: Shell configurations are managed by chezmoi - scripts should only install tools, not configure shells. For installer profile edits or activation repairs, read [the shell-ownership decision](docs/adr/0002-let-chezmoi-own-shell-configuration.md).

### Common Tools Installed

- Version Control: git, gh (GitHub CLI). Ubuntu, WSL and Pi install gh from GitHub's apt repository, not the distribution archive, whose 2.46.0 is broken ([ADR 0028](docs/adr/0028-install-gh-from-githubs-apt-repository.md)). Run `bash tests/github-cli-installation-contract.sh`.
- Shell: fish (with completions), tmux
- Node.js: shared mise runtime. Pi requires >=22.19 and `fs.globSync`; the skills CLI requires >=22.20. Preserve a compatible global selection even when setup inherits another Node. If needed, provision Node 24 or official Node 22 binaries on Linux ARMv7 without compilation. Validate ordinary HOME selection and fresh-shell activation before Pi package mutations. Preserve project pins and conflicting HOME overrides. Chezmoi owns shell activation and retires managed fnm startup. All six scripts enable Node idiomatic project pins additively and native `activate_aggressive` PATH precedence, require the process-local activation revision plus runtime/policy checks, and repair failure through one targeted Chezmoi apply before independently rechecking. Preserve unrelated files/scripts, runtime installations, native config precedence, intentional overrides, and npm security. Keep Bash helpers identical and repair failures blocking dependent setup. Do not add private Pi runtimes, launchers, or npm adapters. Run `bash tests/shared-node-runtime-contract.sh`; set `PI_RUNTIME_DOTFILES_SOURCE` for native repair-to-skills integration and `PWSH_BIN` for PowerShell fixtures.
- Python: pyenv (Python version management)
- Security: 1Password CLI, Tailscale
- Dotfiles: Chezmoi (with auto-sync)
- Terminal: Starship prompt
- CI/CD: act (local GitHub Actions)
- AI agents and developer CLIs: Notion CLI (`ntn`), Claude Code CLI, Antigravity CLI (`agy`), Codex CLI, Pi coding agent
- Codex CLI: All five Bash scripts share one `install_codex_cli`, which runs OpenAI's native installer (`chatgpt.com/codex/install.sh`) into `~/.local/bin/codex` and removes Bun and Homebrew cask copies first. macOS uses it too, not the cask: the cask's quarantined binary held its first launch on a Gatekeeper consent dialog that no one answers on a headless Mac (c9ec07f), and curl downloads carry no quarantine. After the version check, `codex login status` must load the chezmoi-managed `~/.codex/config.toml`: a load error fails setup and names only the file, line and column, because Codex's message can echo a configured secret. "Not logged in" and a stored API key only warn, because setup never signs in and these machines use the owner's ChatGPT sign-in. After Pi updates its packages, `refresh_codex_pstack_plugin` reruns `codex plugin marketplace add` on Pi's pstack checkout and `codex plugin add pstack@pstack-claude`, because Codex copies the plugin into its cache at add time and never refreshes it. Then `apply_codex_parity` runs the dotfiles' `~/.agents/codex/parity.mjs --write` with the shared Node runtime, which trusts the guard hooks, re-trusts the pstack hook that a plugin add resets to `modified`, and syncs Pi's MCP servers into Codex, so it must stay after the plugin refresh. Setup writes no other `~/.codex` file; dotfiles own them. Run `python3 tests/test_codex_profile_isolation.py`.
- Antigravity CLI (`agy`): All six scripts install it when `agy` is missing and smoke-test `agy --version`; bb runs Gemini 4 Neon through it. On macOS and Linux the installer gets a disposable `HOME` and an explicit `--dir` for the real `~/.local/bin`, because Google's installer otherwise appends PATH blocks to chezmoi-owned shell profiles. On Windows, `--skip-path --skip-aliases` keeps profiles untouched and setup adds `%LOCALAPPDATA%\agy\bin` to the user PATH itself. Linux ARMv7, a 32-bit userland on a 64-bit ARM kernel, and other platforms without a build warn and continue; musl hosts get Google's static musl build. A failed install or smoke test warns and joins the aggregated failure result. `agy` updates itself, so setup never reinstalls it, signs in, registers MCP servers or writes `~/.gemini`. Run `bash tests/agy-installation-contract.sh`, with `PWSH_BIN` for the Windows fixtures.
- Gemini CLI: Retired in favor of Antigravity CLI. Every setup run asks Bun to remove its global `@google/gemini-cli` and then deletes the dangling `gemini` shim an older Bun can leave in its global bin directory. Setup never edits Bun's manifest, lockfile or `node_modules`. Any other `gemini` command is preserved and reported, and setup never touches `~/.gemini`, `~/.agents`, credentials or `agy`. A failed list, removal or check joins the aggregated failure result. There is no opt-out and nothing installs it again. Run `bash tests/gemini-cli-retirement-contract.sh`, with `PWSH_BIN` for the Windows fixtures.
- Agent skills/plugins: Setup installs no general-purpose global skill suite. pstack (a Pi package) covers the retired suite's workflows, and dotfiles own the only kept skill, `pr` ([ADR 0025](docs/adr/0025-retire-the-scowalt-engineering-skill-suite.md)).
- Retired skills: Setup removes global `pr-lens`, `simple-english`, and `show-me` copies on each machine's next setup run, including user-modified copies and update records. Cover shared, default, and explicitly selected Claude, Codex, and Pi locations, plus default Gemini CLI and Cursor locations. Unlink skill links without following targets. Reject linked ancestors and malformed metadata, and preserve the trusted Bazzite HOME alias. Preserve unrelated skills, credentials, project files, hooks, and hosted diagrams. Blocked Pi profiles stay untouched and produce a failed retirement result. Do not install or invoke any retired skill, run fleet cleanup, or upload diagrams during development.
- Scowalt engineering skills: Retired. Every setup run removes the suite's names from the same global locations as the other retirements. These are the embedded baseline, historical and obsolete names, the names in `~/.agents/.setup-matt-pocock-skills.json`, and names whose update records come from `mattpocock/skills` or `scowalt/engineering-skills`. Removal includes user-modified copies. Never remove `pr` copies, because dotfiles manage them; drop only `pr` update records from those two sources. Keep the inventory for later runs that select new profiles. Removal is offline and never fetches, stages or runs the skills CLI. There is no opt-out and no reinstall path. Setup still calls `setup_matt_pocock_skills` / `Setup-MattPocockSkills` and aggregates its failure. Retain the internal Matt-named wrappers, inventory path and fixture paths.
- Skill paths: Codex and Pi read the dotfiles-managed `~/.agents/skills/pr`. Claude Code reads its own copy in `~/.claude/skills`. Keep the shared embedded managed-skill policy identical in all six scripts. Pi ownership deduplicates only kept names: remove an identical direct Pi `pr` duplicate, preserve and exclude a modified one, and leave blocked profiles untouched. Do not add exclusions for retired names, since setup removes those copies. The dotfiles template renders the same single `pr` rule. Run `tests/test_managed_skill_suite.py`, the ownership and managed-agent skill contracts (the latter retains the `simple-english-skill-contract.sh` filename), weekly regressions, and PowerShell reliability fixtures with `PWSH_BIN` through the audited runner. Extract helpers and use temporary homes, never live setup or skill execution.
- Impeccable skills: All six ordinary callers converge the official stable five-provider payload, including Pi's native global variant, without work/headless exclusions beyond existing platform gates. Keep `lib/impeccable-skill.{cjs,bash,ps1}` synchronized with `tools/embed-impeccable-skill.py`. Call `converge_impeccable_skill` / `Invoke-ImpeccableConvergence` after dotfiles and Pi permission/ownership preparation, honor blocked profiles and shared Node/npm policy, and aggregate failure through independent work, reboot reporting and log finalization. Exact `BAN_IMPECCABLE=1` removes recognized default/selected copies and owned helpers offline; clearing it permits reinstall. Preserve upstream content, custom Pi resources, unrelated settings/skills, the Scowalt suite and other skill retirements, hooks, projects, shell configuration and engine caches. Validate one isolated installer snapshot before transactional promotion; incomplete/unsupported native artifacts never establish readiness. Engines live in upstream's launcher cache, not the skill: verify each skill's `scripts/engine-checksums.txt` against the release digest, copy optional newer helpers only when staged, and never manage `~/.impeccable` ([ADR 0026](docs/adr/0026-verify-impeccable-engines-from-the-skill-manifest.md)). Before changing this policy or callers, read the canonical adapters and `tests/test_impeccable_convergence.py` / `tests/test_impeccable_callers.py`; run both Impeccable contracts and the affected managed-skill, Pi/profile/runtime, environment/default, reliability, weekly, headless and containment matrix with inert external effects. Native platforms and live Pi usability remain separately authorized rollout evidence.
- Notion CLI: Setup uses the native installer on macOS and Linux. Setup uses WinGet on Windows. Setup does not run `ntn login` or install shell completions.
- Claude Code CLI: Setup uses the Anthropic native installer instead of npm or Bun. Thus, the CLI does not require a global Node runtime. Setup installs or updates the CLI on supported machines, with no opt-out. Setup ignores `BAN_CLAUDE_CODE` and preserves existing `.env.local` files.
- Work machines: Setup installs Google Cloud CLI. Setup updates its components when the component manager is available.
- Skill-suite opt-outs: The `BAN_SCOWALT_ENGINEERING_SKILLS`, `BAN_MATT_POCOCK_SKILLS` and `BAN_MATT_POCKOCK_SKILLS` settings are retired with the suite. Setup ignores them, new `.env.local` templates omit them, and existing `.env.local` files keep their bytes. PR Lens, Simple English, `show-me` and suite removal have no opt-out.
- If Claude Code setup warns that another `claude` command shadows the native binary, do not authenticate Fable with bare `claude` until PATH/package cleanup is done; use the native path printed by the script.
- Pi's default model, model shortlist and thinking preferences belong to the dotfiles: `private_settings.json.tmpl` and its shared `pi-model-policy.json`. Setup runs after the dotfiles are applied, so it must not write `defaultProvider`, `defaultModel`, `defaultThinkingLevel` or `modelThinkingLevels`; anything it set there would override the dotfiles ([ADR 0020](docs/adr/0020-let-dotfiles-own-pi-model-defaults.md)). Pi uses its existing OpenAI Codex login, not a new key in `models.json`. Setup removes the retired Synthetic provider from `models.json` but preserves other providers, `auth.json`, and existing `~/.env.local` files. Machines with `ZAI_API_KEY` still get the optional z.ai GLM Coding Plan provider at `https://api.z.ai/api/coding/paas/v4`. Its models are `glm-5.3`, `glm-5-turbo`, and `glm-4.7`. GLM-5.3 supports `low`/`high`/`max` reasoning, so its `thinkingLevelMap` leaves `minimal`/`medium`/`xhigh` unmapped. Missing z.ai keys produce warnings only on work machines and never change the default model. Pi uses package-managed goal/autoresearch skills. The autoresearch dashboard uses `Ctrl+Shift+R` so `Ctrl+Shift+F` remains Pi transcript search.
- Pi output style: `pi-prose` is retired. Every setup run must remove it from the default and explicitly configured global Pi profiles, including previously user-selected copies. Remove its Pi package declarations, direct npm dependency declarations, matching lockfile records, and installed package directory. Preserve existing custom prose files, including empty or malformed configurations. Preserve unrelated packages, credentials, and project data. Do not reinstall the package or seed a prose default. Dotfiles must not list the package or manage its initial configuration.
- Pi prose retirement: Keep the embedded Node cleanup identical in all six scripts. Run it after dotfiles application and before Pi package operations. Do not invoke npm or Pi, run lifecycle scripts, resolve dependencies, or relax npm security policy to remove the package. Resolve only the trusted account HOME boundary. Reject linked profile/store directories and JSON metadata. Unlink a linked package without following its target. Preflight both profiles and stop Pi package operations on malformed, unverified, or failed cleanup. Continue unrelated work and finish logs with a failed setup result. Preserve cached shared dependencies and custom prose files. Run `bash tests/pi-prose-contract.sh` with `PWSH_BIN` set for Windows wrapper coverage. Use only extracted functions and temporary fixtures, never live setup or remote cleanup.

### OpenCode v2 CLI

- Maintain official stable 2.x CLI/TUI installation separately from Pi Go. Native Linux/macOS headless runs are included; Windows/WSL whole-setup `HEADLESS=1` rejection remains before provisioning and is exempt. Preserve newer releases, pins, custom/uncertain copies and unsupported architectures without source builds. Keep shared policy in `lib/opencode-cli.{cjs,bash,ps1}` and regenerate all six standalone entry points with `python3 tools/embed-opencode-cli.py`.
- Match official artifact bytes before executing even `--version`; accept only the exact expected bare version or official `opencode v<version>` line from a successful isolated probe. Stage and verify before command promotion, and retain/restore the prior command on failure. Migration quarantines identified commands only; package stores/registrations and application data stay intact. Preserve the bounded version-discovery conflict behavior, exact npm wrapper evidence, safe archives/URLs, ownership checks, native Windows ACL checks and generic-upgrade exclusions; compiler compatibility does not gate native migration. Before changing these boundaries, read [the command-only migration decision](docs/adr/0004-keep-opencode-migration-command-only.md), `lib/opencode-cli.cjs` and `tests/opencode-cli.test.cjs`.
- Existing recognized account/package/Homebrew routes and authorized ancestors follow ADR 0012's directory rule on Linux and macOS. Regular files follow ADR 0018 on both Unix platforms; root/system directory rules remain strict. Exercise real migration with privacy-proof external operations forbidden, retaining parent-first traversal and mode/group/identity revalidation. The [captured Mac evidence](docs/adr/0010-accept-opencode-darwin-homebrew-directories.md) does not prove downstream native recovery.
- Installation/version checks only: preserve shell configuration, credentials, Pi/Go defaults and all agent/skill/plugin configuration. Aggregate failures through log finalization. Run `bash tests/opencode-cli-contract.sh` and affected AI-agent, reliability, weekly, headless, runtime, Pi Go/wiring, Paseo non-management and CLT/Homebrew contracts. Use temporary extracted fixtures and inert native probes; native rollout is separate. `PWSH_BIN` and optional installed `OPENCODE_TEST_CMD_SHIM` add fixture coverage without application execution.

### OpenCode Go for Pi

- All six scripts add Go access for Pi on personal and work machines, with whichever Go models the installed Pi has built in. Leave Pi's default model to the dotfiles. The separate OpenCode CLI installer above does not configure Go credentials or substitute paid Zen.
- Read the setup-specific `OPENCODE_GO_API_KEY` from the account's `~/.env.local` without executing the file in the credential helper. A nonempty value replaces only the active Pi profile's `opencode-go` credential in private `auth.json`. Missing input preserves it. Keep other credentials, existing environment files, `models.json`, project data, and other global Pi profiles unchanged. Do not export shared `OPENCODE_API_KEY`, which Pi recognizes for both Go and Zen.
- Coordinate auth writes with Pi's native credential lock. Reject malformed or linked metadata, protect local secret permissions and Windows ACLs, and never print keys or arbitrary exception output. Keep the embedded credential helper identical in all six scripts. Check the installed built-in Go catalog without an inference request: it needs at least one chat model, and every chat model must name provider `opencode-go` and an `https://opencode.ai/inference/go` or older `/zen/go` address, with or without a further path, which keeps chat requests off paid Zen endpoints. Classifier models are not checked. Never require a particular model, because Pi drops retired ones and a failed check blocks all Pi package maintenance. Reject explicit active `opencode-go` model/provider overrides without rewriting them. Trust the already-installed Pi code under its normal npm umask, but require private credentials and a non-group/world-writable direct credential-writing profile; ordinary ancestors retain group access. Set `PI_GO_LOCK_MODULE` to Pi's installed `proper-lockfile/index.js` for the additional offline native-lock/catalog fixtures. Failed Go validation blocks later Pi package operations; continue unrelated work and report the failed result. Go diagnostics must carry a controlled operation label and allowlisted reason or native error code through every Bash/PowerShell wrapper. Reject unrecognized helper output and never echo raw stderr, arbitrary exceptions, credentials, or custom paths. Preserve the failing operation across cleanup, and report unknown causes without guessing.
- Some Go models, such as the Contributor ones, retain prompts and responses and use them for training. The user accepts availability on work machines. Account subscription, training consent, and the disabled Go **Use balance** option remain user responsibilities. The Go endpoint alone cannot guarantee subscription-only billing. Setup must not buy access, change account settings, or make model requests.
- Run `bash tests/pi-opencode-go-contract.sh` and `bash tests/opencode-go-wiring-contract.sh`, with `PWSH_BIN` for PowerShell wrappers, plus affected AI-agent, model-default, headless, shared-runtime, and Telegram contracts. Extract only tested functions and use temporary homes/inert commands. Never run live setup or fleet changes during development.

### Pi profile permissions

- All six scripts prepare the default and explicitly selected Pi profile directories after dotfiles and before Pi mutations. Keep the embedded permission helper identical. Preflight both profiles; prepare only the explicit `.pi`, `.pi/agent` and selected-profile leaf boundaries inside HOME to `0700` or equivalent private native Windows ACLs. Preserve ordinary HOME/selected ancestors and their group access, file contents and credential permissions; revalidate directory UID/GID/mode/device/inode. Do not recurse or follow linked profiles. Preserve the trusted Linux system HOME alias. Permission failure blocks later Pi mutations, while unrelated work continues. Unix leaf creation uses isolated `/usr/bin/python3` descriptor-relative operations and fails closed when unavailable. Windows creation and ACL changes use pinned native handles and stable volume/file identity.
- Run `tests/pi-profile-permissions-contract.sh` and affected Go/package/runtime suites with available `PWSH_BIN`. Use only extracted helpers and temporary fixtures. Native Windows ACL behavior still needs Windows verification.

### Pi package maintenance and Codex profiles

- **Visual Explainer**: Before changing installation, legacy-copy migration or its Git-refresh exception, read `lib/pi-visual-explainer.{cjs,bash,ps1}` and `tests/test_pi_visual_explainer.py`. Keep embeddings synchronized with `tools/embed-pi-visual-explainer.py`. All six ordinary callers install the full native package in the active global profile, preserving user pins/filters. Remove only exact verified legacy duplicates; custom/uncertain conflicts fail without deletion. Run its contract and Pi package/caller regressions through mandatory audited containment; never load the live extension for validation.
- Follow the latest stable `pi-mcp-adapter` release, including new major versions, with the unversioned `npm:pi-mcp-adapter` declaration in all six scripts and dotfiles. Retire setup-imposed compatibility/security version freezes, not user-selected pins, runtime major policies or temporary upgrade holds. If current releases violate npm policy, report failure without an older-version fallback or relaxed restrictions.
- Keep the embedded adapter recovery code identical. Repair only the active global profile's adapter sources and direct npm dependency entries before other package operations. Preserve source filters, unrelated data, other profiles, and npm configuration. Let npm update its own lockfiles. Opt-out removes declarations without installing the adapter. Reject malformed or linked managed metadata before changes.
- Dotfiles must retain the unversioned adapter in the default global Pi package list unless `BAN_PI_MCP_ADAPTER=1`. Setup verifies stable installed-version metadata, the native npm dependency selection, its nonempty regular `index.ts` and enabled package resource selection. Preserve filters and report disabled, duplicate, or unverified declarations as failures. Do not execute live extensions to validate setup: they can start MCP servers. The optional registry probe loads the real adapter in an isolated HOME with network calls blocked. Set `PI_ADAPTER_DOTFILES_SOURCE` for repeated render/setup fixtures.
- Required Pi package helpers must return failure on failed installs, removals, or validation. Callers aggregate failures and finish logs after unaffected work. Existing registrations cannot prove a failed update succeeded. Retirement and metadata safety failures must block further Pi package operations.
- pstack (`git:github.com/scowalt/pstack-claude`, the owner's fork of `michael-denyer/pstack-claude` whose agent tools start bb child threads inside bb) and Scott's skill collection (`git:github.com/scowalt/skills`) are companion packages. Pi's install leaves an untracked `package-lock.json` in each checkout, so the refresh preflight's `npmOutput` table allows only npm output there, after verifying the checkout's origin. Any checkout may also hold `__pycache__/` directories its `.gitignore` ignores, because running a skill's Python scripts creates them, Pi's `git clean -fdx` removes them, and Python rebuilds them. Every other change in any Git checkout still blocks refresh. Setup removes the upstream `git:github.com/michael-denyer/pstack-claude` declaration before installing the fork, because both register the same Pi tools.
- In the five Bash scripts, `factory_selected_pi_package` checks whether the active Pi profile registers the folder that `factory-sync` selected under `versions/`. If so, skip `pi install` for that package. Installing from Git registers a duplicate, and installing the folder rewrites the absolute path. Codex uses Pi's selected pstack folder too. Without a matching selection, keep the usual install path.
- Jane Street's `git:github.com/janestreet/agent_skills` is also a companion package, for its `socratic-tutor` skill. The repository has no `package.json` or `skills/` directory, so Pi clones and updates it but discovers no resources in it. The dotfiles settings template loads the skill through the `skills` entry `git/github.com/janestreet/agent_skills/socratic-tutor`, which resolves against the active Pi profile. The checkout has no npm output, so it needs no `npmOutput` entry.
- Run `bash tests/pi-package-maintenance-contract.sh`, with `PWSH_BIN` for Windows wrapper coverage. The optional registry probe requires `PI_PACKAGE_NPM_CLI` and `PI_PACKAGE_CLI` JavaScript entry points. It uses temporary homes, disables lifecycle scripts, and retains remote URL restrictions.
- On Linux and macOS, Codex's native installer gets a disposable `HOME`, an explicit real `CODEX_INSTALL_DIR`, and the account's `CODEX_HOME`. Do not let the installer edit Chezmoi-managed profiles. Preserve the trusted tool PATH and Node-free binary smoke test. Run `bash tests/codex-profile-isolation-contract.sh`.

### Unmanaged legacy Paseo and headless boundaries

- Preserve existing Paseo installations, services, configuration, credentials, plugins, data, recovery files and existing environment files. Setup no longer manages or contacts Paseo; add neither lifecycle/validation/cleanup operations nor automatic migration to BB. Independent Pi OpenCode Go and full upstream skill suites remain managed; do not filter skills by mentions of Paseo.
- Dotfiles source no longer distributes the GitHub-token helper or service drop-in. Preserve already-deployed artifacts: no deletion rules or live apply as part of this removal.
- Preserve early exact `HEADLESS=1` rejection on Windows/WSL with generic no-login diagnostics, BB's independent WSL boundary, native Linux headless platform restrictions, Ubuntu's separate passwordless-sudo opt-in, macOS headless effects (including skipping the desktop forks) and BB desktop non-management on every other platform. Other flag values do not enable headless mode.
- Run `bash tests/paseo-non-management-contract.sh` and `bash tests/headless-contract.sh`, plus BB/Pi/runtime/reliability contracts after orchestration changes. Fixtures extract callers and use temporary state/inert commands; never run live setup, daemon inventory, apps or skills. Set `PASEO_UNMANAGED_DOTFILES_SOURCE` for the read-only cross-repository source contract and `PWSH_BIN` for PowerShell fixtures.

### Telegram alerts

- New environment files include commented `TELEGRAM_ALERTS_BOT_TOKEN` and `TELEGRAM_ALERTS_CHAT_ID` entries.
- Preserve existing `~/.env.local` files. Never print, commit, or distribute real alert credentials.
- Dotfiles own the global agent policy and `~/.config/agent-docs/telegram-alerts.md` request guide.
- Agents call Telegram directly. Do not add a notification helper, service, or shell-profile change to setup scripts.
- Work-machine alerts require Scott's explicit permission. Credentials alone do not grant permission.
- Run `bash tests/telegram-alerts-contract.sh` after environment-template changes.

### Important Notes

- Scripts require SSH keys to be registered with GitHub before running
- Ubuntu script enforces creation of 'scowalt' user
- All scripts configure fish as the default shell
- Chezmoi manages dotfiles with automatic git operations
- **IMPORTANT**: Do not add shell configuration (bashrc, zshrc, fish config, PowerShell profiles) in setup scripts - these are managed by chezmoi and will be overridden

## GitHub SSH Key Security Model

The setup scripts automatically detect whether a machine is physical or a VPS to enforce security best practices:

### Physical Machines (Local Access)

- **Detection**: No virtualization detected, no cloud-init present, or explicitly identified as Raspberry Pi/macOS/WSL
- **SSH Access**: Full write access via SSH authentication keys (`~/.ssh/id_rsa`)
- **Security Rationale**: Physical machines are in your possession and pose minimal risk if compromised
- **Examples**: Laptops, desktops, Raspberry Pi devices, WSL on Windows

### VPS/Cloud Machines (Remote Access)

- **Detection**: Virtualization detected (systemd-detect-virt), cloud-init present, or cloud provider IP address
- **SSH Access**: Read-only access via deploy keys (`~/.ssh/dotfiles-deploy-key`)
- **Write Access**: Optional via fine-grained tokens manually configured in `~/.env.local`
- **Security Rationale**: VPS compromise should not grant attackers write access to all your GitHub repositories
- **Examples**: DigitalOcean droplets, AWS EC2 instances, Linode VPS, Vultr servers, Hetzner cloud

### Detection Algorithm

The scripts use a weighted scoring system with multiple heuristic signals:

1. **Virtualization (3 points)**: `systemd-detect-virt` output, DMI product/vendor strings
2. **Cloud-init (2 points)**: Presence of `/etc/cloud/cloud.cfg`
3. **IP Analysis (2 points)**: Cloud provider detection via ipinfo.io
4. **Special Cases**: Raspberry Pi always detected as physical (ARM + device tree)

**Threshold**: 3+ points = VPS, otherwise physical

**Override**: Set `MACHINE_TYPE=physical` or `MACHINE_TYPE=vps` environment variable to manually override detection

### Debugging Detection

Enable debug output to see detection decisions:

```bash
DEBUG=1 ./ubuntu.sh
```

This will show:

- VPS score
- Which signals were detected
- Final decision (vps or physical)

### Migration Strategy

**Existing VPS machines with SSH auth keys**:

- Keys continue to work (not automatically removed)
- Manually remove from GitHub after confirming deploy key works
- Future runs of setup scripts will use deploy keys instead

## Nerd Font Symbols

### What are Nerd Fonts?

Nerd Fonts are patched fonts that include thousands of icons from popular icon sets (Font Awesome, Devicons, Octicons, etc.). These scripts use Nerd Font symbols extensively for visual feedback in terminal output.

### Working with Nerd Font Symbols as an LLM

**IMPORTANT UPDATE**: AI coding agents can successfully edit files containing Nerd Font symbols and preserve them correctly. The symbols are essential to the visual design.

#### How to handle them

1. **When editing**: Nerd Font symbols will be preserved automatically when using the Edit tool
2. **To add new ones**: Use Unicode characters directly in your edits:
   - Arrow: → (U+2192)
   - Checkmark: ✓ (U+2713)
   - Warning: ⚠ (U+26A0)
   - Cross/Error: ✗ (U+2717)
   - Sparkles: ✨ (U+2728)
   - Apple: 🍎 (U+1F34E)
   - Penguin: 🐧 (U+1F427)
   - Strawberry: 🍓 (U+1F353)
   - Window: 🪟 (U+1FA9F)

#### Common symbols used in these scripts

- Success indicators: ✓ (checkmark)
- Error indicators: ✗ (cross)
- Warning indicators: ⚠ (warning sign)
- Action indicators: → (arrow)
- Special icons: 🍎 (Apple emoji for macOS)

#### Example

```bash
print_success() { printf "${GREEN}✓ %s${NC}\n" "$1"; }  # The ✓ is a Nerd Font symbol
```

**Remember**: These symbols are part of the user experience design. They make terminal output more readable and visually appealing.

## Logging Conventions

### Print Functions (Bash Scripts)

All bash scripts use consistent logging functions with Nerd Font symbols:

```bash
print_section()  # Bold section headers with === borders
print_message()  # Cyan messages with → arrow
print_success()  # Green messages with ✓ checkmark  
print_warning()  # Yellow messages with ⚠ warning sign
print_error()    # Red messages with ✗ cross
print_debug()    # Gray messages with subtle indent
```

### When to Use Each Level

- **print_section**: Major stages of the setup process
- **print_message**: General information and actions being taken
- **print_success**: Successful completions
- **print_warning**: ONLY for actual warnings (not for "already installed")
- **print_error**: Failures that stop execution
- **print_debug**: Informational messages like "already installed" or "already configured"

### PowerShell Equivalents

```powershell
Write-Section   # White on dark blue background
Write-Message   # Cyan with arrow symbol
Write-Success   # Green with checkmark
Write-Warning   # Yellow with warning icon
Write-Error     # Red with cross icon
Write-Debug     # Dark gray with indent
```

### Visual Structure

Scripts are organized into clear sections with:

1. Emoji header showing platform (🍎 macOS, 🐧 Linux, 🍓 Pi, 🪟 Windows)
2. Version and last change info in gray
3. Logical sections for different setup stages
4. Sparkle emoji (✨) for completion message

## Important Implementation Notes

### Tool Installation Order

When installing tools that depend on package managers or shell configuration:

1. **Install package managers first** (Homebrew, fnm, pyenv)
2. **Apply dotfiles configuration** (chezmoi apply)
3. **Configure shell** (set default shell, install plugins)
4. **Install tools that require the configured environment**

This is critical because tools like fnm are initialized in shell configuration files deployed by chezmoi. Installing npm packages before the shell is configured will fail.

### Platform-Specific Considerations

#### Raspberry Pi Color Output

On Raspberry Pi, `printf` with format specifiers may not render ANSI color codes correctly. Use `echo -e` instead:

```bash
# May show raw escape codes on Pi
printf "\n%s🍓 Raspberry Pi Setup%s\n" "${BOLD}" "${NC}"

# Works correctly on Pi
echo -e "\n${BOLD}🍓 Raspberry Pi Setup${NC}"
```

#### Windows Unicode Support

Newer Unicode characters (like 🪟 window emoji from Unicode 13.0) may not display correctly in all Windows terminals. Use Nerd Font symbols instead:

```powershell
# May show as ?????? in some terminals
Write-Host "🪟 Windows Setup"

# More compatible approach
$windowsIcon = [char]0xf17a  # Windows logo from Nerd Fonts
Write-Host "$windowsIcon Windows Setup"
```

### Shell Integration Best Practices

When setup scripts need to use tools installed during the setup process:

1. **Source the appropriate initialization** for the current shell session
2. **Provide fallback instructions** if the tool isn't available
3. **Check tool availability** before attempting to use it

Example pattern for runtime-dependent installs:

```bash
# Try to initialize fnm for current session
if [ -f ~/.config/fish/config.fish ]; then
    eval "$(fnm env --use-on-cd)"
fi

# Check if npm is now available before installing Node-based tools
if ! command -v npm &> /dev/null; then
    print_warning "npm not found. Install Node-based tools after fnm is ready."
    return
fi
```

### Node.js and fnm Management

#### Key Learnings from Implementation

1. **fnm Installation with Chezmoi**: When using fnm with chezmoi-managed dotfiles:
   - Use `--skip-shell` flag during fnm installation to prevent it from modifying shell configs
   - Let chezmoi handle all shell configuration including fnm initialization

2. **Node.js Version Detection**: fnm behavior can be tricky:
   - `fnm current` returns exit code 0 even when no version is set (outputs "none")
   - `fnm list` may show only "* system" when no Node.js versions are installed
   - Always check the actual output content, not just exit codes

3. **Parsing fnm list Output**: The output format varies:
   - With versions: `* v20.11.0 default`
   - Without versions: `* system`
   - Use regex to specifically look for version numbers: `grep -E "^[[:space:]]*\*?[[:space:]]*v[0-9]"`

4. **Automatic Node.js Installation**: The scripts now:
   - Check if any real Node.js versions exist (not just system)
   - Install LTS automatically if none found
   - Set the first available version as default if none is set
   - Re-initialize fnm environment after setting default

5. **PATH Considerations**:
   - fnm installs to different locations on different platforms
   - Ubuntu/Pi: `~/.local/share/fnm`
   - macOS/WSL (via Homebrew): Managed by brew
   - Always use full path to fnm binary during initialization: `"$HOME"/.local/share/fnm/fnm`

#### Common Issues and Solutions

- **"fnm: command not found"**: PATH not set correctly, use full path to binary
- **"none" as current version**: No default set, need to run `fnm default <version>`
- **Only "system" in fnm list**: No Node.js versions installed, need to run `fnm install --lts`
- **npm not found after fnm install**: Need to re-source fnm env after installing Node.js

### pyenv Installation Handling

The pyenv installer will fail if `~/.pyenv` directory already exists. The scripts now handle this by:

1. Checking if the directory exists when `pyenv` command is not found
2. Attempting to fix PATH by adding `$HOME/.pyenv/bin`
3. If pyenv is found after PATH fix, continue normally
4. If not found, warn user that manual intervention may be required

This prevents the confusing situation where pyenv is partially installed but not functional.

### Interactive Prompts with curl|bash

When scripts are executed via `curl | bash`, stdin is the script content itself, not the terminal. This means `read` commands will get EOF immediately instead of waiting for user input.

**Solution**: Read from `/dev/tty` explicitly:

```bash
# Won't work with curl|bash - gets EOF immediately
read -r

# Works correctly - reads from terminal
read -r < /dev/tty

# For reading into a variable
read -r response < /dev/tty
```

This applies to any interactive prompt in the scripts (e.g., deploy key setup confirmation).

### SSH Commands Consuming stdin with curl|bash

When running scripts via `curl | bash`, SSH commands can consume the remaining script content from stdin, causing the script to exit prematurely with code 0.

**Problem**: `ssh -T git@github.com` reads from stdin by default. When stdin is the script content (via curl pipe), SSH consumes it, leaving nothing for bash to execute.

**Solution**: Redirect stdin from `/dev/null`:

```bash
# Will consume script content and cause early exit
ssh -T git@github.com 2>&1 | grep -q "successfully authenticated"

# Fixed - prevents ssh from reading stdin
ssh -T git@github.com < /dev/null 2>&1 | grep -q "successfully authenticated"
```

**Symptoms of this bug**:

- Script exits with code 0 (success) but doesn't complete
- EXIT trap shows `$LINENO` as 1 (context reset)
- Happens consistently at the same point (first SSH command)

This fix has been applied to all SSH authentication checks in all setup scripts.

### Chezmoi Initialization Validation

Simply checking if `~/.local/share/chezmoi` exists is not sufficient to determine if chezmoi is properly initialized. The directory might exist but be empty or corrupted (missing `.git`).

**Solution**: Check for the `.git` subdirectory:

```bash
local chez_src="${HOME}/.local/share/chezmoi"

# Check if directory exists but is not a valid git repo
if [[ -d "${chez_src}" ]] && [[ ! -d "${chez_src}/.git" ]]; then
    print_warning "chezmoi directory exists but is not a git repository. Reinitializing..."
    rm -rf "${chez_src}"
fi
```

This prevents the "fatal: not a git repository" error during `chezmoi update`.

### Deploy Key Setup for Non-Main Users

The scripts support running dotfiles setup for users other than the main user (scowalt) via SSH deploy keys. This is more reliable than requiring personal access tokens.

**Architecture**:

1. **Deploy key generation**: `~/.ssh/dotfiles-deploy-key` (ed25519)
2. **SSH config alias**: `github-dotfiles` host that uses the deploy key. `bootstrap_ssh_config` appends it only when `~/.ssh/dotfiles-deploy-key` exists and only before chezmoi clones or updates; after that, dotfiles' `private_dot_ssh/private_config.tmpl` owns it and writes it whenever that key exists, for any user
3. **Chezmoi initialization**: Uses `git@github-dotfiles:scowalt/dotfiles.git` instead of the default SSH URL

**How it works**:

```bash
# SSH config (~/.ssh/config) set up by bootstrap_ssh_config()
Host github-dotfiles
    HostName github.com
    User git
    IdentityFile ~/.ssh/dotfiles-deploy-key
    IdentitiesOnly yes

# Chezmoi init for non-main users
chezmoi init --apply --force "git@github-dotfiles:scowalt/dotfiles.git"
```

**User flow**:

1. Script detects no SSH/token access to dotfiles repo
2. Generates deploy key and displays public key
3. User adds deploy key to GitHub repo settings (read-only)
4. Script tests the key with retry loop
5. Chezmoi initializes using the `github-dotfiles` alias

## Development Practices

### Code Quality Tools

This repository uses automated tools to maintain code quality:

- **Shellcheck**: Validates all shell scripts for common issues and best practices
- **Markdownlint**: Ensures consistent markdown formatting
  - Configuration: `.markdownlint.json`
  - MD013 (line length) is disabled to allow long lines in documentation
- **Lefthook**: Manages pre-commit hooks
  - Runs via `bunx` (preferred over `npx`)

#### ShellCheck Configuration

This repository is configured for maximum error detection with shellcheck:

**Configuration File**: `.shellcheckrc`

- `severity=style` - Catches all issues including style suggestions
- `enable=all` - Enables all optional checks
- `external-sources=true` - Follows external source files
- `check-sourced=true` - Validates sourced scripts
- `shell=bash` - Uses bash dialect by default

**Automated Validation**:

- **Pre-commit hook**: Validates staged shell scripts before commit
- **CI**: Validates all shell scripts on pull requests and `main`
- **Manual validation**: Simply run `shellcheck script.sh` - the `.shellcheckrc` handles all settings automatically

**Shell Script Standards**:

- Use `[[ ]]` for test conditions instead of `[ ]`
- Always brace variable references: `"${variable}"` not `"$variable"`
- Use `read -r` to prevent backslash mangling
- Separate command substitution for complex pipelines to avoid masking return values
- Quote all variable expansions to prevent word splitting

### Contract CI

Pushes to `main` and pull requests run [the Contracts workflow](.github/workflows/contracts.yml) in GitHub Actions; there is no pre-push hook. It lints every script and Markdown file, then runs each entry of `tools/run-contracts.py --list` as a parallel job through the audited fixture runner above. The inventory is every `tests/*.sh` contract plus direct containment, dispatch, CLT, Homebrew-result and managed-skill regressions. Slow suites get their own jobs from `DEDICATED_JOBS` in that tool, split into `suite:i/n` shards when their count exceeds one; the remaining suites run sequentially in `batch:i/n` jobs, balanced by the CI seconds recorded in `BATCH_SECONDS`, keeping the matrix well under the 40 concurrent jobs shared by every workflow on the account. For shards the runner sets `SETUP_TEST_SHARD`, and each module that imports `contract_shard.load_tests` runs every n-th test; other contract steps repeat in each shard unless the contract assigns them to one shard, as `bb-server-contract.sh` does with its inline shell fixtures. Optional live integrations remain disabled.

To run contracts locally, use Linux with `/usr/bin/python3`, a C compiler and existing native Node, PowerShell, mise, Chezmoi and Bun executables. Discovery is limited to `/usr/bin:/bin`; otherwise pass absolute native paths with `--node`, `--pwsh`, `--mise`, `--chezmoi` and `--bun`. Shims and missing tools fail closed; no tools are installed. Name inventory entries to run a subset, or none for the whole suite: `env -i PATH=/usr/bin:/bin /usr/bin/python3 -I tools/run-contracts.py --help`.

### Commit Guidelines

- Always run shellcheck on modified shell scripts before committing
- **IMPORTANT**: Update script version numbers whenever making changes to any script
- Use descriptive commit messages that explain the "why" not just the "what"
- Include the robot emoji and AI attribution for AI-assisted commits

### Version Number Management

**Critical Rule**: Whenever you modify any setup script, you MUST update its version number.

Each script has a version number in its header that follows this pattern:

```bash
# Bash scripts (mac.sh, ubuntu.sh, wsl.sh, pi.sh, bazzite.sh)
echo -e "${GRAY}Version XX | Last changed: Description of change${NC}"
```

```powershell
# PowerShell scripts (win.ps1)
Write-Host "Version XX | Last changed: Description of change" -ForegroundColor DarkGray
```

**Steps for updating versions:**

1. Increment the version number by 1
2. Update the "Last changed" description to match your commit message
3. Keep it concise (one line describing the change)
