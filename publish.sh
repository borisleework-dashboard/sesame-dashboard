#!/usr/bin/env bash
# 把 publish/ 嘅內容推送上去（GitHub Pages）。
# 用法：
#   ./publish/publish.sh                  # 只更新本地副本（等同 python3 publish/sync.py）
#   ./publish/publish.sh --remote <url>   # 首次：設定 remote 並推送
#   ./publish/publish.sh --push           # 之後每次：更新 + commit + push
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

python3 sync.py

REMOTE=""
if [[ "${1:-}" == "--remote" ]]; then
  REMOTE="${2:?需要 remote URL，例如 git@github.com:borisleework-dashboard/borisleework-dashboard.github.io.git}"
elif [[ "${1:-}" != "--push" ]]; then
  echo "本地副本已更新；未推送。"
  exit 0
fi

if [[ ! -d .git ]]; then
  git init -q -b main
fi

if [[ -n "$REMOTE" ]]; then
  if git remote get-url origin >/dev/null 2>&1; then
    git remote set-url origin "$REMOTE"
  else
    git remote add origin "$REMOTE"
  fi
fi

if ! git remote get-url origin >/dev/null 2>&1; then
  echo "未設定 remote：先執行 ./publish/publish.sh --remote <repo-url>" >&2
  exit 1
fi

# 首次或新環境：確保有 commit 身分（用 repo 擁有者的 GitHub noreply 身分）
if ! git config user.email >/dev/null 2>&1; then
  git config user.email "362717449+borisleework-dashboard@users.noreply.github.com"
fi
if ! git config user.name >/dev/null 2>&1; then
  git config user.name "borisleework-dashboard"
fi

git add -A
if git diff --cached --quiet; then
  echo "冇變動，無需 commit。"
else
  git commit -q -m "Update dashboards ($(TZ=Asia/Hong_Kong date '+%Y-%m-%d %H:%M HKT'))"
fi
git push -u origin main
echo "已推送：$(git remote get-url origin)"
