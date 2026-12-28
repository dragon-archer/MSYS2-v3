#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob

queue_repo=v3-build
repo_root=$(cygpath -u "${PWD}")
packages="${repo_root}/artifacts/packages"
work="${repo_root}/artifacts/current"
mkdir -p "${packages}"

# HACK: Get better compression rate
printf '%s\n' "COMPRESSZST=(zstd -c -T0 --ultra -22 -)" >> /etc/makepkg.conf

mapfile -t tasks <<< "${BUILD_QUEUE}"
for task in "${!tasks[@]}"; do
    IFS=$'\t' read -r pkgbase group msystem vendored pkgrel <<< "${tasks[task]}"
    printf '::group::Build %s/%s\n' "${msystem}" "${pkgbase}"
    MSYSTEM="${msystem}" CHERE_INVOKING=1 V3_PKGREL="${pkgrel}" \
        UPSTREAM_DIR=".upstream/${group}" PKGDEST="${work}" \
        /usr/bin/bash --login .github/scripts/build-package.sh "${pkgbase}" "${vendored}"
    archives=("${work}"/*.pkg.tar.zst)
    (( ${#archives[@]} > 0 ))
    mv -- "${archives[@]}" "${packages}/"
    mkdir -p "${packages}/${msystem,,}"
    mv -- "${work}/${pkgbase}.SRCINFO" "${packages}/${msystem,,}/"
    printf '%s\n' '::endgroup::'

    if (( task + 1 == ${#tasks[@]} )); then
        break
    fi

    archives=("${archives[@]/#"$work"/"$packages"}")
    repo-add "${packages}/${queue_repo}.db.tar.zst" "${archives[@]}"
    if (( task == 0 )); then
        sed -i "1i [${queue_repo}]\nServer = file://${packages}\nSigLevel = Never\n" /etc/pacman.conf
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
