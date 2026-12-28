#!/usr/bin/env python3
import re
from collections import defaultdict
from dataclasses import dataclass

import pacdb

MINGW_REPOS = ("ucrt64", "clang64", "clangarm64", "mingw64", "mingw32")


@dataclass
class Binary:
    name: str
    base: str
    version: str
    depends: set
    makedepends: set
    provides: set
    replaces: set


def read_database(path):
    for pkg in pacdb.Database(path.stem, path):
        yield Binary(
            pkg.name,
            pkg.base or pkg.name,
            str(pkg.version),
            set(pkg.depends),
            set(pkg.makedepends),
            set(pkg.provides),
            set(pkg.replaces),
        )


def load_repositories(directory, v3):
    binaries = {}
    overlays = [path for path in (v3, directory / "staging.db") if path.exists()]
    for path in [*overlays, *(directory / f"{repo}.db" for repo in (*MINGW_REPOS, "msys"))]:
        for pkg in read_database(path):
            binaries.setdefault(pkg.name, pkg)
    return binaries


def recipe_fields(srcinfo):
    """Keep split overrides separate from evaluated, top-level PKGBUILD fields."""
    sections = {None: {}}
    fields = sections[None]
    for line in srcinfo.splitlines():
        key, _, value = line.strip().partition(" = ")
        key = key.removesuffix("_x86_64")
        if key == "pkgname":
            fields = sections.setdefault(value, {})
        elif key in ("depends", "makedepends", "provides", "replaces"):
            values = fields.setdefault(key, set())
            if value:
                values.add(re.split(r"[<>=]", value, maxsplit=1)[0])
    return sections


def planned_binaries(base, versions, srcinfo, available, previous=None):
    sections = recipe_fields(srcinfo)
    baseline = recipe_fields(previous) if previous else {}
    for name, version in versions.items():
        old = available.get(name)
        fields = {}
        for key in ("depends", "makedepends", "provides", "replaces"):
            values = sections[name].get(key, sections[None].get(key, set()))
            if key in sections[name] and old and old.base == base:
                # makepkg extracts assignments inside package_* without their surrounding
                # shell conditions. Use the binary record for these split-specific fields.
                actual = getattr(old, key)
                if name in baseline:
                    before = baseline[name].get(key, baseline[None].get(key, set()))
                    values = (actual - (before - values)) | (values - before)
                else:
                    values = actual
            fields[key] = values
        yield Binary(name, base, version, **fields)


class Index:
    def __init__(self, binaries):
        self.binaries = binaries
        self.providers = defaultdict(list)
        for pkg in binaries.values():
            for name in pkg.provides:
                self.providers[name].append(pkg)

    def resolve(self, name):
        candidates = self.providers.get(name, ())
        replacing = [pkg for pkg in candidates if name in pkg.replaces]
        if replacing:
            candidates = replacing
        elif name in self.binaries:
            return self.binaries[name]
        if len(candidates) > 1:
            names = sorted(pkg.name for pkg in candidates)
            raise ValueError(f"Ambiguous provider for {name}: {', '.join(names)}")
        return candidates[0] if candidates else None


def build_graph(packages, available, planned):
    owners = {}
    binaries = {}
    for build, outputs in planned.items():
        for pkg in outputs:
            if pkg.name in owners:
                raise ValueError(f"Duplicate planned binary: {pkg.name}")
            owners[pkg.name] = build
            binaries[pkg.name] = pkg

    installed = Index(available)
    future = Index(available | binaries)
    graph = {build: set() for build in packages}
    reasons = {}
    for build, entry in packages.items():
        todo = []
        for pkg in planned[build]:
            todo.extend((dep, "depends", (pkg.name,)) for dep in sorted(pkg.depends))
            todo.extend((dep, "makedepends", (pkg.name,)) for dep in sorted(pkg.makedepends))
        visited = set()
        while todo:
            dep, kind, path = todo.pop()
            try:
                old = installed.resolve(dep)
                new = future.resolve(dep) if kind or old is None else None
            except ValueError as exc:
                raise ValueError(f"{' -> '.join(path)}: {exc}") from exc
            if new and new.name in owners:
                owner = owners[new.name]
                if owner == build:
                    if kind == "depends":  # Sibling output of the same build.
                        continue
                elif old is None or new.base not in entry.optional_deps:
                    graph[build].add(owner)
                    reason = (*path, dep)
                    if dep != new.name:
                        reason += (new.name,)
                    reasons.setdefault((build, owner), reason)
                    continue
            if old is None:
                raise ValueError(f"Unsatisfied dependency: {' -> '.join((*path, dep))}")
            # Installed binaries bring only runtime dependencies. A satisfiable indirect
            # dependency never orders two builds. Visit split binaries individually.
            if old.name not in visited:
                visited.add(old.name)
                todo.extend((child, None, (*path, old.name)) for child in sorted(old.depends))
    return graph, reasons
