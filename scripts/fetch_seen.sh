#!/usr/bin/env bash
# gh-pages의 seen.json을 <work>/seen_prev.json으로 받는다.
#
# 브랜치나 파일이 없는 것(첫 실행)과 가져오기 실패(네트워크·인증 오류)를 가른다.
# 앞의 경우는 빈 목록으로 시작하고, 뒤의 경우는 실패로 끝낸다. 실패를 첫 실행으로
# 보면 발행 단계가 30일치 기록을 오늘 실은 항목만으로 덮어쓰고, 그 사실이 어디에도
# 드러나지 않는다. 실패하면 job이 멈추고 Discord 실패 알림이 나간다.
#
# 사용법: fetch_seen.sh WORK_DIR   (저장소 작업 트리 안에서 실행)
set -euo pipefail

work=${1:?usage: fetch_seen.sh WORK_DIR}
out="$work/seen_prev.json"
empty='{"version": 1, "entries": []}'

set +e
git ls-remote --exit-code --heads origin gh-pages >/dev/null
rc=$?
set -e

if [ "$rc" -eq 2 ]; then
  mkdir -p "$work"
  echo "$empty" > "$out"
  echo "gh-pages 브랜치가 없어 빈 목록으로 시작한다"
  exit 0
fi
if [ "$rc" -ne 0 ]; then
  echo "::error::gh-pages를 조회하지 못했다 (git ls-remote 종료 코드 $rc). seen.json을 덮어쓰지 않도록 멈춘다" >&2
  exit 1
fi

git fetch -q --depth=1 origin gh-pages
mkdir -p "$work"
if git cat-file -e FETCH_HEAD:seen.json 2>/dev/null; then
  git show FETCH_HEAD:seen.json > "$out"
  echo "seen.json을 받았다"
else
  echo "$empty" > "$out"
  echo "gh-pages에 seen.json이 없어 빈 목록으로 시작한다"
fi
