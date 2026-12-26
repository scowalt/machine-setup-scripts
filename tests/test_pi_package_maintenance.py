#!/usr/bin/env python3
import json
import os
from pathlib import Path
import re
import shutil
import shlex
import subprocess
import tempfile
import unittest
from contract_shard import load_tests

from test_pi_visual_explainer import bash_definitions, run_with_file_stdin

ROOT = Path(__file__).resolve().parents[1]
BASH = ('mac.sh', 'ubuntu.sh', 'wsl.sh', 'pi.sh', 'bazzite.sh')
PWSH = os.environ.get('PWSH_BIN') or shutil.which('pwsh')
NODE = subprocess.check_output(['node', '-p', 'process.execPath'], text=True).strip()
ADAPTER = 'npm:pi-mcp-adapter'
BRIDGE = 'git:github.com/scowalt/pi-claude-bridge'
UPSTREAM_BRIDGE = 'npm:pi-claude-bridge'
LATEST_VERSION = '5.3.0'
REAL_CALLER_PARTS = 3
FUNCTIONS = {
    'adapter': ('setup_pi_mcp_adapter', 'Setup-PiMcpAdapter'),
    'bridge': ('setup_pi_claude_bridge', 'Setup-PiClaudeBridge'),
    'companions': ('setup_pi_companion_packages', 'Setup-PiCompanionPackages'),
    'visual': ('setup_pi_visual_explainer', 'Setup-PiVisualExplainer'),
    'goal': ('setup_pi_goal_autoresearch', 'Setup-PiGoalAutoresearch'),
    'subagents': ('remove_pi_subagents', 'Remove-PiSubagents'),
    'rpiv': ('remove_pi_rpiv_packages', 'Remove-PiRpivPackages'),
    'refresh': ('refresh_pi_packages', 'Update-PiPackages'),
}

FAKE_PI = r'''#!/usr/bin/python3
import json, os, pathlib, re, sys
statefile=pathlib.Path(os.environ['FIXTURE_STATE']); state=json.loads(statefile.read_text())
args=sys.argv[1:]; action=args[0]; package=args[1] if len(args)>1 else ''
with statefile.with_suffix('.calls').open('a') as f: f.write(json.dumps(args)+'\n')
def identity(value):
    match=re.match(r'^(?:npm:(?:@[^/]+/)?[^@]+|git:[^@]+)',value)
    return match.group() if match else value
if state.get('fail') in (action, package):
    print('npm error code EALLOWREMOTE'); sys.exit(1)
if action=='list':
    if state.get('bad_list'): sys.exit(0)
    print('\n'.join(state.get('packages',[]))); sys.exit(0)
if action=='update':
    if state.get('fail') == 'update': sys.exit(1)
    broken=state.get('unreachable',[])+state.get('fail_update',[])
    if not broken: sys.exit(0)
    settings=pathlib.Path(os.environ['PI_CODING_AGENT_DIR'])/'settings.json'
    declared=[p if isinstance(p,str) else p['source'] for p in json.loads(settings.read_text()).get('packages',[])]
    targets=[args[2]] if args[1:2]==['--extension'] else declared
    sys.exit(1 if any(t in broken for t in targets) else 0)
if action=='install' and package in state.get('unreachable',[]):
    print("fatal: could not read Username for 'https://github.com': terminal prompts disabled"); sys.exit(1)
if action=='remove':
    filtered=[p for p in state.get('packages',[]) if identity(p)!=identity(package)]
    if filtered==state.get('packages',[]): print('No matching package found'); sys.exit(1)
    state['packages']=filtered
elif action=='install':
    if state.get('restricted') and package=='npm:pi-mcp-adapter':
        print('npm error code EALLOWREMOTE'); sys.exit(1)
    state['packages']=[p for p in state.get('packages',[]) if identity(p)!=identity(package)]+[package]
    agent=pathlib.Path(os.environ['PI_CODING_AGENT_DIR'])
    if package.startswith('npm:pi-mcp-adapter'):
        store=agent/'npm'; store.mkdir(parents=True,exist_ok=True)
        manifest=store/'package.json'; value=json.loads(manifest.read_text()) if manifest.exists() else {}
        version=state.get('latest_version', '5.3.0')
        value.setdefault('dependencies',{})['pi-mcp-adapter']=version if os.environ.get('npm_config_save_exact')=='true' else '^'+version
        if state.get('bad_dependency'): value['dependencies']['pi-mcp-adapter']='^99.0.0'
        manifest.write_text(json.dumps(value))
        installed=store/'node_modules/pi-mcp-adapter';installed.mkdir(parents=True,exist_ok=True)
        metadata={'name':'pi-mcp-adapter','version':version,'pi':{'extensions':['./index.ts']}}
        if state.get('bad_manifest'): metadata['pi']['extensions']=[]
        (installed/'package.json').write_text(json.dumps(metadata))
        entry=installed/'index.ts'
        if entry.exists() or entry.is_symlink(): entry.unlink()
        if state.get('bad_resource')=='empty': entry.write_text('')
        elif state.get('bad_resource')=='linked': entry.symlink_to(installed/'package.json')
        elif state.get('bad_resource')!='missing': entry.write_text('export default function(pi) {}\n')
    # pi install registers packages in the active global settings, not just npm.
    settings=agent/'settings.json';value=json.loads(settings.read_text()) if settings.exists() else {}
    entries=value.get('packages',[])
    if not any((p if isinstance(p,str) else p['source'])==package for p in entries): entries.append(package)
    value['packages']=entries;settings.write_text(json.dumps(value))
statefile.write_text(json.dumps(state))
'''


def extract(script, name):
    text = (ROOT / script).read_text()
    pattern = r'^function ' + name + r' \{\n.*?^\}' if script.endswith('.ps1') else r'^' + name + r'\(\) \{\n.*?^\}'
    match = re.search(pattern, text, re.M | re.S)
    return match.group() if match else ''


class PackageMaintenance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='pi-maintenance-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / 'home'; self.home.mkdir()
        self.agent = self.home / '.pi/agent'; self.agent.mkdir(parents=True)
        self.bin = self.root / 'bin'; self.bin.mkdir()
        for name, text in [('pi', FAKE_PI), ('npm', '#!/bin/sh\nexit 0\n')]:
            file = self.bin / name; file.write_text(text); file.chmod(0o700)
        self.statefile = self.root / 'state.json'
        self.state = {'packages': ['npm:pi-goal', 'npm:pi-autoresearch', 'npm:pi-web-access']}
        self.env = {'HOME': str(self.home), 'USERPROFILE': str(self.home), 'PI_CODING_AGENT_DIR': str(self.agent),
                    'PATH': os.pathsep.join([str(self.bin), str(Path(NODE).parent), os.defpath]),
                    'FIXTURE_STATE': str(self.statefile), 'LC_ALL': 'C', 'PI_OFFLINE': '1'}

    def run_helper(self, script, *helpers):
        self.statefile.write_text(json.dumps(self.state))
        names = [pair[1 if script.endswith('.ps1') else 0] for pair in FUNCTIONS.values()]
        if script.endswith('.ps1'):
            names += ['Prepare-PiMcpAdapter', 'Remove-PiMcpAdapterSettings', 'Remove-PiGoalAutoresearchSettings',
                      'Set-PiAutoresearchShortcut', 'Set-JsonProperty', 'Remove-JsonProperty']
            code = '''$ErrorActionPreference='Stop'
function Write-Message { param($Text) }
function Write-Debug { param($Text) }
function Write-Success { param($Text) Write-Host "SUCCESS: $Text" }
function Write-Warning { param($Text) Write-Host "WARNING: $Text" }
function Write-Error { param($Text) Write-Host "ERROR: $Text" }
function Test-EnvLocalFlag { param($Name) return [Environment]::GetEnvironmentVariable($Name) -eq '1' }
''' + '\n'.join(extract(script, name) for name in names)
            code += r'''
$tokens=$null; $errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($env:FIXTURE_SOURCE,[ref]$tokens,[ref]$errors)
if ($errors.Count) { throw 'Invalid fixture source' }
foreach ($definition in $ast.EndBlock.Statements) {
    if ($definition -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $definition.Name -eq 'Invoke-PiVisualExplainerPolicy') {
        . ([scriptblock]::Create($definition.Extent.Text))
    }
}
'''
            code += '\n$result=' + ' -and '.join('(' + FUNCTIONS[helper][1] + ')' for helper in helpers) + '\nif ($result -isnot [bool]) { Write-Host "INVALID-RESULT"; exit 99 }; if (-not $result) { exit 1 }\n'
            fixture = self.root / 'fixture.ps1'
            fixture.write_text(code)
            command = [PWSH, '-NoProfile', '-NonInteractive', '-File', str(fixture)]
        else:
            names += ['prepare_pi_mcp_adapter', 'remove_pi_mcp_adapter_settings', 'remove_pi_goal_autoresearch_settings',
                      'configure_pi_autoresearch_shortcut']
            code = '''print_message() { :; }
print_debug() { :; }
print_success() { printf 'SUCCESS: %s\\n' "$*"; }
print_warning() { printf 'WARNING: %s\\n' "$*"; }
print_error() { printf 'ERROR: %s\\n' "$*"; }
''' + '\n'.join(extract(script, name) for name in names) + '\n' + ' && '.join(FUNCTIONS[helper][0] for helper in helpers) + '\n'
            code = bash_definitions(script) + '\n' + code
            command = ['bash', '--noprofile', '--norc']
        result = run_with_file_stdin(command, code, env={**self.env, 'FIXTURE_SOURCE': str(ROOT / script)}, cwd=self.root,
                                text=True, capture_output=True, timeout=60)
        self.state = json.loads(self.statefile.read_text())
        return result

    def test_setup_final_status_and_log_finalization(self):
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            for failure in ('adapter', 'bridge', 'companions', 'visual', 'goal', 'subagents', 'rpiv', 'refresh', 'prose', 'prepare', 'permissions', 'askclaude-policy', 'workspace-trust', 'none'):
                with self.subTest(script=script, failure=failure):
                    text = (ROOT / script).read_text()
                    windows = script.endswith('.ps1')
                    names = re.findall(r'^function ([\w-]+)(?:\s|\()', text, re.M) if windows else re.findall(r'^(\w+)\(\) \{', text, re.M)
                    if windows:
                        code = "$ErrorActionPreference='Stop'\n" + '\n'.join('function ' + n + ' { return $true }' for n in names)
                        for key, pair in FUNCTIONS.items():
                            code += '\nfunction ' + pair[1] + ' { Write-Host "PACKAGE-STEP:' + key + '"; return $' + ('false' if key == failure else 'true') + ' }'
                        code += '\nfunction Prepare-PiMcpAdapter { return $' + ('false' if failure == 'prepare' else 'true') + ' }'
                        code += '\nfunction Prepare-PiProfilePermissions { return $' + ('false' if failure == 'permissions' else 'true') + ' }'
                        code += '\nfunction Remove-PiProse { return $' + ('false' if failure == 'prose' else 'true') + ' }'
                        code += '\nfunction Disable-PiAskClaude { return $' + ('false' if failure == 'askclaude-policy' else 'true') + ' }'
                        code += '\nfunction Configure-BbPiTrust { return $' + ('false' if failure == 'workspace-trust' else 'true') + ' }'
                        code += '\nfunction Update-PiPackages { Write-Host "PACKAGE-STEP:refresh"; return $' + ('false' if failure == 'refresh' else 'true') + ' }'
                        code += '''
function Test-EnvLocalFlag { return $false }
function Remove-CompoundEngineeringResources { Write-Host 'UNRELATED-CONTINUED'; return $true }
function Get-SetupLogDirectory { return (Join-Path $env:HOME 'logs') }
function Start-Transcript { }
function Complete-SetupLog { Write-Host 'LOG-FINALIZED' }
'''
                        code += extract(script, 'Invoke-WindowsSetupTasks') + '\n' + extract(script, 'Initialize-WindowsEnvironment')
                        code += '\ntry { Initialize-WindowsEnvironment } catch { Write-Host "EXPECTED-SETUP-ERROR"; exit 1 }\n'
                        fixture = self.root / 'main.ps1'; fixture.write_text(code)
                        command = [PWSH, '-NoProfile', '-NonInteractive', '-File', str(fixture)]
                    else:
                        code = '\n'.join(n + '() { return 0; }' for n in names)
                        for key, pair in FUNCTIONS.items():
                            code += '\n' + pair[0] + '() { echo "PACKAGE-STEP:' + key + '"; return ' + ('1' if key == failure else '0') + '; }'
                        code += '\nprepare_pi_mcp_adapter() { return ' + ('1' if failure == 'prepare' else '0') + '; }'
                        code += '\nprepare_pi_profile_permissions() { return ' + ('1' if failure == 'permissions' else '0') + '; }'
                        code += '\nremove_pi_prose() { return ' + ('1' if failure == 'prose' else '0') + '; }'
                        code += '\ndisable_pi_askclaude() { return ' + ('1' if failure == 'askclaude-policy' else '0') + '; }'
                        code += '\nconfigure_bb_pi_trust() { return ' + ('1' if failure == 'workspace-trust' else '0') + '; }'
                        code += '\nrefresh_pi_packages() { echo "PACKAGE-STEP:refresh"; return ' + ('1' if failure == 'refresh' else '0') + '; }'
                        code += '''
print_warning() { printf '%s\\n' "$*"; }
remove_compound_engineering_resources() { printf 'UNRELATED-CONTINUED\\n'; }
start_setup_log() { :; }
finish_setup_log() { printf 'LOG-FINALIZED:%s\\n' "$1"; return "$1"; }
'''
                        tail = extract(script, 'run_setup_tasks')
                        tail = tail[re.search(r'^    if ! [^\n]*prepare_pi_profile_permissions', tail, re.M).start():]
                        code += '\nrun_setup_tasks() {\nlocal _setup_had_errors=0 _pi_go_ready=0 PI_PROFILE_MUTATIONS_BLOCKED=0\n' + tail
                        code += '\n' + extract(script, 'main') + '\nmain\n'
                        command = ['bash', '--noprofile', '--norc']
                    result = run_with_file_stdin(command, code, env=self.env, cwd=self.root, capture_output=True, text=True, timeout=60)
                    self.assertEqual(result.returncode, 0 if failure == 'none' else 1, result.stdout + result.stderr)
                    self.assertIn('UNRELATED-CONTINUED', result.stdout)
                    self.assertIn('LOG-FINALIZED', result.stdout)
                    if failure != 'none': self.assertNotIn('Setup complete!', result.stdout)
                    if failure in ('prose', 'prepare', 'permissions', 'askclaude-policy', 'workspace-trust'):
                        self.assertNotIn('PACKAGE-STEP:', result.stdout)
                    else:
                        self.assertIn('PACKAGE-STEP:goal', result.stdout)
                        self.assertLess(result.stdout.index('PACKAGE-STEP:adapter'), result.stdout.index('PACKAGE-STEP:subagents'))
                    if failure in FUNCTIONS and failure != 'refresh':
                        self.assertNotIn('PACKAGE-STEP:refresh', result.stdout)
                    elif failure not in ('prose', 'prepare', 'permissions', 'askclaude-policy', 'workspace-trust'):
                        self.assertIn('PACKAGE-STEP:refresh', result.stdout)

    def run_real_trust_caller(self, script, prior_failure=False):
        windows = script.endswith('.ps1')
        text = (ROOT / script).read_text()
        if windows:
            names = re.findall(r'^function ([\w-]+)(?:\s|\()', text, re.M)
            real = ('Prepare-PiProfilePermissions', 'Disable-PiAskClaude', 'Remove-PiProse',
                    'Configure-BbPiTrust', 'Invoke-BbPiTrustPolicy',
                    'Set-PiOpenCodeGoProvider', 'Prepare-PiMcpAdapter', 'Setup-PiMcpAdapter', 'Update-PiPackages', 'Invoke-PiVisualExplainerPolicy')
            code = r'''$ErrorActionPreference='Stop'
$tokens=$null; $errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile($env:FIXTURE_SOURCE,[ref]$tokens,[ref]$errors)
if ($errors.Count) { throw 'Invalid fixture source' }
foreach ($definition in $ast.EndBlock.Statements) {
    if ($definition -is [System.Management.Automation.Language.FunctionDefinitionAst]) {
        . ([scriptblock]::Create($definition.Extent.Text))
    }
}
'''
            code += '\n'.join('function ' + n + ' { return $true }' for n in names if n not in real)
            code += '''
function Write-Debug { }
function Write-Message { }
function Write-Section { }
function Write-Success { }
function Write-Warning($Text) { Write-Host $Text }
function Test-EnvLocalFlag { return $false }
function Remove-CompoundEngineeringResources { Write-Host 'UNRELATED-CONTINUED'; return $true }
function Test-PendingReboot { Write-Host 'REBOOT-CHECKED'; return $false }
function Get-SetupLogDirectory { return (Join-Path $env:HOME 'logs') }
function Start-Transcript { }
function Complete-SetupLog { Write-Host 'LOG-FINALIZED' }
'''
            caller = extract(script, 'Invoke-WindowsSetupTasks')
            tail = caller[caller.index('    if (-not (Prepare-PiProfilePermissions))'):]
            code += '\nfunction Invoke-WindowsSetupTasks {\n$script:PiProfileMutationsBlocked=$false\n$piSetupFailed=$' + str(prior_failure).lower() + '\n$piOpenCodeGoReady=$false\n' + tail
            code += '\n' + extract(script, 'Initialize-WindowsEnvironment')
            code += '\ntry { Initialize-WindowsEnvironment } catch { Write-Host "EXPECTED-SETUP-ERROR"; exit 1 }\n'
            fixture = self.root / 'real-caller.ps1'
            fixture.write_text(code)
            command = [PWSH, '-NoProfile', '-NonInteractive', '-File', str(fixture)]
        else:
            names = re.findall(r'^(\w+)\(\) \{', text, re.M)
            real = ('prepare_pi_profile_permissions', 'disable_pi_askclaude', 'remove_pi_prose',
                    'configure_bb_pi_trust', 'bb_pi_trust_policy',
                    'configure_pi_opencode_go', 'prepare_pi_mcp_adapter', 'setup_pi_mcp_adapter', 'refresh_pi_packages', 'pi_visual_explainer_policy')
            code = bash_definitions(script) + '\n'
            code += '\n'.join(n + '() { return 0; }' for n in names if n not in real)
            code += '''
print_warning() { printf '%s\\n' "$*"; }
remove_compound_engineering_resources() { printf 'UNRELATED-CONTINUED\\n'; }
check_pending_reboot() { printf 'REBOOT-CHECKED\\n'; }
start_setup_log() { :; }
finish_setup_log() { printf 'LOG-FINALIZED:%s\\n' "$1"; return "$1"; }
'''
            caller = extract(script, 'run_setup_tasks')
            tail = caller[re.search(r'^    if ! [^\n]*prepare_pi_profile_permissions', caller, re.M).start():]
            code += '\nrun_setup_tasks() {\nlocal _setup_had_errors=' + str(int(prior_failure)) + ' _pi_go_ready=0 PI_PROFILE_MUTATIONS_BLOCKED=0\n' + tail
            code += '\n' + extract(script, 'main') + '\nmain\n'
            command = ['bash', '--noprofile', '--norc']
        self.statefile.write_text(json.dumps(self.state))
        return run_with_file_stdin(command, code, env={**self.env, 'FIXTURE_SOURCE': str(ROOT / script)}, cwd=self.root,
                              capture_output=True, text=True, timeout=30)

    def check_real_caller(self, part):
        from test_pi_opencode_go_setup import GoSetupTests, KEY
        go = GoSetupTests()
        go.setUp()
        self.addCleanup(go.doCleanups)
        cases = [(script, selected) for script in (*BASH, *(['win.ps1'] if PWSH else [])) for selected in (False, True)]
        for script, selected in cases[part::REAL_CALLER_PARTS]:
            with self.subTest(script=script, selected=selected):
                case = PackageMaintenance()
                case.setUp()
                self.addCleanup(case.doCleanups)
                default = case.agent
                if selected:
                    case.agent = case.home / 'profiles/team/active'
                    case.agent.mkdir(parents=True)
                    case.env['PI_CODING_AGENT_DIR'] = str(case.agent)
                case.env.pop('PI_OFFLINE')
                shutil.copytree(go.home / '.local', case.home / '.local')
                shutil.copy2(go.envfile, case.home / '.env.local')
                settings, _ = case.seed_affected_store()
                settings['packages'].append('npm:pi-prose')
                (case.agent / 'settings.json').write_text(json.dumps(settings))
                retired = case.agent / 'npm/node_modules/pi-prose'
                retired.mkdir(parents=True)
                (retired / 'package.json').write_text('{"name":"pi-prose","scripts":{"uninstall":"exit 99"}}')
                (retired / 'index.js').write_text('throw Error("must not execute")')
                (case.agent / 'prose').mkdir()
                sentinel = case.agent / 'prose/config.json'
                sentinel.write_text('{custom malformed prose is preserved')
                auth = case.agent / 'auth.json'
                auth.write_text('{"keep":{"type":"api_key","key":"fixture-unrelated"}}')
                ordinary = [case.home, case.agent / 'npm', case.agent / 'npm/node_modules']
                if selected:
                    ordinary += [case.agent.parent, case.agent.parent.parent]
                    (default / 'auth.json').write_text('inactive fixture credential')
                    (default / 'settings.json').write_text('{"packages":["npm:pi-prose"]}')
                for directory in ordinary:
                    directory.chmod(0o2775)
                metadata = lambda p: (p.stat().st_uid, p.stat().st_gid, p.stat().st_mode, p.stat().st_dev, p.stat().st_ino)
                before = {p: metadata(p) for p in ordinary}
                for repeat in range(2):
                    result = case.run_real_trust_caller(script)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('LOG-FINALIZED', result.stdout)
                    self.assertIn('UNRELATED-CONTINUED', result.stdout)
                    self.assertNotIn(KEY, result.stdout + result.stderr)
                    self.assertEqual(json.loads(auth.read_text()), {
                        'keep': {'type': 'api_key', 'key': 'fixture-unrelated'},
                        'opencode-go': {'type': 'api_key', 'key': KEY}})
                    self.assertFalse(retired.exists())
                    self.assertEqual(sentinel.read_text(), '{custom malformed prose is preserved')
                    self.assertEqual(json.loads((case.agent / 'npm/package.json').read_text())['dependencies']['pi-mcp-adapter'], '^' + LATEST_VERSION)
                    self.assertEqual(json.loads((case.agent / 'settings.json').read_text())['packages'], [
                        {'source': ADAPTER, 'extensions': ['index.ts'], 'skills': []}, 'npm:unrelated'])
                    self.assertEqual({p: metadata(p) for p in ordinary}, before)
                    self.assertEqual(case.agent.stat().st_mode & 0o7777, 0o700)
                    trust = case.agent / 'trust.json'
                    self.assertTrue(json.loads(trust.read_text())[str(case.home / '.bb/plugins/environment-git-worktree/host-data/worktrees')])
                    self.assertEqual(auth.stat().st_mode & 0o7777, 0o600)
                    if selected:
                        self.assertEqual((default / 'auth.json').read_text(), 'inactive fixture credential')
                        self.assertEqual(json.loads((default / 'settings.json').read_text()), {'packages': []})
                    calls = [json.loads(line) for line in case.statefile.with_suffix('.calls').read_text().splitlines()]
                    self.assertIn(['update', '--extensions', '--no-approve'], calls)
                    self.assertFalse(any('pi-prose' in str(call) for call in calls))
                if script not in ('ubuntu.sh', 'win.ps1'):
                    continue
                for failure in ('earlier', 'permissions', 'credential', 'prose', 'workspace-trust', 'adapter', 'install', 'resource', 'refresh'):
                    with self.subTest(failure=failure):
                        callsfile = case.statefile.with_suffix('.calls')
                        callsfile.unlink(missing_ok=True)
                        target = case.agent / ('npm/package.json' if failure == 'adapter' else 'trust.json' if failure == 'workspace-trust' else 'settings.json')
                        original = target.read_bytes()
                        credential = auth.read_bytes()
                        if failure == 'permissions':
                            case.home.chmod(0o2777)
                        elif failure == 'credential':
                            auth.chmod(0o644)
                        elif failure in ('prose', 'workspace-trust', 'adapter'):
                            target.write_text('{malformed-fixture-do-not-log')
                        elif failure in ('install', 'refresh'):
                            case.state['fail'] = 'install' if failure == 'install' else 'update'
                        elif failure == 'resource':
                            case.state['bad_resource'] = 'empty'
                        try:
                            result = case.run_real_trust_caller(script, prior_failure=failure == 'earlier')
                            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                            self.assertIn('UNRELATED-CONTINUED', result.stdout)
                            self.assertIn('REBOOT-CHECKED', result.stdout)
                            self.assertIn('LOG-FINALIZED', result.stdout)
                            self.assertNotIn(KEY, result.stdout + result.stderr)
                            self.assertNotIn('malformed-fixture-do-not-log', result.stdout + result.stderr)
                            self.assertEqual(auth.read_bytes(), credential)
                            calls = [json.loads(line) for line in callsfile.read_text().splitlines()] if callsfile.exists() else []
                            if failure in ('permissions', 'credential', 'prose', 'workspace-trust', 'adapter'):
                                self.assertEqual(calls, [])
                            self.assertEqual(['update', '--extensions', '--no-approve'] in calls, failure in ('earlier', 'refresh'))
                        finally:
                            case.home.chmod(0o2775)
                            auth.chmod(0o600)
                            target.write_bytes(original)
                            case.state.pop('fail', None)
                            case.state.pop('bad_resource', None)

    @unittest.skipIf(os.name == 'nt', 'POSIX metadata with portable PowerShell adapters')
    def test_real_caller_converges_private_pi_through_group_writable_ancestors_1(self):
        self.check_real_caller(0)

    @unittest.skipIf(os.name == 'nt', 'POSIX metadata with portable PowerShell adapters')
    def test_real_caller_converges_private_pi_through_group_writable_ancestors_2(self):
        self.check_real_caller(1)

    @unittest.skipIf(os.name == 'nt', 'POSIX metadata with portable PowerShell adapters')
    def test_real_caller_converges_private_pi_through_group_writable_ancestors_3(self):
        self.check_real_caller(2)

    def seed_affected_store(self):
        store = self.agent / 'npm'; store.mkdir(exist_ok=True)
        settings = {'packages': [{'source': 'npm:pi-mcp-adapter@2.33.0', 'extensions': ['index.ts'], 'skills': []},
                                 'npm:unrelated'], 'privateSentinel': 'DO-NOT-LOG-FIXTURE'}
        manifest = {'dependencies': {'pi-mcp-adapter': '^2.33.0', 'unrelated': '1.0.0'}, 'private': True}
        (self.agent / 'settings.json').write_text(json.dumps(settings))
        (store / 'package.json').write_text(json.dumps(manifest))
        (store / 'package-lock.json').write_text('{"lockfileVersion":3,"fixture":"npm owns this"}')
        (self.home / '.npmrc').write_text('allow-remote=none\n//registry.example/:_authToken=DO-NOT-LOG-FIXTURE\n')
        return settings, manifest

    def test_affected_custom_profile_recovers_idempotently(self):
        default = self.agent / 'settings.json'; default.write_text('{"untouched":"default profile"}')
        self.agent = self.home / 'custom agent'; self.agent.mkdir()
        self.env['PI_CODING_AGENT_DIR'] = str(self.agent)
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                settings, manifest = self.seed_affected_store()
                settings['packages'][0]['source'] = ADAPTER
                manifest['dependencies']['pi-mcp-adapter'] = '^' + LATEST_VERSION
                ordinary = (self.home, self.agent / 'npm')
                for directory in ordinary:
                    directory.chmod(0o2775)
                before = [(p.stat().st_uid, p.stat().st_gid, p.stat().st_mode) for p in ordinary]
                for _ in range(2):
                    result = self.run_helper(script, 'adapter')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(json.loads((self.agent / 'settings.json').read_text()), settings)
                    self.assertEqual(json.loads((self.agent / 'npm/package.json').read_text()), manifest)
                    self.assertNotIn('DO-NOT-LOG-FIXTURE', result.stdout + result.stderr)
                    self.assertEqual([(p.stat().st_uid, p.stat().st_gid, p.stat().st_mode) for p in ordinary], before)
                self.assertEqual(default.read_text(), '{"untouched":"default profile"}')
                self.assertIn('allow-remote=none', (self.home / '.npmrc').read_text())
                self.assertEqual((self.agent / 'npm/package-lock.json').read_text(), '{"lockfileVersion":3,"fixture":"npm owns this"}')

    def test_banned_adapter_removes_only_its_managed_records(self):
        self.env['BAN_PI_MCP_ADAPTER'] = '1'
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                settings, manifest = self.seed_affected_store()
                settings['packages'].pop(0)
                del manifest['dependencies']['pi-mcp-adapter']
                ordinary = (self.home, self.agent / 'npm')
                for directory in ordinary:
                    directory.chmod(0o2775)
                before = [(p.stat().st_uid, p.stat().st_gid, p.stat().st_mode) for p in ordinary]
                result = self.run_helper(script, 'adapter')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(json.loads((self.agent / 'settings.json').read_text()), settings)
                self.assertEqual(json.loads((self.agent / 'npm/package.json').read_text()), manifest)
                self.assertFalse(self.statefile.with_suffix('.calls').exists(), 'Opt-out must not install adapter')
                self.assertEqual([(p.stat().st_uid, p.stat().st_gid, p.stat().st_mode) for p in ordinary], before)

    def test_disabled_or_unverified_extension_filters_do_not_report_success(self):
        for entry in ({'extensions': []}, {'extensions': ['-index.ts']},
                      {'extensions': ['!index.ts']}, {'autoload': False},
                      {'extensions': ['./index.ts']}, {'extensions': ['other.ts']},
                      {'extensions': ['*.ts']}, {'extensions': 'index.ts'},
                      {'extensions': [42]}, {'extensions': ['+index.ts', '-index.ts']}):
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, entry=entry):
                    settings, _ = self.seed_affected_store()
                    settings['packages'][0] = dict(source=ADAPTER, skills=[], **entry)
                    target = self.agent / 'settings.json'
                    target.write_text(json.dumps(settings))
                    result = self.run_helper(script, 'adapter')
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertNotIn('SUCCESS:', result.stdout)
                    self.assertIn('pi config', result.stdout + result.stderr)
                    self.assertEqual(json.loads(target.read_text()), settings)

    def test_explicit_enabled_filters_are_preserved(self):
        for entry in ({}, {'skills': []}, {'extensions': ['index.ts']},
                      {'extensions': ['+./index.ts']},
                      {'extensions': ['*.ts', '+index.ts']},
                      {'extensions': ['!*', '+./index.ts']},
                      {'autoload': False, 'extensions': ['!index.ts', '+index.ts']}):
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, entry=entry):
                    settings, _ = self.seed_affected_store()
                    settings['packages'][0] = dict(source=ADAPTER, **entry)
                    target = self.agent / 'settings.json'
                    target.write_text(json.dumps(settings))
                    result = self.run_helper(script, 'adapter')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('enabled in the active global profile', result.stdout)
                    self.assertEqual(json.loads(target.read_text()), settings)

    def test_missing_empty_or_linked_entry_point_fails_validation(self):
        for resource in ('missing', 'empty', 'linked'):
            self.state['bad_resource'] = resource
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, resource=resource):
                    result = self.run_helper(script, 'adapter')
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertNotIn('SUCCESS:', result.stdout)

    def test_missing_manifest_extension_fails_validation(self):
        self.state['bad_manifest'] = True
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                result = self.run_helper(script, 'adapter')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertNotIn('SUCCESS:', result.stdout)

    def test_duplicate_adapter_entries_are_not_assumed_enabled(self):
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                settings, _ = self.seed_affected_store()
                settings['packages'].insert(0, {'source': ADAPTER, 'extensions': []})
                (self.agent / 'settings.json').write_text(json.dumps(settings))
                result = self.run_helper(script, 'adapter')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertNotIn('SUCCESS:', result.stdout)

    def test_invalid_or_prerelease_installed_version_fails_validation(self):
        for version in ('invalid', '', '5.4.0-beta.1'):
            self.state['latest_version'] = version
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, version=version):
                    result = self.run_helper(script, 'adapter')
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertNotIn('SUCCESS:', result.stdout)

    def test_installed_version_must_match_native_dependency_selection(self):
        self.state['bad_dependency'] = True
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                result = self.run_helper(script, 'adapter')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertNotIn('SUCCESS:', result.stdout)

    def test_malformed_metadata_is_preserved_without_running_pi(self):
        for relative in ('settings.json', 'npm/package.json', 'npm/package-lock.json'):
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, relative=relative):
                    self.seed_affected_store()
                    target = self.agent / relative
                    original = target.read_bytes()
                    target.write_text('{DO-NOT-LOG-FIXTURE invalid JSON')
                    before = {p: p.read_bytes() for p in self.agent.rglob('*') if p.is_file()}
                    result = self.run_helper(script, 'adapter')
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertEqual({p: p.read_bytes() for p in before}, before)
                    self.assertFalse(self.statefile.with_suffix('.calls').exists())
                    self.assertNotIn('DO-NOT-LOG-FIXTURE', result.stdout + result.stderr)
                    target.write_bytes(original)

    def test_linked_metadata_is_not_followed(self):
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            for hardlink in (False, True):
                with self.subTest(script=script, hardlink=hardlink):
                    self.seed_affected_store()
                    target = self.agent / 'npm/package.json'
                    outside = self.root / 'outside.json'
                    original = target.read_bytes(); outside.write_bytes(original)
                    target.unlink()
                    if hardlink: os.link(outside, target)
                    else: target.symlink_to(outside)
                    result = self.run_helper(script, 'adapter')
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertEqual(outside.read_bytes(), original)
                    self.assertFalse(self.statefile.with_suffix('.calls').exists())
                    target.unlink()

    def test_linked_store_is_not_followed(self):
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                self.seed_affected_store()
                store = self.agent / 'npm'
                outside = self.root / ('outside-store-' + script)
                store.rename(outside)
                before = (outside / 'package.json').read_bytes()
                store.symlink_to(outside, target_is_directory=True)
                result = self.run_helper(script, 'adapter')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual((outside / 'package.json').read_bytes(), before)
                self.assertFalse(self.statefile.with_suffix('.calls').exists())
                store.unlink()

    def test_legacy_cleanup_failure_survives_successful_companion_update(self):
        self.state['packages'].append('npm:pi-ask-user')
        self.state['fail'] = 'remove'
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                result = self.run_helper(script, 'companions')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('npm:pi-web-access installed/updated', result.stdout)
                self.assertIn('Failed to remove legacy Pi package npm:pi-ask-user', result.stdout)

    def test_bridge_replaces_upstream_npm_package_idempotently(self):
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                self.state['packages'] = ['npm:pi-web-access', UPSTREAM_BRIDGE]
                self.statefile.with_suffix('.calls').unlink(missing_ok=True)
                for _ in range(2):
                    result = self.run_helper(script, 'bridge')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn('WARNING:', result.stdout)
                    self.assertEqual(self.state['packages'], ['npm:pi-web-access', BRIDGE])
                calls = [json.loads(line) for line in self.statefile.with_suffix('.calls').read_text().splitlines()]
                self.assertEqual(calls.count(['remove', UPSTREAM_BRIDGE]), 1)
                self.assertLess(calls.index(['install', BRIDGE]), calls.index(['remove', UPSTREAM_BRIDGE]))

    def test_failed_upstream_bridge_removal_is_a_failure(self):
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                self.state['packages'] = [UPSTREAM_BRIDGE]
                self.state['fail'] = 'remove'
                result = self.run_helper(script, 'bridge')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('Failed to remove upstream Pi package npm:pi-claude-bridge', result.stdout)
                self.assertIn(BRIDGE, self.state['packages'])

    def select_factory_packages(self, *names):
        selected = {}
        for name in names:
            package = self.agent / 'versions' / ('a' * 40 + '-fixture1') / name
            package.mkdir(parents=True, exist_ok=True)
            (self.agent / 'selected').mkdir(exist_ok=True)
            (self.agent / 'selected' / name).write_text(f'{package}\n')
            selected[name] = str(package)
        return selected

    def recorded_calls(self):
        return [json.loads(line) for line in self.statefile.with_suffix('.calls').read_text().splitlines()]

    def test_factory_selected_packages_are_not_registered_again(self):
        self.env.pop('PI_OFFLINE')
        settings = self.agent / 'settings.json'
        selected = self.select_factory_packages('pi-claude-bridge', 'pstack-claude', 'skills')
        registered = [selected['pi-claude-bridge'], {'source': selected['pstack-claude'], 'skills': ['!how']}, selected['skills']]
        legacy = [UPSTREAM_BRIDGE, 'git:github.com/michael-denyer/pstack-claude']
        for script in BASH:
            with self.subTest(script=script):
                self.statefile.with_suffix('.calls').unlink(missing_ok=True)
                settings.write_text(json.dumps({'packages': registered}))
                self.state = {'packages': [*selected.values(), *legacy]}
                for _ in range(2):
                    result = self.run_helper(script, 'bridge', 'companions', 'refresh')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn('WARNING:', result.stdout)
                installs = [call[1] for call in self.recorded_calls() if call[0] == 'install']
                self.assertEqual(installs, ['npm:pi-web-access', 'git:github.com/janestreet/agent_skills'] * 2)
                self.assertEqual(json.loads(settings.read_text())['packages'], [*registered, *installs[:2]])
                self.assertEqual(self.state['packages'], [*selected.values(), *installs[:2]])

    def test_unusable_factory_selection_installs_from_git(self):
        source = 'git:github.com/scowalt/skills'
        settings = self.agent / 'settings.json'
        selected = self.select_factory_packages('skills')['skills']
        outside = self.root / 'versions/fixture/skills'
        outside.mkdir(parents=True)
        missing = selected.replace('fixture1', 'fixture2')
        for script in BASH:
            for case, selection, registered in (('unregistered', selected, source), ('outside', str(outside), str(outside)),
                                                ('missing', missing, missing)):
                with self.subTest(script=script, case=case):
                    self.statefile.with_suffix('.calls').unlink(missing_ok=True)
                    (self.agent / 'selected/skills').write_text(selection + '\n')
                    settings.write_text(json.dumps({'packages': [registered]}))
                    self.state = {'packages': [registered]}
                    result = self.run_helper(script, 'companions')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(['install', source], self.recorded_calls())

    def test_factory_selection_does_not_skip_an_explicit_overlay(self):
        overlay = 'git:git.example.com/owner/pstack-claude'
        selected = self.select_factory_packages('pstack-claude')['pstack-claude']
        folder = self.home / '.agents/overlays/work'
        folder.mkdir(parents=True)
        (folder / 'pstack-package.txt').write_text(overlay + '\n')
        for script in BASH:
            with self.subTest(script=script):
                (self.agent / 'settings.json').write_text(json.dumps({'packages': [overlay]}))
                self.state = {'packages': [overlay]}
                self.statefile.with_suffix('.calls').unlink(missing_ok=True)
                result = self.run_helper(script, 'companions')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(['install', overlay], self.recorded_calls())
                self.assertNotIn(['remove', selected], self.recorded_calls())

    def test_absent_legacy_packages_and_goal_opt_out_are_successful(self):
        self.env['BAN_PI_GOAL_AUTORESEARCH'] = '1'
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            for helper in ('subagents', 'rpiv', 'goal'):
                with self.subTest(script=script, helper=helper):
                    result = self.run_helper(script, helper)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn('WARNING:', result.stdout)

    @unittest.skipUnless(os.environ.get('PI_ADAPTER_DOTFILES_SOURCE'),
                         'Set PI_ADAPTER_DOTFILES_SOURCE for the cross-repository render/setup fixture')
    def test_dotfiles_and_setup_keep_adapter_and_bridge_enabled_across_repeated_runs(self):
        dotfiles = Path(os.environ['PI_ADAPTER_DOTFILES_SOURCE'])
        template = dotfiles / 'private_dot_pi/private_agent/private_settings.json.tmpl'
        config = self.root / 'chezmoi.json'; config.write_text('{}')
        source = self.root / 'empty-source'; source.mkdir()
        shared = source / '.chezmoitemplates'; shared.mkdir()
        shutil.copy2(dotfiles / '.chezmoitemplates/pi-model-policy.json', shared)
        shutil.copy2(dotfiles / '.chezmoitemplates/pi-settings.json', shared)
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            for work in ('0', '1'):
                for disabled in ('0', '1'):
                    with self.subTest(script=script, work=work, disabled=disabled):
                        self.env.update(WORK_MACHINE=work, BAN_PI_MCP_ADAPTER=disabled)
                        envfile = self.home / '.env.local'
                        envfile.write_text(f'WORK_MACHINE={work}\nBAN_PI_MCP_ADAPTER={disabled}\n')
                        before = envfile.read_bytes()
                        target = self.agent / 'settings.json'
                        target.write_text('{"packages":[]}')
                        result = self.run_helper(script, 'bridge')
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertEqual(json.loads(target.read_text())['packages'], [BRIDGE])
                        self.assertIn(['install', BRIDGE], [
                            json.loads(line) for line in self.statefile.with_suffix('.calls').read_text().splitlines()
                        ])
                        for _ in range(2):
                            rendered = subprocess.run([
                                shutil.which('chezmoi'), '--config', str(config), '--source', str(source),
                                '--destination', str(self.home), '--cache', str(self.root / 'chezmoi-cache'),
                                '--persistent-state', str(self.root / 'chezmoi-state'),
                                '--override-data', json.dumps({'chezmoi': {'homeDir': str(self.home),
                                    'os': 'windows' if script.endswith('.ps1') else 'darwin' if script == 'mac.sh' else 'linux'}}),
                                'execute-template', '--file', str(template),
                            ], env=self.env, cwd=self.root, capture_output=True, text=True, check=True)
                            settings = json.loads(rendered.stdout)
                            self.assertEqual(ADAPTER in settings['packages'], disabled != '1')
                            self.assertNotIn(UPSTREAM_BRIDGE, settings['packages'])
                            self.assertEqual(settings['packages'].count(BRIDGE), 1,
                                             'Dotfiles must retain the enabled bridge registration without another install')
                            target.write_text(rendered.stdout)
                            for helper in ('adapter', 'bridge'):
                                result = self.run_helper(script, helper)
                                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                                self.assertEqual(json.loads(target.read_text()), settings)
                        self.assertEqual(envfile.read_bytes(), before)

    def run_git(self, *args, cwd=None):
        env = dict(self.env)
        for key in list(env):
            if key.startswith('GIT_'):
                del env[key]
        return subprocess.run(['git', '-c', 'maintenance.auto=false', *args], cwd=cwd or self.root, env=env, text=True,
                              capture_output=True, check=True)

    def seed_git_checkout(self, source='git:github.com/example/fixture@v1', repo='example/fixture'):
        checkout = self.agent / 'git/github.com' / repo
        checkout.mkdir(parents=True)
        self.run_git('init', '-q', cwd=checkout)
        (checkout / 'tracked.txt').write_text('clean\n')
        self.run_git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                     'add', 'tracked.txt', cwd=checkout)
        self.run_git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                     'commit', '-qm', 'fixture', cwd=checkout)
        (self.agent / 'settings.json').write_text(json.dumps({'packages': [source]}))
        return checkout

    def test_refresh_targets_only_active_global_profile_and_preserves_declarations(self):
        self.env.pop('PI_OFFLINE')
        project = self.root / '.pi'; project.mkdir()
        project_settings = project / 'settings.json'
        project_settings.write_text(json.dumps({'packages': ['npm:project-only']}))
        other = self.home / '.pi/other'; other.mkdir()
        other_settings = other / 'settings.json'; other_settings.write_text('{"packages":["npm:other"]}')
        settings = {'npmCommand': ['fixture-npm', '--safe'], 'packages': [
            'npm:exact@1.2.3', 'npm:range@^2.0.0', '/local/package',
            {'source': 'npm:disabled', 'extensions': [], 'skills': ['!legacy/**']},
        ], 'sentinel': 'preserved'}
        target = self.agent / 'settings.json'; target.write_text(json.dumps(settings))
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                if self.statefile.with_suffix('.calls').exists(): self.statefile.with_suffix('.calls').unlink()
                result = self.run_helper(script, 'refresh')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                calls = [json.loads(line) for line in self.statefile.with_suffix('.calls').read_text().splitlines()]
                self.assertEqual(calls, [['update', '--extensions', '--no-approve']])
                self.assertEqual(json.loads(target.read_text()), settings)
                self.assertEqual(project_settings.read_text(), '{"packages": ["npm:project-only"]}')
                self.assertEqual(other_settings.read_text(), '{"packages":["npm:other"]}')

    def test_refresh_offline_malformed_or_linked_settings_and_command_failure_are_incomplete(self):
        cases = ('offline', 'malformed', 'linked', 'command')
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            for case in cases:
                with self.subTest(script=script, case=case):
                    self.env.pop('PI_OFFLINE', None); self.state.pop('fail', None)
                    target = self.agent / 'settings.json'
                    if target.exists() or target.is_symlink(): target.unlink()
                    outside = self.root / ('outside-' + script + '-' + case)
                    if case == 'offline': self.env['PI_OFFLINE'] = 'yes'; target.write_text('{}')
                    elif case == 'malformed': target.write_text('{invalid')
                    elif case == 'linked': outside.write_text('{}'); target.symlink_to(outside)
                    else: target.write_text('{}'); self.state['fail'] = 'update'
                    calls = self.statefile.with_suffix('.calls')
                    if calls.exists(): calls.unlink()
                    result = self.run_helper(script, 'refresh')
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertNotIn('SUCCESS:', result.stdout)
                    if case != 'command': self.assertFalse(calls.exists())
                    else:
                        self.assertEqual(json.loads(calls.read_text().strip()), ['update', '--extensions', '--no-approve'])
                        self.assertIn('Pi package refresh: the native `pi update` command failed.', result.stdout + result.stderr)
                        self.assertNotIn('Visual Explainer', result.stdout + result.stderr)
                    if target.is_symlink(): target.unlink()

    def test_refresh_skips_only_the_private_package_the_companion_step_could_not_reach(self):
        self.env.pop('PI_OFFLINE')
        private = 'git:github.com/scowalt/pstack-claude'
        declared = ['npm:pi-web-access', private, 'git:github.com/scowalt/skills', 'git:github.com/janestreet/agent_skills']
        settings = self.agent / 'settings.json'
        calls = self.statefile.with_suffix('.calls')
        each = lambda *sources: [['update', '--extension', source, '--no-approve'] for source in sources]
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            for case in ('unreachable', 'reachable', 'other-failure'):
                with self.subTest(script=script, case=case):
                    settings.write_text(json.dumps({'packages': declared}))
                    self.state = {'packages': list(declared), 'unreachable': [] if case == 'reachable' else [private]}
                    if case == 'other-failure': self.state['fail_update'] = ['git:github.com/scowalt/skills']
                    calls.unlink(missing_ok=True)
                    result = self.run_helper(script, 'companions', 'refresh')
                    updates = [call for call in map(json.loads, calls.read_text().splitlines()) if call[0] == 'update']
                    if case == 'unreachable':
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertIn('Skipping private Pi package ' + private, result.stdout)
                        self.assertEqual(updates, each(*(source for source in declared if source != private)))
                    elif case == 'reachable':
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertEqual(updates, [['update', '--extensions', '--no-approve']])
                    else:
                        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                        self.assertEqual(updates, each('npm:pi-web-access', 'git:github.com/scowalt/skills'))
                        self.assertIn('Pi package refresh: the native `pi update` command failed.', result.stdout + result.stderr)
                        self.assertNotIn('Visual Explainer', result.stdout + result.stderr)

    def test_refresh_noncanonical_git_aliases_fail_closed_before_update(self):
        self.env.pop('PI_OFFLINE')
        sources = (
            'https://github.com/example/fixture/tree/v1',
            'git:github.com/example/fixture#v1',
            'https://github.com/example/fixture/',
            'https://github.com/example/fixture.git/',
            'https://github.com/example/%66ixture@v1',
            'git:github:example/fixture@v1',
            'git:github:example/fixture#v1',
            'https://www.github.com/example/fixture',
            'https://www.gitlab.com/example/fixture',
            'https://www.bitbucket.org/example/fixture',
            'https://www.gist.github.com/example/fixture',
            'https://github.com/example/fixture.git.git',
            'https://gitlab.com/example/fixture.git.git@v1',
        )
        for source in sources:
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, source=source):
                    git_root = self.agent / 'git'
                    if git_root.exists(): shutil.rmtree(git_root)
                    checkout = self.seed_git_checkout(source)
                    (checkout / 'tracked.txt').write_text('edited\n')
                    calls = self.statefile.with_suffix('.calls')
                    if calls.exists(): calls.unlink()
                    result = self.run_helper(script, 'refresh')
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertFalse(calls.exists())

    def test_refresh_git_preflight_blocks_tracked_untracked_ignored_and_unverified_checkouts(self):
        self.env.pop('PI_OFFLINE')
        for condition in ('tracked', 'untracked', 'ignored', 'not-repository', 'linked-metadata', 'parent-repository'):
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, condition=condition):
                    git_root = self.agent / 'git'
                    if git_root.exists(): shutil.rmtree(git_root)
                    checkout = self.seed_git_checkout()
                    if condition == 'tracked': (checkout / 'tracked.txt').write_text('edited\n')
                    elif condition == 'untracked': (checkout / 'new.txt').write_text('new\n')
                    elif condition == 'ignored':
                        (checkout / '.gitignore').write_text('ignored.txt\n')
                        self.run_git('add', '.gitignore', cwd=checkout)
                        self.run_git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'ignore', cwd=checkout)
                        (checkout / 'ignored.txt').write_text('ignored\n')
                    elif condition == 'not-repository': shutil.rmtree(checkout / '.git')
                    elif condition == 'linked-metadata':
                        metadata = self.root / ('git-metadata-' + script)
                        if metadata.exists(): shutil.rmtree(metadata)
                        (checkout / '.git').rename(metadata)
                        (checkout / '.git').symlink_to(metadata, target_is_directory=True)
                    elif condition == 'parent-repository':
                        shutil.rmtree(checkout / '.git')
                        self.run_git('init', '-q', cwd=git_root)
                    calls = self.statefile.with_suffix('.calls')
                    if calls.exists(): calls.unlink()
                    result = self.run_helper(script, 'refresh')
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertFalse(calls.exists())

    def test_missing_checkout_rejects_linked_or_dangling_ancestors(self):
        self.env.pop('PI_OFFLINE')
        for condition in ('linked-host', 'linked-owner', 'dangling-host', 'dangling-owner'):
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, condition=condition):
                    git_root = self.agent / 'git'
                    if git_root.exists(): shutil.rmtree(git_root)
                    git_root.mkdir()
                    outside = self.root / ('outside-' + script + '-' + condition)
                    if outside.exists(): shutil.rmtree(outside)
                    target = self.root / ('missing-' + script + '-' + condition)
                    if target.exists(): shutil.rmtree(target)
                    host = git_root / 'github.com'
                    if condition == 'linked-host':
                        outside.mkdir(); host.symlink_to(outside, target_is_directory=True)
                    elif condition == 'dangling-host': host.symlink_to(target, target_is_directory=True)
                    else:
                        host.mkdir()
                        owner = host / 'example'
                        if condition == 'linked-owner': outside.mkdir(); owner.symlink_to(outside, target_is_directory=True)
                        else: owner.symlink_to(target, target_is_directory=True)
                    (self.agent / 'settings.json').write_text(json.dumps({'packages': ['git:github.com/example/fixture']}))
                    calls = self.statefile.with_suffix('.calls')
                    if calls.exists(): calls.unlink()
                    result = self.run_helper(script, 'refresh')
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertFalse(calls.exists())

    def test_refresh_rejects_inherited_git_repository_redirection(self):
        self.env.pop('PI_OFFLINE')
        for variable in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR',
                         'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES'):
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, variable=variable):
                    git_root = self.agent / 'git'
                    if git_root.exists(): shutil.rmtree(git_root)
                    git_root.mkdir()
                    (self.agent / 'settings.json').write_text(json.dumps({'packages': ['git:github.com/example/fixture']}))
                    self.env[variable] = str(self.root / 'redirected')
                    calls = self.statefile.with_suffix('.calls')
                    if calls.exists(): calls.unlink()
                    try:
                        result = self.run_helper(script, 'refresh')
                    finally:
                        self.env.pop(variable, None)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertFalse(calls.exists())

    def test_clean_canonical_git_checkouts_refresh_without_modification(self):
        self.env.pop('PI_OFFLINE')
        sources = ('git:github.com/example/fixture@v1',
                   'git:git@github.com:example/fixture@v1',
                   'https://github.com/example/fixture.git@v1',
                   'ssh://git@github.com/example/fixture@v1')
        for source in sources:
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, source=source):
                    git_root = self.agent / 'git'
                    if git_root.exists(): shutil.rmtree(git_root)
                    checkout = self.seed_git_checkout(source)
                    before = (checkout / 'tracked.txt').read_bytes()
                    result = self.run_helper(script, 'refresh')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual((checkout / 'tracked.txt').read_bytes(), before)

    def test_checkout_preflight_accepts_linked_home_ancestor(self):
        self.env.pop('PI_OFFLINE')
        alias = self.root / 'home-alias'
        alias.symlink_to(self.home, target_is_directory=True)
        self.env.update(HOME=str(alias), USERPROFILE=str(alias), PI_CODING_AGENT_DIR=str(alias / '.pi/agent'))
        self.seed_git_checkout()
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                result = self.run_helper(script, 'refresh')
                self.assertNotIn('safety preflight', result.stdout, 'git reports real paths under a linked HOME ancestor')

    def test_refresh_allows_only_pstack_dependency_output_from_its_origin(self):
        self.env.pop('PI_OFFLINE')
        source = 'git:github.com/scowalt/pstack-claude'
        for condition in ('lockfile', 'tool-dependencies', 'linked-tool-dependencies', 'extra-file',
                          'wrong-origin', 'other-repository'):
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, condition=condition):
                    git_root = self.agent / 'git'
                    if git_root.exists(): shutil.rmtree(git_root)
                    if condition == 'other-repository':
                        checkout = self.seed_git_checkout()
                        self.run_git('remote', 'add', 'origin', 'https://github.com/example/fixture', cwd=checkout)
                    else:
                        checkout = self.seed_git_checkout(source, 'scowalt/pstack-claude')
                        origin = 'https://github.com/example/fixture' if condition == 'wrong-origin' else 'https://github.com/scowalt/pstack-claude'
                        self.run_git('remote', 'add', 'origin', origin, cwd=checkout)
                    (checkout / 'package-lock.json').write_text('{"lockfileVersion":3}')
                    if condition == 'extra-file': (checkout / 'new.txt').write_text('new\n')
                    if condition.endswith('tool-dependencies'):
                        scripts = checkout / 'plugins/pstack/skills/poteto-mode/scripts'
                        scripts.mkdir(parents=True)
                        (scripts / 'package.json').write_text('{}\n')
                        (checkout / '.gitignore').write_text('plugins/pstack/skills/poteto-mode/scripts/node_modules/\n')
                        self.run_git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                                     'add', '.gitignore', 'plugins', cwd=checkout)
                        self.run_git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                                     'commit', '-qm', 'tools', cwd=checkout)
                        if condition == 'tool-dependencies':
                            (scripts / 'node_modules/commander').mkdir(parents=True)
                        else:
                            outside = self.root / ('outside-tools-' + script)
                            outside.mkdir(exist_ok=True)
                            (scripts / 'node_modules').symlink_to(outside, target_is_directory=True)
                    calls = self.statefile.with_suffix('.calls')
                    if calls.exists(): calls.unlink()
                    result = self.run_helper(script, 'refresh')
                    if condition in ('lockfile', 'tool-dependencies'):
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    else:
                        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                        self.assertFalse(calls.exists())

    def test_refresh_allows_only_scowalt_skills_npm_output_from_its_origin(self):
        self.env.pop('PI_OFFLINE')
        source = 'git:github.com/scowalt/skills'
        for condition in ('lockfile', 'extra-file', 'pstack-tool-dependencies', 'wrong-origin'):
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, condition=condition):
                    git_root = self.agent / 'git'
                    if git_root.exists(): shutil.rmtree(git_root)
                    checkout = self.seed_git_checkout(source, 'scowalt/skills')
                    origin = 'https://github.com/example/fixture' if condition == 'wrong-origin' else 'https://github.com/scowalt/skills'
                    self.run_git('remote', 'add', 'origin', origin, cwd=checkout)
                    (checkout / 'package-lock.json').write_text('{"lockfileVersion":3}')
                    if condition == 'extra-file': (checkout / 'new.txt').write_text('new\n')
                    if condition == 'pstack-tool-dependencies':
                        modules = checkout / 'plugins/pstack/skills/poteto-mode/scripts/node_modules/commander'
                        modules.mkdir(parents=True)
                        (modules / 'package.json').write_text('{}\n')
                    calls = self.statefile.with_suffix('.calls')
                    if calls.exists(): calls.unlink()
                    result = self.run_helper(script, 'refresh')
                    if condition == 'lockfile':
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    else:
                        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                        self.assertFalse(calls.exists())

    def test_refresh_allows_only_pi_claude_bridge_npm_output_from_its_origin(self):
        self.env.pop('PI_OFFLINE')
        for condition in ('modified-lockfile', 'modified-tracked-file', 'extra-file', 'wrong-origin'):
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, condition=condition):
                    git_root = self.agent / 'git'
                    if git_root.exists(): shutil.rmtree(git_root)
                    checkout = self.seed_git_checkout(BRIDGE, 'scowalt/pi-claude-bridge')
                    origin = 'https://github.com/example/fixture' if condition == 'wrong-origin' else 'https://github.com/scowalt/pi-claude-bridge'
                    self.run_git('remote', 'add', 'origin', origin, cwd=checkout)
                    (checkout / '.gitignore').write_text('node_modules/\n')
                    (checkout / 'package-lock.json').write_text('{"version":"0.13.0","lockfileVersion":3}\n')
                    (checkout / 'index.js').write_text('module.exports = {};\n')
                    self.run_git('add', '.gitignore', 'package-lock.json', 'index.js', cwd=checkout)
                    self.run_git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                                 'commit', '-qm', 'seed tracked lockfile', cwd=checkout)
                    (checkout / 'package-lock.json').write_text('{"version":"0.13.1","lockfileVersion":3}\n')
                    modules = checkout / 'node_modules/fixture'
                    modules.mkdir(parents=True)
                    (modules / 'package.json').write_text('{}\n')
                    if condition == 'modified-tracked-file':
                        (checkout / 'index.js').write_text('module.exports = { changed: true };\n')
                    if condition == 'extra-file':
                        (checkout / 'new.txt').write_text('new\n')
                    calls = self.statefile.with_suffix('.calls')
                    if calls.exists(): calls.unlink()
                    result = self.run_helper(script, 'refresh')
                    if condition == 'modified-lockfile':
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertEqual(json.loads(calls.read_text().strip()), ['update', '--extensions', '--no-approve'])
                    else:
                        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                        self.assertIn('safety preflight failed', result.stdout)
                        self.assertFalse(calls.exists())

    def test_refresh_accepts_only_ignored_python_cache_directories(self):
        self.env.pop('PI_OFFLINE')
        cases = {
            'skills-ignored-cache': (True, 'scowalt/skills', '__pycache__/\n', 'cache'),
            'any-checkout-ignored-cache': (True, 'example/fixture', '__pycache__/\n*.py[cod]\n', 'cache'),
            'root-ignored-cache': (True, 'example/fixture', '__pycache__/\n', 'root-cache'),
            'unignored-cache': (False, 'example/fixture', None, 'cache'),
            'ignored-bytecode-files': (False, 'example/fixture', '*.pyc\n', 'cache'),
            'linked-cache': (False, 'example/fixture', '__pycache__\n', 'linked-cache'),
            'ignored-cache-file': (False, 'example/fixture', '__pycache__\n', 'cache-file'),
            'cache-beside-ignored-file': (False, 'example/fixture', '__pycache__/\nnotes.txt\n', 'cache-and-notes'),
        }
        for condition, (accepted, repo, ignore, shape) in cases.items():
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, condition=condition):
                    git_root = self.agent / 'git'
                    if git_root.exists(): shutil.rmtree(git_root)
                    checkout = self.seed_git_checkout('git:github.com/' + repo, repo)
                    if repo == 'scowalt/skills':
                        self.run_git('remote', 'add', 'origin', 'https://github.com/scowalt/skills', cwd=checkout)
                    if ignore is not None:
                        (checkout / '.gitignore').write_text(ignore)
                        self.run_git('add', '.gitignore', cwd=checkout)
                        self.run_git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                                     'commit', '-qm', 'ignore', cwd=checkout)
                    scripts = checkout / 'skills/fixture/scripts'
                    scripts.mkdir(parents=True)
                    if shape == 'cache-file':
                        (scripts / '__pycache__').write_text('not a cache directory\n')
                    elif shape == 'linked-cache':
                        outside = self.root / ('outside-cache-' + script)
                        outside.mkdir(exist_ok=True)
                        (scripts / '__pycache__').symlink_to(outside, target_is_directory=True)
                    else:
                        cache = (checkout if shape == 'root-cache' else scripts) / '__pycache__'
                        cache.mkdir()
                        (cache / 'attach.cpython-314.pyc').write_bytes(b'\x00bytecode')
                    if shape == 'cache-and-notes': (checkout / 'notes.txt').write_text('user notes\n')
                    calls = self.statefile.with_suffix('.calls')
                    if calls.exists(): calls.unlink()
                    result = self.run_helper(script, 'refresh')
                    if accepted:
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertEqual(json.loads(calls.read_text().strip()), ['update', '--extensions', '--no-approve'])
                    else:
                        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                        self.assertIn('safety preflight failed', result.stdout)
                        self.assertFalse(calls.exists())

    def test_embedded_refresh_policy_is_identical(self):
        policies = []
        for script in (*BASH, 'win.ps1'):
            body = extract(script, 'Update-PiPackages' if script.endswith('.ps1') else 'refresh_pi_packages')
            if script.endswith('.ps1'):
                policy = body.split("$code = @'\n", 1)[1].split("\n'@", 1)[0]
            else:
                policy = body.split("<<'PI_PACKAGE_REFRESH_JS'\n", 1)[1].split('\nPI_PACKAGE_REFRESH_JS', 1)[0]
            policies.append(policy)
        self.assertTrue(all(policy == policies[0] for policy in policies))

    def test_embedded_recovery_policy_is_identical(self):
        policies = []
        for script in (*BASH, 'win.ps1'):
            body = extract(script, 'Prepare-PiMcpAdapter' if script.endswith('.ps1') else 'prepare_pi_mcp_adapter')
            if script.endswith('.ps1'):
                policy = body.split("$code = @'\n", 1)[1].split("\n'@", 1)[0]
            else:
                policy = body.split("<<'PI_ADAPTER_POLICY_JS'\n", 1)[1].split('\nPI_ADAPTER_POLICY_JS', 1)[0]
            policies.append(policy)
        self.assertTrue(all(policy == policies[0] for policy in policies))

    @unittest.skipUnless(os.environ.get('PI_PACKAGE_NPM_CLI') and os.environ.get('PI_PACKAGE_CLI'),
                         'Optional registry probe requires PI_PACKAGE_NPM_CLI (npm 12+) and PI_PACKAGE_CLI')
    def test_real_restricted_npm_clean_affected_and_banned_stores(self):
        for name, variable in [('npm', 'PI_PACKAGE_NPM_CLI'), ('pi', 'PI_PACKAGE_CLI')]:
            command = shlex.join([NODE, str(Path(os.environ[variable]).resolve())])
            (self.bin / name).write_text('#!/bin/sh\nexec ' + command + ' "$@"\n')
        userconfig = self.root / 'npm-userconfig'; userconfig.write_text('')
        globalconfig = self.root / 'npm-globalconfig'; globalconfig.write_text('')
        self.env.update({'npm_config_allow_remote': 'none', 'npm_config_ignore_scripts': 'true',
                         'npm_config_userconfig': str(userconfig), 'npm_config_globalconfig': str(globalconfig),
                         'npm_config_cache': str(self.root / 'npm-cache'), 'npm_config_audit': 'false',
                         'npm_config_fund': 'false'})

        def cli(*args, success=True):
            result = subprocess.run(args, env=self.env, cwd=self.root, capture_output=True, text=True, timeout=120)
            if success: self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result

        broken = cli('pi', 'install', 'npm:pi-mcp-adapter@2.33.0', success=False)
        self.assertNotEqual(broken.returncode, 0)
        self.assertIn('EALLOWREMOTE', broken.stdout + broken.stderr)
        code = '''print_message() { :; }; print_success() { :; }; print_debug() { :; }
print_warning() { printf '%s\\n' "$*" >&2; }
''' + extract('ubuntu.sh', 'prepare_pi_mcp_adapter') + '\n' + extract('ubuntu.sh', 'setup_pi_mcp_adapter') + '\nsetup_pi_mcp_adapter\n'
        fixture = self.root / 'real-adapter.sh'; fixture.write_text(code)
        cli('bash', str(fixture))
        sdk = Path(os.environ['PI_PACKAGE_CLI']).resolve().with_name('index.js')
        loaded = cli(NODE, str(ROOT / 'tests/pi-mcp-adapter-load.mjs'), str(sdk), str(self.agent), str(self.root))
        self.assertIn('PASS: unpinned adapter loads MCP tools', loaded.stdout)
        installed_version = json.loads((self.agent / 'npm/node_modules/pi-mcp-adapter/package.json').read_text())['version']
        self.assertRegex(installed_version, r'^\d+\.\d+\.\d+$')
        self.assertNotEqual(installed_version, '2.32.1')
        cli('pi', 'install', 'npm:is-number@7.0.0')
        store = self.agent / 'npm'
        metadata = json.loads(cli('npm', 'view', 'pi-mcp-adapter@2.33.0', '--json').stdout)
        if isinstance(metadata, list):
            self.assertEqual(len(metadata), 1)
            metadata = metadata[0]
        self.assertEqual(metadata['version'], '2.33.0')
        manifest = json.loads((store / 'package.json').read_text())
        manifest['dependencies']['pi-mcp-adapter'] = '^2.33.0'
        (store / 'package.json').write_text(json.dumps(manifest))
        settings = json.loads((self.agent / 'settings.json').read_text())
        settings['packages'] = [{'source': 'npm:pi-mcp-adapter@2.33.0', 'skills': []}, 'npm:is-number@7.0.0']
        (self.agent / 'settings.json').write_text(json.dumps(settings))
        for lockpath in [store / 'package-lock.json', store / 'node_modules/.package-lock.json']:
            lock = json.loads(lockpath.read_text())
            if '' in lock['packages']: lock['packages']['']['dependencies']['pi-mcp-adapter'] = '^2.33.0'
            entry = lock['packages']['node_modules/pi-mcp-adapter']
            entry.update(version='2.33.0', dependencies=metadata['dependencies'],
                         resolved=metadata['dist']['tarball'], integrity=metadata['dist']['integrity'])
            lockpath.write_text(json.dumps(lock))
        installed = store / 'node_modules/pi-mcp-adapter/package.json'
        installed.write_text(json.dumps({'name': 'pi-mcp-adapter', 'version': '2.33.0', 'dependencies': metadata['dependencies']}))
        for _ in range(2): cli('bash', str(fixture))
        self.assertEqual(json.loads(installed.read_text())['version'], installed_version)
        self.assertEqual(json.loads((self.agent / 'settings.json').read_text())['packages'],
                         [{'source': ADAPTER, 'skills': []}, 'npm:is-number@7.0.0'])
        self.env['BAN_PI_MCP_ADAPTER'] = '1'
        cli('bash', str(fixture))
        cli('pi', 'install', 'npm:is-number@7.0.0')
        cli('bash', str(fixture))
        self.assertNotIn('pi-mcp-adapter', json.loads((store / 'package.json').read_text())['dependencies'])
        self.assertEqual(json.loads((store / 'node_modules/is-number/package.json').read_text())['version'], '7.0.0')
        self.assertEqual(userconfig.read_text(), '')
        self.assertEqual(globalconfig.read_text(), '')

    def test_adapter_follows_latest_across_major_releases(self):
        for version in (LATEST_VERSION, '6.0.0', '12.10.2'):
            self.state['latest_version'] = version
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, version=version):
                    self.seed_affected_store()
                    calls = self.statefile.with_suffix('.calls'); calls.unlink(missing_ok=True)
                    result = self.run_helper(script, 'adapter')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(ADAPTER, self.state['packages'])
                    self.assertEqual([json.loads(line) for line in calls.read_text().splitlines()],
                                     [['install', ADAPTER], ['list']])
                    manifest = json.loads((self.agent / 'npm/package.json').read_text())
                    self.assertEqual(manifest['dependencies']['pi-mcp-adapter'], '^' + version)
                    installed = self.agent / 'npm/node_modules/pi-mcp-adapter/package.json'
                    self.assertEqual(json.loads(installed.read_text())['version'], version)

    def test_latest_policy_failure_never_falls_back_or_weakens_npm_security(self):
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            with self.subTest(script=script):
                settings, _ = self.seed_affected_store()
                store = self.agent / 'npm'
                installed = store / 'node_modules/pi-mcp-adapter/package.json'
                installed.parent.mkdir(parents=True, exist_ok=True)
                installed.write_text('{"name":"pi-mcp-adapter","version":"2.32.1"}')
                before = installed.read_bytes()
                policy = (self.home / '.npmrc').read_bytes()
                lock = (store / 'package-lock.json').read_bytes()
                calls = self.statefile.with_suffix('.calls'); calls.unlink(missing_ok=True)
                self.state['restricted'] = True
                result = self.run_helper(script, 'adapter')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertNotIn('SUCCESS:', result.stdout)
                self.assertIn('EALLOWREMOTE', result.stdout)
                self.assertEqual([json.loads(line) for line in calls.read_text().splitlines()], [['install', ADAPTER]])
                self.assertEqual(installed.read_bytes(), before)
                self.assertEqual((self.home / '.npmrc').read_bytes(), policy)
                self.assertEqual((store / 'package-lock.json').read_bytes(), lock)
                settings['packages'][0]['source'] = ADAPTER
                self.assertEqual(json.loads((self.agent / 'settings.json').read_text()), settings)
                self.assertEqual(json.loads((store / 'package.json').read_text())['dependencies']['pi-mcp-adapter'], 'latest')

    def test_native_npm_save_policy_is_preserved(self):
        for setting in ('true', 'false'):
            self.env['npm_config_save_exact'] = setting
            for script in (*BASH, *(['win.ps1'] if PWSH else [])):
                with self.subTest(script=script, setting=setting):
                    result = self.run_helper(script, 'adapter')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    dependency = json.loads((self.agent / 'npm/package.json').read_text())['dependencies']['pi-mcp-adapter']
                    self.assertEqual(dependency, LATEST_VERSION if setting == 'true' else '^' + LATEST_VERSION)

    def test_other_managed_failures_are_not_hidden_by_stale_registrations(self):
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            for helper in ('bridge', 'companions', 'goal', 'subagents', 'rpiv'):
                with self.subTest(script=script, helper=helper):
                    self.state['fail'] = 'remove' if helper in ('subagents', 'rpiv') else 'install'
                    result = self.run_helper(script, helper)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertNotIn('extensions are active', result.stdout)

    def test_inconclusive_package_validation_is_failure(self):
        self.state['bad_list'] = True
        for script in (*BASH, *(['win.ps1'] if PWSH else [])):
            for helper in ('adapter', 'bridge', 'companions', 'goal'):
                with self.subTest(script=script, helper=helper):
                    result = self.run_helper(script, helper)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_failed_adapter_install_is_a_failure(self):
        for script in BASH:
            with self.subTest(script=script):
                self.state['fail'] = 'install'
                result = self.run_helper(script, 'adapter')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('EALLOWREMOTE', result.stdout)

    @unittest.skipUnless(PWSH, 'Set PWSH_BIN to run PowerShell wrappers')
    def test_windows_failed_adapter_install_returns_false(self):
        self.state['fail'] = 'install'
        result = self.run_helper('win.ps1', 'adapter')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('EALLOWREMOTE', result.stdout)


if __name__ == '__main__':
    unittest.main()
