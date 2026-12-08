import json
import os
import re
import subprocess
import sys
import tarfile
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import yaml

GROUPS = {
    'msys2': 'MSYS',
    'mingw': 'UCRT64',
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


def recipe_dependencies(srcinfo):
    requires = set()
    provides = set()
    for line in srcinfo.splitlines():
        key, _, value = line.strip().partition(' = ')
        key = key.removesuffix('_x86_64')
        name = re.split(r'[<>=]', value, maxsplit=1)[0]
        if key in ('depends', 'makedepends'):
            requires.add(name)
        elif key == 'provides':
            provides.add(name)
    return requires, provides


def build_queues(matrix, metadata):
    packages = {entry['pkgbase']: entry for entry in matrix}
    if len(packages) != len(matrix):
        raise ValueError('Duplicate pkgbase in build plan')
    names = {}
    aliases = {}
    requirements = {}
    for pkgbase, srcinfo in metadata.items():
        requirements[pkgbase], provides = recipe_dependencies(srcinfo)
        for name in recipe_versions(srcinfo):
            names.setdefault(name, set()).add(pkgbase)
        for name in provides:
            aliases.setdefault(name, set()).add(pkgbase)

    graph = {pkgbase: set() for pkgbase in packages}
    for pkgbase, requires in requirements.items():
        for name in requires:
            providers = names.get(name) or aliases.get(name, set())
            if pkgbase not in providers:
                graph[pkgbase].update(providers - set(packages[pkgbase].get('optional_deps', ())))

    try:
        order = list(TopologicalSorter({name: sorted(deps) for name, deps in graph.items()}).static_order())
    except CycleError as error:
        raise SystemExit('Build dependency cycle: ' + ' -> '.join(error.args[1]) +
                         '. Use optional_deps only for dependencies available from existing repositories.') from error
    neighbours = {name: deps.copy() for name, deps in graph.items()}
    for name, deps in graph.items():
        for dep in deps:
            neighbours[dep].add(name)

    components = {}
    for name in order:
        if name in components:
            continue
        pending = [name]
        while pending:
            neighbour = pending.pop()
            if neighbour not in components:
                components[neighbour] = name
                pending.extend(neighbours[neighbour])

    queues = {}
    for name in order:
        queues.setdefault(components[name], []).append(packages[name])
    return list(queues.values())


def package_list():
    with open('packages.yml', encoding='utf-8') as stream:
        config = yaml.safe_load(stream)

    for group, recipes in config.items():
        msystem = GROUPS[group]
        for pkgbase, options in recipes.items():
            options = {} if options is None else options
            vendored = options.get('vendored', False)
            pkgrel = options.get('pkgrel')
            optional_deps = options.get('optional_deps', [])
            if not re.fullmatch(r'[a-zA-Z0-9_+@][a-zA-Z0-9_+.@-]*', pkgbase) or type(vendored) is not bool:
                raise ValueError(f'Invalid package entry: {group}/{pkgbase}')
            if 'pkgrel' in options and (type(pkgrel) is not int or pkgrel < 1):
                raise ValueError(f'pkgrel must be a positive integer: {group}/{pkgbase}')
            if not isinstance(optional_deps, list) or any(not isinstance(dep, str) for dep in optional_deps):
                raise ValueError(f'optional_deps must list package bases: {group}/{pkgbase}')
            yield {
                'group': group,
                'pkgbase': pkgbase,
                'vendored': vendored,
                'msystem': msystem,
                'pkgrel': '' if pkgrel is None else str(pkgrel),
                'optional_deps': optional_deps,
            }


def sparse_paths(packages, group):
    return '\n'.join(['.ci', *(package['pkgbase'] for package in packages
                             if package['group'] == group and not package['vendored'])])


def checkout_paths(packages):
    for group in GROUPS:
        recipes = [package for package in packages if package['group'] == group]
        if not recipes:
            continue
        paths = sparse_paths(recipes, group)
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
        yield package


def schedule_matrix(matrix):
    metadata = {}
    for package in matrix:
        group = package['group']
        pkgbase = package['pkgbase']
        env = dict(os.environ, MSYSTEM=package['msystem'], V3_PKGREL=package['pkgrel'],
                   UPSTREAM_DIR=f'.upstream/{group}')
        if package['msystem'] == 'UCRT64':
            env.update(MINGW_PREFIX='/ucrt64', MINGW_PACKAGE_PREFIX='mingw-w64-ucrt-x86_64',
                       MINGW_CHOST='x86_64-w64-mingw32')
        print(f'Lint {group}/{pkgbase}', file=sys.stderr, flush=True)
        metadata[pkgbase] = subprocess.check_output(
            ['bash', '.github/scripts/build-package.sh', pkgbase, str(package['vendored']).lower(), 'lint'],
            env=env, text=True, encoding='utf-8',
        )
    for queue in build_queues(matrix, metadata):
        name = queue[0]['pkgbase']
        print(f"Queue {name}: {' -> '.join(package['pkgbase'] for package in queue)}", file=sys.stderr)
        yield {
            'name': name,
            'packages': json.dumps([{key: package[key] for key in ('pkgbase', 'group', 'msystem', 'vendored', 'pkgrel')}
                                    for package in queue], separators=(',', ':')),
            **{f'{group}_paths': sparse_paths(queue, group) for group in GROUPS
               if any(package['group'] == group for package in queue)},
        }


if __name__ == '__main__':
    if sys.argv[1:] == ['--schedule']:
        print('matrix=' + json.dumps(list(schedule_matrix(json.loads(os.environ['BUILD_MATRIX']))), separators=(',', ':')))
    elif sys.argv[1:] == ['--checkout-paths']:
        checkout_paths(list(package_list()))
    else:
        print('matrix=' + json.dumps(list(build_matrix(package_list())), separators=(',', ':')))
