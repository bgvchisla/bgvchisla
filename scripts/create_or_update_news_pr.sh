#!/usr/bin/env bash
set -euo pipefail

OUTPUT_FILE="${1:?Expected output file}"
COMMIT_MESSAGE="${2:?Expected commit message}"
REPOSITORY="${GITHUB_REPOSITORY:?Missing repository}"
BRANCH="automation/data-update-news-feed"
: "${GH_TOKEN:?Missing GitHub token}"

if [[ "$OUTPUT_FILE" != "news.json" ]]; then
  echo "Refusing unapproved news output: $OUTPUT_FILE" >&2
  exit 2
fi

# Preserve the freshly collected dataset while rebuilding the stable PR branch
# from the latest main. The branch is dedicated exclusively to news.json.
TEMP_NEWS="$(mktemp)"
cp -- "$OUTPUT_FILE" "$TEMP_NEWS"
trap 'rm -f "$TEMP_NEWS"' EXIT

git fetch origin main
REMOTE_SHA="$(git ls-remote origin "refs/heads/$BRANCH" | awk 'NR == 1 {print $1}')"
if [[ -n "$REMOTE_SHA" ]]; then
  git fetch origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
  REMOTE_SHA="$(git rev-parse "refs/remotes/origin/$BRANCH")"
fi

git switch --force-create "$BRANCH" origin/main
cp -- "$TEMP_NEWS" "$OUTPUT_FILE"
git add -- "$OUTPUT_FILE"

OPEN_PR="$(gh pr list --repo "$REPOSITORY" --head "$BRANCH" --state open --limit 1 --json number --jq '.[0].number // empty')"
if git diff --cached --quiet -- "$OUTPUT_FILE"; then
  echo "The freshly collected news data matches main; no publication PR is needed."
  if [[ -n "$OPEN_PR" ]]; then
    gh pr close "$OPEN_PR" --repo "$REPOSITORY" \
      --comment "Затворен автоматично: текущият проверен новинарски поток вече съвпада с main." \
      --delete-branch
  fi
  echo "changed=false" >> "$GITHUB_OUTPUT"
  exit 0
fi

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git commit -m "$COMMIT_MESSAGE"

if [[ -n "$REMOTE_SHA" ]]; then
  git push "--force-with-lease=refs/heads/$BRANCH:$REMOTE_SHA" origin "$BRANCH"
else
  git push --set-upstream origin "$BRANCH"
fi

if [[ -z "$OPEN_PR" ]]; then
  gh pr create --repo "$REPOSITORY" --base main --head "$BRANCH" \
    --title "$COMMIT_MESSAGE" \
    --body "Автоматично обновяване на `news.json` от проверените RSS/Atom и институционални източници.

Тази постоянна заявка се обновява при всяка успешна проверка. Сливането се извършва автоматично само след независим одит, успешни задължителни проверки за точния commit и потвърждение, че клонът е актуален спрямо `main`."
else
  echo "Updated existing news PR #$OPEN_PR with the latest checked dataset."
fi

echo "changed=true" >> "$GITHUB_OUTPUT"
