#!/usr/bin/env bash
set -eo pipefail

pkgbase=$1
vendored=$2
mode=${3:-build}
if [[ ${mode} == srcinfo ]]; then
    repo_root=$(pwd -P)
    mkdir -p "${repo_root}/.local"
    build_dir=$(mktemp -d "${repo_root}/.local/v3-srcinfo.XXXXXX")
elif [[ ${mode} == build ]]; then
    repo_root=$(cygpath -u "${PWD}")
    build_dir=$(mktemp -d /v3-build.XXXXXX)
else
    printf 'Unknown mode: %s\n' "${mode}" >&2
    exit 2
fi
trap 'cd / && rm -rf -- "${build_dir}"' EXIT

upstream_dir="${repo_root}/${UPSTREAM_DIR:-.upstream}"
recipe="${upstream_dir}/${pkgbase}"
if [[ ${vendored} == true ]]; then
    recipe="${repo_root}/${pkgbase}"
fi

if [[ ${mode} == srcinfo && ${MAKEPKG_LINT_PKGBUILD:-0} == 0 ]]; then
    cp -- "${recipe}/PKGBUILD" "${build_dir}/"
else
    cp -a "${recipe}/." "${build_dir}/"
fi
cd "${build_dir}"

if [[ ${mode} == build ]]; then
    bash "${upstream_dir}/.ci/fetch-validpgpkeys.sh" >&2
fi
cp "${repo_root}/.github/scripts/package-overrides.sh" v3-overrides.sh
printf '\nsource "${startdir}/v3-overrides.sh"\n' >> PKGBUILD
if [[ ${mode} == srcinfo ]]; then
    if [[ ${MSYSTEM} != MSYS ]]; then
        source "${repo_root}/pacman/makepkg_mingw.d.${MSYSTEM,,}.conf"
        export MINGW_PREFIX MINGW_PACKAGE_PREFIX MINGW_CHOST
    fi
    if [[ ${MAKEPKG_LINT_PKGBUILD:-0} == 0 ]]; then
        printf 'lint_pkgbuild() { :; }\n' >> PKGBUILD
    fi
    makepkg --printsrcinfo
    exit
fi

export PKGDEST="${PKGDEST:-${repo_root}/artifacts/packages}"
export LOGDEST="${repo_root}/artifacts/logs"
mkdir -p "${PKGDEST}" "${LOGDEST}"
makepkg --noconfirm --nocheck --syncdeps --rmdeps --cleanbuild --log
makepkg --printsrcinfo > "${PKGDEST}/${pkgbase}.SRCINFO"
