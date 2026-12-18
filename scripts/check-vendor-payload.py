# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
"""Reject vendor payloads that lack redistribution clearance in the selected sources."""

import argparse
import hashlib
from pathlib import Path

FIRMWARE_SHA256 = {
    't5fw-1.14.4.0.bin': '9c1765249d8624e4c2d037240f79bd75fb8f7865fe06f5f4eec499e3c6f1b7ef',
    't5fw-1.15.37.0.bin': '39aa4766219e4d1920e71d98647458034998b412ee1730f0340d4f88e207d5a7',
}


def main():
    parser = argparse.ArgumentParser()
    root = Path(__file__).resolve().parents[1] / 'sources'
    parser.add_argument('--middleware-source', type=Path, default=root / 'truenas')
    parser.add_argument('--binaries-source', type=Path, default=root / 'truenas_binaries')
    args = parser.parse_args()
    middleware = args.middleware_source
    binaries = args.binaries_source
    if not (middleware / 'debian/debian/copyright').is_file() or not (binaries / 'debian/control').is_file():
        parser.error('selected source checkouts are missing')

    payload = binaries / 'files'
    forbidden_names = {'storcli', 'storcli2', 'sas2flash', 'sas3flash', 'sas2ircu', 'sas3ircu', 'chelsio_adapter_config', 'wsocat'}
    forbidden = [p for p in payload.rglob('*') if p.is_file() and (p.suffix == '.bin' or p.name in forbidden_names)]
    vpds = middleware / 'src/freenas/usr/local/share/vpds'
    forbidden.extend(p for p in vpds.rglob('*') if p.is_file())
    if forbidden:
        raise SystemExit('Uncleared vendor payload remains: ' + ', '.join(str(p) for p in forbidden))

    firmware = middleware / 'src/freenas/usr/local/share/firmware'
    for name, expected in FIRMWARE_SHA256.items():
        path = firmware / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise SystemExit(f'Chelsio firmware differs from licensed linux-firmware bytes: {name}')
    notice = (middleware / 'debian/debian/copyright').read_text()
    if 'Copyright (c) 2011 Chelsio Communications' not in notice or 'Redistribution and use in binary form' not in notice:
        raise SystemExit('Chelsio redistribution notice is missing')
    print('Selected vendor payload boundary and Chelsio notice verified')


if __name__ == '__main__':
    main()
