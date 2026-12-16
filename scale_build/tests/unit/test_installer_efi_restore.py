# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
"""A failed second boot-disk install must restore both loaders and modules."""

import ast
import contextlib
import os
import re
from types import SimpleNamespace
from pathlib import Path
import shutil
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[3] / 'truenas_install' / '__main__.py'
NODE = next(node for node in ast.parse(SOURCE.read_text()).body
            if isinstance(node, ast.FunctionDef) and node.name == 'preserve_efi_upgrade')


class EfiRestoreTests(unittest.TestCase):
    def test_optional_partition_lookup_skips_only_absent_partition(self):
        source = ast.parse(SOURCE.read_text())
        node = next(item for item in source.body if isinstance(item, ast.FunctionDef)
                    and item.name == 'get_optional_partition_guid')
        table = 'Number  Start (sector)    End (sector)  Size       Code  Name\n'
        calls = []
        def run_command(command):
            calls.append(command)
            if command[1] == '-p':
                return SimpleNamespace(stdout=table)
            raise AssertionError('missing partition must not be queried')
        namespace = dict(re=re, run_command=run_command, get_partition_guid=lambda *_: 'ESP')
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), namespace)
        self.assertIsNone(namespace['get_optional_partition_guid']('sda', 2))
        self.assertEqual(calls, [['sgdisk', '-p', '/dev/sda']])

        def broken_command(_command):
            raise RuntimeError('GPT read failed')
        namespace['run_command'] = broken_command
        with self.assertRaisesRegex(RuntimeError, 'GPT read failed'):
            namespace['get_optional_partition_guid']('sda', 2)

    def test_second_disk_failure_restores_both_disks_and_shared_modules(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'root'
            esp = root / 'boot/efi/EFI'
            modules = root / 'boot/grub/x86_64-efi'
            modules.mkdir(parents=True)
            (modules / 'normal.mod').write_text('old')
            partitions = {'/dev/a': {'debian': 'old-a', 'boot': 'old-a-boot'},
                          '/dev/b': {'debian': 'old-b', 'boot': 'old-b-boot'}}
            mounted = None

            def run_command(command):
                nonlocal mounted
                if command[2] == 'mount':
                    mounted = command[-2]
                    shutil.rmtree(esp, ignore_errors=True)
                    for name, value in partitions[mounted].items():
                        path = esp / name
                        path.mkdir(parents=True)
                        (path / 'grubx64.efi').write_text(value)
                elif command[2] == 'umount':
                    partitions[mounted] = {
                        name: (esp / name / 'grubx64.efi').read_text()
                        for name in ('debian', 'boot') if (esp / name).exists()
                    }
                    mounted = None
                else:
                    raise AssertionError(command)

            namespace = dict(contextlib=contextlib, tempfile=tempfile, os=os,
                             shutil=shutil, run_command=run_command)
            exec(compile(ast.Module(body=[NODE], type_ignores=[]), str(SOURCE), 'exec'), namespace)
            preserve = namespace['preserve_efi_upgrade']
            with self.assertRaisesRegex(RuntimeError, 'second disk failed'):
                with preserve(str(root), True) as capture:
                    for partition in partitions:
                        run_command(['chroot', str(root), 'mount', '-t', 'vfat', partition, '/boot/efi'])
                        capture(partition)
                        for name in ('debian', 'boot'):
                            (esp / name / 'grubx64.efi').write_text('new')
                        (modules / 'normal.mod').write_text('new')
                        run_command(['chroot', str(root), 'umount', '/boot/efi'])
                    raise RuntimeError('second disk failed')
            self.assertEqual(partitions, {'/dev/a': {'debian': 'old-a', 'boot': 'old-a-boot'},
                                          '/dev/b': {'debian': 'old-b', 'boot': 'old-b-boot'}})
            self.assertEqual((modules / 'normal.mod').read_text(), 'old')


if __name__ == '__main__':
    unittest.main()
