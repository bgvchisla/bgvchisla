#!/usr/bin/env bash
set -euo pipefail

REPOSITORY="${GITHUB_REPOSITORY:?Missing repository}"
: "${GH_TOKEN:?Missing GitHub token}"
BRANCH="automation/rss-feed"
PR_TITLE="Refresh RSS feed"

git fetch origin main
REMOTE_SHA="$(git ls-remote origin "refs/heads/$BRANCH" | awk 'NR == 1 {print $1}')"
if [[ -n "$REMOTE_SHA" ]]; then
  git fetch origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
  REMOTE_SHA="$(git rev-parse "refs/remotes/origin/$BRANCH")"
fi

# Always rebuild from the latest main so the feed cannot be based on stale data.
git switch --force-create "$BRANCH" origin/main
python scripts/generate_rss.py
python scripts/generate_rss.py --check
git add -- feed.xml

OPEN_PR="$(gh pr list --repo "$REPOSITORY" --head "$BRANCH" --state open --limit 1 --json number --jq '.[0].number // empty')"
if [[ -n "$REMOTE_SHA" && -n "$OPEN_PR" ]]; then
  REMOTE_FEED_SHA="$(git rev-parse "refs/remotes/origin/$BRANCH:feed.xml" 2>/dev/null || true)"
  GENERATED_FEED_SHA="$(git hash-object feed.xml)"
  MAIN_SHA="$(git rev-parse origin/main)"
  REMOTE_BASE="$(git merge-base origin/main "refs/remotes/origin/$BRANCH")"
  if [[ "$REMOTE_FEED_SHA" == "$GENERATED_FEED_SHA" && "$REMOTE_BASE" == "$MAIN_SHA" ]]; then
    echo "The existing RSS PR already contains the current feed and is based on latest main."
    exit 0
  fi
fi
if git diff --cached --quiet -- feed.xml; then
  echo "The generated RSS feed already matches main."
  if [[ -n "$OPEN_PR" ]]; then
    gh pr close "$OPEN_PR" --repo "$REPOSITORY" \
      --comment "Затворен автоматично: feed.xml вече съвпада с актуалните източници в main." \
      --delete-branch
  elif [[ -n "$REMOTE_SHA" ]]; then
    git push origin --delete "$BRANCH"
  fi
  exit 0
fi

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git commit -m "Refresh generated RSS feed"

if [[ -n "$REMOTE_SHA" ]]; then
  git push "--force-with-lease=refs/heads/$BRANCH:$REMOTE_SHA" origin "$BRANCH"
else
  git push --set-upstream origin "$BRANCH"
fi

if [[ -z "$OPEN_PR" ]]; then
  gh pr create --repo "$REPOSITORY" --base main --head "$BRANCH" \
    --title "$PR_TITLE" \
    --body "Автоматично генериран RSS 2.0 фийд от актуалните news.json, analizi/articles.json и meta описанията на анализите. Променя се само feed.xml. PR се слива автоматично единствено след успешни задължителни проверки за точния commit и потвърждение, че branch е актуален спрямо main."
else
  echo "Updated existing RSS PR #$OPEN_PR."
fi
