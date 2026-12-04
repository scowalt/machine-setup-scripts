from pathlib import Path
import subprocess
import tempfile
import unittest

from extract_setup_fixture import definitions

ROOT = Path(__file__).resolve().parents[1]
COREPACK = '#!/bin/bash\nprintf "%s\\n" "$*" >> "${PNPM_TEST_ROOT}/corepack-calls"\n' \
           'printf "#!/bin/sh\\nexit 0\\n" > "$(dirname "$0")/pnpm"; chmod 700 "$(dirname "$0")/pnpm"\n'


class CorepackPnpm(unittest.TestCase):
    def enable(self, corepack, pnpm, pnpm_exit=0):
        with tempfile.TemporaryDirectory(prefix='corepack-pnpm-') as tmp:
            root = Path(tmp)
            commands = root / 'commands'
            commands.mkdir()
            if corepack:
                (commands / 'corepack').write_text(COREPACK)
                (commands / 'corepack').chmod(0o700)
            if pnpm:
                (commands / 'pnpm').write_text(f'#!/bin/sh\nexit {pnpm_exit}\n')
                (commands / 'pnpm').chmod(0o700)
            program = definitions((ROOT / 'ubuntu.sh').read_text()) + '\nenable_corepack_pnpm\nprintf "status=%s\\n" "$?"\ncommand -v pnpm\n'
            result = subprocess.run(['/bin/bash', '--noprofile', '--norc'], input=program, text=True, capture_output=True,
                                    env={'HOME': str(root), 'PNPM_TEST_ROOT': str(root), 'PATH': f'{commands}:/usr/bin:/bin'})
            calls = (root / 'corepack-calls').read_text().splitlines() if (root / 'corepack-calls').exists() else []
            return result, calls, str(commands / 'pnpm')

    def test_missing_pnpm_is_enabled_through_corepack(self):
        result, calls, pnpm = self.enable(corepack=True, pnpm=False)
        self.assertIn('pnpm is on PATH through corepack.', result.stdout)
        self.assertIn('status=0', result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1], pnpm)
        self.assertEqual(calls, ['enable pnpm'])

    def test_existing_pnpm_is_left_alone(self):
        result, calls, _ = self.enable(corepack=True, pnpm=True)
        self.assertIn('pnpm is already on PATH.', result.stdout)
        self.assertIn('status=0', result.stdout)
        self.assertEqual(calls, [])

    def test_broken_pnpm_shim_is_replaced_through_corepack(self):
        result, calls, pnpm = self.enable(corepack=True, pnpm=True, pnpm_exit=127)
        self.assertIn('pnpm is on PATH through corepack.', result.stdout)
        self.assertIn('status=0', result.stdout)
        self.assertEqual(calls, ['enable pnpm'])

    def test_missing_corepack_reports_failure(self):
        result, calls, _ = self.enable(corepack=False, pnpm=False)
        self.assertIn('corepack not found', result.stdout)
        self.assertIn('status=1', result.stdout)
        self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
