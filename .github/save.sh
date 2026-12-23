#!/usr/bin/env bash
# Commit the bot's own files and push, also when somebody pushed meanwhile.
# Losing posted.json means the next run may post the same menu twice.
set -u
git config user.name "github-actions[bot]"
git config user.email "github-actions[bot]@users.noreply.github.com"
mkdir -p site/data
for f in posted.json history.json status.json site/data; do
  if [ -e "$f" ]; then git add "$f"; fi
done
git diff --staged --quiet || git commit -q -m "Update item history [skip ci]" || exit 1
for wait in 0 5 20; do
  sleep "$wait"
  git push -q && exit 0
  # In a rebase "theirs" is this run's commit: only the bot writes these files.
  git pull -q --rebase -X theirs || git rebase --abort
done
echo "::warning::could not save to GitHub"
exit 1
