#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "${repo_root}"

bash_setup_scripts=(mac.sh ubuntu.sh wsl.sh pi.sh bazzite.sh)

fail() {
    printf '✗ %s\n' "$1" >&2
    exit 1
}

for file in "${bash_setup_scripts[@]}"; do
    test_root=$(mktemp -d)
    mock_bin="${test_root}/bin"
    package_state="${test_root}/packages"
    command_log="${test_root}/commands"
    mkdir -p "${mock_bin}" "${test_root}/home"
    printf '%s\n' 'npm:pi-ask-user' 'git:github.com/michael-denyer/pstack-claude' > "${package_state}"
    : > "${command_log}"
    unreachable_log="${test_root}/unreachable"

    printf '#!/usr/bin/env bash\nexit 0\n' > "${mock_bin}/npm"
    cat > "${mock_bin}/pi" <<'MOCK_PI'
#!/usr/bin/env bash
set -euo pipefail

printf '%s\n' "$*" >> "${PI_MOCK_COMMAND_LOG}"

case "${1:-}" in
    list)
        printf 'User packages:\n'
        while IFS= read -r package; do
            [[ -n "${package}" ]] && printf '  %s\n' "${package}"
        done < "${PI_MOCK_PACKAGE_STATE}"
        ;;
    remove)
        package=${2:?missing package source}
        if grep -Fxq -- "${package}" "${PI_MOCK_PACKAGE_STATE}"; then
            tmp=$(mktemp)
            grep -Fxv -- "${package}" "${PI_MOCK_PACKAGE_STATE}" > "${tmp}" || :
            mv "${tmp}" "${PI_MOCK_PACKAGE_STATE}"
        else
            exit 1
        fi
        ;;
    install)
        package=${2:?missing package source}
        if [[ "${PI_MOCK_FAIL_PRIVATE_PSTACK:-0}" == "1" && "${package}" == "git:github.com/scowalt/pstack-claude" ]]; then
            printf 'remote: Repository not found.\nfatal: repository '\''https://github.com/scowalt/pstack-claude/'\'' not found\n' >&2
            exit 1
        fi
        if [[ "${PI_MOCK_FAIL_PUBLIC_PACKAGE:-0}" == "1" && "${package}" == "git:github.com/scowalt/skills" ]]; then
            printf 'fatal: unable to access '\''https://github.com/scowalt/skills/'\''\n' >&2
            exit 1
        fi
        if ! grep -Fxq -- "${package}" "${PI_MOCK_PACKAGE_STATE}"; then
            printf '%s\n' "${package}" >> "${PI_MOCK_PACKAGE_STATE}"
        fi
        ;;
    *)
        printf 'Unexpected pi command: %s\n' "$*" >&2
        exit 1
        ;;
esac
MOCK_PI
    chmod +x "${mock_bin}/npm" "${mock_bin}/pi"

    SETUP_SCRIPT="${repo_root}/${file}" \
        HOME="${test_root}/home" \
        PATH="${mock_bin}:${PATH}" \
        PI_MOCK_PACKAGE_STATE="${package_state}" \
        PI_MOCK_COMMAND_LOG="${command_log}" \
        UNREACHABLE_LOG="${unreachable_log}" \
        bash -c '
            source <(awk '\''/^(factory_selected_pi_package|setup_pi_companion_packages)\(\) \{$/ {copy=1} copy {print} /^}$/ {copy=0}'\'' "${SETUP_SCRIPT}")
            print_message() { :; }
            print_success() { :; }
            print_warning() { :; }
            setup_pi_companion_packages > /dev/null
            setup_pi_companion_packages > /dev/null
            printf "%s" "${PI_UNREACHABLE_PACKAGES[*]}" > "${UNREACHABLE_LOG}"
        '

    [[ ! -s "${unreachable_log}" ]] || fail "${file}: reachable packages were recorded as unreachable"

    for legacy in 'npm:pi-ask-user' 'git:github.com/michael-denyer/pstack-claude'; do
        if grep -Fxq -- "${legacy}" "${package_state}"; then
            fail "${file}: legacy Pi package ${legacy} remains installed"
        fi
    done

    for package in 'npm:pi-web-access' 'git:github.com/scowalt/pstack-claude' 'git:github.com/scowalt/skills' 'git:github.com/janestreet/agent_skills'; do
        count=$(grep -Fxc -- "${package}" "${package_state}" || true)
        [[ "${count}" -eq 1 ]] || fail "${file}: expected one installed entry for ${package}, found ${count}"

        install_count=$(grep -Fxc -- "install ${package}" "${command_log}" || true)
        [[ "${install_count}" -eq 2 ]] || fail "${file}: expected ${package} to update on both setup runs, found ${install_count} installs"
    done

    for package in \
        'npm:pi-prose' \
        'npm:@juicesharp/rpiv-ask-user-question' \
        'npm:@juicesharp/rpiv-todo'; do
        if grep -Fxq -- "${package}" "${package_state}"; then
            fail "${file}: removed package ${package} is installed"
        fi
        if grep -Fxq "install ${package}" "${command_log}"; then
            fail "${file}: attempted to install removed package ${package}"
        fi
    done

    install_line=$(grep -nFx 'install npm:pi-web-access' "${command_log}" | head -n 1 | cut -d: -f1)
    for legacy in 'npm:pi-ask-user' 'git:github.com/michael-denyer/pstack-claude'; do
        remove_count=$(grep -Fxc -- "remove ${legacy}" "${command_log}" || true)
        [[ "${remove_count}" -eq 1 ]] || fail "${file}: expected one removal of ${legacy}, found ${remove_count}"

        remove_line=$(grep -nFx -- "remove ${legacy}" "${command_log}" | cut -d: -f1)
        [[ "${remove_line}" -lt "${install_line}" ]] || fail "${file}: installed packages before removing ${legacy}"
    done

    : > "${package_state}"
    : > "${command_log}"
    warning_log="${test_root}/warnings"
    : > "${warning_log}"
    SETUP_SCRIPT="${repo_root}/${file}" \
        HOME="${test_root}/home" \
        PATH="${mock_bin}:${PATH}" \
        PI_MOCK_PACKAGE_STATE="${package_state}" \
        PI_MOCK_COMMAND_LOG="${command_log}" \
        PI_MOCK_FAIL_PRIVATE_PSTACK=1 \
        WARNING_LOG="${warning_log}" \
        UNREACHABLE_LOG="${unreachable_log}" \
        bash -c '
            source <(awk '\''/^(factory_selected_pi_package|setup_pi_companion_packages)\(\) \{$/ {copy=1} copy {print} /^}$/ {copy=0}'\'' "${SETUP_SCRIPT}")
            print_message() { :; }
            print_success() { :; }
            print_warning() { printf "%s\n" "$*" >> "${WARNING_LOG}"; }
            setup_pi_companion_packages > /dev/null
            printf "%s" "${PI_UNREACHABLE_PACKAGES[*]}" > "${UNREACHABLE_LOG}"
            PI_MOCK_FAIL_PRIVATE_PSTACK=0 setup_pi_companion_packages > /dev/null
            printf "%s" "${PI_UNREACHABLE_PACKAGES[*]}" > "${UNREACHABLE_LOG}.after-access"
        ' || fail "${file}: private pstack-claude auth failure should not fail setup_pi_companion_packages"

    unreachable=$(< "${unreachable_log}")
    [[ "${unreachable}" == 'git:github.com/scowalt/pstack-claude' ]] || \
        fail "${file}: inaccessible private pstack-claude was not recorded as unreachable"
    [[ ! -s "${unreachable_log}.after-access" ]] || \
        fail "${file}: a later run with access kept pstack-claude in the unreachable list"

    grep -Fq 'Skipping private Pi package git:github.com/scowalt/pstack-claude' "${warning_log}" || \
        fail "${file}: missing skip warning when private pstack-claude is inaccessible"

    for package in 'npm:pi-web-access' 'git:github.com/scowalt/skills' 'git:github.com/janestreet/agent_skills'; do
        grep -Fxq -- "${package}" "${package_state}" || \
            fail "${file}: expected ${package} to install even when private pstack-claude is skipped"
    done

    if SETUP_SCRIPT="${repo_root}/${file}" \
        HOME="${test_root}/home" \
        PATH="${mock_bin}:${PATH}" \
        PI_MOCK_PACKAGE_STATE="${package_state}" \
        PI_MOCK_COMMAND_LOG="${command_log}" \
        PI_MOCK_FAIL_PUBLIC_PACKAGE=1 \
        UNREACHABLE_LOG="${unreachable_log}" \
        bash -c '
            source <(awk '\''/^(factory_selected_pi_package|setup_pi_companion_packages)\(\) \{$/ {copy=1} copy {print} /^}$/ {copy=0}'\'' "${SETUP_SCRIPT}")
            print_message() { :; }
            print_success() { :; }
            print_warning() { :; }
            status=0
            setup_pi_companion_packages > /dev/null || status=$?
            printf "%s" "${PI_UNREACHABLE_PACKAGES[*]}" > "${UNREACHABLE_LOG}"
            exit "${status}"
        '; then
        fail "${file}: public companion package failure should fail setup_pi_companion_packages"
    fi
    [[ ! -s "${unreachable_log}" ]] || fail "${file}: a public package failure was recorded as unreachable"

    : > "${command_log}"
    printf '%s\n' 'git:github.com/scowalt/pstack-claude' > "${package_state}"
    mkdir -p "${test_root}/overlay-home/.agents/overlays/work"
    printf '%s\n' 'git:git.example.com/owner/pstack-claude' > "${test_root}/overlay-home/.agents/overlays/work/pstack-package.txt"
    SETUP_SCRIPT="${repo_root}/${file}" \
        HOME="${test_root}/overlay-home" \
        PATH="${mock_bin}:${PATH}" \
        PI_MOCK_PACKAGE_STATE="${package_state}" \
        PI_MOCK_COMMAND_LOG="${command_log}" \
        bash -c '
            source <(awk '\''/^(factory_selected_pi_package|setup_pi_companion_packages)\(\) \{$/ {copy=1} copy {print} /^}$/ {copy=0}'\'' "${SETUP_SCRIPT}")
            print_message() { :; }
            print_success() { :; }
            print_warning() { :; }
            setup_pi_companion_packages > /dev/null
        ' || fail "${file}: overlay pstack-package.txt failed setup_pi_companion_packages"

    grep -Fxq 'remove git:github.com/scowalt/pstack-claude' "${command_log}" || \
        fail "${file}: overlay pstack-package.txt did not remove default git:github.com/scowalt/pstack-claude"
    grep -Fxq 'git:git.example.com/owner/pstack-claude' "${package_state}" || \
        fail "${file}: overlay pstack-package.txt did not install override package"
    if grep -Fxq 'git:github.com/scowalt/pstack-claude' "${package_state}"; then
        fail "${file}: overlay pstack-package.txt left default git:github.com/scowalt/pstack-claude installed"
    fi

    rm -rf "${test_root}"
done

printf '✓ Pi companion package contract checks passed\n'
