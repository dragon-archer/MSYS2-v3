# MSYS2-v3

**Unofficial** [MSYS2](https://www.msys2.org/) package repository providing packages built for the `x86-64-v3` microarchitecture level.

This is **NOT** part of the official MSYS2 project. Use at your own risk. If you encounter any issues, please report them [here](https://github.com/dragon-archer/MSYS2-v3/issues) first.

## Overview

- Targets `MSYS` and `UCRT64` environments (`CLANG64` may be added in the future).
- All packages carry a `.v3` suffix (or `.v3.<n>`) in `pkgrel`.
- The [`nightly`](https://github.com/dragon-archer/MSYS2-v3/releases/tag/nightly) release serves package archives and the `x86-64-v3.db` and `x86-64-v3.files` databases. The [`repo`](https://github.com/dragon-archer/MSYS2-v3/tree/repo) branch also hosts a copy of the databases, with `.SRCINFO` files for each pkgbase that are built here.
- Most packages are built directly using the same PKGBUILDs from the official MSYS2 repositories. A few packages are vendored in this repository, see corresponding `README.md` files for details.

### Limitations

- Requires an `x86-64-v3` capable CPU (AVX2, BMI2, FMA, etc.).
- Packages are currently unsigned (`SigLevel = Never`).

## Usage

Add the `[x86-64-v3]` repository **above** the official MSYS2 repositories in `/etc/pacman.conf`:

```ini
[x86-64-v3]
Server = https://github.com/dragon-archer/MSYS2-v3/releases/download/nightly
SigLevel = Never
```

Then synchronize databases and upgrade installed packages:

```bash
pacman -Suuy # May trigger a core update due to `pacman` itself needs update.
pacman -Suu
```

To opt out of the `x86-64-v3` repository, comment out or remove the `[x86-64-v3]` section in `/etc/pacman.conf`, then re-running the 2-stage upgrade above.

Currently only packages listed in [`packages.yml`](packages.yml) are built. Feel free to open a issue or PR to request additional packages.

## Repository Structure & CI

- [`packages.yml`](packages.yml): Lists packages to build under `msys2` (`MSYS`) and `mingw` (`UCRT64`). Each entry supports:
  - `vendored`: Use a recipe directory in this repository instead of checking out from upstream `msys2/MSYS2-packages` or `msys2/MINGW-packages`.
  - `pkgrel`: Optional positive integer appended as `.v3.<n>` to trigger rebuilds without an upstream version bump.
  - `optional_deps`: Avoid bootstrap cycles.
- [`.github/workflows/nightly.yml`](.github/workflows/nightly.yml): Runs on pushes to `main`, pull requests, manual dispatch, and every 8 hours:
  1. **Plan** (`ubuntu-latest`): Compares upstream/vendored `.SRCINFO` against the `repo` branch, skips up-to-date packages, and groups remaining packages into topologically sorted build queues.
  2. **Build** (`windows-latest`): Applies [`.github/scripts/package-overrides.sh`](.github/scripts/package-overrides.sh) (`pkgrel+=.v3...`, `arch=('x86_64')`) and builds each queue in MSYS2, feeding earlier outputs in a queue into a local repository for downstream packages.
  3. **Publish** (`ubuntu-latest`, `main` only): Uploads new package archives to the `nightly` release, updates the databases, then commits the databases and `.SRCINFO` files to the `repo` branch.

For a manual run, enter `A:B,C:D` in `optional_deps` to add `B` to `A`'s optional dependencies and `D` to `C`'s for that run only. Use package bases from `packages.yml`. This lets `A` build before `B` when a usable version of the dependency is already available.

## License

Repository scripts and packaging configuration are licensed under the [BSD 3-Clause License](LICENSE). Individual upstream packages and patches retain their respective licenses.
