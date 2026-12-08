#!/usr/bin/env bash
set -eo pipefail

pkgbase=$1
vendored=$2
repo_root=$(cygpath -u "${PWD}")
upstream_dir="${repo_root}/.upstream"
recipe="${upstream_dir}/${pkgbase}"
if [[ ${vendored} == true ]]; then
    recipe="${repo_root}/${pkgbase}"
fi

export PKGDEST="${repo_root}/artifacts/packages"
export LOGDEST="${repo_root}/artifacts/logs"
export MAKEPKG_LINT_PKGBUILD=1
mkdir -p "${PKGDEST}" "${LOGDEST}"

build_dir=$(mktemp -d /v3-build.XXXXXX)
trap 'cd / && rm -rf -- "${build_dir}"' EXIT
cp -a "${recipe}/." "${build_dir}/"
cd "${build_dir}"

bash "${upstream_dir}/.ci/fetch-validpgpkeys.sh" >&2
cp "${repo_root}/.github/scripts/package-overrides.sh" v3-overrides.sh
printf '\nsource "${startdir}/v3-overrides.sh"\n' >> PKGBUILD
makepkg --noconfirm --noprogressbar --nocheck --syncdeps --rmdeps --cleanbuild --log
makepkg --printsrcinfo > "${PKGDEST}/${pkgbase}.SRCINFO"
