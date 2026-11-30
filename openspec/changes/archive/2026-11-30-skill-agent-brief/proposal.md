## Why

Reddit 수집이 2026-11-18부터 매일 실패한다. Reddit이 RSS를 폐지해 되살릴 경로가 없다. 남은 Hacker News는 점수 하한 없이 `Claude Code`를 검색해 잡음이 대부분이었다. 독자가 원하는 것은 화제 순위가 아니라 스킬과 에이전트(서브에이전트, 에이전트 팀) 사용 팁이다.

설계 전문은 `docs/superpowers/specs/2026-11-30-skill-agent-brief-design.md`, 구현 계획은 `docs/superpowers/plans/2026-11-30-skill-agent-brief.md`에 있다.

## What Changes

- **BREAKING** Reddit 글 수집과 Reddit 댓글 보강을 제거한다.
- 소스를 넷으로 바꾼다: Claude Code 변경 기록, 공식 플러그인 마켓플레이스, 커뮤니티 스킬 목록(VoltAgent/awesome-agent-skills), Hacker News(다중 검색어, 20점 이상). 시간 창은 모두 72시간이다.
- **BREAKING** LLM 1차를 주제 묶기에서 통과 판정·섹션 분류·중복 합치기로 바꾼다. 교차 소스 점수, Reddit 슬롯 예약, 상위 8 선택을 섹션별 정렬과 섹션당 5건 상한으로 바꾼다.
- 페이지를 출처별 세 섹션(공식 변경 / 새 스킬 / 커뮤니티 논의)으로 조립한다. LLM 2차는 항목별 요약 JSON만 쓰고 구조·설치 명령·신뢰 정보는 스크립트가 만든다.
- 이미 실은 항목을 gh-pages의 `seen.json`으로 거른다.
- 통과 항목이 0건이어도 수집에 성공한 소스가 있으면 발행한다.

## Capabilities

### New Capabilities

없음.

### Modified Capabilities

- `community-collection`: Reddit 요구사항 삭제, 새 소스 셋 추가, HN 조건 변경, 이미 실은 항목 제외, 원문 보강.
- `topic-ranking`: 주제 묶기·점수·슬롯 예약·상위 8 삭제, 통과 판정·중복 병합·섹션별 정렬·섹션당 상한 추가.
- `brief-publication`: 요약문 작성과 페이지 조립을 항목 단위로 바꾸고, 항목 상세 형식·설치 방법 금지 규칙·seen.json 갱신 추가.
- `daily-automation`: 단계 구성, LLM 출력 검증, 재실행 경로, 발행 여부 판정 갱신.
