# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
"""Cache identity accepts a signed InRelease-only archived mirror."""

import ast
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
import urllib.parse

SOURCE = Path(__file__).resolve().parents[3] / 'scale_build/bootstrap/hash.py'


class VendorMirrorHashTests(unittest.TestCase):
    def test_inrelease_only_mirror(self):
        source = ast.parse(SOURCE.read_text())
        node = next(item for item in source.body if isinstance(item, ast.FunctionDef)
                    and item.name == 'get_repo_hash')
        urls = []
        class Response:
            def __init__(self, status_code, content):
                self.status_code = status_code
                self.content = content
            def raise_for_status(self):
                if self.status_code >= 400:
                    raise RuntimeError(self.status_code)
        def get(url, timeout):
            urls.append(url)
            return Response(404 if url.endswith('/Release') else 200, b'signed mirror')
        namespace = dict(requests=SimpleNamespace(get=get), urllib=urllib, os=os, hashlib=hashlib)
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), namespace)
        base = 'https://mirror.example/netdata/'
        expected = hashlib.sha256(b'signed mirror' + base.encode()).hexdigest()
        self.assertEqual(namespace['get_repo_hash'](base, 'trixie'), expected)
        self.assertEqual(urls, [base + 'dists/trixie/Release', base + 'dists/trixie/InRelease'])


if __name__ == '__main__':
    unittest.main()
