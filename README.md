# reddit-claude

Claude Code의 스킬과 에이전트(서브에이전트, 에이전트 팀) 사용 팁은 공식 변경 기록, 공식 플러그인
마켓플레이스, 커뮤니티 스킬 목록, Hacker News에 흩어져 있다. 쓸 만한 스킬을 설치하고 서브에이전트
사용법을 자기 프로젝트에 적용하려면 매일 네 곳을 돌아야 하고, 대부분은 개발과 무관하거나 홍보글이다.

하루 한 번 자동으로 모아 까다로운 통과 조건을 넘은 항목만 세 섹션(공식 변경 / 새 스킬 / 커뮤니티 논의)에
싣는다. 항목마다 무엇을 하는지, 원문에 적힌 설치·적용 방법, 믿어도 되는지(출처 종류, 스타, 셸 실행·외부 전송
여부, 관련 보안 경고), 출처를 붙인다.

**브리프: https://junroot.github.io/reddit-claude/**

주소는 고정이고 매일 덮어쓴다. 과거 브리프는 남기지 않는다. 같은 항목이 며칠 연속 실리지 않도록
이미 실은 항목 목록(`seen.json`, 30일 보관)만 gh-pages에 남긴다.

## 언제 도착하나

한국 시간 **05:40**에 시작해 **05:50~06:00경** 도착한다. 발행되면 Discord로 알린다.
통과 항목이 없는 날과 실행이 실패한 날에도 알린다 — 알림이 없으면 조용한 날과 멈춘 날을 구분할 수 없다.

GitHub Actions 스케줄은 원래 수 분에서 수십 분까지 밀릴 수 있다. 지연 자체는 실패가 아니다.

## 무엇을 모으나

모든 소스의 시간 창은 72시간이다. HN 점수와 저장소 스타는 며칠에 걸쳐 쌓이므로 하루치에 높은 기준을
걸면 이틀째에 기준을 넘는 항목을 놓친다.

| 소스 | 대상 | 통과 조건 | 섹션 |
|---|---|---|---|
| 변경 기록 | `anthropics/claude-code`의 `CHANGELOG.md` + 릴리스 시각 | `Added`/`Changed`/`Improved`로 시작하고 스킬·서브에이전트·에이전트 팀·플러그인·훅을 다루는 줄 | 공식 변경 |
| 공식 마켓플레이스 | `anthropics/claude-plugins-official`의 `marketplace.json` | 창 안 신규 등재 전부(이름 변경 제외) | 공식 변경 |
| 커뮤니티 스킬 목록 | `VoltAgent/awesome-agent-skills` README | 원본 GitHub 저장소 스타 100 이상 + LLM이 개발 워크플로용으로 판정 | 새 스킬 |
| Hacker News | Algolia `search`, 검색어 7개 | 20점 이상 + LLM이 범위 안으로 판정 | 새 스킬 또는 커뮤니티 논의 |

범위는 스킬(슬래시 명령 포함), 서브에이전트, 에이전트 팀, 플러그인, 훅이다. `CLAUDE.md`, MCP, 출력
스타일은 다루지 않는다. 섹션마다 최대 5건이고, 섹션 안은 그 섹션 소스의 신호(스타, HN 점수)로만 정렬한다.

## 어떻게 도나

```
 [1] collect     스크립트   네 소스 수집, 스크립트 통과 조건 적용, seen 제외  → items.json, status.json
 [2] judge       LLM 1차    커뮤니티 항목 통과 판정·섹션 분류·중복 합치기      → judged.json
 [3] arrange     스크립트   섹션별 정렬, 섹션당 5건 상한                        → arranged.json
 [4] enrich      스크립트   요약 재료(문서·SKILL.md·README·HN 댓글) 수집        → materials.json
 [5] summarize   LLM 2차    항목별 요약과 사용법                                → brief.json
 [6] publish     스크립트   페이지 조립, seen.json 갱신                          → gh-pages
```

**판단만 LLM이 하고 수집·정렬·상한·설치 명령·발행은 스크립트가 한다.** 왜 이 항목이 실렸는지 규칙으로
설명할 수 있어야 하기 때문이다. 1차 LLM은 통과 여부만 판정하고 순위를 매기지 않으며, 2차 LLM은 확정된
섹션 위에서 항목별 문장만 쓴다. 섹션 구조, 설치 명령, 신뢰 정보 줄은 발행 스크립트가 만든다.
**설치·적용 방법은 보강 단계가 받은 원문에 있는 것만 싣는다.** 원문에 없으면 "원문 참고"라고 쓴다.

수집·정리·보강·발행 스크립트는 Python 3 표준 라이브러리만 쓴다. 이 경로에는 의존성 설치
단계가 없어 패키지 저장소 장애가 실패 원인에서 빠진다.

## 실행하기

```bash
# 전체 파이프라인 (Actions에서 수동 실행)
gh workflow run brief.yml

# 요약 단계부터 다시 (이전 실행의 산출물을 재사용한다)
gh workflow run brief.yml -f from_run_id=<이전 실행 ID>
```

두 번째 형태는 요약 문장만 다시 쓰고 싶을 때 쓴다. 수집과 1차 판정을 다시 하면 결과가 달라지고
구독 한도를 더 쓴다.

스크립트를 따로 돌릴 수도 있다.

```bash
mkdir -p work && echo '{"version": 1, "entries": []}' > work/seen_prev.json
export GITHUB_TOKEN=$(gh auth token)   # 공개 저장소 조회 한도를 올린다
python3 scripts/collect.py --work work
python3 scripts/llm_input.py judge --work work
# (여기서 LLM이 prompts/judge.md를 따라 work/judged.json을 만든다)
python3 scripts/validate_judged.py --work work
python3 scripts/arrange.py --work work
python3 scripts/enrich.py --work work
python3 scripts/llm_input.py summarize --work work
# (여기서 LLM이 prompts/summarize.md를 따라 work/brief.json을 만든다)
python3 scripts/publish.py --work work
```

## 테스트

```bash
python3 -m unittest discover -s tests
```

의존성이 없으므로 설치할 것이 없다.

## 필요한 시크릿

| 이름 | 용도 |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | Actions에서 LLM 실행 (구독 인증) |
| `DISCORD_WEBHOOK_URL` | 발행 및 실패 알림 |
| `GITHUB_TOKEN` | 공개 저장소 조회, gh-pages 발행 (Actions 기본 제공) |

### 토큰 갱신

`CLAUDE_CODE_OAUTH_TOKEN`은 **만료된다.** 만료되면 LLM 단계가 실패하고 브리프가 멈춘다.
감지 수단은 Discord 실패 알림뿐이다.

```bash
claude setup-token          # 로컬에서 실행. 토큰은 한 번만 표시된다
```

발급한 값을 저장소 시크릿 `CLAUDE_CODE_OAUTH_TOKEN`에 바로 교체한다.

토큰은 발급한 개인 계정에 묶이므로 그 계정의 구독 한도를 함께 쓴다. 같은 계정으로 Claude를
많이 쓴 날은 새벽 실행이 한도에 걸릴 수 있다.

## 설계 문서

| 문서 | 내용 |
|---|---|
| `openspec/specs/` | 네 능력의 현재 요구사항과 시나리오 |
| `docs/superpowers/specs/2026-11-30-skill-agent-brief-design.md` | 스킬·에이전트 브리프로 바꾼 이유와 설계 |
| `docs/superpowers/plans/2026-11-30-skill-agent-brief.md` | 그 구현 계획 |
| `openspec/changes/add-daily-community-brief/` | 최초 파이프라인의 설계(결정 D1~D14). 실행 골격은 지금도 이 결정을 따른다 |
| `openspec/changes/archive/` | 이후 변경 기록 |
