# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
import copy
import functools
import jsonschema
import re
import tomllib
import yaml

from pathlib import Path
from urllib.parse import urlparse

from scale_build.config import (
    APT_BASE_CUSTOM, APT_INTERNAL_BUILD, GENASIS_VENDOR_APT_BASE, SKIP_SOURCE_REPO_VALIDATION, TRAIN,
)
from scale_build.exceptions import CallError, MissingManifest
from scale_build.utils.paths import MANIFEST


BRANCH_REGEX = re.compile(r'(branch\s*:\s*)\b[\w/\.-]+\b')
SSH_SOURCE_REGEX = re.compile(r'^[\w]+@(\w.+):(\w.+)')

INDIVIDUAL_REPO_SCHEMA = {
    'type': 'object',
    'properties': {
        'name': {'type': 'string'},
        'identity_file_path': {'type': 'string'},
        'batch_priority': {'type': 'integer'},
        'predepscmd': {
            'type': 'array',
            'items': {'type': 'string'},
        },
        'build_constraints': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'name': {'type': 'string'},
                    'value': {
                        'anyOf': [
                            {'type': 'string'},
                            {'type': 'integer'},
                            {'type': 'boolean'},
                        ],
                    },
                    'type': {
                        'type': 'string',
                        'enum': ['boolean', 'string', 'integer'],
                    },
                },
                'required': ['name', 'value', 'type'],
            },
        },
        'buildcmd': {
            'type': 'array',
            'items': {'type': 'string'},
        },
        'prebuildcmd': {
            'type': 'array',
            'items': {'type': 'string'},
        },
        'depscmd': {
            'type': 'array',
            'items': {'type': 'string'},
        },
        'deps_path': {'type': 'string'},
        'supports_ccache': {'type': 'boolean'},
        'generate_version': {'type': 'boolean'},
        'debian_version': {'type': 'string', 'minLength': 1},
        'explicit_deps': {
            'type': 'array',
            'items': {'type': 'string'},
        },
        'subdir': {'type': 'string'},
        'deoptions': {'type': 'string'},
        'jobs': {'type': 'integer'},
        'debian_fork': {'type': 'boolean'},
        'env': {'type': 'object', 'patternProperties': {'^.+$': {'type': 'string'}}},
    },
    'additionalProperties': False,
}
MANIFEST_SCHEMA = {
    'type': 'object',
    'properties': {
        'code_name': {'type': 'string'},
        'debian_release': {'type': 'string'},
        'identity_file_path_default': {'type': 'string'},
        'apt-repos': {
            'type': 'object',
            'properties': {
                'base-url': {'type': 'string', 'pattern': '.*/$'},
                'base-url-internal': {'type': 'string', 'pattern': '.*/$'},
                'url': {'type': 'string'},
                'key': {'type': 'string'},
                'distribution': {'type': 'string'},
                'components': {'type': 'string'},
                'additional': {
                    'type': 'array',
                    'items': {
                        'type': 'object',
                        'properties': {
                            'url': {'type': 'string'},
                            'distribution': {'type': 'string'},
                            'component': {'type': 'string'},
                            'key': {'type': 'string'},
                        },
                        'required': ['url', 'distribution', 'component',],
                    }
                }
            },
            'required': ['url', 'key', 'distribution', 'components', 'additional'],
        },
        'base-packages': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'install_recommends': {'type': 'boolean'},
                    'name': {'type': 'string'},
                },
                'required': ['install_recommends', 'name'],
                'additionalProperties': False,
            },
        },
        'base-prune': {
            'type': 'array',
            'items': {'type': 'string'},
        },
        'build-epoch': {'type': 'integer'},
        'apt_preferences': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'Package': {'type': 'string'},
                    'Pin': {'type': 'string'},
                    'Pin-Priority': {'type': 'integer'},
                },
                'required': ['Package', 'Pin', 'Pin-Priority'],
            }
        },
        'additional-packages': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'name': {'type': 'string'},
                    'comment': {'type': 'string'},
                    'install_recommends': {'type': 'boolean'},
                },
                'required': ['name', 'comment', 'install_recommends'],
                'additionalProperties': False,
            }
        },
        'iso-packages': {
            'type': 'array',
            'items': {'type': 'string'},
        },
        'sources': {
            'type': 'array',
            'items': {
                **{k: v for k, v in INDIVIDUAL_REPO_SCHEMA.items() if k != 'properties'},
                'properties': {
                    **INDIVIDUAL_REPO_SCHEMA['properties'],
                    'branch': {'type': 'string'},
                    'repo': {'type': 'string'},
                    'subpackages': {
                        'type': 'array',
                        'items': {
                            **INDIVIDUAL_REPO_SCHEMA,
                            'required': ['name'],
                        },
                    },
                },
                'required': ['name', 'branch', 'repo'],
            }
        },
        'extensions': {
            'type': 'object',
            'properties': {
                'nvidia': {
                    'type': 'object',
                    'properties': {
                        'current': {'type': 'string'},
                    },
                    'required': ['current'],
                    'additionalProperties': False,
                },
            },
            'additionalProperties': False,
        },
    },
    'required': [
        'code_name',
        'debian_release',
        'apt-repos',
        'base-packages',
        'base-prune',
        'build-epoch',
        'apt_preferences',
        'additional-packages',
        'iso-packages',
        'sources'
    ],
}


def get_manifest_str():
    try:
        with open(MANIFEST, 'r') as f:
            return f.read()
    except FileNotFoundError:
        raise MissingManifest()


def validate_apt_preferences_order(manifest):
    packages = [p['Package'] for p in manifest['apt_preferences']]
    if sorted(packages, key=lambda k: k.strip('*')) != packages:
        raise CallError('Please list down apt preferences in alphabetical order')


@functools.cache
def get_manifest():
    try:
        manifest = yaml.safe_load(get_manifest_str())
        jsonschema.validate(manifest, MANIFEST_SCHEMA)
        validate_apt_preferences_order(manifest)
        return manifest
    except yaml.YAMLError:
        raise CallError('Provided manifest has invalid format')
    except jsonschema.ValidationError as e:
        raise CallError(f'Provided manifest is invalid: {e}')


def get_release_code_name():
    return get_manifest()['code_name']


def get_truenas_train():
    return TRAIN or f'geNASis-{get_release_code_name()}-release'


def update_packages_branch(branch_name):
    # We would like to update branches but if we use python module, we would lose the comments which is not desired
    # Let's please use regex and find a better way to do this in the future
    manifest_str = get_manifest_str()
    updated_str = BRANCH_REGEX.sub(fr'\1{branch_name}', manifest_str)

    with open(MANIFEST, 'w') as f:
        f.write(updated_str)


def validate_manifest():
    manifest = get_manifest()
    if SKIP_SOURCE_REPO_VALIDATION:
        return

    fork_lock_path = Path(MANIFEST).with_name('fork-source-lock.toml')
    fork_sources = tomllib.loads(fork_lock_path.read_text()) if fork_lock_path.exists() else {}

    # A fork must match the exact repository recorded in the source lock.
    invalid_packages = []
    for package in manifest['sources']:
        repo_source = package['repo']
        if fork_sources.get(package['name'], {}).get('repo') == repo_source:
            continue
        if url := SSH_SOURCE_REGEX.findall(repo_source):
            hostname, repo_path = url[0]
        else:
            url = urlparse(repo_source)
            hostname = url.hostname
            repo_path = url.path

        if hostname not in ['github.com', 'www.github.com'] or not repo_path.lower().strip('/').startswith((
            'truenas/', 'ixsystems/'
        )):
            invalid_packages.append(package['name'])

    if invalid_packages:
        raise CallError(
            f'{",".join(invalid_packages)!r} are using repos from unsupported git upstream. Scale-build only '
            'accepts packages from github.com/truenas, github.com/ixsystems, or exact URLs in '
            'conf/fork-source-lock.toml (To skip this for dev '
            'purposes, please set "SKIP_SOURCE_REPO_VALIDATION" in your environment).'
        )


@functools.cache
def get_apt_base_url(check_custom: bool) -> str:
    apt_repos = get_manifest()['apt-repos']
    if not check_custom:
        return apt_repos['base-url']

    if APT_BASE_CUSTOM:
        if APT_BASE_CUSTOM.endswith('/') is False:
            raise CallError('APT_BASE_CUSTOM must end with a trailing slash')

        return APT_BASE_CUSTOM

    return apt_repos['base-url-internal'] if APT_INTERNAL_BUILD else apt_repos['base-url']


@functools.cache
def get_apt_repos(check_custom: bool) -> dict:
    apt_repos = copy.deepcopy(get_manifest()['apt-repos'])
    base_url = get_apt_base_url(check_custom)

    def resolve_url(value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme in ('http', 'https') and parsed.netloc:
            return value if value.endswith('/') else value + '/'
        if parsed.scheme or value.startswith('/'):
            raise CallError(f'Invalid APT repository URL: {value!r}')
        return f'{base_url}{value}'

    apt_repos['url'] = resolve_url(apt_repos['url'])
    for repo in apt_repos['additional']:
        repo['url'] = resolve_url(repo['url'])

    # A disposable build can use an archived, signed mirror of the vendor inputs.
    # Do not embed that temporary address in the installed system's APT sources.
    if check_custom and GENASIS_VENDOR_APT_BASE:
        base = GENASIS_VENDOR_APT_BASE
        parsed = urlparse(base)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or not base.endswith('/'):
            raise CallError('GENASIS_VENDOR_APT_BASE must be an HTTP(S) URL ending with /')
        vendor_prefix = 'https://apt.sys.truenas.net/halfmoon/nightlies/'
        for repo in apt_repos['additional']:
            if repo['url'].startswith(vendor_prefix):
                repo['url'] = base + repo['url'][len(vendor_prefix):]

    return apt_repos
