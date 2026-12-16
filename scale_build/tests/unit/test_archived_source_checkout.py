# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
"""An exact local source archive must work with the network unavailable."""

import ast
import logging
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / 'packages/git.py'


class ArchivedSourceCheckoutTests(unittest.TestCase):
    def test_fresh_checkout_uses_local_mirror(self):
        def git(*args):
            return subprocess.check_output(['git', *map(str, args)], text=True).strip()

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            origin = root / 'upstream'
            git('init', '-q', origin)
            git('-C', origin, 'config', 'user.name', 'Test')
            git('-C', origin, 'config', 'user.email', 'test@example.invalid')
            (origin / 'file').write_text('source')
            git('-C', origin, 'add', 'file')
            git('-C', origin, 'commit', '-qm', 'source')
            revision = git('-C', origin, 'rev-parse', 'HEAD')
            archive = root / 'archive/repos'
            archive.mkdir(parents=True)
            git('clone', '-q', '--bare', origin, archive / 'middleware.git')
            (root / 'conf').mkdir()
            invalid_origin = 'https://offline.invalid/middleware'
            (root / 'conf/fork-source-lock.toml').write_text(
                f'[truenas]\nrepo = "{invalid_origin}"\ncommit = "{revision}"\n')
            checkout = root / 'sources/truenas'
            checkout.parent.mkdir()
            node = next(node for node in ast.parse(SOURCE.read_text()).body
                        if isinstance(node, ast.ClassDef) and node.name == 'GitPackageMixin')
            method = next(node for node in node.body
                          if isinstance(node, ast.FunctionDef) and node.name == 'checkout_archived_candidate')
            def run(command, **kwargs):
                result = subprocess.run(command, text=True, capture_output=True)
                if result.returncode:
                    raise AssertionError(f'{command}: {result.stderr}')
                return result
            namespace = dict(os=os, Path=Path, tomllib=tomllib, run=run,
                             logger=logging.getLogger(__name__))
            exec(compile(ast.Module(body=[method], type_ignores=[]), str(SOURCE), 'exec'), namespace)
            package = SimpleNamespace(name='truenas', source_path=str(checkout),
                                      origin=invalid_origin, exists=False,
                                      update_git_manifest=lambda: None)
            with patch.dict(os.environ, {'GENASIS_PRIVATE_SOURCE_ARCHIVE': str(root / 'archive')}):
                self.assertTrue(namespace['checkout_archived_candidate'](package, revision))
            self.assertEqual(git('-C', checkout, 'rev-parse', 'HEAD'), revision)
            self.assertEqual(git('-C', checkout, 'remote', 'get-url', 'origin'), invalid_origin)
