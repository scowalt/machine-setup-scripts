#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "${repo_root}"
tmp_root=$(mktemp -d)
trap 'rm -rf "${tmp_root}"' EXIT

fail() {
    printf 'FAIL: %s\n' "$1" >&2
    exit 1
}

assert_command_count() {
    local command=$1
    local expected=$2
    local description=$3
    local count
    count=$(grep -Fxc -- "${command}" "${command_log}" || true)
    [[ "${count}" == "${expected}" ]] || fail "${file}: ${description}"
}

for file in mac.sh ubuntu.sh wsl.sh pi.sh bazzite.sh; do
    installer_body=$(awk '/^install_claude_code\(\) \{/ { printing=1 } printing { print } printing && /^}$/ { exit }' "${file}")
    [[ -n "${installer_body}" ]] || fail "${file}: missing Claude Code installer"
    (
        export HOME="${tmp_root}/${file}"
        export BAN_CLAUDE_CODE=1
        export SETUP_ORIGINAL_PATH="${PATH}"
        export SETUP_ORIGINAL_CLAUDE_COMMAND="${HOME}/.local/bin/claude"
        mkdir -p "${HOME}"
        command_log="${HOME}/commands"
        touch "${command_log}"
        supported=1

        # shellcheck disable=SC2317,SC2329
        print_debug() { :; }
        # shellcheck disable=SC2317,SC2329
        print_message() { :; }
        # shellcheck disable=SC2317,SC2329
        print_success() { :; }
        # shellcheck disable=SC2317,SC2329
        print_warning() { fail "${file}: unexpected warning: $1"; }
        # shellcheck disable=SC2317,SC2329
        claude_code_supported_platform() { [[ "${supported}" == 1 ]]; }
        # shellcheck disable=SC2317,SC2329
        claude_code_native_path() { printf '%s\n' "${HOME}/.local/bin/claude"; }
        # shellcheck disable=SC2317,SC2329
        claude_code_path_has_native_provenance() { [[ -f "$1" ]]; }
        # shellcheck disable=SC2317,SC2329
        claude_code_warn_if_shadowed() { :; }
        # shellcheck disable=SC2317,SC2329
        claude_code_run_installer() {
            printf 'install\n' >> "${command_log}"
            touch "${HOME}/.local/bin/claude"
        }
        # shellcheck disable=SC2317,SC2329
        claude_code_run_safely() {
            printf '%s\n' "$2" >> "${command_log}"
            printf 'mock claude 1.0\n'
        }
        eval "${installer_body}"
        env_body=$(awk '/^(migrate_token_files|create_env_local)\(\) \{/ { printing=1 } printing { print } printing && /^}$/ { printing=0 }' "${file}")
        eval "${env_body}"
        source "${repo_root}/lib/setup-policy.bash"
        unset BB_THREAD_ID BB_ENVIRONMENT_ID BB_TERMINAL_ID
        create_env_local
        if grep -q 'BAN_CLAUDE_CODE' "${HOME}/.env.local"; then
            fail "${file}: new environment template contains retired flag"
        fi
        printf 'BAN_CLAUDE_CODE=1\nKEEP=unchanged\n' > "${HOME}/.env.local"
        cp "${HOME}/.env.local" "${HOME}/original-env"
        create_env_local

        install_claude_code
        assert_command_count install 1 'BAN_CLAUDE_CODE blocked fresh install'
        assert_command_count --version 1 'fresh install was not verified'

        install_claude_code
        assert_command_count install 1 'rerun reinstalled a working native binary'
        assert_command_count update 1 'BAN_CLAUDE_CODE blocked update'
        assert_command_count --version 3 'update was not verified'

        supported=0
        cp "${command_log}" "${HOME}/before-unsupported"
        install_claude_code
        cmp -s "${command_log}" "${HOME}/before-unsupported" || fail "${file}: unsupported platform invoked installer or binary"
        cmp -s "${HOME}/.env.local" "${HOME}/original-env" || fail "${file}: changed an existing environment file"
    )
    printf 'PASS: %s installs and updates with the retired flag set; platform guard remains\n' "${file}"
done

for file in mac.sh ubuntu.sh wsl.sh pi.sh bazzite.sh; do
    run_safely_body=$(awk '/^claude_code_(kill_process_tree|run_safely)\(\) \{/ { printing=1 } printing { print } printing && /^}$/ { printing=0 }' "${file}")
    [[ -n "${run_safely_body}" ]] || fail "${file}: missing claude_code_run_safely"
    lock_file="${tmp_root}/${file}.lock"
    (
        eval "${run_safely_body}"
        declare -F claude_code_kill_process_tree > /dev/null || fail "${file}: missing claude_code_kill_process_tree"
        exec 9>"${lock_file}"
        flock -n 9 || fail "${file}: fixture could not take the setup lock"
        export CLAUDE_CODE_COMMAND_TIMEOUT_SECONDS=5
        output=$(claude_code_run_safely /bin/sh -c 'sleep 0.2; printf ok')
        [[ "${output}" == ok ]] || fail "${file}: wrapped command output was not returned"
        set +e
        CLAUDE_CODE_COMMAND_TIMEOUT_SECONDS=1 claude_code_run_safely /bin/sleep 30
        status=$?
        set -e
        [[ "${status}" == 124 ]] || fail "${file}: timed-out command returned ${status}, not 124"
    )
    flock -n "${lock_file}" true || fail "${file}: setup lock still held after setup exited"
    printf 'PASS: %s releases the setup lock when claude_code_run_safely returns\n' "${file}"
done

for file in mac.sh ubuntu.sh wsl.sh pi.sh bazzite.sh win.ps1; do
    if grep -q 'BAN_CLAUDE_CODE' "${file}"; then
        fail "${file}: still contains the retired Claude Code opt-out"
    fi
done
# shellcheck disable=SC2016
grep -Fq 'if (-not (Test-ClaudeCodeSupportedPlatform))' win.ps1 || fail 'Windows: missing platform guard'
printf '%s\n' 'PASS: Windows static installation contract (PowerShell execution not covered by this test)'

# shellcheck disable=SC2016
grep -Fq 'Setup ignores `BAN_CLAUDE_CODE`' CLAUDE.md || fail 'CLAUDE.md: missing retired-flag guidance'
printf '%s\n' 'PASS: Claude Code installation contracts'
