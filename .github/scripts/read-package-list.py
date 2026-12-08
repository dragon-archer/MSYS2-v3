import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

import yaml

GROUPS = {
    'msys2': ('msys2/MSYS2-packages', 'MSYS'),
    'mingw': ('msys2/MINGW-packages', 'UCRT64'),
}
REPO_INDEX = Path('repo-index')


def published_versions(database):
    if not database.exists():
        return {}
    versions = {}
    with tarfile.open(database) as archive:
        for entry in archive:
            if entry.isfile() and entry.name.endswith('/desc'):
                record = archive.extractfile(entry).read().decode()
                fields = dict(field.split('\n', 1) for field in record.strip().split('\n\n'))
                versions[fields['%NAME%']] = fields['%VERSION%']
    return versions


def recipe_versions(srcinfo):
    fields = {}
    names = []
    for line in srcinfo.splitlines():
        key, _, value = line.strip().partition(' = ')
        if key == 'pkgname':
            names.append(value)
        elif key in ('epoch', 'pkgver', 'pkgrel'):
            fields[key] = value
    epoch = int(fields.get('epoch', 0))
    version = f"{fields['pkgver']}-{fields['pkgrel']}"
    if epoch:
        version = f'{epoch}~{version}'
    if not names:
        raise ValueError('SRCINFO contains no package names')
    return dict.fromkeys(names, version)


def package_list():
    with open('packages.yml', encoding='utf-8') as stream:
        config = yaml.safe_load(stream)

    for group, recipes in config.items():
        upstream, msystem = GROUPS[group]
        for pkgbase, options in recipes.items():
            options = {} if options is None else options
            vendored = options.get('vendored', False)
            pkgrel = options.get('pkgrel')
            if not re.fullmatch(r'[a-zA-Z0-9_+@][a-zA-Z0-9_+.@-]*', pkgbase) or type(vendored) is not bool:
                raise ValueError(f'Invalid package entry: {group}/{pkgbase}')
            if 'pkgrel' in options and (type(pkgrel) is not int or pkgrel < 1):
                raise ValueError(f'pkgrel must be a positive integer: {group}/{pkgbase}')
            yield {
                'group': group,
                'pkgbase': pkgbase,
                'vendored': vendored,
                'upstream': upstream,
                'msystem': msystem,
                'pkgrel': '' if pkgrel is None else str(pkgrel),
            }


def checkout_paths(packages):
    for group in GROUPS:
        recipes = [package for package in packages if package['group'] == group]
        if not recipes:
            continue
        paths = '\n'.join(['.ci', *(package['pkgbase'] for package in recipes if not package['vendored'])])
        print(f'{group}_paths<<END:PATHS\n{paths}\nEND:PATHS')


def build_matrix(packages):
    published = published_versions(REPO_INDEX / f"{os.environ['PACMAN_REPO']}.db")
    for package in packages:
        group = package['group']
        pkgbase = package['pkgbase']
        revision = package['pkgrel']
        suffix = f'.v3.{revision}' if revision else '.v3'
        cache = REPO_INDEX / f'{pkgbase}.SRCINFO'
        if not cache.is_file():
            print(f'Build {group}/{pkgbase}: missing SRCINFO', file=sys.stderr)
        else:
            expected = recipe_versions(cache.read_text(encoding='utf-8'))
            if not next(iter(expected.values())).endswith(suffix):
                print(f'Build {group}/{pkgbase}: expected pkgrel suffix {suffix}', file=sys.stderr)
            else:
                changes = {name: version for name, version in expected.items() if published.get(name) != version}
                if not changes:
                    print(f'Skip {group}/{pkgbase}: already published', file=sys.stderr)
                    continue
                for name, version in changes.items():
                    print(f'Build {name}: {published.get(name, "missing")} -> {version}', file=sys.stderr)
        yield {
            **package,
            'upstream_sha': os.environ[f'{group.upper()}_SHA'],
        }


def lint_matrix(matrix):
    for package in matrix:
        group = package['group']
        pkgbase = package['pkgbase']
        env = dict(os.environ, MSYSTEM=package['msystem'], V3_PKGREL=package['pkgrel'],
                   UPSTREAM_DIR=f'.upstream/{group}')
        if package['msystem'] == 'UCRT64':
            env.update(MINGW_PREFIX='/ucrt64', MINGW_PACKAGE_PREFIX='mingw-w64-ucrt-x86_64',
                       MINGW_CHOST='x86_64-w64-mingw32')
        print(f'Lint {group}/{pkgbase}', flush=True)
        subprocess.run(
            ['bash', '.github/scripts/build-package.sh', pkgbase, str(package['vendored']).lower(), 'lint'],
            env=env, check=True,
        )


if __name__ == '__main__':
    if sys.argv[1:] == ['--lint']:
        lint_matrix(json.loads(os.environ['BUILD_MATRIX']))
    elif sys.argv[1:] == ['--checkout-paths']:
        checkout_paths(list(package_list()))
    else:
        print('matrix=' + json.dumps(list(build_matrix(package_list())), separators=(',', ':')))
