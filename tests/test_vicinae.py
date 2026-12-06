from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from extract_setup_fixture import validate_function

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'mac.sh').read_text()
MOCKS = r'''
print_message() { printf 'message:%s\n' "$*"; }
print_success() { printf 'success:%s\n' "$*"; }
print_debug() { printf 'debug:%s\n' "$*"; }
print_error() { printf 'error:%s\n' "$*"; }
brew() {
    printf 'brew:%s\n' "$*" >> "${CALLS}"
    case "$*" in
        'list --cask vicinae') [[ "${BREW_HAS:-0}" == 1 ]] ;;
        'install --cask vicinae') [[ "${INSTALL_OK:-1}" == 1 ]] ;;
        *) printf 'unexpected:brew\n' >> "${CALLS}"; return 90 ;;
    esac
}
uname() {
    [[ "$*" == -m ]] || return 90
    printf '%s\n' "${ARCH:-arm64}"
}
sw_vers() {
    [[ "$*" == -productVersion ]] || return 90
    [[ -n "${MACOS:-}" ]] || return 1
    printf '%s\n' "${MACOS}"
}
for forbidden in open sudo curl xattr codesign launchctl killall; do
    eval "${forbidden}() { printf 'unexpected:${forbidden}\n' >> \"\${CALLS}\"; return 90; }"
done
'''


def function(name, source=SOURCE):
    block = re.search(rf'^{name}\(\) \{{\n.*?^\}}', source, re.M | re.S)[0]
    validate_function(block)
    return block


class Vicinae(unittest.TestCase):
    def run_installer(self, **variables):
        with tempfile.TemporaryDirectory(prefix='vicinae-') as root:
            apps = Path(root) / 'Applications'
            apps.mkdir()
            if variables.pop('MANUAL_APP', False):
                (apps / 'Vicinae.app').mkdir()
            body = function('install_vicinae')
            self.assertEqual(body.count('/Applications/Vicinae.app'), 2)
            body = body.replace('/Applications/Vicinae.app', f'{apps}/Vicinae.app')
            calls = Path(root) / 'calls'
            env = {'PATH': '/usr/bin:/bin', 'HOME': root, 'CALLS': str(calls), 'MACOS': '15.4', **variables}
            result = subprocess.run(['/bin/bash', '--noprofile', '--norc', '-c', MOCKS + body + '\ninstall_vicinae'],
                                    env=env, stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=20)
            recorded = calls.read_text().splitlines() if calls.exists() else []
            self.assertNotIn('unexpected', '\n'.join(recorded), result.stdout + result.stderr)
            self.assertNotIn('command not found', result.stderr)
            return result, recorded

    def test_headed_mac_installs_the_cask(self):
        for headless in ('', '0', 'true'):
            with self.subTest(headless=headless):
                result, calls = self.run_installer(HEADLESS=headless)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(calls, ['brew:list --cask vicinae', 'brew:install --cask vicinae'])
                self.assertIn('success:Vicinae installed.', result.stdout)

    def test_exact_headless_skips_before_any_effect(self):
        result, calls = self.run_installer(HEADLESS='1')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_existing_installations_are_preserved(self):
        result, calls = self.run_installer(BREW_HAS='1')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(calls, ['brew:list --cask vicinae'])
        result, calls = self.run_installer(MANUAL_APP=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(calls, ['brew:list --cask vicinae'])
        self.assertIn('outside Homebrew', result.stdout)

    def test_unsupported_macs_skip_without_failing(self):
        for version in ('14.3.1', '14', '13.6'):
            with self.subTest(version=version):
                result, calls = self.run_installer(MACOS=version)
                self.assertEqual(result.returncode, 0)
                self.assertNotIn('brew:install --cask vicinae', calls)
        result, calls = self.run_installer(ARCH='x86_64')
        self.assertEqual(result.returncode, 0)
        self.assertNotIn('brew:install --cask vicinae', calls)
        for version in ('14.4', '14.10', '26.1'):
            with self.subTest(version=version):
                result, calls = self.run_installer(MACOS=version)
                self.assertIn('brew:install --cask vicinae', calls)

    def test_failures_are_reported_to_the_caller(self):
        result, calls = self.run_installer(INSTALL_OK='0')
        self.assertEqual(result.returncode, 1)
        self.assertIn('error:Failed to install Vicinae.', result.stdout)
        result, calls = self.run_installer(MACOS='')
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('brew:install --cask vicinae', calls)


LINUX_MOCKS = r"""
print_message() { printf 'message:%s\n' "$*"; }
print_success() { printf 'success:%s\n' "$*"; }
print_debug() { printf 'debug:%s\n' "$*"; }
print_warning() { printf 'warning:%s\n' "$*"; }
print_error() { printf 'error:%s\n' "$*"; }
uname() { [[ "$*" == -m ]] || return 90; printf '%s\n' "${ARCH:-x86_64}"; }
curl() {
    printf 'curl:%s\n' "$*" >> "${CALLS}"
    [[ "${DOWNLOAD_OK:-1}" == 1 ]] || return 22
    printf '%s\n' 'printf "installer:%s|TERM=%s\n" "$*" "${TERM}" >> "${CALLS}"; [[ -t 0 ]] || read -r -t 1 _ && printf "installer:read-stdin\n" >> "${CALLS}"; exit "${INSTALL_STATUS:-0}"'
}
systemctl() { printf 'systemctl:%s\n' "$*" >> "${CALLS}"; [[ "${ENABLE_OK:-1}" == 1 ]]; }
for forbidden in sudo rpm-ostree dnf apt-get brew; do
    eval "${forbidden}() { printf 'unexpected:${forbidden}\n' >> \"\${CALLS}\"; return 90; }"
done
"""


class LinuxVicinae(unittest.TestCase):
    def test_ubuntu_and_bazzite_share_one_installer_and_call_it(self):
        bodies = {name: function('install_vicinae', (ROOT / name).read_text()) for name in ('ubuntu.sh', 'bazzite.sh')}
        self.assertEqual(bodies['ubuntu.sh'], bodies['bazzite.sh'])
        for name in ('ubuntu.sh', 'bazzite.sh'):
            tasks = function('run_setup_tasks', (ROOT / name).read_text())
            self.assertIn('    install_vicinae || _setup_had_errors=1\n', tasks)
        for name in ('pi.sh', 'wsl.sh'):
            self.assertNotIn('vicinae', (ROOT / name).read_text().lower())

    def run_installer(self, **variables):
        with tempfile.TemporaryDirectory(prefix='vicinae-linux-') as root:
            calls = Path(root) / 'calls'
            env = {'PATH': '/usr/bin:/bin', 'HOME': root, 'CALLS': str(calls), **variables}
            script = LINUX_MOCKS + function('install_vicinae', (ROOT / 'ubuntu.sh').read_text()) + '\ninstall_vicinae'
            result = subprocess.run(['/bin/bash', '--noprofile', '--norc', '-c', script], env=env,
                                    input='setup-script-remainder\n', text=True, capture_output=True, timeout=20)
            recorded = calls.read_text().splitlines() if calls.exists() else []
            self.assertNotIn('unexpected', '\n'.join(recorded), result.stdout + result.stderr)
            return result, [c.replace(root, '$HOME') for c in recorded]

    def test_headed_machine_runs_the_user_prefix_installer_without_stdin(self):
        for arch in ('x86_64', 'aarch64'):
            with self.subTest(arch=arch):
                result, calls = self.run_installer(ARCH=arch)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(calls, ['curl:-fsSL --max-time 60 https://vicinae.com/install',
                                         'installer:--prefix $HOME/.local|TERM=dumb',
                                         'systemctl:--user enable vicinae.service'])
                self.assertIn('success:Vicinae is installed and up to date.', result.stdout)

    def test_headless_and_unsupported_architectures_skip_before_any_effect(self):
        for variables in ({'HEADLESS': '1'}, {'ARCH': 'armv7l'}, {'ARCH': 'riscv64'}):
            with self.subTest(**variables):
                result, calls = self.run_installer(**variables)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(calls, [])

    def test_failures_reach_the_caller_and_service_problems_only_warn(self):
        result, calls = self.run_installer(DOWNLOAD_OK='0')
        self.assertEqual(result.returncode, 1)
        self.assertIn('error:Failed to download the Vicinae installer.', result.stdout)
        result, calls = self.run_installer(INSTALL_STATUS='3')
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('systemctl:--user enable vicinae.service', calls)
        result, calls = self.run_installer(ENABLE_OK='0')
        self.assertEqual(result.returncode, 0)
        self.assertIn("warning:Vicinae is installed, but its user service could not be enabled; start it with 'vicinae server'.",
                      result.stdout)


class WindowsVicinae(unittest.TestCase):
    def test_winget_installs_vicinae_instead_of_flow_launcher(self):
        packages = re.search(r'^\ufeff?\$wingetPackages = \((.*?)^\)', (ROOT / 'win.ps1').read_text(), re.M | re.S)[1]
        self.assertIn('"Vicinae.Vicinae"', packages)
        self.assertNotIn('Flow-Launcher', packages)


if __name__ == '__main__':
    unittest.main()
