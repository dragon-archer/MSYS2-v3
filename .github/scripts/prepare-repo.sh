#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob

artifacts=$1
stage=$2
assets="${stage}/assets"
index="${stage}/index"
mkdir -p "${assets}" "${index}"

packages=()
for package in "${artifacts}"/*.pkg.tar.zst "${artifacts}"/*/*.pkg.tar.zst; do
    asset="${assets}/${package##*/}"
    if [[ -e "${asset}" ]]; then
        printf 'Duplicate package: %s\n' "${package##*/}" >&2
        exit 1
    fi
    cp -- "${package}" "${asset}"
    packages+=("${asset}")
done
if [[ ${#packages[@]} -eq 0 ]]; then
    printf 'No package archives found in %s\n' "${artifacts}" >&2
    exit 1
fi

repo-add "${stage}/${PACMAN_REPO}.db.tar.gz" "${packages[@]}"
cp -- "${stage}/${PACMAN_REPO}.db.tar.gz" "${index}/${PACMAN_REPO}.db"
cp -- "${stage}/${PACMAN_REPO}.files.tar.gz" "${index}/${PACMAN_REPO}.files"
