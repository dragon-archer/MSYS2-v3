#!/usr/bin/env bash
set -euo pipefail

gh release upload "${RELEASE_TAG}" publish/assets/* --repo "${PUBLISH_REPO}"
gh release upload "${RELEASE_TAG}" "publish/index/${PACMAN_REPO}".{files,db} --repo "${PUBLISH_REPO}" --clobber
indexes=(publish/index/*)
cp -R -- "${indexes[@]}" repo-index/
cd repo-index
git add -- "${indexes[@]##*/}"
git -c user.name='github-actions[bot]' \
    -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
    commit -m "Publish packages from ${GITHUB_SHA} (run ${GITHUB_RUN_ID}/${GITHUB_RUN_ATTEMPT})"
git push origin "HEAD:refs/heads/${REPO_BRANCH}"
