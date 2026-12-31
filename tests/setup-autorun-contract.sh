#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "${tmp}"' EXIT
python3 - "${tmp}" <<'PY'
import pathlib, sys
sys.path.insert(0, str(pathlib.Path('tests').resolve()))
from extract_setup_fixture import definitions, validate_function
source = pathlib.Path('ubuntu.sh').read_text()
root = pathlib.Path(sys.argv[1])
root.joinpath('helpers.sh').write_text(definitions(source))
start = source.index("    : 'BEGIN_BB_SERVER_CALLER'")
end = source.index('    if ! prepare_pi_profile_permissions; then', start)
caller = 'bb_caller() {\n' + source[start:end] + '}\n'
validate_function(caller)
root.joinpath('caller.sh').write_text(caller)
mac = pathlib.Path('mac.sh').read_text()
root.joinpath('mac-helpers.sh').write_text(definitions(mac))
start = mac.index('    if setup_has_agent_ide bb; then\n        setup_bb_machine mac')
end = mac.index('    install_claude_code || _setup_had_errors=1', start)
caller = 'mac_bb_caller() {\n' + mac[start:end] + '}\n'
validate_function(caller)
root.joinpath('mac-caller.sh').write_text(caller)
PY
fail() { printf 'setup-autorun contract: %s\n' "$1" >&2; exit 1; }
export SETUP_AUTORUN_TEST_ROOT="${tmp}"
unset BB_DATA_DIR
home="${tmp}/home"
runner="${home}/.local/bin/setup-autorun"
units="${home}/.config/systemd/user"
mkdir -p "${tmp}/bin" "${home}"

cat > "${tmp}/bin/systemctl" <<'MOCK'
#!/bin/sh
printf '%s\n' "$*" >> "${SETUP_AUTORUN_TEST_ROOT}/systemctl.log"
case "$*" in *"${SYSTEMCTL_FAIL_ON:-no such command}"*) exit 1 ;; esac
MOCK
cat > "${tmp}/install" <<'MOCK'
#!/usr/bin/env bash
: > "${SETUP_AUTORUN_TEST_ROOT}/systemctl.log"
HOME="${SETUP_AUTORUN_TEST_ROOT}/home" PATH="${SETUP_AUTORUN_TEST_ROOT}/bin:${PATH}" \
    bash -c 'source "$1"; install_setup_autorun' _ "${SETUP_AUTORUN_TEST_ROOT}/helpers.sh"
MOCK
chmod +x "${tmp}/bin/systemctl" "${tmp}/install"

"${tmp}/install" > /dev/null
modes=$(stat -c %a "${runner}" "${units}/setup-autorun.service" "${units}/setup-autorun.timer")
[[ "${modes}" == $'755\n644\n644' ]] || fail 'first install modes'
calls=$(<"${tmp}/systemctl.log")
[[ "${calls}" == $'--user daemon-reload\n--user enable --now setup-autorun.timer' ]] || fail 'first install enables the timer'
grep -q "exec %h/.local/bin/setup-autorun" "${units}/setup-autorun.service" || fail 'service runs the runner'
grep -q '^Unit=setup-autorun.service$' "${units}/setup-autorun.timer" || fail 'timer starts the service'

out=$("${tmp}/install")
[[ "${out}" == *'already installed'* && ! -s "${tmp}/systemctl.log" ]] || fail 'unchanged rerun touches nothing'
leftovers=$(find "${home}" -name '*.setup-new')
[[ -z "${leftovers}" ]] || fail 'temporary files are removed'

cp "${runner}" "${tmp}/first-runner"
printf '#!/bin/sh\necho stale\n' > "${runner}"
chmod 775 "${runner}"
exec 3< "${runner}"
"${tmp}/install" > /dev/null
held=$(cat <&3)
exec 3<&-
[[ "${held}" == *stale* ]] || fail 'running copy keeps its bytes'
mode=$(stat -c %a "${runner}")
cmp -s "${tmp}/first-runner" "${runner}" && [[ "${mode}" == 755 ]] || fail 'stale runner is replaced'
calls=$(<"${tmp}/systemctl.log")
[[ "${calls}" == '--user daemon-reload' ]] || fail 'update reloads without enabling'

chmod 664 "${units}/setup-autorun.timer"
"${tmp}/install" > /dev/null
mode=$(stat -c %a "${units}/setup-autorun.timer")
[[ "${mode}" == 644 ]] || fail 'mode drift is repaired'

for failing in daemon-reload enable; do
    rm "${units}/setup-autorun.timer"
    status=0
    SYSTEMCTL_FAIL_ON="${failing}" "${tmp}/install" > /dev/null 2>&1 || status=$?
    [[ "${status}" -ne 0 ]] || fail "failed ${failing} is reported"
    "${tmp}/install" > /dev/null
    calls=$(<"${tmp}/systemctl.log")
    [[ "${calls}" == *'enable --now setup-autorun.timer'* ]] || fail "failed ${failing} is retried on the next run"
done

cat > "${tmp}/caller" <<'MOCK'
#!/usr/bin/env bash
print_error() { printf 'ERROR: %s\n' "$1"; }
setup_has_agent_ide() { [[ ",${AGENT_IDE:-bb}," == *",$1,"* ]]; }
bb_server_platform_ready() { return "${PLATFORM_STATUS:-0}"; }
install_setup_autorun() { echo INSTALL; return "${INSTALL_STATUS:-0}"; }
setup_bb_server() { echo SERVER; }
refresh_bb_plugins() { :; }
check_setup_log_watcher() { :; }
setup_bb_machine() { echo MACHINE; }
source "${SETUP_AUTORUN_TEST_ROOT}/caller.sh"
_setup_had_errors=0
_bb_selection_status=$1
bb_caller
echo "ERRORS=${_setup_had_errors}"
MOCK
chmod +x "${tmp}/caller"
export HEADLESS=1
out=$("${tmp}/caller" 0)
[[ "${out}" == *INSTALL*SERVER*ERRORS=0* ]] || fail 'BB_SERVER=1 installs the rerun before the server'
out=$(INSTALL_STATUS=1 "${tmp}/caller" 0)
[[ "${out}" == *'Could not install the idle-agent setup rerun.'*SERVER*ERRORS=1* ]] || fail 'install failure is aggregated and the server still runs'
out=$(PLATFORM_STATUS=1 "${tmp}/caller" 0)
[[ "${out}" != *INSTALL* && "${out}" == *ERRORS=1* ]] || fail 'unready platform skips the rerun'
out=$("${tmp}/caller" 1)
[[ "${out}" == *INSTALL*MACHINE*ERRORS=0* ]] || fail 'a headless bb host without the server installs the rerun'
out=$(INSTALL_STATUS=1 "${tmp}/caller" 1)
[[ "${out}" == *'Could not install the idle-agent setup rerun.'*MACHINE*ERRORS=1* ]] || fail 'bb host install failure is aggregated'
out=$(HEADLESS=0 "${tmp}/caller" 1)
[[ "${out}" != *INSTALL* && "${out}" == *MACHINE* ]] || fail 'a bb host without HEADLESS=1 skips the rerun'
out=$(AGENT_IDE=other "${tmp}/caller" 1)
[[ "${out}" != *INSTALL* ]] || fail 'a host with no agent IDE to check skips the rerun'
out=$("${tmp}/caller" 2)
[[ "${out}" != *INSTALL* ]] || fail 'an invalid BB_SERVER skips the rerun'
out=$(HEADLESS=0 "${tmp}/caller" 0)
[[ "${out}" != *INSTALL* && "${out}" == *SERVER*ERRORS=0* ]] || fail 'BB_SERVER=1 without HEADLESS=1 skips the rerun'
out=$(AGENT_IDE=wonderbase "${tmp}/caller" 0)
[[ "${out}" == *INSTALL*ERRORS=0* && "${out}" != *SERVER* ]] || fail 'Wonderbase installs the rerun without the bb server'
out=$(AGENT_IDE=wonderbase INSTALL_STATUS=1 "${tmp}/caller" 1)
[[ "${out}" == *'Could not install the idle-agent setup rerun.'*ERRORS=1* && "${out}" != *MACHINE* ]] || fail 'Wonderbase install failure is aggregated'
out=$(AGENT_IDE=wonderbase HEADLESS=0 "${tmp}/caller" 0)
[[ "${out}" != *INSTALL* ]] || fail 'Wonderbase without HEADLESS=1 skips the rerun'
out=$(AGENT_IDE=bb,wonderbase "${tmp}/caller" 0)
installs=$(grep -c INSTALL <<< "${out}")
[[ "${installs}" == 1 && "${out}" == *SERVER* ]] || fail 'bb and Wonderbase install the rerun once'
out=$(AGENT_IDE=bb,wonderbase "${tmp}/caller" 1)
installs=$(grep -c INSTALL <<< "${out}")
[[ "${installs}" == 1 && "${out}" == *INSTALL*MACHINE* ]] || fail 'Wonderbase installs the rerun once on a bb machine-preparation host'
unset HEADLESS

mac_home="${tmp}/mac-home"
mac_runner="${mac_home}/.local/bin/setup-autorun"
mac_plist="${mac_home}/Library/LaunchAgents/com.scowalt.setup-autorun.plist"
uid=$(id -u)
mac_job="gui/${uid}/com.scowalt.setup-autorun"
mkdir -p "${tmp}/mac-bin" "${mac_home}"
cat > "${tmp}/mac-bin/launchctl" <<'MOCK'
#!/bin/sh
root="${SETUP_AUTORUN_TEST_ROOT}"
printf '%s\n' "$*" >> "${root}/launchctl.log"
case "$*" in *"${LAUNCHCTL_FAIL_ON:-no such command}"*) exit 1 ;; esac
case "$1" in
    print) case "$2" in */*/*) [ -e "${root}/loaded" ] ;; *) [ -z "${LAUNCHCTL_NO_GUI:-}" ] ;; esac ;;
    bootstrap) : > "${root}/loaded" ;;
    bootout) rm -f -- "${root}/loaded" ;;
esac
MOCK
cat > "${tmp}/mac-install" <<'MOCK'
#!/usr/bin/env bash
: > "${SETUP_AUTORUN_TEST_ROOT}/launchctl.log"
HOME="${SETUP_AUTORUN_TEST_ROOT}/mac-home" PATH="${SETUP_AUTORUN_TEST_ROOT}/mac-bin:${PATH}" \
    bash -c 'source "$1"; install_setup_autorun' _ "${SETUP_AUTORUN_TEST_ROOT}/mac-helpers.sh"
MOCK
chmod +x "${tmp}/mac-bin/launchctl" "${tmp}/mac-install"
plist_value() {
    python3 -c 'import plistlib, sys; value = plistlib.load(open(sys.argv[1], "rb"))
for key in sys.argv[2:]: value = value[key]
print(value)' "${mac_plist}" "$@"
}
mac_calls() { cat "${tmp}/launchctl.log"; }

out=$(LAUNCHCTL_NO_GUI=1 "${tmp}/mac-install")
[[ "${out}" == *'starts at the next login'* && -e "${mac_plist}" && ! -e "${tmp}/loaded" ]] || fail 'macOS without a login session writes the job and waits for login'
rm -f -- "${mac_plist}"
"${tmp}/mac-install" > /dev/null
modes=$(stat -c %a "${mac_runner}" "${mac_plist}")
[[ "${modes}" == $'755\n644' ]] || fail 'macOS first install modes'
[[ -d "${mac_home}/.local/state/setup-autorun" ]] || fail 'macOS log directory exists before launchd opens the log'
calls=$(mac_calls)
[[ "${calls}" == "print gui/${uid}"$'\n'"print ${mac_job}"$'\n'"bootstrap gui/${uid} ${mac_plist}" ]] || fail 'macOS first install loads the job'
job=$(plist_value Label; plist_value ProgramArguments; plist_value StartInterval; plist_value StandardOutPath)
[[ "${job}" == "com.scowalt.setup-autorun"$'\n'"['${mac_runner}']"$'\n600\n'"${mac_home}/.local/state/setup-autorun/launchd.log" ]] \
    || fail 'job runs the runner every ten minutes and logs to the state directory'
job_path=$(plist_value EnvironmentVariables PATH)
[[ ":${job_path}:" == *":${mac_home}/.local/bin:"* && ":${job_path}:" == *:/opt/homebrew/bin:* ]] || fail 'job PATH finds bb, gh and jq'
grep -q 'https://scripts.scowalt.com/setup/mac.sh' "${mac_runner}" || fail 'macOS runner downloads mac.sh'

out=$("${tmp}/mac-install")
calls=$(mac_calls)
[[ "${out}" == *'already installed'* && "${calls}" != *boot* ]] || fail 'unchanged macOS rerun loads nothing'
leftovers=$(find "${mac_home}" -name '*.setup-new')
[[ -z "${leftovers}" ]] || fail 'macOS temporary files are removed'

printf '#!/bin/sh\necho stale\n' > "${mac_runner}"
chmod 775 "${mac_runner}"
"${tmp}/mac-install" > /dev/null
calls=$(mac_calls)
mode=$(stat -c %a "${mac_runner}")
grep -q 'bb thread list' "${mac_runner}" && [[ "${mode}" == 755 && "${calls}" != *boot* ]] \
    || fail 'a stale macOS runner is replaced without reloading the job'

printf 'stale\n' > "${mac_plist}"
status=0
out=$(SETUP_AUTORUN=1 "${tmp}/mac-install") || status=$?
calls=$(mac_calls)
[[ "${status}" -ne 0 && "$(<"${mac_plist}")" == stale && "${calls}" != *boot* && "${out}" == *'run mac.sh by hand'* ]] \
    || fail 'a run started by the job reports a job definition it cannot reload'
"${tmp}/mac-install" > /dev/null
calls=$(mac_calls)
job=$(plist_value Label)
[[ "${job}" == com.scowalt.setup-autorun && "${calls}" == *"bootout ${mac_job}"*"bootstrap gui/${uid} ${mac_plist}"* ]] \
    || fail 'a manual run reloads a changed job definition'

printf 'stale\n' > "${mac_plist}"
status=0
out=$(LAUNCHCTL_FAIL_ON=bootstrap "${tmp}/mac-install") || status=$?
attempts=$(grep -c '^bootstrap' "${tmp}/launchctl.log")
[[ "${status}" -ne 0 && "${attempts}" == 5 && "${out}" == *'Could not reload'* ]] || fail 'a reload retries bootstrap, then reports failure'
"${tmp}/mac-install" > /dev/null
[[ -e "${tmp}/loaded" ]] || fail 'a failed reload loads the job on the next run'

rm -f -- "${tmp}/loaded"
status=0
LAUNCHCTL_FAIL_ON=bootstrap "${tmp}/mac-install" > /dev/null 2>&1 || status=$?
[[ "${status}" -ne 0 ]] || fail 'a failed bootstrap is reported'
"${tmp}/mac-install" > /dev/null
[[ -e "${tmp}/loaded" ]] || fail 'a failed bootstrap is retried on the next run'

cat > "${tmp}/mac-caller" <<'MOCK'
#!/usr/bin/env bash
print_error() { printf 'ERROR: %s\n' "$1"; }
setup_has_agent_ide() { [[ ",${AGENT_IDE:-bb}," == *",$1,"* ]]; }
setup_bb_machine() { echo MACHINE; }
refresh_bb_plugins() { echo REFRESH; }
install_setup_autorun() { echo INSTALL; return "${INSTALL_STATUS:-0}"; }
source "${SETUP_AUTORUN_TEST_ROOT}/mac-caller.sh"
_setup_had_errors=0
mac_bb_caller
echo "ERRORS=${_setup_had_errors}"
MOCK
chmod +x "${tmp}/mac-caller"
out=$(HEADLESS=1 "${tmp}/mac-caller")
[[ "${out}" == *MACHINE*REFRESH*INSTALL*ERRORS=0* ]] || fail 'a headless macOS bb host installs the rerun'
out=$(HEADLESS=1 INSTALL_STATUS=1 "${tmp}/mac-caller")
[[ "${out}" == *'Could not install the idle-agent setup rerun.'*ERRORS=1* ]] || fail 'macOS install failure is aggregated'
for headless in '' 0 true; do
    out=$(HEADLESS="${headless}" "${tmp}/mac-caller")
    [[ "${out}" == *MACHINE* && "${out}" != *INSTALL* ]] || fail "HEADLESS='${headless}' skips the macOS rerun"
done
out=$(HEADLESS=1 AGENT_IDE=wonderbase "${tmp}/mac-caller")
[[ "${out}" != *INSTALL* ]] || fail 'a macOS host without bb skips the rerun'
cat > "${tmp}/bin/curl" <<'MOCK'
#!/bin/sh
[ "${CURL_STATUS:-0}" = 0 ] || exit 22
while [ "$#" -gt 1 ]; do [ "$1" = -o ] && out=$2; shift; done
cp "${CURL_BODY}" "${out}"
MOCK
cat > "${tmp}/bin/bb" <<'MOCK'
#!/bin/sh
[ "${BB_STATUS:-0}" = 0 ] || exit 1
if [ "$1" = machine ]; then
    [ "$2" = show ] && grep -qx "$3" "${BB_DATA_DIR}/known-hosts" 2> /dev/null
    exit
fi
limit=200
host=
while [ "$#" -gt 0 ]; do
    case "$1" in --limit) limit=$2 ;; --host) host=$2 ;; esac
    shift
done
if [ -n "${BB_DATA_DIR:-}" ]; then
    threads=$(cat "${BB_DATA_DIR}/threads.json") || exit 1
else
    threads=${BB_THREADS}
fi
printf '%s\n' "${threads}" | jq -c --argjson n "${limit}" --arg host "${host}" \
    '[.[] | select($host == "" or .environmentHostId == $host)] | .[:$n]'
MOCK
cat > "${tmp}/bin/sudo" <<'MOCK'
#!/bin/sh
[ "$*" = '-n true' ] && [ "${SUDO_STATUS:-0}" = 0 ]
MOCK
cat > "${tmp}/setup-v1.sh" <<'MOCK'
#!/bin/sh
echo ran >> "${SETUP_AUTORUN_TEST_ROOT}/ran"
exit "${SETUP_FIXTURE_STATUS:-0}"
MOCK
cat > "${tmp}/setup-v2.sh" <<'MOCK'
#!/bin/sh
echo ran >> "${SETUP_AUTORUN_TEST_ROOT}/ran"
MOCK
printf 'not a script\n' > "${tmp}/html"
cat > "${tmp}/autorun" <<'MOCK'
#!/usr/bin/env bash
root="${SETUP_AUTORUN_TEST_ROOT}"
idle='[{"status":"idle"},{"status":"error"}]'
CURL_BODY="${CURL_BODY:-${root}/setup-v1.sh}" BB_THREADS="${BB_THREADS:-${idle}}" \
    SETUP_AUTORUN_BB_MACHINES_DIR="${BB_MACHINES:-${root}/no-bb-machines}" \
    SETUP_AUTORUN_WONDERBASE_DB="${WONDERBASE_DB:-${root}/no-wonderbase.sqlite}" \
    XDG_RUNTIME_DIR="${root}/runtime" SETUP_AUTORUN_STATE_DIR="${root}/state" PATH="${AUTORUN_PATH:-${root}/bin:${PATH}}" "${AUTORUN_RUNNER}" "$@"
MOCK
chmod +x "${tmp}/bin/curl" "${tmp}/bin/bb" "${tmp}/bin/sudo" "${tmp}/autorun"
state="${tmp}/state"
mkdir -p "${tmp}/nobb"
cp "${tmp}/bin/curl" "${tmp}/nobb/curl"
wonderbase_db() {
    rm -f -- "${tmp}/wonderbase.sqlite"
    python3 - "${tmp}/wonderbase.sqlite" "$@" <<'PY'
import json, sqlite3, sys
# Each argument is thread:status[:request]. A request is a runtime request on the run's turn:
# ask (a live question), ask-by-message, refresh (auth_refresh), answered, or held (queueHeld).
db = sqlite3.connect(sys.argv[1])
db.executescript("""
CREATE TABLE orchestration_v2_projection_threads (thread_id TEXT PRIMARY KEY, title TEXT NOT NULL);
CREATE TABLE orchestration_v2_projection_runs (run_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, status TEXT NOT NULL, requested_at TEXT NOT NULL, payload_json TEXT NOT NULL);
CREATE TABLE orchestration_v2_projection_run_attempts (attempt_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, run_id TEXT NOT NULL);
CREATE TABLE orchestration_v2_projection_provider_turns (provider_turn_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, run_attempt_id TEXT);
CREATE TABLE orchestration_v2_projection_runtime_requests (runtime_request_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, provider_turn_id TEXT, kind TEXT NOT NULL, status TEXT NOT NULL, payload_json TEXT NOT NULL);
""")
requests = {
    "ask": ("user_input", "pending", "live"),
    "ask-by-message": ("user_input", "pending", "message"),
    "refresh": ("auth_refresh", "pending", "live"),
    "answered": ("user_input", "resolved", "live"),
}
for n, spec in enumerate(sys.argv[2:]):
    thread, status, *extra = spec.split(":")
    request = extra[0] if extra else None
    run, attempt, turn = f"run{n}", f"attempt{n}", f"turn{n}"
    db.execute("INSERT OR IGNORE INTO orchestration_v2_projection_threads VALUES (?, ?)", (thread, f"Thread {thread}"))
    db.execute("INSERT INTO orchestration_v2_projection_runs VALUES (?, ?, ?, ?, ?)",
               (run, thread, status, f"2026-12-07T20:09:{n:02}.000Z", json.dumps({"queueHeld": request == "held"})))
    db.execute("INSERT INTO orchestration_v2_projection_run_attempts VALUES (?, ?, ?)", (attempt, thread, run))
    db.execute("INSERT INTO orchestration_v2_projection_provider_turns VALUES (?, ?, ?)", (turn, thread, attempt))
    if request in requests:
        kind, state, capability = requests[request]
        db.execute("INSERT INTO orchestration_v2_projection_runtime_requests VALUES (?, ?, ?, ?, ?, ?)",
                   (f"request{n}", thread, turn, kind, state, json.dumps({"responseCapability": {"type": capability}})))
db.commit()
PY
}
nobb="${tmp}/nobb:/usr/bin:/bin"
check_runner() {
    local platform=$1 out status count recorded now many machines local_busy
    export AUTORUN_RUNNER=$2
    rm -rf -- "${state}" "${tmp}/ran" "${tmp}/runtime" "${tmp}/bb-machines"
    runs() { [[ ! -f "${tmp}/ran" ]] || wc -l < "${tmp}/ran"; }

    out=$(BB_THREADS='[{"status":"active"},{"status":"pending"},{"status":"idle"}]' "${tmp}/autorun")
    [[ "${out}" == 'skip: 2 bb thread(s) running' ]] || fail 'busy threads skip'
    many=$(jq -nc '[range(250) | {status: "idle"}] + [{status: "active"}]')
    out=$(BB_THREADS="${many}" "${tmp}/autorun")
    [[ "${out}" == 'skip: 1 bb thread(s) running' ]] || fail 'a busy thread past the first 200 skips'
    out=$(BB_STATUS=1 "${tmp}/autorun" 2> /dev/null)
    [[ "${out}" == 'skip: could not list bb threads' ]] || fail 'bb failure skips'

    machines="${tmp}/bb-machines"
    mkdir -p "${machines}/server-a" "${machines}/server-b"
    printf 'host_me\n' > "${machines}/server-a/host-id"
    printf 'host_me\n' > "${machines}/server-b/host-id"
    printf '[]\n' > "${machines}/server-b/threads.json"
    printf 'host_me\n' > "${machines}/server-a/known-hosts"
    printf 'host_me\n' > "${machines}/server-b/known-hosts"
    local_busy='[{"status":"active"}]'
    printf '[{"status":"active","environmentHostId":"host_other"},{"status":"idle","environmentHostId":"host_me"}]\n' > "${machines}/server-a/threads.json"
    out=$(BB_MACHINES="${machines}" BB_THREADS="${local_busy}" "${tmp}/autorun" --dry-run)
    [[ "${out}" == 'would run: new version'* ]] || fail 'an enrolled host ignores threads on other hosts and has no local server to ask'
    printf '[{"status":"stopping","environmentHostId":"host_me"}]\n' > "${machines}/server-a/threads.json"
    out=$(BB_MACHINES="${machines}" "${tmp}/autorun")
    [[ "${out}" == 'skip: 1 bb thread(s) running' ]] || fail 'a thread on this host in any enrolled server skips'
    rm -- "${machines}/server-a/threads.json"
    out=$(BB_MACHINES="${machines}" "${tmp}/autorun" 2> /dev/null)
    [[ "${out}" == 'skip: could not list bb threads from server-a' ]] || fail 'an unreachable enrolled server skips'
    printf '[]\n' > "${machines}/server-a/threads.json"
    : > "${machines}/server-b/host-id"
    out=$(BB_MACHINES="${machines}" "${tmp}/autorun")
    [[ "${out}" == 'skip: could not list bb threads from server-b' ]] || fail 'an empty host id skips'
    printf 'host_me\n' > "${machines}/server-b/host-id"
    printf 'host_old\n' > "${machines}/server-a/host-id"
    out=$(BB_MACHINES="${machines}" "${tmp}/autorun")
    [[ "${out}" == 'skip: could not list bb threads from server-a' ]] || fail 'a host id the server does not know skips'
    printf 'host_me\r\n' > "${machines}/server-a/host-id"
    out=$(BB_MACHINES="${machines}" "${tmp}/autorun")
    [[ "${out}" == 'skip: could not list bb threads from server-a' ]] || fail 'a malformed host id skips'
    printf 'host_me\n' > "${machines}/server-a/host-id"
    chmod 000 "${machines}/server-a/host-id"
    if ! cat "${machines}/server-a/host-id" > /dev/null 2>&1; then
        out=$(BB_MACHINES="${machines}" "${tmp}/autorun")
        [[ "${out}" == 'skip: could not list bb threads from server-a' ]] || fail 'an unreadable host id skips'
    fi
    chmod 644 "${machines}/server-a/host-id"
    out=$(BB_MACHINES="${machines}" SUDO_STATUS=1 "${tmp}/autorun")
    [[ "${out}" == 'skip: passwordless sudo unavailable' ]] || fail 'an enrolled host without passwordless sudo skips'
    out=$(BB_MACHINES="${machines}" "${tmp}/autorun" --dry-run)
    [[ "${out}" == 'would run: new version'* ]] || fail 'an idle enrolled host with a known host id runs'
    [[ ! -e "${tmp}/ran" && ! -s "${state}/seen-hashes" ]] || fail 'enrolled-host checks record nothing'

    wonderbase_db a:running b:waiting c:queued d:completed e:failed f:interrupted g:cancelled
    out=$(AUTORUN_PATH="${nobb}" WONDERBASE_DB="${tmp}/wonderbase.sqlite" "${tmp}/autorun")
    [[ "${out}" == 'skip: 3 Wonderbase run(s) active' ]] || fail 'active Wonderbase runs skip'
    out=$(WONDERBASE_DB="${tmp}/wonderbase.sqlite" "${tmp}/autorun")
    [[ "${out}" == 'skip: 3 Wonderbase run(s) active' ]] || fail 'Wonderbase is checked when bb is idle'
    wonderbase_db a:completed b:failed
    out=$(AUTORUN_PATH="${nobb}" WONDERBASE_DB="${tmp}/wonderbase.sqlite" "${tmp}/autorun" --dry-run)
    [[ "${out}" == 'would run: new version'* ]] || fail 'idle Wonderbase lets the run go ahead without bb'
    wonderbase_db a:completed a:running:ask a:queued b:waiting:ask c:queued:held
    out=$(AUTORUN_PATH="${nobb}" WONDERBASE_DB="${tmp}/wonderbase.sqlite" "${tmp}/autorun" --dry-run)
    [[ "${out}" == 'would run: new version'* ]] \
        || fail 'runs waiting on a question, runs queued behind them and held runs do not block setup'
    wonderbase_db a:running:ask b:running:ask-by-message c:running:refresh d:running:answered e:running e:queued f:queued
    out=$(AUTORUN_PATH="${nobb}" WONDERBASE_DB="${tmp}/wonderbase.sqlite" "${tmp}/autorun")
    [[ "${out}" == 'skip: 5 Wonderbase run(s) active' ]] \
        || fail 'a run past its question, an app-answered request, a queued run that can start and working runs skip'
    out=$(BB_THREADS='[{"status":"active"}]' WONDERBASE_DB="${tmp}/wonderbase.sqlite" "${tmp}/autorun")
    [[ "${out}" == 'skip: 1 bb thread(s) running' ]] || fail 'busy bb skips when Wonderbase is idle'
    printf 'not a database' > "${tmp}/wonderbase.sqlite"
    out=$(AUTORUN_PATH="${nobb}" WONDERBASE_DB="${tmp}/wonderbase.sqlite" "${tmp}/autorun" 2> /dev/null)
    [[ "${out}" == 'skip: could not read Wonderbase runs' ]] || fail 'unreadable Wonderbase state skips'
    out=$(AUTORUN_PATH="${nobb}" "${tmp}/autorun")
    [[ "${out}" == 'skip: found neither bb nor Wonderbase to check' ]] || fail 'a host with no agent server to check skips'
    out=$(CURL_STATUS=1 "${tmp}/autorun")
    [[ "${out}" == 'skip: could not download'* ]] || fail 'download failure skips'
    out=$(CURL_BODY="${tmp}/html" "${tmp}/autorun")
    [[ "${out}" == 'skip: download is not a script' ]] || fail 'non-script skips'
    out=$("${tmp}/autorun" --dry-run)
    [[ "${out}" == 'would run: new version'* ]] || fail 'dry run reports a new version'
    [[ ! -e "${tmp}/ran" ]] || fail 'nothing ran before an idle real check'
    mkdir -p "${tmp}/runtime"
    if [[ "${platform}" == ubuntu ]]; then
        exec 8> "${tmp}/runtime/machine-setup.lock"
        flock -n 8
        out=$("${tmp}/autorun")
        exec 8>&-
    else
        mkdir "${tmp}/runtime/machine-setup.lock.d"
        printf '%s\n' "$$" > "${tmp}/runtime/machine-setup.lock.d/pid"
        out=$("${tmp}/autorun")
        rm -rf -- "${tmp}/runtime/machine-setup.lock.d"
    fi
    [[ "${out}" == 'skip: another machine setup run is in progress' && ! -s "${state}/seen-hashes" ]] || fail 'a running setup is not interrupted or recorded'

    status=0
    out=$(SETUP_FIXTURE_STATUS=3 "${tmp}/autorun") || status=$?
    count=$(runs)
    [[ "${status}" == 3 && "${out}" == *'run: new version'*'done: exit 3'* && "${count}" == 1 ]] || fail 'idle new version runs and returns its status'
    recorded=$(cut -f3,4 "${state}/runs.tsv")
    [[ "${recorded}" == $'new version\t3' ]] || fail 'run is recorded'
    out=$("${tmp}/autorun")
    count=$(runs)
    [[ "${out}" == 'skip: version '*' already ran and last run was 0m ago' && "${count}" == 1 ]] || fail 'same version waits an hour'
    out=$(CURL_BODY="${tmp}/setup-v2.sh" "${tmp}/autorun")
    count=$(runs)
    [[ "${out}" == *'run: new version'* && "${count}" == 2 ]] || fail 'new version runs at once'
    now=$(date +%s)
    echo $(( now - 3601 )) > "${state}/last-run"
    out=$("${tmp}/autorun")
    count=$(runs)
    [[ "${out}" == *'run: hourly rerun'* && "${count}" == 3 ]] || fail 'hourly rerun after an hour'

    exec 9> "${state}/lock"
    flock -n 9
    out=$("${tmp}/autorun")
    exec 9>&-
    [[ "${out}" == 'skip: another setup-autorun holds the lock' ]] || fail 'lock prevents overlap'
}
(
    export HOME="${home}" AUTORUN_RUNNER="${runner}" AUTORUN_PATH="${tmp}/shims:${tmp}/bin:${PATH}"
    machine="${tmp}/bb-machines/server"
    mkdir -p "${HOME}/.bb/bin" "${tmp}/shims" "${machine}"
    cp "${tmp}/bin/bb" "${HOME}/.bb/bin/bb"
    printf '#!/bin/sh\nexit 1\n' > "${tmp}/shims/bb"
    chmod +x "${tmp}/shims/bb"
    out=$(BB_THREADS='[{"status":"active"}]' "${tmp}/autorun")
    [[ "${out}" == 'skip: 1 bb thread(s) running' ]] || fail "managed bb should beat a broken PATH shim: ${out}"
    printf 'host_me\n' > "${machine}/host-id"
    cp "${machine}/host-id" "${machine}/known-hosts"
    printf '[{"status":"active","environmentHostId":"host_me"}]\n' > "${machine}/threads.json"
    out=$(BB_MACHINES="${tmp}/bb-machines" "${tmp}/autorun")
    [[ "${out}" == 'skip: 1 bb thread(s) running' ]] || fail "enrolled checks should use managed bb: ${out}"
    out=$(AUTORUN_PATH="${nobb}" BB_STATUS=1 "${tmp}/autorun")
    [[ "${out}" == 'skip: could not list bb threads' ]] || fail "managed bb failure without bb on PATH skips: ${out}"
    [[ ! -e "${tmp}/ran" && ! -s "${state}/seen-hashes" ]] || fail 'managed bb skips record nothing'
    cat > "${tmp}/setup-path.sh" <<'MOCK'
#!/bin/sh
printf '%s\n' "${PATH}" > "${SETUP_AUTORUN_TEST_ROOT}/setup-path"
MOCK
    CURL_BODY="${tmp}/setup-path.sh" "${tmp}/autorun" > /dev/null
    [[ "$(<"${tmp}/setup-path")" == "${AUTORUN_PATH}" ]] || fail 'setup inherits the original PATH'
)
check_runner ubuntu "${runner}"
check_runner mac "${mac_runner}"

dead=$(bash -c 'echo $$')
mkdir "${tmp}/runtime/machine-setup.lock.d"
printf '%s\n' "${dead}" > "${tmp}/runtime/machine-setup.lock.d/pid"
out=$("${tmp}/autorun" --dry-run)
[[ "${out}" == 'skip: version '* ]] || fail 'a lock left by a setup run that ended does not block the macOS rerun'
printf '%s\n' "$$" > "${tmp}/runtime/machine-setup.lock.d/pid"
LC_ALL=C TZ=UTC ps -p "$$" -o lstart= > "${tmp}/runtime/machine-setup.lock.d/process-start"
out=$("${tmp}/autorun" --dry-run)
[[ "${out}" == 'skip: another machine setup run is in progress' ]] || fail 'a running setup with a matching start time blocks the macOS rerun'
printf 'Thu Jan  1 00:00:00 1970\n' > "${tmp}/runtime/machine-setup.lock.d/process-start"
out=$("${tmp}/autorun" --dry-run)
[[ "${out}" == 'skip: version '* ]] || fail 'a lock whose PID was reused does not block the macOS rerun'
rm -rf -- "${tmp}/runtime/machine-setup.lock.d" "${state}" "${tmp}/ran"
cat > "${tmp}/setup-orphan.sh" <<'MOCK'
#!/bin/sh
sleep 30 &
echo "$!" > "${SETUP_AUTORUN_TEST_ROOT}/orphan"
MOCK
CURL_BODY="${tmp}/setup-orphan.sh" "${tmp}/autorun" > /dev/null
out=$(CURL_BODY="${tmp}/setup-orphan.sh" "${tmp}/autorun" --dry-run)
orphan=$(<"${tmp}/orphan")
kill "${orphan}"
[[ "${out}" == 'skip: version '* ]] || fail 'a process that setup leaves behind does not hold the runner lock'
rm -rf -- "${state}"
cat > "${tmp}/setup-env.sh" <<'MOCK'
#!/bin/sh
echo "setup output SETUP_AUTORUN=${SETUP_AUTORUN:-}"
MOCK
out=$(CURL_BODY="${tmp}/setup-env.sh" "${tmp}/autorun")
[[ "${out}" != *'setup output'* && "$(<"${state}/last-run.log")" == 'setup output SETUP_AUTORUN=1' ]] \
    || fail 'the macOS rerun tells setup it started from the job and keeps its output out of the launchd log'
cat > "${tmp}/setup-hang.sh" <<'MOCK'
#!/bin/sh
exec sleep 30
MOCK
status=0
SECONDS=0
out=$(CURL_BODY="${tmp}/setup-hang.sh" SETUP_AUTORUN_TIMEOUT_SECONDS=1 "${tmp}/autorun" 2> /dev/null) || status=$?
[[ "${status}" == 142 && "${SECONDS}" -lt 20 && "${out}" == *'timeout: setup ran longer than 1s'*'done: exit 142' ]] \
    || fail 'a macOS setup run that hangs is stopped'
recorded=$(tail -n 1 "${state}/runs.tsv" | cut -f3,4)
[[ "${recorded}" == $'new version\t142' ]] || fail 'a stopped run is recorded'

checkout="${tmp}/checkout"
runs_tsv="${home}/.local/state/setup-autorun/runs.tsv"
now=$(date +%s)
version=$(sha256sum ubuntu.sh | cut -d' ' -f1)
mkdir -p "${tmp}/proof-bin" "${checkout}" "${runs_tsv%/*}" "${home}/.t3/userdata"
cp -R .agents "${checkout}/.agents"
ln -s "${tmp}/wonderbase.sqlite" "${home}/.t3/userdata/statev2.sqlite"
cat > "${tmp}/proof-bin/systemctl" <<'MOCK'
#!/bin/sh
case "$*" in
    '--user is-enabled setup-autorun.timer') echo "${TIMER_ENABLED:-enabled}" ;;
    '--user is-active setup-autorun.timer') echo "${TIMER_ACTIVE:-active}" ;;
esac
MOCK
cat > "${tmp}/proof-bin/journalctl" <<'MOCK'
#!/bin/sh
echo '2026-12-09T15:39:10-05:00 bash[1]: skip: 3 Wonderbase run(s) active'
MOCK
cat > "${tmp}/prove" <<'MOCK'
#!/usr/bin/env bash
cd "${SETUP_AUTORUN_TEST_ROOT}/checkout" || exit
HOME="${SETUP_AUTORUN_TEST_ROOT}/home" PATH="${SETUP_AUTORUN_TEST_ROOT}/proof-bin:${PATH}" \
    .agents/outcomes/setup-autorun-runs/proof 2>&1
MOCK
chmod +x "${tmp}/proof-bin/systemctl" "${tmp}/proof-bin/journalctl" "${tmp}/prove"
checkout_git() {
    GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_DATE="@$1 +0000" GIT_COMMITTER_DATE="@$1 +0000" \
        git -C "${checkout}" -c user.name=fixture -c user.email=fixture@example.invalid -c maintenance.auto=false "${@:2}"
}
publish() {
    sed "s/^MIN_INTERVAL_SECONDS=.*/&${2:-}/" ubuntu.sh > "${checkout}/ubuntu.sh"
    checkout_git "$1" add ubuntu.sh
    checkout_git "$1" commit -q -m 'Change setup'
}
record() {
    local started
    started=$(date -d "@$1" --iso-8601=seconds)
    printf '%s\t%s\thourly rerun\t%s\n' "${started}" "${version}" "$2" >> "${runs_tsv}"
}
healthy() {
    "${tmp}/install" > /dev/null
    rm -rf -- "${checkout}/.git" "${runs_tsv}"
    checkout_git "${now}" init -q -b main
    publish $(( now - 172800 ))
    record $(( now - 7200 )) 1
    record $(( now - 3600 )) 0
    wonderbase_db a:running b:running:ask
}
holds() {
    out=$("${tmp}/prove") || fail "the outcome holds when $1: ${out}"
    [[ "${out}" == 'ok: the published ubuntu.sh ran in the last 24 hours and exited 0' ]] || fail "the proof prints one steady line when $1"
}
breaks() {
    status=0
    out=$("${tmp}/prove") || status=$?
    [[ "${status}" == 1 && "${out}" == *"$2"* ]] || fail "the outcome breaks when $1: ${out}"
}

healthy
holds 'setup ran an hour ago and a thread is busy now'
publish $(( now - 1800 )) ' # changed'
holds 'main changed the runner after the newest run'
healthy
publish $(( now - 3900 )) ' # changed'
holds 'the newest run started while the version before the change was still cached'
healthy
checkout_git $(( now - 86400 )) checkout -q -b change
publish $(( now - 86400 )) ' # changed'
checkout_git $(( now - 1800 )) checkout -q main
checkout_git $(( now - 1800 )) merge -q --no-ff -m 'Merge change' change
holds 'main merged an older commit after the newest run'
healthy
rm -rf -- "${state}"
AUTORUN_RUNNER="${runner}" "${tmp}/autorun" > /dev/null
cp "${state}/runs.tsv" "${runs_tsv}"
publish "${now}" ' # changed'
holds 'setup-autorun itself recorded the newest run'

healthy
publish $(( now - 5400 )) ' # changed'
breaks 'the newest run used a version main had replaced' 'used an ubuntu.sh that main had already replaced'
healthy
printf '#!/bin/sh\n' > "${runner}"
breaks 'setup ran and left an old runner in place' 'is not the runner in the ubuntu.sh that the newest run used'
rm -- "${runner}"
breaks 'the runner is missing' 'is not the runner in the ubuntu.sh that the newest run used'
healthy
TIMER_ENABLED=disabled breaks 'the timer is disabled' 'setup-autorun.timer is disabled, not enabled'
TIMER_ACTIVE=inactive breaks 'the timer is stopped' 'setup-autorun.timer is inactive, not active'
record $(( now - 1800 )) 1
breaks 'the newest run failed' 'exited 1'
record $(( now + 3600 )) 0
breaks 'the newest run is in the future' 'not in the last 24 hours'
for row in '' 'not a row' $'yesterday\tversion\thourly rerun\t0'; do
    printf '%s' "${row}" > "${runs_tsv}"
    breaks "the newest row is '${row}'" 'runs.tsv has no readable newest run'
done
rm -- "${runs_tsv}"
breaks 'there is no run history' 'runs.tsv has no readable newest run'
healthy
printf 'not a database' > "${tmp}/wonderbase.sqlite"
breaks 'Wonderbase state is unreadable' 'statev2.sqlite cannot be read'
rm -- "${tmp}/wonderbase.sqlite"
breaks 'Wonderbase state is missing' 'statev2.sqlite cannot be read'

rm -- "${runs_tsv}"
record $(( now - 86460 )) 0
wonderbase_db a:running:ask b:running:ask-by-message c:running:refresh d:running:answered e:running e:queued f:queued g:queued:held h:completed
breaks 'setup has not run for a day' 'not in the last 24 hours'
[[ "${out}" == *'skip: 3 Wonderbase run(s) active'*$'running\t2026-12-07T20:09:04.000Z\tThread e'* ]] \
    || fail 'a broken outcome shows the skipped checks and the busy runs'
listed=$(grep -c $'\t2026-12-07T20:09:' <<< "${out}")
gate=$(AUTORUN_RUNNER="${runner}" AUTORUN_PATH="${nobb}" WONDERBASE_DB="${tmp}/wonderbase.sqlite" "${tmp}/autorun" --dry-run)
[[ "${gate}" == "skip: ${listed} Wonderbase run(s) active" ]] || fail "a broken outcome lists the runs that setup-autorun counts: ${gate}"

echo 'setup-autorun installer, caller, runner and outcome proof fixtures passed'
