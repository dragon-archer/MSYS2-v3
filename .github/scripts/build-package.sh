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
cp "${repo_root}/.github/scripts/package-overrides.sh" "${build_dir}/v3-overrides.sh"
cd "${build_dir}"
printf '\nsource "${startdir}/v3-overrides.sh"\n' >> PKGBUILD

bash "${upstream_dir}/.ci/fetch-validpgpkeys.sh"
makepkg --noconfirm --noprogressbar --nocheck --syncdeps --rmdeps --cleanbuild --log
