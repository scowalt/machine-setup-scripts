#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from extract_setup_fixture import validate_function

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ('mac.sh', 'ubuntu.sh', 'wsl.sh', 'pi.sh', 'bazzite.sh')
PROFILES = ('.profile', '.bashrc', '.bash_profile', '.zshrc', '.zprofile')
CLEANUP_WARNING = 'WARNING: Could not safely inspect old Codex releases; skipped remaining cleanup.'
CLEANUP_DEFERRAL = 'Codex deferred optional old-release cleanup; remaining releases were retained.'
BREW_FIXTURE = '''
brew() {
    printf '%s\\n' "$*" >> "$TEST_BREW_LOG"
    case "$*" in
        'list --cask codex') [[ "$TEST_BREW" != absent ]] ;;
        'uninstall --cask codex') [[ "$TEST_BREW" != uninstall-fails ]] ;;
        *) return 99 ;;
    esac
}
'''


def function(script, name):
    source = (ROOT / script).read_text()
    start = source.index(f'\n{name}() {{\n') + 1
    end = source.index('\n}\n', start) + 3
    block = source[start:end]
    validate_function(block)
    return block


class CodexProfiles(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='codex-profile-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / 'account'
        self.home.mkdir()
        self.installer = self.root / 'installer'
        self.installer.write_text('''#!/bin/sh
set -eu
[ "${CODEX_NON_INTERACTIVE:-}" = 1 ] || exit 43
printf '%s\\n' "$HOME" > "$TEST_CAPTURE"
printf '%s\\n' "$(umask)" > "$TEST_CAPTURE.umask"
if [ -f "$HOME/stderr" ]; then
    find "$HOME/stderr" -type f -perm 0600 > "$TEST_CAPTURE.private-log"
fi
printf 'installer progress\\n'
for profile in .profile .bashrc .bash_profile .zshrc .zprofile; do
    printf 'export PATH=installer-change\\n' >> "$HOME/$profile"
done
printf '%s' "${TEST_STDERR:-}" >&2
[ "${TEST_STATUS:-0}" = 0 ] || exit "$TEST_STATUS"
bin="${CODEX_INSTALL_DIR:-$HOME/.local/bin}"
data="${CODEX_HOME:-$HOME/.codex}"
mkdir -p "$bin" "$data/packages/standalone"
cp "$TEST_CODEX" "$bin/codex"
chmod 700 "$bin/codex"
case "${TEST_BINARY:-working}" in
    missing) rm "$bin/codex" ;;
    broken) printf '#!/bin/sh\\necho codex: probe failure >&2\\nexit 17\\n' > "$bin/codex" ;;
esac
''')
        self.codex = self.root / 'codex'
        self.codex.write_text('''#!/bin/sh
if [ "$*" = '--version' ]; then echo codex-cli 9.9.9; exit 0; fi
[ "$*" = 'login status' ] || exit 64
[ "$CODEX_HOME" = "$TEST_EXPECTED_CODEX_HOME" ] || { echo "wrong CODEX_HOME $CODEX_HOME"; exit 65; }
case "${TEST_LOGIN:-signed-in}" in
    signed-in) echo 'Logged in using ChatGPT' ;;
    api-key) echo 'API key configured - ***'; echo 'Authentication is checked when you send a request.' ;;
    signed-out) echo 'WARNING: proceeding, even though we could not create PATH aliases'; echo 'Not logged in'; exit 1 ;;
    bad-config) echo 'Error loading configuration: /codex/config.toml:3:23: invalid type: string "ghp_SECRETVALUE", expected f64'; exit 1 ;;
    crash) echo 'thread main panicked' >&2; exit 101 ;;
esac
''')

    def invoke(self, script, custom=False, fail=False, stderr='', status=None, binary='working', block_stderr=False, brew=None, login='signed-in'):
        env = {'HOME': str(self.home), 'PATH': os.defpath, 'LC_ALL': 'C',
               'TEST_INSTALLER': str(self.installer), 'TEST_CAPTURE': str(self.root / 'installer-home'),
               'TEST_STATUS': str(status if status is not None else (42 if fail else 0)),
               'TEST_STDERR': stderr, 'TEST_BINARY': binary,
               'TEST_BLOCK_STDERR': '1' if block_stderr else '0', 'TMPDIR': str(self.root),
               'TEST_BREW': brew or '', 'TEST_BREW_LOG': str(self.root / 'brew.log'),
               'TEST_CODEX': str(self.codex), 'TEST_LOGIN': login, 'TEST_EXPECTED_CODEX_HOME': ''}
        if custom:
            env['CODEX_HOME'] = env['TEST_EXPECTED_CODEX_HOME'] = str(self.home / 'custom codex')
        code = '''
umask 022
print_message() { :; }
print_debug() { printf 'DEBUG: %s\\n' "$*"; }
print_success() { printf '%s\\n' "$*"; }
print_error() { printf '%s\\n' "$*" >&2; }
print_warning() { printf 'WARNING: %s\\n' "$*"; }
bun() { :; }
''' + (BREW_FIXTURE if brew else '') + '''claude_code_trusted_curl() { printf /fixture-curl; }
claude_code_run_safely() {
    if [[ "$1" == /fixture-curl ]]; then
        shift
        while [[ "$1" != -o ]]; do shift; done
        cp "$TEST_INSTALLER" "$2"
        if [[ "$TEST_BLOCK_STDERR" == 1 ]]; then mkdir "${2%/*}/stderr"; fi
    else
        "$@"
    fi
}
''' + function(script, 'install_codex_cli') + '\ninstall_codex_cli\n'
        return subprocess.run(['bash', '--noprofile', '--norc', '-c', code], env=env, cwd=self.root,
                              capture_output=True, text=True, timeout=10)

    def test_installer_preserves_profiles_on_repeated_runs(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                before = {}
                for profile in PROFILES:
                    file = self.home / profile
                    file.write_text('# Chezmoi-owned; preserve exactly\n')
                    before[profile] = file.read_bytes()
                for _ in range(2):
                    result = self.invoke(script)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual({p: (self.home / p).read_bytes() for p in PROFILES}, before)
                self.assertTrue((self.home / '.local/bin/codex').is_file())
                self.assertTrue((self.home / '.codex/packages/standalone').is_dir())
                scratch = Path((self.root / 'installer-home').read_text().strip())
                self.assertNotEqual(scratch, self.home)
                self.assertFalse(scratch.exists(), 'Temporary installer HOME was leaked')

    def test_fresh_account_and_custom_codex_home(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, custom=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue((self.home / 'custom codex/packages/standalone').is_dir())
                self.assertFalse((self.home / '.codex').exists())
                self.assertTrue(all(not (self.home / p).exists() for p in PROFILES))

    def test_successful_installer_reports_only_exact_cleanup_warning_as_deferral(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, stderr=CLEANUP_WARNING + '\n')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('DEBUG: ' + CLEANUP_DEFERRAL, result.stdout)
                self.assertNotIn(CLEANUP_WARNING, result.stdout + result.stderr)
                self.assertEqual(result.stderr, '')
                self.assertIn('Codex CLI installed/updated (codex-cli 9.9.9)', result.stdout)

    def test_diagnostics_are_private_without_changing_the_native_installer_umask(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('installer progress', result.stdout)
                capture = self.root / 'installer-home'
                self.assertEqual(int(Path(str(capture) + '.umask').read_text().strip(), 8), 0o22)
                scratch = Path(capture.read_text().strip())
                self.assertEqual(Path(str(capture) + '.private-log').read_text().strip(), str(scratch / 'stderr'))
                self.assertFalse(scratch.exists())

    def test_diagnostic_reservation_failure_never_runs_the_installer(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, block_stderr=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Failed to prepare Codex installer diagnostics.', result.stderr)
                self.assertFalse((self.root / 'installer-home').exists())
                self.assertFalse(list(self.root.glob('tmp.*')), 'Temporary installer HOME was leaked')

    def test_other_installer_diagnostics_are_preserved_including_unterminated_lines(self):
        diagnostics = ('WARNING: another operation failed.\n\n'
                       + CLEANUP_WARNING + ' Additional detail.\n'
                       + CLEANUP_WARNING + '\n  final diagnostic without newline')
        expected = diagnostics.replace(CLEANUP_WARNING + '\n', '') + '\n'
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, stderr=diagnostics)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stderr, expected)
                self.assertEqual(result.stdout.count(CLEANUP_DEFERRAL), 1)

    def test_cleanup_warning_does_not_hide_installer_failures_or_timeouts(self):
        for script in SCRIPTS:
            for status in (42, 124):
                with self.subTest(script=script, status=status):
                    result = self.invoke(script, stderr=CLEANUP_WARNING + '\n', status=status)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(CLEANUP_WARNING, result.stderr)
                    self.assertIn(f'Codex installer failed with exit code {status}.', result.stderr)
                    self.assertNotIn(CLEANUP_DEFERRAL, result.stdout)
                    self.assertNotIn('Codex CLI installed/updated', result.stdout)
                    self.assertFalse(Path((self.root / 'installer-home').read_text().strip()).exists())

    def test_cleanup_deferral_never_substitutes_for_native_binary_verification(self):
        for script in SCRIPTS:
            for binary, error in (('missing', 'is missing'), ('broken', 'smoke test failed without Node.js')):
                with self.subTest(script=script, binary=binary):
                    result = self.invoke(script, stderr=CLEANUP_WARNING + '\n', binary=binary)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, result.stderr)
                    self.assertNotIn('Codex CLI installed/updated', result.stdout)
                    self.assertFalse(Path((self.root / 'installer-home').read_text().strip()).exists())

    def test_failed_smoke_test_reports_exit_code_and_stderr(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, binary='broken')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('codex: probe failure\n', result.stderr)
                self.assertIn('smoke test failed without Node.js on PATH (exit code 17).', result.stderr)

    def test_retired_homebrew_cask_is_removed_so_it_cannot_shadow_the_native_binary(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                (self.root / 'brew.log').unlink(missing_ok=True)
                result = self.invoke(script, brew='installed')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual((self.root / 'brew.log').read_text(), 'list --cask codex\nuninstall --cask codex\n')
                self.assertIn('Codex CLI installed/updated (codex-cli 9.9.9)', result.stdout)

    def test_homebrew_without_the_cask_is_left_alone(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                (self.root / 'brew.log').unlink(missing_ok=True)
                result = self.invoke(script, brew='absent')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual((self.root / 'brew.log').read_text(), 'list --cask codex\n')

    def test_failed_cask_removal_stops_before_the_installer(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, brew='uninstall-fails')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Failed to remove Homebrew's codex cask.", result.stderr)
                self.assertFalse((self.root / 'installer-home').exists())
                self.assertNotIn('Codex CLI installed/updated', result.stdout)

    def test_signed_in_codex_reports_no_sign_in_warning(self):
        for script in SCRIPTS:
            for custom in (False, True):
                with self.subTest(script=script, custom=custom):
                    result = self.invoke(script, custom=custom)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('DEBUG: Codex loaded its configuration and is signed in.', result.stdout)
                    self.assertNotIn('not signed in', result.stdout)

    def test_stored_api_key_warns_to_sign_in_with_chatgpt(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, login='api-key')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("WARNING: Codex is signed in with a stored API key, not ChatGPT. Run 'codex login' once, "
                              "or 'codex login --device-auth' over SSH, to use ChatGPT.", result.stdout)
                self.assertNotIn('signed in.', result.stdout.replace('not signed in', ''))

    def test_signed_out_codex_installs_and_names_the_login_command(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, login='signed-out')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('Codex CLI installed/updated (codex-cli 9.9.9)', result.stdout)
                self.assertIn("WARNING: Codex is not signed in. Run 'codex login' once, or 'codex login --device-auth' over SSH.",
                              result.stdout)

    def test_config_codex_cannot_load_fails_setup_without_echoing_its_values(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, login='bad-config')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Codex could not load its configuration at /codex/config.toml:3:23. Run 'codex doctor' to see why.",
                              result.stderr)
                self.assertNotIn('SECRETVALUE', result.stdout + result.stderr)

    def test_unexplained_login_status_failure_fails_setup(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.invoke(script, login='crash')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("'codex login status' failed with exit code 101. Run 'codex doctor' to see why.", result.stderr)

    def test_failed_installer_preserves_profiles_and_cleans_temporary_home(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                profile = self.home / '.profile'
                profile.write_text('# keep on failure\n')
                result = self.invoke(script, fail=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('exit code 42', result.stderr)
                self.assertEqual(profile.read_text(), '# keep on failure\n')
                self.assertTrue(all(not (self.home / p).exists() for p in PROFILES if p != '.profile'))
                self.assertFalse(Path((self.root / 'installer-home').read_text().strip()).exists())



class CodexParity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='codex-parity-test-')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.calls = self.home / 'calls'

    def run_parity(self, script, parity=True, node_ready=True, node_status=0, codex=True):
        if codex:
            (self.home / '.local/bin').mkdir(parents=True, exist_ok=True)
            (self.home / '.local/bin/codex').write_text('#!/bin/sh\nexit 0\n')
            (self.home / '.local/bin/codex').chmod(0o700)
        if parity:
            (self.home / '.agents/codex').mkdir(parents=True, exist_ok=True)
            (self.home / '.agents/codex/parity.mjs').write_text('// dotfiles parity\n')
        env = {'HOME': str(self.home), 'PATH': os.defpath, 'LC_ALL': 'C', 'TEST_CALLS': str(self.calls),
               'TEST_NODE_READY': '1' if node_ready else '0', 'TEST_NODE_STATUS': str(node_status)}
        code = '''
print_message() { :; }
print_debug() { printf 'DEBUG: %s\\n' "$*"; }
print_success() { printf '%s\\n' "$*"; }
print_error() { printf '%s\\n' "$*" >&2; }
ensure_shared_node_runtime() { printf 'ensure-node\\n' >> "$TEST_CALLS"; [[ "$TEST_NODE_READY" == 1 ]]; }
node() {
    local stdin=tty
    [[ -t 0 ]] || stdin=$(cat)
    printf 'node %s stdin=[%s]\\n' "$*" "${stdin}" >> "$TEST_CALLS"
    return "$TEST_NODE_STATUS"
}
''' + function(script, 'apply_codex_parity') + '\napply_codex_parity\n'
        return subprocess.run(['bash', '--noprofile', '--norc', '-c', code], env=env, cwd=self.home,
                              capture_output=True, text=True, timeout=10)

    def calls_made(self):
        return self.calls.read_text() if self.calls.exists() else ''

    def test_runs_the_dotfiles_parity_script_with_the_shared_node(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                self.calls.unlink(missing_ok=True)
                result = self.run_parity(script)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.calls_made(),
                                 f'ensure-node\nnode {self.home}/.agents/codex/parity.mjs --write stdin=[]\n')
                self.assertIn('Codex hooks and MCP servers match the dotfiles.', result.stdout)

    def test_skips_quietly_without_codex_or_the_parity_script(self):
        for script in SCRIPTS:
            for codex, parity in ((True, False), (False, True)):
                with self.subTest(script=script, codex=codex, parity=parity):
                    self.temp.cleanup()
                    self.home.mkdir()
                    result = self.run_parity(script, parity=parity, codex=codex)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(self.calls_made(), '')
                    self.assertIn("DEBUG: Codex or the dotfiles' Codex parity script is missing", result.stdout)

    def test_missing_node_fails_without_running_the_script(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                self.calls.unlink(missing_ok=True)
                result = self.run_parity(script, node_ready=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.calls_made(), 'ensure-node\n')
                self.assertIn('Codex parity needs the shared Node runtime', result.stderr)

    def test_failed_parity_script_fails_setup(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.run_parity(script, node_status=3)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Codex parity sync failed', result.stderr)
                self.assertNotIn('match the dotfiles', result.stdout)


class CodexPstackPlugin(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='codex-pstack-test-')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.calls = self.home / 'calls'

    def run_refresh(self, script, codex=True, checkout=True, profile=None, fail_on='', fail_once=False):
        agent = Path(profile) if profile else self.home / '.pi/agent'
        self.pstack = agent / 'git/github.com/scowalt/pstack-claude'
        if checkout:
            (self.pstack / '.agents/plugins').mkdir(parents=True, exist_ok=True)
            (self.pstack / '.agents/plugins/marketplace.json').write_text('{}\n')
        if codex:
            (self.home / '.local/bin').mkdir(parents=True, exist_ok=True)
            binary = self.home / '.local/bin/codex'
            binary.write_text('''#!/bin/sh
stdin=tty
[ -t 0 ] || stdin=$(cat)
printf '%s stdin=[%s]\\n' "$*" "$stdin" >> "$TEST_CALLS"
if [ -n "$TEST_FAIL_ON" ]; then
    case "$*" in "$TEST_FAIL_ON"*)
        if [ "$TEST_FAIL_ONCE" != 1 ] || [ ! -e "$TEST_CALLS.failed" ]; then : > "$TEST_CALLS.failed"; exit 9; fi ;;
    esac
fi
echo noisy output
''')
            binary.chmod(0o700)
        env = {'HOME': str(self.home), 'PATH': os.defpath, 'LC_ALL': 'C', 'TEST_CALLS': str(self.calls),
               'TEST_FAIL_ON': fail_on, 'TEST_FAIL_ONCE': '1' if fail_once else '0'}
        Path(str(self.calls) + '.failed').unlink(missing_ok=True)
        if profile:
            env['PI_CODING_AGENT_DIR'] = str(profile)
        code = '''
print_message() { :; }
print_debug() { printf 'DEBUG: %s\\n' "$*"; }
print_success() { printf '%s\\n' "$*"; }
print_error() { printf '%s\\n' "$*" >&2; }
''' + function(script, 'factory_selected_pi_package') + function(script, 'refresh_codex_pstack_plugin') + '\nrefresh_codex_pstack_plugin\n'
        return subprocess.run(['bash', '--noprofile', '--norc', '-c', code], env=env, cwd=self.home,
                              capture_output=True, text=True, timeout=10)

    def calls_made(self):
        return self.calls.read_text() if self.calls.exists() else ''

    def test_adds_the_marketplace_then_reinstalls_the_plugin_from_pis_checkout(self):
        for script in SCRIPTS:
            for profile in (None, str(self.home / 'custom pi')):
                with self.subTest(script=script, profile=profile):
                    self.calls.unlink(missing_ok=True)
                    result = self.run_refresh(script, profile=profile)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(self.calls_made(), f'plugin marketplace add {self.pstack} stdin=[]\n'
                                                        'plugin add pstack@pstack-claude stdin=[]\n')
                    self.assertEqual(result.stdout, "Codex's pstack plugin matches Pi's pstack checkout.\n")

    def test_uses_the_pstack_version_factory_sync_selected_for_pi(self):
        for script in SCRIPTS:
            for profile in (None, str(self.home / 'custom pi')):
                for registered in (True, False):
                    with self.subTest(script=script, profile=profile, registered=registered):
                        self.calls.unlink(missing_ok=True)
                        agent = Path(profile) if profile else self.home / '.pi/agent'
                        selected = agent / 'versions' / ('a' * 40 + '-fixture1') / 'pstack-claude'
                        (selected / '.agents/plugins').mkdir(parents=True, exist_ok=True)
                        (selected / '.agents/plugins/marketplace.json').write_text('{}\n')
                        (agent / 'selected').mkdir(exist_ok=True)
                        (agent / 'selected/pstack-claude').write_text(f'{selected}\n')
                        source = str(selected) if registered else 'git:github.com/scowalt/pstack-claude'
                        (agent / 'settings.json').write_text(json.dumps({'packages': [{'source': source, 'skills': ['!how']}]}))
                        result = self.run_refresh(script, profile=profile)
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertEqual(self.calls_made(), f'plugin marketplace add {selected if registered else self.pstack} stdin=[]\n'
                                                            'plugin add pstack@pstack-claude stdin=[]\n')

    def test_skips_without_codex_or_a_pstack_checkout(self):
        for script in SCRIPTS:
            for codex, checkout in ((False, True), (True, False)):
                with self.subTest(script=script, codex=codex, checkout=checkout):
                    self.temp.cleanup()
                    self.home.mkdir()
                    result = self.run_refresh(script, codex=codex, checkout=checkout)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(self.calls_made(), '')
                    self.assertIn("DEBUG: Codex or Pi's pstack checkout is missing", result.stdout)

    def test_marketplace_from_another_source_is_replaced_with_pis_checkout(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                self.calls.unlink(missing_ok=True)
                result = self.run_refresh(script, fail_on='plugin marketplace add', fail_once=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.calls_made(), f'plugin marketplace add {self.pstack} stdin=[]\n'
                                                    'plugin marketplace remove pstack-claude stdin=[]\n'
                                                    f'plugin marketplace add {self.pstack} stdin=[]\n'
                                                    'plugin add pstack@pstack-claude stdin=[]\n')

    def test_failed_marketplace_or_plugin_add_fails_setup(self):
        for script in SCRIPTS:
            for step, calls, error in (('plugin marketplace add', 3, "Failed to add Pi's pstack checkout"),
                                       ('plugin add', 2, "Failed to refresh Codex's pstack plugin")):
                with self.subTest(script=script, step=step):
                    self.calls.unlink(missing_ok=True)
                    result = self.run_refresh(script, fail_on=step)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(len(self.calls_made().splitlines()), calls)
                    self.assertIn(error, result.stderr)

if __name__ == '__main__':
    unittest.main()
