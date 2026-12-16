# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
"""An upgrade must stop before losing a key stored only in external KMIP."""

import ast
import contextlib
from pathlib import Path
import sqlite3
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[3] / 'truenas_install' / '__main__.py'
NODE = next(node for node in ast.parse(SOURCE.read_text()).body
            if isinstance(node, ast.FunctionDef) and node.name == 'external_kmip_keys')


class ExternalKmipTests(unittest.TestCase):
    def test_external_only_keys_block_but_local_keys_do_not(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / 'data'
            data.mkdir()
            db = data / 'freenas-v1.db'
            with contextlib.closing(sqlite3.connect(db)) as conn:
                conn.execute('CREATE TABLE storage_encrypteddataset (kmip_uid TEXT, encryption_key TEXT)')
                conn.execute('CREATE TABLE storage_disk (disk_kmip_uid TEXT, disk_passwd TEXT)')
                conn.execute('CREATE TABLE system_advanced (adv_kmip_uid TEXT, adv_sed_passwd TEXT)')
                conn.execute('INSERT INTO storage_encrypteddataset VALUES (?, ?)', ('external-dataset', None))
                conn.execute('INSERT INTO storage_disk VALUES (?, ?)', ('external-disk', 'local-key'))
                conn.execute('INSERT INTO system_advanced VALUES (?, ?)', ('external-sed', ''))
                conn.commit()
            namespace = {'Path': Path, 'sqlite3': sqlite3, 'contextlib': contextlib,
                         'database_path': lambda root: str(Path(root) / 'data/freenas-v1.db')}
            exec(compile(ast.Module(body=[NODE], type_ignores=[]), str(SOURCE), 'exec'), namespace)
            check = namespace['external_kmip_keys']
            self.assertEqual(check(root), ['encrypted datasets', 'global SED password'])
            with contextlib.closing(sqlite3.connect(db)) as conn:
                conn.execute('UPDATE storage_encrypteddataset SET encryption_key = ?', ('local-key',))
                conn.execute('UPDATE system_advanced SET adv_sed_passwd = ?', ('local-key',))
                conn.commit()
            self.assertEqual(check(root), [])


if __name__ == '__main__':
    unittest.main()
