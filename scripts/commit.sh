#!/usr/bin/env bash
# Stage, commit and push regenerated obfuscated outputs, then mark the bot
# commit with a success status. Run from the repository working directory.
set -euo pipefail

: "${OUTPUT_ROOT:?OUTPUT_ROOT is required}"
: "${COMMIT_MESSAGE:?COMMIT_MESSAGE is required}"
: "${TARGET_BRANCH:?TARGET_BRANCH is required}"
OUTPUT_SUFFIX="${OUTPUT_SUFFIX:-_obfuscated}"
GITHUB_API_URL="${GITHUB_API_URL:-https://api.github.com}"
STATUS_CONTEXT="${STATUS_CONTEXT:-uri-obfuscate}"

BOT_NAME="github-actions[bot]"
BOT_EMAIL="41898282+github-actions[bot]@users.noreply.github.com"

toplevel="$(git rev-parse --show-toplevel)"

# OUTPUT_ROOT relative to the repository root.
if [[ "$OUTPUT_ROOT" = /* ]]; then
  abs="$(cd "$OUTPUT_ROOT" && pwd -P)"
  case "$abs" in
    "$toplevel") rel="" ;;
    "$toplevel"/*) rel="${abs#"$toplevel"/}" ;;
    *) echo "error: OUTPUT_ROOT '$OUTPUT_ROOT' is outside the repository" >&2; exit 1 ;;
  esac
else
  rel="$OUTPUT_ROOT"
  while [[ "$rel" == ./* ]]; do rel="${rel#./}"; done
  rel="${rel%/}"
  [[ "$rel" == "." ]] && rel=""
fi

if [[ -n "$rel" ]]; then
  pathspec=":(glob)${rel}/**/*${OUTPUT_SUFFIX}.ttl"
else
  pathspec=":(glob)**/*${OUTPUT_SUFFIX}.ttl"
fi

cd "$toplevel"

# git add fails on a pathspec matching nothing, so check for changes first.
if [[ -z "$(git status --porcelain --untracked-files=all -- "$pathspec")" ]]; then
  echo "no changes"
  exit 0
fi

git add -A -- "$pathspec"

if git diff --cached --quiet -- "$pathspec"; then
  echo "no changes"
  exit 0
fi

git -c user.name="$BOT_NAME" -c user.email="$BOT_EMAIL" \
  commit --quiet -m "$COMMIT_MESSAGE"

push() {
  git push origin "HEAD:refs/heads/${TARGET_BRANCH}"
}

if ! push; then
  echo "push rejected; rebasing onto origin/${TARGET_BRANCH} and retrying" >&2
  if [[ "$(git rev-parse --is-shallow-repository)" == "true" ]]; then
    git fetch --unshallow origin
  fi
  if ! git -c user.name="$BOT_NAME" -c user.email="$BOT_EMAIL" \
      pull --rebase --autostash origin "$TARGET_BRANCH" || ! push; then
    echo "error: could not push obfuscated outputs to '${TARGET_BRANCH}'." >&2
    echo "Check branch protection rules (the bot must be allowed to push), or set 'commit: false' and commit the outputs yourself." >&2
    exit 1
  fi
fi

sha="$(git rev-parse HEAD)"

if [[ -n "${GITHUB_TOKEN:-}" && -z "${ACT+x}" ]]; then
  : "${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required to set a commit status}"
  context_json="${STATUS_CONTEXT//\\/\\\\}"
  context_json="${context_json//\"/\\\"}"
  curl -fsS -X POST \
    -H "Authorization: Bearer ${GITHUB_TOKEN}" \
    -H "Accept: application/vnd.github+json" \
    -H "X-GitHub-Api-Version: 2022-11-28" \
    "${GITHUB_API_URL}/repos/${GITHUB_REPOSITORY}/statuses/${sha}" \
    -d "{\"state\":\"success\",\"context\":\"${context_json}\",\"description\":\"Obfuscated outputs are up to date\"}" \
    >/dev/null
else
  echo "skipping commit status"
fi

echo "$sha"
