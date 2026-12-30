#!/usr/bin/env bash
set -euo pipefail

python3 .github/scripts/maintain-repo.py check-capacity
gh release upload "${RELEASE_TAG}" publish/assets/* --repo "${PUBLISH_REPO}"
gh release upload "${RELEASE_TAG}" "publish/index/${PACMAN_REPO}".{files,db} --repo "${PUBLISH_REPO}" --clobber
python3 .github/scripts/maintain-repo.py manifest
indexes=(publish/index/*)
cp -R -- "${indexes[@]}" repo-index/
cd repo-index
git add -- "${indexes[@]##*/}"
git -c user.name='github-actions[bot]' \
    -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
    commit -m "Publish packages from ${GITHUB_SHA}" -m "${CI_JOB}"
git push origin "HEAD:refs/heads/${REPO_BRANCH}"
