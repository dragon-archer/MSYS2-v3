# MSYS2-v3

An unofficial [MSYS2](https://www.msys2.org/) package repository providing packages built for the `x86-64-v3` microarchitecture level.

> [!NOTE]
> This project is independent of the official MSYS2 project. Use at your own risk, and please report issues [here](https://github.com/dragon-archer/MSYS2-v3/issues) first.

## Overview

- **Environments:** Targets `MSYS`, `UCRT64`, and `CLANG64`.
- **Versioning:** All packages carry a `.v3` (or `.v3.<n>`) suffix in `pkgrel`.
- **Distribution:** The [`nightly`](https://github.com/dragon-archer/MSYS2-v3/releases/tag/nightly) release serves package archives along with the zstd-compressed `x86-64-v3.db` and `x86-64-v3.files` databases. The [`repo`](https://github.com/dragon-archer/MSYS2-v3/tree/repo) branch stores the same databases and one `<environment>/<pkgbase>.SRCINFO` per build (for example, `msys/gcc.SRCINFO` or `ucrt64/mingw-w64-crt.SRCINFO`).
- **Recipes:** Most packages are built directly from official MSYS2 PKGBUILDs. A few packages are vendored in this repository; see each directory's `README.md` for details.

## Requirements & Limitations

- Requires an `x86-64-v3`-capable CPU (AVX2, BMI2, FMA, etc.).
- Packages are currently unsigned (`SigLevel = Never`).
- Only packages listed in [`packages.yml`](packages.yml) are built. Feel free to open an issue or pull request to request additional packages.

## Usage

### Enable the Repository

Add the `[x86-64-v3]` repository **above** the official MSYS2 repositories in `/etc/pacman.conf`:

```ini
[x86-64-v3]
Server = https://github.com/dragon-archer/MSYS2-v3/releases/download/nightly
SigLevel = Never
```

### Upgrade Packages

Synchronize package databases and upgrade installed packages:

```bash
pacman -Suuy  # May trigger a core update when pacman itself is upgraded
pacman -Suu
```

### Opt Out

To revert to official MSYS2 packages, remove or comment out the `[x86-64-v3]` section in `/etc/pacman.conf`, then re-run the two-step upgrade above.

## Repository Structure & CI

- [`packages.yml`](packages.yml): `msys2` lists MSYS packages. Each MinGW section (`ucrt64`, `clang64`) enables that environment and lists its additional packages; all enabled MinGW environments also build the packages under `mingw`. Each entry supports:
  - `vendored`: Use a recipe directory in this repository instead of checking out upstream `msys2/MSYS2-packages` or `msys2/MINGW-packages`.
  - `pkgrel`: Optional positive integer appended as `.v3.<n>` to trigger rebuilds without an upstream version bump.
  - `optional_deps`: Optional dependencies used to break bootstrap cycles.
- [`.github/workflows/nightly.yml`](.github/workflows/nightly.yml): Runs on pushes to `main`, pull requests, manual dispatch, and every 8 hours:
  1. **Plan** (`ubuntu-latest`): Compares upstream and vendored `.SRCINFO` files against the `repo` branch, skips up-to-date packages, and groups remaining packages into topologically sorted build queues.
  2. **Build** (`windows-latest`): Applies [`.github/scripts/package-overrides.sh`](.github/scripts/package-overrides.sh) (`pkgrel+=.v3...`, `arch=('x86_64')`) and builds each queue in MSYS2, feeding earlier outputs in a queue into a local repository for downstream packages.
  3. **Publish** (`ubuntu-latest`, `main` only): Uploads new package archives to the `nightly` release, updates the databases, and commits the databases, `.SRCINFO` files, and `assets.yaml` to the `repo` branch. The manifest records the size and SHA-256 of every `nightly` asset, including older packages and both databases.

### Manual Workflow Runs

For a manual dispatch, pass `A:B,C:D` in `optional_deps` to add `B` to `A`'s optional dependencies and `D` to `C`'s for that run only. This allows `A` to build before `B` when a usable version of the dependency is already available. Prefix with an environment (such as `ucrt64/A:B`) to scope the override to that environment.

### Previewing Build Queues Locally

Run the queue planner directly to preview build order without PKGBUILD linting:

```bash
.github/scripts/read-package-list.py --simulate mingw-w64-crt mingw-w64-winpthreads
```

A bare `pkgbase` selects all of its enabled environments; an environment-prefixed name such as `ucrt64/mingw-w64-crt` selects only that environment.

## License

Repository scripts and packaging configuration are licensed under the [BSD 3-Clause License](LICENSE). Individual upstream packages and patches retain their respective licenses.
