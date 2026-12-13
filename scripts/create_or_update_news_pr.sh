#!/usr/bin/env bash
set -euo pipefail

OUTPUT_FILE="${1:?Expected output file}"
COMMIT_MESSAGE="${2:?Expected commit message}"
REPOSITORY="${GITHUB_REPOSITORY:?Missing repository}"
BRANCH="automation/data-update-news-feed"
: "${GH_TOKEN:?Missing GitHub token}"

if [[ "$OUTPUT_FILE" != "news.json" || ! -s "feed.xml" ]]; then
  echo "Expected news.json plus a generated, non-empty feed.xml." >&2
  exit 2
fi

# Preserve both files while rebuilding the stable PR branch from latest main.
# News and RSS are one atomic publication unit and may never drift apart.
TEMP_DIR="$(mktemp -d)"
cp -- news.json "$TEMP_DIR/news.json"
cp -- feed.xml "$TEMP_DIR/feed.xml"
trap 'rm -rf "$TEMP_DIR"' EXIT

git fetch origin main
REMOTE_SHA="$(git ls-remote origin "refs/heads/$BRANCH" | awk 'NR == 1 {print $1}')"
if [[ -n "$REMOTE_SHA" ]]; then
  git fetch origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
  REMOTE_SHA="$(git rev-parse "refs/remotes/origin/$BRANCH")"
fi

git switch --force-create "$BRANCH" origin/main
cp -- "$TEMP_DIR/news.json" news.json
cp -- "$TEMP_DIR/feed.xml" feed.xml
git add -- news.json feed.xml

OPEN_PR="$(gh pr list --repo "$REPOSITORY" --head "$BRANCH" --state open --limit 1 --json number --jq '.[0].number // empty')"
if git diff --cached --quiet -- news.json feed.xml; then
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
    --body "Атомарно обновяване на news.json и feed.xml от проверените RSS/Atom и институционални източници.

news.json и feed.xml се генерират от един и същ snapshot и се обновяват заедно при всяка успешна проверка. Сливането се извършва автоматично само след независим одит, успешни задължителни проверки за точния commit и потвърждение, че клонът е актуален спрямо main."
else
  echo "Updated existing news PR #$OPEN_PR with the latest checked dataset."
fi

echo "changed=true" >> "$GITHUB_OUTPUT"
