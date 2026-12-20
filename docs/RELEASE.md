# Release Procedure

This document describes the standard release process for `pc98-clean-bios` based on [`.github/workflows/release.yml`](../.github/workflows/release.yml) and `tools/bump_version.py`.

The release notes for new versions and the rolling `master` build list
**macOS (Mac), Windows, and Linux**. The Windows GUI is a native download.
ROM builds run on macOS, Linux, and Windows through WSL.

## 1. Bump Version on `develop`

1. Sync `develop` with `origin/develop`:
   ```sh
   git checkout develop
   git pull origin develop
   ```
2. Bump the version across `VERSION`, `pyproject.toml`, `uv.lock`, BIOS/BASIC headers, and test cases:
   ```sh
   python3 tools/bump_version.py <NEW_VERSION>   # e.g. 0.1.7
   python3 tools/bump_version.py --check
   ```
3. Commit on a branch, push, open a PR into `develop`, wait for `build-and-test` to pass, and squash-merge it into `develop`:
   ```sh
   git checkout -b chore/bump-<NEW_VERSION>
   git add VERSION pyproject.toml uv.lock bios/ spec/
   git commit -m "chore(release): bump version to <NEW_VERSION>"
   git push -u origin chore/bump-<NEW_VERSION>
   gh pr create --base develop --title "chore(release): bump version to <NEW_VERSION>"
   ```

## 2. Create Release PR (`develop` -> `master`)

> **Important notes:**
> - `.github/workflows/release.yml` maintains a rolling `master` tag (`refs/tags/master`). Always fetch the `master` **branch** explicitly with `refs/heads/master:refs/remotes/origin/master` instead of `git fetch origin master` (which fetches the tag into `FETCH_HEAD` without updating `origin/master`).
> - Merge release PRs into `master` using a regular merge commit (`--merge`), **not** `--squash`, so `develop` and `master` keep a shared merge history and avoid recurring conflicts.

1. Create a release branch from the updated `develop`:
   ```sh
   git checkout develop
   git pull origin develop
   git checkout -b release/v<NEW_VERSION>
   ```
2. If `master` has diverged (e.g. from prior squash merges), merge `refs/heads/master` into the release branch before pushing:
   ```sh
   git fetch origin refs/heads/master:refs/remotes/origin/master
   git merge -X ours origin/master
   python3 tools/bump_version.py --check
   ```
3. Push and open a PR against `master`:
   ```sh
   git push -u origin release/v<NEW_VERSION>
   gh pr create --base master --head release/v<NEW_VERSION> --title "release: v<NEW_VERSION>"
   ```

## 3. Merge to `master` and Verify Automated Release

1. Wait for `build-and-test` to pass on the PR:
   ```sh
   gh pr checks <PR_NUMBER> --watch
   ```
2. Merge with `--merge` (not `--squash`):
   ```sh
   gh pr merge <PR_NUMBER> --merge --delete-branch
   ```
3. Merging into `master` automatically triggers `.github/workflows/release.yml` (`build-and-test` followed by `release`), which:
   - Packages `dist/roms/*`, `LICENSE`, and `README.md` into `pc98-clean-bios-v<NEW_VERSION>.zip`.
   - Creates the `v<NEW_VERSION>` GitHub Release with generated notes.
   - Updates the rolling `master` pre-release and `master` tag.
4. Verify the release and switch back to `develop`:
   ```sh
   gh run list --branch master --limit 3
   gh release view v<NEW_VERSION>
   git checkout develop
   git pull origin develop
   ```
