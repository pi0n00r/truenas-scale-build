# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
"""Verify that an upgrade cannot strand a VM on removed 2 MB firmware."""

import ast
import os
from pathlib import Path
import sqlite3


def legacy_vm_reader():
    source = (Path(__file__).resolve().parents[1] / 'truenas_install/__main__.py').read_text()
    functions = [
        node for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name in {'database_path', 'legacy_ovmf_vms'}
    ]
    namespace = {'os': os, 'Path': Path, 'sqlite3': sqlite3}
    exec(compile(ast.Module(body=functions, type_ignores=[]), '<installer>', 'exec'), namespace)
    return namespace['legacy_ovmf_vms']


def test_legacy_ovmf_upgrade_check(tmp_path):
    reader = legacy_vm_reader()
    assert reader(tmp_path) == []
    data = tmp_path / 'data'
    data.mkdir()
    db = data / 'freenas-v1.db'
    with sqlite3.connect(db) as conn:
        conn.execute('CREATE TABLE vm_vm (name TEXT, bootloader TEXT, bootloader_ovmf TEXT)')
        conn.executemany('INSERT INTO vm_vm VALUES (?, ?, ?)', [
            ('LegacyVM', 'UEFI', 'OVMF_CODE.fd'),
            ('Current', 'UEFI', 'OVMF_CODE_4M.fd'),
            ('Unset', 'UEFI', None),
            ('Unknown', 'UEFI', 'OVMF_CODE_custom.fd'),
            ('Secure', 'UEFI', 'OVMF_CODE_4M.secboot.strictnx.fd'),
            ('BIOS', 'UEFI_CSM', 'OVMF_CODE.fd'),
        ])
    assert reader(tmp_path) == ['LegacyVM', 'Unknown', 'Unset']
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE vm_vm SET bootloader_ovmf = 'OVMF_CODE_4M.fd' WHERE name = 'LegacyVM'")
    assert reader(tmp_path) == ['Unknown', 'Unset']


def test_older_vm_schema_uses_legacy_firmware(tmp_path):
    reader = legacy_vm_reader()
    data = tmp_path / 'data'
    data.mkdir()
    with sqlite3.connect(data / 'freenas-v1.db') as conn:
        conn.execute('CREATE TABLE vm_vm (name TEXT, bootloader TEXT)')
        conn.execute("INSERT INTO vm_vm VALUES ('Old', 'UEFI')")
    assert reader(tmp_path) == ['Old']
