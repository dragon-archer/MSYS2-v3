#!/usr/bin/env python3
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict
from functools import cache, cmp_to_key
from pathlib import Path

import requests
import yaml

KEEP_VERSIONS = 3
ASSET_LIMIT = 1000
WRITE_INTERVAL = 1  # seconds between GitHub asset mutations

REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "dragon-archer/MSYS2-v3")
NIGHTLY = os.environ.get("RELEASE_TAG", "nightly")
DATABASE = os.environ.get("PACMAN_REPO", "x86-64-v3")
INDEX = Path("repo-index")
STAGE = Path("publish/index")
MANIFEST = "assets.yaml"
API = f"https://api.github.com/repos/{REPOSITORY}"
SNAPSHOT = re.compile(r"snapshots/\d{4}-\d{2}-\d{2}")
PACKAGE = re.compile(r"([\w+@.-]+)-([^-]+-\d+(?:\.\d+)*)\.v3(?:\.(\d+))?-(\w+)\.pkg\.tar\.zst")

github = requests.Session()
if token := os.environ.get("GH_TOKEN"):
    github.headers["Authorization"] = f"Bearer {token}"


def request(method, url, **kwargs):
    response = github.request(method, url, timeout=120, **kwargs)
    response.raise_for_status()
    return response


def pages(path):
    url = f"{API}/{path}?per_page=100"
    while url:
        response = request("GET", url)
        yield from response.json()
        url = response.links.get("next", {}).get("url")


def assets(release):
    return {a["name"]: a for a in pages(f"releases/{release['id']}/assets")}


def metadata(asset):
    if asset["state"] != "uploaded" or not re.fullmatch(r"sha256:[0-9a-f]{64}", asset["digest"] or ""):
        raise ValueError(f"Incomplete asset: {asset['name']}")
    return {"size": asset["size"], "sha256": asset["digest"].removeprefix("sha256:")}


def manifest(files):
    return {name: metadata(files[name]) for name in sorted(files)}


def write_manifest(directory, records):
    with (directory / MANIFEST).open("w", encoding="utf-8", newline="\n") as stream:
        yaml.safe_dump(records, stream, default_flow_style=None, sort_keys=False, width=4096)


def verify_indexes(directory, records):
    for suffix in ("db", "files"):
        path = directory / f"{DATABASE}.{suffix}"
        if hashlib.sha256(path.read_bytes()).hexdigest() != records[path.name]["sha256"]:
            raise ValueError(f"Index differs from {NIGHTLY}: {path.name}")


def current_packages(database, records):
    descriptions = subprocess.check_output(["bsdtar", "-xOf", "-", "*/desc"], input=database).decode()
    current = set()
    for entry in descriptions.split("%FILENAME%\n")[1:]:
        name = entry.split("\n", 1)[0]
        digest = entry.split("%SHA256SUM%\n", 1)[1].split("\n", 1)[0]
        if records[name]["sha256"] != digest:
            raise ValueError(f"Package differs from database: {name}")
        current.add(name)
    if not current:
        raise ValueError("No packages in database")
    return current


@cache
def vercmp(left, right):
    return int(subprocess.check_output(["vercmp", left, right]))


def version_key(version):
    # MSYS2 uses '~' for epochs, while the Linux runner's vercmp expects ':'.
    epoch, _, version = version.rpartition("~")
    return int(epoch or 0), cmp_to_key(vercmp)(version)


def candidates(records, current):
    packages = defaultdict(dict)
    remove = set()
    for name in records:
        if match := PACKAGE.fullmatch(name):
            package, upstream, revision, arch = match.groups()
            versions = packages[package, arch]
            versions[upstream] = max(versions.get(upstream, (-1, "")), (int(revision or 0), name))
            remove.add(name)

    for versions in packages.values():
        newest = sorted(versions, key=version_key, reverse=True)[:KEEP_VERSIONS]
        remove.difference_update(versions[v][1] for v in newest)
    return remove - current


def copy_asset(asset, upload):
    name = asset["name"]
    print(f"Copy {name}")
    with tempfile.TemporaryFile() as stream:
        with requests.get(asset["browser_download_url"], stream=True, timeout=120) as source:
            source.raise_for_status()
            shutil.copyfileobj(source.raw, stream)
        stream.seek(0)
        result = request(
            "POST", upload, params={"name": name}, data=stream, headers={"Content-Type": "application/octet-stream"}
        ).json()
        if metadata(result) != metadata(asset):
            raise ValueError(f"Copy differs from source: {name}")
    time.sleep(WRITE_INTERVAL)


def snapshot(files):
    tag = os.environ["SNAPSHOT_TAG"]
    if not SNAPSHOT.fullmatch(tag):
        raise ValueError(f"Invalid snapshot tag: {tag}")
    records = yaml.safe_load((INDEX / MANIFEST).read_text(encoding="utf-8"))
    if manifest(files) != records:
        raise ValueError(f"{tag} differs from {NIGHTLY}")
    verify_indexes(INDEX, records)

    release = next((r for r in pages("releases") if r["tag_name"] == tag), None)
    if release is None:
        release = request(
            "POST",
            f"{API}/releases",
            json={
                "tag_name": tag,
                "name": f"Snapshot {tag.removeprefix('snapshots/')}",
                "draft": True,
            },
        ).json()
    if not release["draft"]:
        raise SystemExit(f"Already published: {tag}")

    upload = release["upload_url"].split("{")[0]
    copied = assets(release)
    for name in sorted(files.keys() - copied.keys()):
        copy_asset(files[name], upload)
    if manifest(assets(release)) != records:
        raise ValueError(f"Incomplete snapshot: {tag}")
    release = request("PATCH", release["url"], json={"draft": False, "make_latest": "false"}).json()
    print(release["html_url"])


def prune(nightly, files, *, preview):
    snapshots = (r for r in pages("releases") if not r["draft"] and SNAPSHOT.fullmatch(r["tag_name"]))
    latest = max(snapshots, key=lambda r: r["published_at"], default=None)
    if latest is None:
        print("No published snapshot; nothing to prune")
        return

    archived = manifest(assets(latest))
    live = manifest(files)
    db = f"{DATABASE}.db"
    if preview and not INDEX.exists():
        response = requests.get(files[db]["browser_download_url"], timeout=120)
        response.raise_for_status()
        database = response.content
    else:
        verify_indexes(INDEX, live)
        database = (INDEX / db).read_bytes()
    current = current_packages(database, live)
    remove = sorted(name for name in candidates(live, current) if archived.get(name) == live[name])
    size = sum(live[name]["size"] for name in remove)
    print(f"Prune using {latest['tag_name']}: {len(remove)} packages ({size / 2**20:.1f} MiB)")
    for name in remove:
        print(f"  {name}")
    if preview:
        return

    for name in remove:
        request("DELETE", files[name]["url"])
        del live[name]
        time.sleep(WRITE_INTERVAL)
    if manifest(assets(nightly)) != live:
        raise ValueError(f"Unexpected {NIGHTLY} assets after pruning")
    write_manifest(INDEX, live)


def check_capacity(files):
    incoming = {p.name for p in Path("publish/assets").glob("*.pkg.tar.zst")}
    count = len(files.keys() | incoming | {f"{DATABASE}.db", f"{DATABASE}.files"})
    print(f"Projected assets: {count}/{ASSET_LIMIT}")
    if count > ASSET_LIMIT:
        raise SystemExit("Release asset limit exceeded; snapshot and prune before publishing")


def maintain(operation):
    nightly = request("GET", f"{API}/releases/tags/{NIGHTLY}").json()
    files = assets(nightly)
    if operation == "check-capacity":
        check_capacity(files)
    elif operation == "manifest":
        records = manifest(files)
        verify_indexes(STAGE, records)
        current_packages((STAGE / f"{DATABASE}.db").read_bytes(), records)
        write_manifest(STAGE, records)
    elif operation == "snapshot":
        snapshot(files)
    else:
        prune(nightly, files, preview=operation != "prune")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Maintain the MSYS2-v3 package release.")
    parser.add_argument(
        "operation",
        nargs="?",
        default="preview-prune",
        choices=(
            "preview-prune",
            "prune",
            "snapshot",
            "check-capacity",
            "manifest",
        ),
    )
    maintain(parser.parse_args().operation)
