# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
"""Interrupted build cleanup must touch only the builder's mounts."""

import ast
import json
import tempfile
import os
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[3] / 'scale_build/clean.py'


class CleanupMountTests(unittest.TestCase):
    def test_unmounts_nested_builder_mounts_only(self):
        node = next(item for item in ast.parse(SOURCE.read_text()).body
                    if isinstance(item, ast.FunctionDef) and item.name == 'unmount_build_mounts')
        calls = []
        def run(command, log):
            calls.append(command)
            if command[0] == 'findmnt':
                return SimpleNamespace(stdout=json.dumps({'filesystems': [
                    {'target': '/builder/tmp/dpkg-overlay/proc'},
                    {'target': '/builder/tmp/dpkg-overlay'},
                    {'target': '/builder/tmp-other'},
                    {'target': '/other/tmp'}]}))
            return SimpleNamespace(stdout='')
        namespace = dict(os=os, json=json, TMP_DIR='/builder/tmp', run=run)
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), namespace)
        namespace['unmount_build_mounts']()
        self.assertEqual(calls[1:], [['umount', '-f', '/builder/tmp/dpkg-overlay/proc'],
                                     ['umount', '-f', '/builder/tmp/dpkg-overlay']])

    def test_refuses_symlinked_cleanup_root(self):
        node = next(item for item in ast.parse(SOURCE.read_text()).body
                    if isinstance(item, ast.FunctionDef) and item.name == 'unmount_build_mounts')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'actual').mkdir()
            (root / 'linked').symlink_to(root / 'actual')
            namespace = dict(os=os, json=json, TMP_DIR=str(root / 'linked'),
                             run=lambda *args, **kwargs: self.fail('findmnt must not run'))
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), namespace)
            with self.assertRaisesRegex(ValueError, 'symlinked'):
                namespace['unmount_build_mounts']()


if __name__ == '__main__':
    unittest.main()
