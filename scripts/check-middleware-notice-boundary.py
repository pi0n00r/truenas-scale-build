# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
"""Reject a public image while installed middleware files carry Enterprise notices."""

import argparse
from itertools import chain
from pathlib import Path


MARKERS = ('LICENSE.IX', 'Enterprise License Agreement')


def packaged_python(root):
    for path in root.rglob('*.py'):
        parent = path.parent
        while parent != root:
            if not (parent / '__init__.py').is_file():
                break
            parent = parent.parent
        else:
            yield path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--source', type=Path,
        default=Path(__file__).resolve().parents[1] / 'sources' / 'truenas',
        help='checked-out middleware repository',
    )
    args = parser.parse_args()
    middleware_root = args.source / 'src' / 'middlewared' / 'middlewared'
    files_root = args.source / 'src' / 'freenas'
    package_root = args.source / 'src' / 'middlewared'
    if not (middleware_root / '__init__.py').is_file() or not files_root.is_dir():
        parser.error(f'middleware package or installed files are missing: {args.source}')

    marked = sorted({
        path.relative_to(args.source).as_posix()
        for path in chain(
            packaged_python(middleware_root),
            (entry for entry in (middleware_root / 'etc_files').rglob('*') if entry.is_file()),
            (entry for entry in files_root.rglob('*') if entry.is_file()),
            (entry for name in ('alembic', 'assets', 'migration')
             for entry in (middleware_root / name).rglob('*') if entry.is_file()),
            (package_root / 'setup.py', middleware_root / 'alembic.ini'),
        )
        if path.is_file() and any(marker in path.read_text(errors='replace') for marker in MARKERS)
    })
    if marked:
        print(f'{len(marked)} installed source files retain separate Enterprise notices:')
        for path in marked:
            print(f'  {path}')
        raise SystemExit('Public image requires a reviewed replacement or exclusion of these files.')
    print('No installed middleware file carries a separate Enterprise notice.')


if __name__ == '__main__':
    main()
