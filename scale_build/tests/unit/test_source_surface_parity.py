# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
"""Protect the rights-scoped 25.04 source-surface check."""

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[3] / 'scripts/check-25-04-surface-parity.py'
spec = importlib.util.spec_from_file_location('surface_parity', SCRIPT)
surface = importlib.util.module_from_spec(spec)
spec.loader.exec_module(surface)


class SurfaceParityRightsTest(unittest.TestCase):
    def test_separately_licensed_baseline_is_excluded_but_open_module_is_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            api = repo / 'src/middlewared/middlewared/api/v25_04_2'
            api.mkdir(parents=True)
            (api / 'failover_reboot.py').write_text('# LICENSE.IX\nclass RebootArgs: pass\n')
            (api / 'pool.py').write_text('class PoolArgs: pass\n')
            subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
            subprocess.run(
                ['git', '-C', str(repo), '-c', 'user.name=Test',
                 '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'baseline'],
                check=True,
            )
            baseline = surface.git(repo, 'rev-parse', 'HEAD').strip()
            excluded = surface.enterprise_marked_paths(repo, baseline)
            self.assertEqual(
                excluded,
                {'src/middlewared/middlewared/api/v25_04_2/failover_reboot.py'},
            )
            allowed = surface.allowed_baseline_modules(
                {'failover_reboot', 'pool'}, 'v25_04_2', excluded,
            )
            self.assertEqual(allowed, {'pool'})
            self.assertIn(('pool.py', 'PoolArgs'), surface.api_symbols(repo, baseline, 'v25_04_2', excluded))
            self.assertNotIn(
                ('failover_reboot.py', 'RebootArgs'),
                surface.api_symbols(repo, baseline, 'v25_04_2', excluded),
            )


if __name__ == '__main__':
    unittest.main()
