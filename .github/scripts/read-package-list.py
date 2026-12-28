#!/usr/bin/env python3
import argparse
import itertools
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import yaml
from build_dependencies import (
    MINGW_REPOS,
    build_graph,
    load_repositories,
    planned_binaries,
    read_database,
)

UPSTREAM = {"msys2": "MSYS2-packages", "mingw": "MINGW-packages"}
REPO_INDEX = Path("repo-index")


@dataclass
class Package:
    target: str
    pkgbase: str
    vendored: bool
    pkgrel: str
    optional_deps: set[str]

    @property
    def group(self):
        return "msys2" if self.target == "msys" else "mingw"

    @property
    def name(self):
        return f"{self.target}/{self.pkgbase}"


def recipe_versions(srcinfo):
    fields = {}
    names = []
    for line in srcinfo.splitlines():
        key, _, value = line.strip().partition(" = ")
        if key == "pkgname":
            names.append(value)
        elif key in ("epoch", "pkgver", "pkgrel"):
            fields[key] = value
    epoch = int(fields.get("epoch", 0))
    version = f"{fields['pkgver']}-{fields['pkgrel']}"
    if epoch:
        version = f"{epoch}~{version}"
    if not names:
        raise ValueError("SRCINFO contains no package names")
    return dict.fromkeys(names, version)


def build_queues(packages, available, planned):
    graph, reasons = build_graph(packages, available, planned)

    try:
        order = list(TopologicalSorter({name: sorted(deps) for name, deps in graph.items()}).static_order())
    except CycleError as error:
        cycle = error.args[1]
        details = [" -> ".join(reasons[dependent, dependency]) for dependency, dependent in itertools.pairwise(cycle)]
        raise SystemExit("Build dependency cycle (dependent needs dependency):\n  " + "\n  ".join(details)) from error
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
    with open("packages.yml", encoding="utf-8") as stream:
        config = yaml.safe_load(stream)

    shared = config.pop("mingw", None) or {}
    for group, recipes in config.items():
        recipes = recipes or {}
        if group == "msys2":
            target = "msys"
        else:
            if group not in MINGW_REPOS:
                raise ValueError(f"Unknown MinGW environment: {group}")
            if duplicates := shared.keys() & recipes.keys():
                raise ValueError(f"Duplicate packages in mingw and {group}: {sorted(duplicates)}")
            target = group
            recipes = shared | recipes
        for pkgbase, options in recipes.items():
            options = {} if options is None else options
            vendored = options.get("vendored", False)
            pkgrel = options.get("pkgrel")
            optional_deps = options.get("optional_deps", [])
            if not re.fullmatch(r"[a-zA-Z0-9_+@][a-zA-Z0-9_+.@-]*", pkgbase) or type(vendored) is not bool:
                raise ValueError(f"Invalid package entry: {group}/{pkgbase}")
            if "pkgrel" in options and (type(pkgrel) is not int or pkgrel < 1):
                raise ValueError(f"pkgrel must be a positive integer: {group}/{pkgbase}")
            if not isinstance(optional_deps, list) or any(not isinstance(dep, str) for dep in optional_deps):
                raise ValueError(f"optional_deps must list package bases: {group}/{pkgbase}")
            yield Package(target, pkgbase, vendored, str(pkgrel or ""), set(optional_deps))


def sparse_paths(packages, group):
    paths = {p.pkgbase for p in packages if p.group == group and not p.vendored}
    return "\n".join([".ci", *sorted(paths)])


def checkout_paths(packages):
    print("mingw_db_sources=" + " ".join(f"mingw/{repo}/{repo}" for repo in MINGW_REPOS))
    for group in sorted({p.group for p in packages}):
        paths = sparse_paths(packages, group)
        print(f"{group}_paths<<END:PATHS\n{paths}\nEND:PATHS")


def recipe_srcinfo(package, upstream, *, lint):
    env = dict(os.environ, MSYSTEM=package.target.upper(), V3_PKGREL=package.pkgrel, UPSTREAM_DIR=upstream.as_posix())
    env["MAKEPKG_LINT_PKGBUILD"] = "1" if lint else "0"
    bash = ["bash"]
    if os.name == "nt":
        bash = [subprocess.check_output(["cygpath", "-w", "/usr/bin/bash.exe"], text=True).strip(), "--login"]
        env["CHERE_INVOKING"] = "1"
    return subprocess.check_output(
        [*bash, ".github/scripts/build-package.sh", package.pkgbase, str(package.vendored).lower(), "srcinfo"],
        env=env,
        text=True,
        encoding="utf-8",
    )


def schedule_matrix(packages, directory, simulate=None):
    repo = os.environ.get("PACMAN_REPO", "x86-64-v3")
    v3 = REPO_INDEX / f"{repo}.db"
    if simulate and not v3.exists():
        v3 = directory / f"{repo}.db"
    published = {pkg.name: pkg.version for pkg in read_database(v3)} if not simulate and v3.exists() else {}
    matrix = {}
    metadata = {}
    for package in packages:
        name = package.name
        if simulate and name not in simulate:
            continue
        revision = package.pkgrel
        suffix = f".v3.{revision}" if revision else ".v3"
        cache = REPO_INDEX / f"{name}.SRCINFO"
        previous = cache.read_text(encoding="utf-8") if cache.is_file() else None
        cached = recipe_versions(previous) if previous and not simulate else {}
        upstream = Path(".upstream") / package.group
        if simulate and not upstream.is_dir():
            upstream = Path("..") / UPSTREAM[package.group]
        if simulate:
            reason = "selected for simulation"
        elif not cached:
            reason = "missing SRCINFO"
        elif not next(iter(cached.values())).endswith(suffix):
            reason = f"expected pkgrel suffix {suffix}"
        elif any(published.get(binary) != version for binary, version in cached.items()):
            reason = "missing or different version in repository"
        else:
            if recipe_versions(recipe_srcinfo(package, upstream, lint=False)) == cached:
                print(f"Skip {name}: already published", file=sys.stderr)
                continue
            reason = "recipe version or split packages changed"
        print(f"Build {name}: {reason}", file=sys.stderr)
        matrix[name] = package
        metadata[name] = upstream, previous

    if not matrix:
        return
    planned = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {
            name: pool.submit(recipe_srcinfo, matrix[name], upstream, lint=not simulate)
            for name, (upstream, _) in metadata.items()
        }
        available = load_repositories(directory, v3)
        for name, job in jobs.items():
            srcinfo = job.result()
            base = matrix[name].pkgbase
            _, previous = metadata[name]
            planned[name] = list(planned_binaries(base, recipe_versions(srcinfo), srcinfo, available, previous))
    for queue in build_queues(matrix, available, planned):
        name = queue[0].name
        sequence = " -> ".join(package.name for package in queue)
        print(f"Queue {name}: {sequence}", file=sys.stdout if simulate else sys.stderr)
        yield {
            "name": name.replace("/", "-"),
            "packages": "\n".join(
                f"{p.pkgbase}\t{p.group}\t{p.target.upper()}\t{str(p.vendored).lower()}\t{p.pkgrel}"
                for p in queue
            ),
            **{f"{group}_paths": sparse_paths(queue, group) for group in sorted({p.group for p in queue})},
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Plan v3 package build queues.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--checkout-paths", action="store_true")
    mode.add_argument(
        "--simulate",
        nargs="+",
        metavar="[TARGET/]PKGBASE",
        help="assume exactly these packages.yml entries need rebuilding and print one line per runner",
    )
    parser.add_argument(
        "--sync-db-dir", type=Path, help="pacman sync database directory (default: local MSYS2 sync directory)"
    )
    args = parser.parse_args()
    packages = list(package_list())
    if args.checkout_paths:
        checkout_paths(packages)
    else:
        selectors = {}
        for package in packages:
            selectors.setdefault(package.pkgbase, []).append(package)
            selectors[package.name] = [package]
        unknown = set(args.simulate or ()) - selectors.keys()
        if unknown:
            parser.error("unknown pkgbase: " + ", ".join(sorted(unknown)))
        simulate = {p.name for key in args.simulate or () for p in selectors[key]}
        if extra := os.environ.get("OPTIONAL_DEPS", "").strip():
            for pair in extra.split(","):
                base, _, dep = map(str.strip, pair.partition(":"))
                if not base or not dep or ":" in dep:
                    parser.error(f"expected pkgbase:dependency in optional_deps, got {pair!r}")
                if base not in selectors or dep not in selectors or "/" in dep:
                    parser.error(f"unknown pkgbase in optional_deps: {pair!r}")
                for package in selectors[base]:
                    package.optional_deps.add(dep)
        directory = args.sync_db_dir or Path("/var/lib/pacman/sync")
        if args.sync_db_dir is None and os.name == "nt":
            directory = Path(subprocess.check_output(["cygpath", "-w", directory.as_posix()], text=True).strip())
        matrix = list(schedule_matrix(packages, directory, simulate))
        if args.simulate is None:
            print("matrix=" + json.dumps(matrix, separators=(",", ":")))
