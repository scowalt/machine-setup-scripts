#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "${repo_root}"

repo_root=$(python3 tests/extract_setup_fixture.py "${repo_root}") || exit 1

bash_setup_scripts=(mac.sh ubuntu.sh wsl.sh pi.sh bazzite.sh)

fail() {
    printf '✗ %s\n' "$1" >&2
    exit 1
}

assert_contains() {
    local file=$1
    local pattern=$2
    local description=$3

    if ! grep -Eq -- "${pattern}" "${file}"; then
        fail "${file}: missing ${description} (${pattern})"
    fi
}

assert_not_contains() {
    local file=$1
    local pattern=$2
    local description=$3

    if grep -Eq -- "${pattern}" "${file}"; then
        fail "${file}: unexpectedly contains ${description} (${pattern})"
    fi
}

first_line_matching() {
    local file=$1
    local pattern=$2

    grep -nE "${pattern}" "${file}" | head -n 1 | cut -d: -f1 || true
}

assert_order() {
    local file=$1
    local first_pattern=$2
    local second_pattern=$3
    local description=$4
    local first_line
    local second_line

    first_line=$(first_line_matching "${file}" "${first_pattern}")
    second_line=$(first_line_matching "${file}" "${second_pattern}")
    [[ -n "${first_line}" && -n "${second_line}" ]] || fail "${file}: cannot check order for ${description}"
    [[ "${first_line}" -lt "${second_line}" ]] || fail "${file}: wrong order for ${description}"
}

for file in "${bash_setup_scripts[@]}"; do
    bash -n "${file}"
    assert_contains "${file}" '^install_claude_code\(\)' 'Claude Code installer function'
    assert_contains "${file}" '^[[:space:]]+install_claude_code([[:space:]]+\|\| _setup_had_errors=1)?$' 'Claude Code main wiring'
    assert_contains "${file}" 'https://claude\.ai/install\.sh' 'Claude Code native installer download'
    codex_call='^[[:space:]]+install_codex_cli \|\| _setup_had_errors=1$'
    assert_contains "${file}" '^install_codex_cli\(\)' 'Codex CLI installer function'
    assert_contains "${file}" "${codex_call}" 'Codex CLI main wiring'
    assert_contains "${file}" 'bun remove -g @openai/codex' 'legacy Bun Codex cleanup'
    assert_contains "${file}" '(codex|native_path).* --version 2> "\$\{probe_stderr\}"' 'Codex CLI no-Node smoke test'
    assert_order "${file}" "${codex_call}" '^[[:space:]]+remove_rtk_resources[[:space:]]+\|\|[[:space:]]+return 1$' 'Codex CLI installed before retired RTK cleanup'
    assert_order "${file}" '^[[:space:]]+setup_pi_companion_packages \|\| ' '^[[:space:]]+refresh_codex_pstack_plugin \|\| _setup_had_errors=1$' 'Codex pstack plugin refreshed after Pi updates pstack'
    assert_order "${file}" '^[[:space:]]+refresh_codex_pstack_plugin \|\| _setup_had_errors=1$' '^[[:space:]]+apply_codex_parity \|\| _setup_had_errors=1$' 'Codex parity re-trusts hooks after the pstack plugin add'
    assert_contains "${file}" '^setup_pi_claude_bridge\(\)' 'Pi Claude bridge setup function'
    assert_contains "${file}" '_package="git:github.com/scowalt/pi-claude-bridge"' 'Pi Claude bridge fork source'
    assert_contains "${file}" '_legacy_package="npm:pi-claude-bridge"' 'upstream Pi Claude bridge cleanup'
    assert_contains "${file}" '^[[:space:]]+setup_pi_claude_bridge \|\| \{ _setup_had_errors=1; _pi_package_maintenance_ok=0; \}$' 'Pi Claude bridge main wiring'
    assert_order "${file}" '^[[:space:]]+elif install_pi_cli; then$' '^[[:space:]]+setup_pi_claude_bridge \|\| \{ _setup_had_errors=1; _pi_package_maintenance_ok=0; \}$' 'Pi installed before Pi Claude bridge'
    assert_contains "${file}" '^configure_pi_opencode_go\(\)' 'Pi Go credential helper'
    assert_order "${file}" '^[[:space:]]+elif install_pi_cli; then$' '^[[:space:]]+if configure_pi_opencode_go; then$' 'Pi installed before Go authentication'
    assert_order "${file}" '^[[:space:]]+if configure_pi_opencode_go; then$' '^[[:space:]]+if \[\[ "\$\{_pi_go_ready\}" -eq 1 \]\] && prepare_pi_mcp_adapter; then$' 'Go validated before Pi package operations'
    assert_contains "${file}" '^setup_pi_mcp_adapter\(\)' 'Pi MCP adapter setup function'
    assert_contains "${file}" 'npm:pi-mcp-adapter' 'Pi MCP adapter package source'
    assert_contains "${file}" '^[[:space:]]+setup_pi_mcp_adapter \|\| _setup_had_errors=1$' 'Pi MCP adapter main wiring'
    assert_contains "${file}" '^setup_pi_companion_packages\(\)' 'Pi companion package setup function'
    assert_contains "${file}" 'npm:pi-ask-user' 'legacy Pi Ask User package source'
    assert_contains "${file}" 'pi remove "\$\{_legacy_package\}"' 'legacy Pi package removal'
    assert_contains "${file}" '^remove_pi_rpiv_packages\(\)' 'Pi RPIV packages removal function'
    assert_contains "${file}" 'npm:pi-web-access' 'Pi Web Access package source'
    assert_contains "${file}" 'git:github.com/scowalt/pstack-claude' 'pstack Pi package source'
    assert_contains "${file}" 'git:github.com/michael-denyer/pstack-claude' 'legacy upstream pstack Pi package source'
    assert_contains "${file}" 'git:github.com/scowalt/skills' 'scowalt/skills Pi package source'
    assert_contains "${file}" 'git:github.com/janestreet/agent_skills' 'Jane Street agent skills Pi package source'
    assert_contains "${file}" '^[[:space:]]+remove_pi_rpiv_packages \|\| _setup_had_errors=1$' 'Pi RPIV packages removal main wiring'
    assert_contains "${file}" '^[[:space:]]+setup_pi_companion_packages \|\| \{ _setup_had_errors=1; _pi_package_maintenance_ok=0; \}$' 'Pi companion package main wiring'
    assert_order "${file}" '^[[:space:]]+setup_pi_claude_bridge \|\| \{ _setup_had_errors=1; _pi_package_maintenance_ok=0; \}$' '^[[:space:]]+setup_pi_companion_packages \|\| \{ _setup_had_errors=1; _pi_package_maintenance_ok=0; \}$' 'Pi companion package setup after Pi Claude bridge'
    assert_not_contains "${file}" 'remove_impeccable_resources' 'unconditional Impeccable retirement'
    assert_contains "${file}" '^remove_compound_engineering_resources\(\)' 'legacy Compound Engineering cleanup function'
    assert_contains "${file}" '^[[:space:]]+remove_compound_engineering_resources$' 'legacy Compound Engineering cleanup wiring'
    assert_order "${file}" '^[[:space:]]+converge_impeccable_skill \|\| _setup_had_errors=1$' '^[[:space:]]+remove_compound_engineering_resources$' 'independent Compound Engineering retirement after Impeccable convergence'
    assert_contains "${file}" '^[[:space:]]+lfg$' 'legacy Compound Engineering lfg skill in cleanup list'
    assert_contains "${file}" '_resource_path="\$\{_agent_dir\}/compound-engineering"' 'legacy Compound Engineering install manifest cleanup path'
done

for file in "${bash_setup_scripts[@]}"; do
    assert_contains "${file}" '^install_opencode_cli\(\)' 'verified OpenCode v2 native installer'
    assert_contains "${file}" '^[[:space:]]+install_opencode_cli \|\| _setup_had_errors=1$' 'aggregated OpenCode installation result'
    assert_not_contains "${file}" 'validate_opencode_keys|BAN_OPENCODE|--agent opencode|opencode\.ai/install|config/opencode/skills' 'unapproved OpenCode integrations'
done
assert_contains win.ps1 '^function Install-OpenCodeCli' 'verified Windows OpenCode native installer'
assert_not_contains win.ps1 'Validate-OpenCodeKeys|BAN_OPENCODE|--agent opencode|opencode\.ai/install' 'unapproved OpenCode integrations'
assert_contains win.ps1 'function Set-PiOpenCodeGoProvider' 'PowerShell Go credential helper'
assert_order win.ps1 '^[[:space:]]+elseif \(Install-PiCli\) \{$' '^[[:space:]]+if \(Set-PiOpenCodeGoProvider\)' 'Pi installed before Go authentication'
assert_order win.ps1 '^[[:space:]]+if \(Set-PiOpenCodeGoProvider\)' '^[[:space:]]+if \([$]piOpenCodeGoReady -and \(Prepare-PiMcpAdapter\)\)' 'Go validated before Pi package operations'

for file in "${bash_setup_scripts[@]}"; do
    assert_contains "${file}" 'https://chatgpt\.com/codex/install\.sh' 'official Codex standalone installer download'
    assert_contains "${file}" 'CODEX_NON_INTERACTIVE=1' 'non-interactive Codex standalone install'
    assert_contains "${file}" 'native_path="\$\{HOME\}/\.local/bin/codex"' 'per-user Codex executable path'
    assert_not_contains "${file}" 'brew (install|upgrade) --cask codex' 'shared Homebrew Codex installation'
done

assert_contains win.ps1 'function Install-ClaudeCode' 'Claude Code installer function'
assert_contains win.ps1 'function Install-CodexCli' 'Codex CLI installer function'
assert_contains win.ps1 '^[[:space:]]+Install-ClaudeCode$' 'Claude Code main wiring'
assert_contains win.ps1 '^[[:space:]]+Install-CodexCli$' 'Codex CLI main wiring'
assert_contains win.ps1 'https://claude\.ai/install\.ps1' 'Claude Code native installer download'
assert_contains win.ps1 'github\.com/openai/codex/releases/latest/download/' 'Codex CLI native release download'
assert_contains win.ps1 'codex-.*pc-windows-msvc\.exe\.zip' 'Codex Windows release asset'
assert_contains win.ps1 'bun remove -g .@openai/codex.' 'legacy Bun Codex cleanup'
assert_contains win.ps1 'codexExe --version' 'Codex CLI no-Node smoke test'
assert_contains win.ps1 'function Setup-PiClaudeBridge' 'Pi Claude bridge setup function'
assert_contains win.ps1 '[$]package = "git:github.com/scowalt/pi-claude-bridge"' 'Pi Claude bridge fork source'
assert_contains win.ps1 '[$]legacyPackage = "npm:pi-claude-bridge"' 'upstream Pi Claude bridge cleanup'
assert_contains win.ps1 '^[[:space:]]+if \(-not \(Setup-PiClaudeBridge\)\) \{ [$]piSetupFailed = [$]true; [$]piPackageMaintenanceOk = [$]false \}$' 'Pi Claude bridge main wiring'
assert_order win.ps1 '^[[:space:]]+Install-CodexCli$' '^[[:space:]]+Remove-RtkResources$' 'Codex CLI installed before retired RTK cleanup'
assert_order win.ps1 '^[[:space:]]+elseif \(Install-PiCli\) \{$' '^[[:space:]]+if \(-not \(Setup-PiClaudeBridge\)\) \{ [$]piSetupFailed = [$]true; [$]piPackageMaintenanceOk = [$]false \}$' 'Pi installed before Pi Claude bridge'
assert_contains win.ps1 'function Setup-PiMcpAdapter' 'Pi MCP adapter setup function'
assert_contains win.ps1 'npm:pi-mcp-adapter' 'Pi MCP adapter package source'
assert_contains win.ps1 '^[[:space:]]+if \(-not \(Setup-PiMcpAdapter\)\) \{ [$]piSetupFailed = [$]true \}$' 'Pi MCP adapter main wiring'
assert_contains win.ps1 'function Setup-PiCompanionPackages' 'Pi companion package setup function'
assert_contains win.ps1 'npm:pi-ask-user' 'legacy Pi Ask User package source'
assert_contains win.ps1 '& pi remove [$]legacyPackage' 'legacy Pi package removal'
assert_contains win.ps1 'function Remove-PiRpivPackages' 'PowerShell Pi RPIV packages removal function'
assert_contains win.ps1 'npm:pi-web-access' 'Pi Web Access package source'
assert_contains win.ps1 'git:github.com/scowalt/pstack-claude' 'pstack Pi package source'
assert_contains win.ps1 'git:github.com/michael-denyer/pstack-claude' 'legacy upstream pstack Pi package source'
assert_contains win.ps1 'git:github.com/scowalt/skills' 'scowalt/skills Pi package source'
assert_contains win.ps1 'git:github.com/janestreet/agent_skills' 'Jane Street agent skills Pi package source'
assert_contains win.ps1 '^[[:space:]]+if \(-not \(Remove-PiRpivPackages\)\) \{ [$]piSetupFailed = [$]true \}$' 'PowerShell Pi RPIV packages removal main wiring'
assert_contains win.ps1 '^[[:space:]]+if \(-not \(Setup-PiCompanionPackages\)\) \{ [$]piSetupFailed = [$]true; [$]piPackageMaintenanceOk = [$]false \}$' 'Pi companion package main wiring'
assert_order win.ps1 '^[[:space:]]+if \(-not \(Setup-PiClaudeBridge\)\) \{ [$]piSetupFailed = [$]true; [$]piPackageMaintenanceOk = [$]false \}$' '^[[:space:]]+if \(-not \(Setup-PiCompanionPackages\)\) \{ [$]piSetupFailed = [$]true; [$]piPackageMaintenanceOk = [$]false \}$' 'Pi companion package setup after Pi Claude bridge'
assert_not_contains win.ps1 'Remove-ImpeccableResources' 'unconditional Impeccable retirement'
assert_contains win.ps1 'function Remove-CompoundEngineeringResources' 'legacy Compound Engineering cleanup function'
assert_contains win.ps1 '^[[:space:]]+Remove-CompoundEngineeringResources$' 'legacy Compound Engineering cleanup wiring'
assert_order win.ps1 '^[[:space:]]+if \(-not \(Invoke-ImpeccableConvergence\)\)' '^[[:space:]]+Remove-CompoundEngineeringResources$' 'independent Compound Engineering retirement after Impeccable convergence'
assert_contains win.ps1 '\|lfg\)' 'legacy Compound Engineering lfg skill in cleanup pattern'
assert_contains win.ps1 'Join-Path [$]agentDir "compound-engineering"' 'legacy Compound Engineering install manifest cleanup path'

source_without_main='s/^main "\$@"$/:/'
for file in "${bash_setup_scripts[@]}"; do
    cleanup_test_root=$(mktemp -d)
    cleanup_home="${cleanup_test_root}/home"
    symlink_target="${cleanup_test_root}/symlink-target"
    mkdir -p \
        "${cleanup_home}/.claude/skills" \
        "${cleanup_home}/.agents/skills/impeccable" \
        "${cleanup_home}/.agents/skills/keep-me" \
        "${cleanup_home}/.cursor/skills/impeccable" \
        "${cleanup_home}/.gemini/skills/impeccable" \
        "${cleanup_home}/.pi/agent/skills/impeccable" \
        "${cleanup_home}/.cursor/agents" \
        "${symlink_target}"
    touch \
        "${cleanup_home}/.agents/skills/impeccable/SKILL.md" \
        "${cleanup_home}/.agents/skills/keep-me/SKILL.md" \
        "${cleanup_home}/.cursor/skills/impeccable/SKILL.md" \
        "${cleanup_home}/.gemini/skills/impeccable/SKILL.md" \
        "${cleanup_home}/.pi/agent/skills/impeccable/SKILL.md" \
        "${cleanup_home}/.cursor/agents/impeccable-manual-edit-applier.md" \
        "${cleanup_home}/.cursor/agents/impeccable-asset-producer.md" \
        "${cleanup_home}/.cursor/agents/impeccable-documenter.md" \
        "${cleanup_home}/.cursor/agents/impeccable-finish-reviewer.md" \
        "${cleanup_home}/.cursor/agents/keep-me.md" \
        "${symlink_target}/sentinel"
    ln -s "${symlink_target}" "${cleanup_home}/.claude/skills/impeccable"

    SETUP_SCRIPT="${repo_root}/${file}" SOURCE_WITHOUT_MAIN="${source_without_main}" \
        HOME="${cleanup_home}" BAN_IMPECCABLE=1 bash -c '
        set -e
        source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
        ensure_skills_cli_node_runtime() { return 99; }
        npm() { return 99; }
        npx() { return 99; }
        converge_impeccable_skill
        converge_impeccable_skill
    '

    for path in \
        "${cleanup_home}/.claude/skills/impeccable" \
        "${cleanup_home}/.agents/skills/impeccable" \
        "${cleanup_home}/.cursor/skills/impeccable" \
        "${cleanup_home}/.gemini/skills/impeccable" \
        "${cleanup_home}/.pi/agent/skills/impeccable" \
        "${cleanup_home}/.cursor/agents/impeccable-manual-edit-applier.md" \
        "${cleanup_home}/.cursor/agents/impeccable-asset-producer.md" \
        "${cleanup_home}/.cursor/agents/impeccable-documenter.md" \
        "${cleanup_home}/.cursor/agents/impeccable-finish-reviewer.md"; do
        [[ ! -e "${path}" && ! -L "${path}" ]] || fail "${file}: offline Impeccable exclusion left ${path}"
    done
    [[ -f "${cleanup_home}/.agents/skills/keep-me/SKILL.md" ]] || fail "${file}: cleanup removed a sibling skill"
    [[ -f "${cleanup_home}/.cursor/agents/keep-me.md" ]] || fail "${file}: cleanup removed a sibling Cursor agent"
    [[ -f "${symlink_target}/sentinel" ]] || fail "${file}: cleanup followed the Impeccable symlink target"
    rm -rf "${cleanup_test_root}"
done

for file in "${bash_setup_scripts[@]}"; do
    cleanup_test_root=$(mktemp -d)
    cleanup_home="${cleanup_test_root}/home"
    symlink_target="${cleanup_test_root}/symlink-target"
    compound_repo="${cleanup_home}/.local/share/compound-engineering-plugin"
    mkdir -p \
        "${cleanup_home}/.agents/skills/keep-me" \
        "${cleanup_home}/.pi/agent/skills/lfg" \
        "${cleanup_home}/.pi/agent/skills/ce-plan" \
        "${cleanup_home}/.pi/agent/skills/keep-me" \
        "${cleanup_home}/.pi/agent/agents" \
        "${cleanup_home}/.pi/agent/compound-engineering" \
        "${compound_repo}/skills/lfg" \
        "${symlink_target}"
    touch \
        "${cleanup_home}/.agents/skills/keep-me/SKILL.md" \
        "${cleanup_home}/.pi/agent/skills/lfg/SKILL.md" \
        "${cleanup_home}/.pi/agent/skills/ce-plan/SKILL.md" \
        "${cleanup_home}/.pi/agent/skills/keep-me/SKILL.md" \
        "${cleanup_home}/.pi/agent/agents/ce-web-researcher.md" \
        "${cleanup_home}/.pi/agent/agents/keep-me.md" \
        "${compound_repo}/skills/lfg/SKILL.md" \
        "${symlink_target}/sentinel"
    printf '%s\n' '{"skills":["lfg"]}' > "${cleanup_home}/.pi/agent/compound-engineering/install-manifest.json"
    ln -s "${compound_repo}/skills/lfg" "${cleanup_home}/.agents/skills/lfg"
    ln -s "${symlink_target}" "${cleanup_home}/.agents/skills/external-link"
    ordinary_dirs=("${cleanup_home}" "${cleanup_home}/.agents" "${cleanup_home}/.agents/skills"
        "${cleanup_home}/.pi" "${cleanup_home}/.pi/agent/skills" "${cleanup_home}/.pi/agent/agents"
        "${cleanup_home}/.local" "${cleanup_home}/.local/share")
    chmod 2775 "${ordinary_dirs[@]}" "${compound_repo}"
    before_modes=$(stat -c '%u:%g:%a:%i' "${ordinary_dirs[@]}")

    SETUP_SCRIPT="${repo_root}/${file}" SOURCE_WITHOUT_MAIN="${source_without_main}" \
        HOME="${cleanup_home}" PI_CODING_AGENT_DIR="" bash -c '
        source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
        remove_compound_engineering_resources
        remove_compound_engineering_resources
    '
    after_modes=$(stat -c '%u:%g:%a:%i' "${ordinary_dirs[@]}")
    [[ "${after_modes}" == "${before_modes}" ]] || fail "${file}: ordinary directory metadata changed"

    for path in \
        "${cleanup_home}/.agents/skills/lfg" \
        "${cleanup_home}/.pi/agent/skills/lfg" \
        "${cleanup_home}/.pi/agent/skills/ce-plan" \
        "${cleanup_home}/.pi/agent/agents/ce-web-researcher.md" \
        "${cleanup_home}/.pi/agent/compound-engineering" \
        "${compound_repo}"; do
        [[ ! -e "${path}" && ! -L "${path}" ]] || fail "${file}: legacy Compound Engineering cleanup left ${path}"
    done
    [[ -f "${cleanup_home}/.agents/skills/keep-me/SKILL.md" ]] || fail "${file}: Compound Engineering cleanup removed a sibling shared skill"
    [[ -f "${cleanup_home}/.pi/agent/skills/keep-me/SKILL.md" ]] || fail "${file}: Compound Engineering cleanup removed a sibling Pi skill"
    [[ -f "${cleanup_home}/.pi/agent/agents/keep-me.md" ]] || fail "${file}: Compound Engineering cleanup removed a sibling Pi agent"
    [[ -L "${cleanup_home}/.agents/skills/external-link" ]] || fail "${file}: Compound Engineering cleanup removed an unrelated shared skill link"
    [[ -f "${symlink_target}/sentinel" ]] || fail "${file}: Compound Engineering cleanup followed a shared skill symlink target"
    rm -rf "${cleanup_test_root}"
done

printf '✓ AI coding agent contract checks passed\n'
