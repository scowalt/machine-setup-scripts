#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "${repo_root}"

repo_root=$(python3 tests/extract_setup_fixture.py "${repo_root}") || exit 1

bash_setup_scripts=(mac.sh ubuntu.sh wsl.sh pi.sh bazzite.sh)
apt_setup_scripts=(ubuntu.sh wsl.sh pi.sh)
dotfiles_setup_scripts=(mac.sh ubuntu.sh wsl.sh pi.sh bazzite.sh)
source_without_main='s/^main "\$@"$/:/'

fail() {
    printf '✗ %s\n' "$1" >&2
    exit 1
}

assert_contains() {
    local file=$1
    local pattern=$2
    local description=$3

    grep -Eq "${pattern}" "${file}" || fail "${file}: missing ${description}"
}

assert_not_contains() {
    local file=$1
    local pattern=$2
    local description=$3

    if grep -Eq "${pattern}" "${file}"; then
        fail "${file}: unexpectedly contains ${description}"
    fi
}

run_setup_tailscale_twice() {
    SETUP_SCRIPT="${repo_root}/mac.sh" SOURCE_WITHOUT_MAIN="${source_without_main}" \
        CALL_LOG="$1" FORMULA_INSTALLED="$2" bash -c '
            source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
            cask_installed=0
            brew() {
                printf "%s\n" "$*" >> "${CALL_LOG}"
                case "$*" in
                    "list --formula tailscale") [[ "${FORMULA_INSTALLED}" -eq 1 ]] ;;
                    "list --cask tailscale-app") [[ "${cask_installed}" -eq 1 ]] ;;
                    "install --cask tailscale-app") cask_installed=1 ;;
                    *) return 90 ;;
                esac
            }
            pgrep() { return 0; }
            open() { return 90; }
            { setup_tailscale && setup_tailscale; } || printf "%s\n" "setup_tailscale failed" >> "${CALL_LOG}"
        '
}

tailscale_tmp=$(mktemp -d)
tailscale_output=$(run_setup_tailscale_twice "${tailscale_tmp}/cask-calls" 0)
[[ "$(grep -c '^install --cask tailscale-app$' "${tailscale_tmp}/cask-calls" || true)" -eq 1 ]] || fail 'mac.sh: canonical Tailscale cask installation was not idempotent'
grep -q 'Tailscale cask installed' <<< "${tailscale_output}" || fail 'mac.sh: successful canonical Tailscale cask install was not reported'

run_setup_tailscale_twice "${tailscale_tmp}/formula-calls" 1 >/dev/null
if grep -q '^setup_tailscale failed$' "${tailscale_tmp}/formula-calls"; then
    fail 'mac.sh: Tailscale setup failed while a Tailscale formula daemon was installed'
fi
if grep -Eq '^(uninstall|services stop|install --cask)' "${tailscale_tmp}/formula-calls"; then
    fail 'mac.sh: Tailscale formula daemon that serves Tailscale SSH was replaced'
fi
rm -rf "${tailscale_tmp}"

for file in "${bash_setup_scripts[@]}"; do
    assert_not_contains "${file}" 'npm update -g' 'blanket global npm update'
    assert_contains "${file}" '^ensure_npm_configuration\(\)' 'npm configuration preflight helper'
    assert_contains "${file}" 'ensure_npm_configuration.*\|\|.*return 1' 'fatal npm configuration preflight before Pi mutation'
    npm_preflight_line=$(grep -nF '    ensure_npm_configuration || return 1' "${file}" | cut -d: -f1)
    npm_mutation_line=$(grep -n 'npm uninstall -g --prefix' "${file}" | head -n 1 | cut -d: -f1)
    [[ "${npm_preflight_line}" -lt "${npm_mutation_line}" ]] || fail "${file}: npm mutation occurs before configuration preflight"
done
assert_not_contains win.ps1 'npm update -g' 'blanket global npm update'
assert_contains win.ps1 '^function Repair-NpmConfiguration' 'PowerShell npm configuration preflight helper'
assert_contains win.ps1 'if \(-not \(Repair-NpmConfiguration\)\)' 'PowerShell npm preflight before Pi mutation'

for file in mac.sh ubuntu.sh wsl.sh pi.sh; do
    assert_contains "${file}" 'Setup completed with errors' 'degraded completion warning'
done
assert_contains win.ps1 'Required Pi coding agent setup failed' 'fatal required Pi failure'

python3 tests/test_managed_skill_suite.py

python3 tests/test_tmux_persistence_retirement.py

for file in ubuntu.sh pi.sh; do
    tailscale_pref_tmp=$(mktemp -d)
    tailscale_pref_output=$(SETUP_SCRIPT="${repo_root}/${file}" SOURCE_WITHOUT_MAIN="${source_without_main}" \
        CALL_LOG="${tailscale_pref_tmp}/calls" bash -c '
            source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
            TAILSCALE_ENABLED=true
            tailscale() {
                if [[ "$1 $2" == "debug prefs" ]]; then
                    printf "{\n  \"RunSSH\": %s\n}\n" "${TAILSCALE_ENABLED}"
                elif [[ "$1 $2" == "set --ssh" ]]; then
                    printf "%s\n" mutation >> "${CALL_LOG}"
                    TAILSCALE_ENABLED=true
                fi
            }
            sudo() { shift; tailscale "$@"; }
            setup_tailscale_ssh
        ')
    [[ ! -e "${tailscale_pref_tmp}/calls" ]] || fail "${file}: formatted true RunSSH preference triggered a mutation"
    grep -q 'Tailscale SSH is already enabled' <<< "${tailscale_pref_output}" || fail "${file}: formatted true RunSSH preference was not recognized"

    tailscale_pref_output=$(SETUP_SCRIPT="${repo_root}/${file}" SOURCE_WITHOUT_MAIN="${source_without_main}" \
        CALL_LOG="${tailscale_pref_tmp}/calls" bash -c '
            source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
            TAILSCALE_ENABLED=false
            can_sudo() { return 0; }
            tailscale() {
                if [[ "$1 $2" == "debug prefs" ]]; then
                    printf "{\n  \"RunSSH\": %s\n}\n" "${TAILSCALE_ENABLED}"
                elif [[ "$1 $2" == "set --ssh" ]]; then
                    printf "%s\n" mutation >> "${CALL_LOG}"
                    TAILSCALE_ENABLED=true
                fi
            }
            sudo() { shift; tailscale "$@"; }
            setup_tailscale_ssh
        ')
    mutation_count=$(grep -c '^mutation$' "${tailscale_pref_tmp}/calls" || true)
    [[ "${mutation_count}" -eq 1 ]] || fail "${file}: disabled RunSSH was not mutated exactly once"
    grep -q 'Tailscale SSH enabled' <<< "${tailscale_pref_output}" || fail "${file}: verified RunSSH mutation lacked success"
    rm -rf "${tailscale_pref_tmp}"
done

unverified_tmp=$(mktemp -d)
trap 'rm -rf "${unverified_tmp}"' EXIT
if SETUP_SCRIPT="${repo_root}/ubuntu.sh" SOURCE_WITHOUT_MAIN="${source_without_main}" bash -c '
    source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
    can_sudo() { return 0; }
    tailscale() {
        [[ "$1 $2" == "debug prefs" ]] && printf "%s\n" "{ \"RunSSH\": false }"
        return 0
    }
    sudo() { shift; tailscale "$@"; }
    setup_tailscale_ssh
' > "${unverified_tmp}/output" 2>&1; then
    fail 'ubuntu.sh: unverified Tailscale SSH mutation returned success'
fi
grep -q 'RunSSH is still disabled' "${unverified_tmp}/output" || fail 'ubuntu.sh: unverified Tailscale SSH mutation lacked diagnosis'
rm -rf "${unverified_tmp}"
trap - EXIT

dotfiles_tmp=$(mktemp -d)
mkdir -p "${dotfiles_tmp}/home/.local/share/chezmoi/.git" "${dotfiles_tmp}/home/.ssh"
touch "${dotfiles_tmp}/home/.ssh/id_rsa" "${dotfiles_tmp}/home/.ssh/id_rsa.pub"
dotfiles_output=$(SETUP_SCRIPT="${repo_root}/ubuntu.sh" SOURCE_WITHOUT_MAIN="${source_without_main}" \
    HOME="${dotfiles_tmp}/home" bash -c '
        source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
        remote="git@github-dotfiles:scowalt/dotfiles.git"
        has_verified_ssh_key() { return 0; }
        ssh() { printf "%s\n" "Hi scowalt! You have successfully authenticated"; }
        git() {
            if [[ "$*" == *"remote get-url origin" ]]; then
                printf "%s\n" "${remote}"
            elif [[ "$*" == *"remote set-url origin git@github.com:scowalt/dotfiles.git" ]]; then
                remote="git@github.com:scowalt/dotfiles.git"
            else
                return 90
            fi
        }
        fix_chezmoi_remote_for_deploy_key
        printf "remote=%s\n" "${remote}"
    ')
grep -q '^remote=git@github.com:scowalt/dotfiles.git$' <<< "${dotfiles_output}" || fail 'ubuntu.sh: personal SSH key did not restore the direct chezmoi remote'
rm -rf "${dotfiles_tmp}"

for file in "${dotfiles_setup_scripts[@]}"; do
    alias_tmp=$(mktemp -d)
    mkdir -p "${alias_tmp}/home/.ssh"
    printf '%s\n' '# Host github-dotfiles' 'Host github-dotfiles-old' > "${alias_tmp}/home/.ssh/config"
    cp "${alias_tmp}/home/.ssh/config" "${alias_tmp}/expected"
    SETUP_SCRIPT="${repo_root}/${file}" SOURCE_WITHOUT_MAIN="${source_without_main}" HOME="${alias_tmp}/home" bash -c '
        source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
        bootstrap_ssh_config > /dev/null
    '
    cmp -s "${alias_tmp}/expected" "${alias_tmp}/home/.ssh/config" || fail "${file}: github-dotfiles alias was added without a deploy key"
    touch "${alias_tmp}/home/.ssh/dotfiles-deploy-key"
    SETUP_SCRIPT="${repo_root}/${file}" SOURCE_WITHOUT_MAIN="${source_without_main}" HOME="${alias_tmp}/home" bash -c '
        source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
        bootstrap_ssh_config > /dev/null
    '
    awk 'tolower($1) == "host" { for (i=2; i<=NF; i++) if ($i == "github-dotfiles") found=1 } END { exit !found }' "${alias_tmp}/home/.ssh/config" || fail "${file}: exact github-dotfiles alias was not restored for the deploy key"
    alias_mode=$(stat -c %a "${alias_tmp}/home/.ssh/config")
    [[ "${alias_mode}" == 600 ]] || fail "${file}: bootstrapped SSH config is not private"
    rm -rf "${alias_tmp}"
done

for file in "${dotfiles_setup_scripts[@]}"; do
    for method in ssh token deploy; do
        init_tmp=$(mktemp -d)
        mkdir -p "${init_tmp}/home"
        SETUP_SCRIPT="${repo_root}/${file}" SOURCE_WITHOUT_MAIN="${source_without_main}" \
            HOME="${init_tmp}/home" METHOD="${method}" CALL_LOG="${init_tmp}/calls" bash -c '
                source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
                DOTFILES_ACCESS_METHOD="${METHOD}"
                chezmoi() { printf "%s\n" "$*" > "${CALL_LOG}"; }
                initialize_chezmoi > /dev/null
            '
        case "${method}" in
            ssh)
                grep -q '^init --apply --force scowalt/dotfiles --ssh$' "${init_tmp}/calls" || fail "${file}: verified SSH method was not used for initial clone"
                ;;
            token)
                grep -q '^init --apply --force https://github.com/scowalt/dotfiles.git$' "${init_tmp}/calls" || fail "${file}: verified token method was not used for initial clone"
                ;;
            deploy)
                grep -q '^init --apply --force git@github-dotfiles:scowalt/dotfiles.git$' "${init_tmp}/calls" || fail "${file}: verified deploy-key method was not used for initial clone"
                ;;
            *)
                fail "Unexpected dotfiles access method in regression test: ${method}"
                ;;
        esac
        rm -rf "${init_tmp}"
    done
    assert_contains "${file}" 'if ! initialize_chezmoi; then' 'propagated chezmoi initialization failure'
done

for file in "${dotfiles_setup_scripts[@]}"; do
    update_line=$(grep -n '^[[:space:]]*if ! update_chezmoi; then$' "${file}" | tail -n 1 | cut -d: -f1)
    bootstrap_line=$(grep -n '^[[:space:]]*bootstrap_ssh_config$' "${file}" | tail -n 1 | cut -d: -f1)
    [[ -n "${update_line}" && -n "${bootstrap_line}" && "${bootstrap_line}" -lt "${update_line}" ]] || fail "${file}: github-dotfiles alias is not bootstrapped before chezmoi update, or setup rewrites the dotfiles-owned SSH config after apply"
done

for file in "${apt_setup_scripts[@]}"; do
    assert_contains "${file}" 'upgrade --with-new-pkgs' 'safe apt upgrade with new dependencies'
    assert_not_contains "${file}" '(dist-upgrade|full-upgrade)' 'package-removing apt upgrade policy'
done

apt_tmp=$(mktemp -d)
apt_output=$(SETUP_SCRIPT="${repo_root}/ubuntu.sh" SOURCE_WITHOUT_MAIN="${source_without_main}" \
    CALL_LOG="${apt_tmp}/calls" bash -c '
        source <(sed "${SOURCE_WITHOUT_MAIN}" "${SETUP_SCRIPT}")
        can_sudo() { return 0; }
        dpkg() { return 0; }
        # The extracted OpenCode contract exercises ownership separately.
        opencode_apt_upgrade_safe() { return 0; }
        wait_for_network_connectivity() { return 0; }
        apt-mark() { [[ "$1" == "showhold" ]] && return 0; }
        sudo() {
            printf "%s\n" "$*" >> "${CALL_LOG}"
            if [[ "$*" == *"upgrade --with-new-pkgs"* ]]; then
                printf "%s\n" \
                    "The following upgrades have been deferred due to phasing:" \
                    "  python3-software-properties" \
                    "The following packages have been kept back:" \
                    "  linux-generic linux-image-generic" \
                    "0 upgraded, 0 newly installed, 0 to remove and 3 not upgraded."
            fi
            return 0
        }
        update_dependencies
    ')
grep -q 'Packages remain kept back after upgrade: python3-software-properties linux-generic linux-image-generic' <<< "${apt_output}" || fail 'ubuntu.sh: residual phased/kept-back packages lacked an actionable warning'
if grep -q 'System packages updated' <<< "${apt_output}"; then
    fail 'ubuntu.sh: residual kept-back packages were reported as a complete update'
fi
grep -q 'apt-mark unhold tmux' "${apt_tmp}/calls" || fail 'ubuntu.sh: tmux was not unheld after apt upgrade'
rm -rf "${apt_tmp}"

printf '✓ Weekly log audit regression checks passed\n'
