#!/usr/bin/env bash
set -eo pipefail

pkgbase=$1
vendored=$2
mode=${3:-build}
if [[ ${mode} == lint ]]; then
    repo_root=$(pwd -P)
    mkdir -p "${repo_root}/.local"
    build_dir=$(mktemp -d "${repo_root}/.local/v3-lint.XXXXXX")
else
    repo_root=$(cygpath -u "${PWD}")
    build_dir=$(mktemp -d /v3-build.XXXXXX)
fi
trap 'cd / && rm -rf -- "${build_dir}"' EXIT

upstream_dir="${repo_root}/${UPSTREAM_DIR:-.upstream}"
recipe="${upstream_dir}/${pkgbase}"
if [[ ${vendored} == true ]]; then
    recipe="${repo_root}/${pkgbase}"
fi

cp -a "${recipe}/." "${build_dir}/"
cd "${build_dir}"

if [[ ${mode} == build ]]; then
    bash "${upstream_dir}/.ci/fetch-validpgpkeys.sh" >&2
fi
cp "${repo_root}/.github/scripts/package-overrides.sh" v3-overrides.sh
printf '\nsource "${startdir}/v3-overrides.sh"\n' >> PKGBUILD
if [[ ${mode} == lint ]]; then
    MAKEPKG_LINT_PKGBUILD=1 makepkg --printsrcinfo
    exit
fi

export PKGDEST="${PKGDEST:-${repo_root}/artifacts/packages}"
export LOGDEST="${repo_root}/artifacts/logs"
mkdir -p "${PKGDEST}" "${LOGDEST}"
makepkg --noconfirm --nocheck --syncdeps --rmdeps --cleanbuild --log
makepkg --printsrcinfo > "${PKGDEST}/${pkgbase}.SRCINFO"
