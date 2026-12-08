#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob

queue_repo=v3-build
repo_root=$(cygpath -u "${PWD}")
packages="${repo_root}/artifacts/packages"
work="${repo_root}/artifacts/current"
mkdir -p "${packages}" "${work}"

queue=$(jq -br '.[] | [.pkgbase, .group, .msystem, .vendored, .pkgrel] | @tsv' <<< "${BUILD_QUEUE}")
mapfile -t tasks <<< "${queue}"
for task in "${!tasks[@]}"; do
    IFS=$'\t' read -r pkgbase group msystem vendored pkgrel <<< "${tasks[task]}"
    printf '::group::Build %s/%s\n' "${group}" "${pkgbase}"
    MSYSTEM="${msystem}" CHERE_INVOKING=1 V3_PKGREL="${pkgrel}" \
        UPSTREAM_DIR=".upstream/${group}" PKGDEST="${work}" \
        /usr/bin/bash --login .github/scripts/build-package.sh "${pkgbase}" "${vendored}"
    archives=("${work}"/*.pkg.tar.zst)
    (( ${#archives[@]} > 0 ))
    mv -- "${archives[@]}" "${work}/${pkgbase}.SRCINFO" "${packages}/"
    printf '%s\n' '::endgroup::'

    if (( task + 1 == ${#tasks[@]} )); then
        break
    fi

    archives=("${archives[@]##*/}")
    archives=("${archives[@]/#/${packages}/}")
    repo-add "${packages}/${queue_repo}.db.tar.gz" "${archives[@]}"
    if (( task == 0 )); then
        {
            printf '[%s]\nServer = file://%s\nSigLevel = Never\n\n' "${queue_repo}" "${packages}"
            cat /etc/pacman.conf
        } > "${work}/pacman.conf"
        mv -- "${work}/pacman.conf" /etc/pacman.conf
    fi

    installed=$(pacman -Qq)
    built=$(pacman -Qpq -- "${archives[@]}")
    targets=()
    while IFS= read -r name; do
        if grep -Fxq -- "${name}" <<< "${installed}"; then
            targets+=("${queue_repo}/${name}")
        fi
    done <<< "${built}"
    pacman --noconfirm -Sy "${targets[@]}"
done
