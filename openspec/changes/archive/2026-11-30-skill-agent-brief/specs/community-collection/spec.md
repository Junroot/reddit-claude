## REMOVED Requirements

### Requirement: Reddit 글 수집

**Reason**: Reddit이 2026-11-13에 RSS를 폐지해 2026-11-18부터 수집이 매일 HTTP 404로 실패한다. 공개 Data API도 2027년 3월에 닫히고 `.json` 엔드포인트는 403을 준다. 되살릴 경로가 없다.

**Migration**: 없음. `top?t=day` 요청, 48시간 창, 피드 순서 등수, `filtered` 기록이 함께 사라진다. `status.json`의 `sources.reddit` 칸은 정규화로 제거된다.

### Requirement: Reddit 댓글 보강 수집

**Reason**: Reddit 수집이 사라져 보강 대상이 없다. 요약 재료는 "원문 보강 수집" 요구사항이 대신한다.

**Migration**: `comments.json` 대신 `materials.json`을 쓴다.

## MODIFIED Requirements

### Requirement: Hacker News 수집

시스템은 Hacker News Algolia의 관련도순 `search` 엔드포인트로 스토리를 수집해야 한다(SHALL). `search_by_date`를 써서는 안 된다(MUST NOT). 조건은 `tags=story`, `numericFilters=created_at_i>=<창 시작>,points>=20`이다(MUST).

검색어는 `Claude Code`, `skill`, `skills`, `subagent`, `subagents`, `agent teams`, `Claude Code hooks` 일곱 개이며 검색어마다 요청을 하나씩 보낸다(MUST). 결과는 `objectID`로 중복을 제거하고 처음 나온 순서를 지킨다(MUST). 한 요청이라도 실패하면 Hacker News 수집 전체를 실패로 기록한다(MUST). 일부 검색어만 빠진 결과를 정상 수집으로 기록하면 그날 HN이 조용했던 것처럼 보인다.

글이 GitHub 저장소를 가리키면 시스템은 그 저장소의 스타 수를 조회해 신호에 남겨야 한다(SHALL). 조회가 실패하면 스타를 비워 두고 수집을 계속한다(MUST).

#### Scenario: 정상 수집

- **WHEN** 수집 단계가 일곱 검색어로 Algolia 검색을 수행하고 결과를 받는다
- **THEN** 시스템은 중복을 뺀 각 항목의 ID, 제목, HN 스레드 URL, 작성자, 게시 시각, `points`, `num_comments`, 외부 URL을 추출한다

#### Scenario: 검색 URL에 점수 하한이 있다

- **WHEN** 검색 요청 URL을 만든다
- **THEN** 경로는 `/api/v1/search`이고 `numericFilters`에 `points>=20`이 들어 있다

#### Scenario: 저장소를 가리키면 대상 키가 저장소

- **WHEN** 글의 외부 URL이 `https://github.com/Foo/Bar`다
- **THEN** 항목의 대상 키는 `foo/bar`다

#### Scenario: 검색 한 번이라도 실패하면 소스 실패

- **WHEN** 일곱 요청 중 하나가 실패한다
- **THEN** 시스템은 Hacker News 수집을 실패로 기록하고 나머지 소스를 계속 진행한다

### Requirement: 공통 항목 스키마 정규화

시스템은 네 소스의 수집 결과를 하나의 공통 항목 스키마로 변환해 `items.json`에 저장해야 한다(SHALL). 소스별 원시 신호는 별도 필드에 보존한다(MUST).

수집 대상 소스는 `changelog`, `marketplace`, `skill_list`, `hn` 넷이다(MUST). 이 목록에 없는 소스 구분값을 항목에 부여해서는 안 된다(MUST NOT).

모든 항목은 같은 대상을 가리키는 키 `target_key`를 가져야 한다(MUST). 스킬·플러그인은 원본 GitHub 저장소(`owner/repo`, 소문자)이고, 변경 기록 항목은 항목 ID를 그대로 쓴다. 게시 시각을 알 수 없는 소스(`marketplace`, `skill_list`)는 `published_at`을 비우고 `published_raw`에 "72시간 이내 등재"를 넣는다(MUST).

#### Scenario: 네 소스가 같은 구조로 변환됨

- **WHEN** 네 소스의 수집이 끝난다
- **THEN** 모든 항목이 소스 구분, 고유 ID, 제목, 원문 URL, 작성자, 게시 시각, 본문, 대상 키, 소스별 원시 신호 필드를 갖는다

#### Scenario: 원문 보존

- **WHEN** 항목의 본문이 길다
- **THEN** 시스템은 `items.json`에 본문을 자르지 않고 온전히 저장한다
- **AND** 본문 길이 제한은 LLM 입력을 만드는 시점에만 적용한다

### Requirement: 수집 결과 기록

시스템은 각 소스의 수집 결과를 `status.json`에 소스 단위로 기록해야 한다(SHALL). 소스마다 수집 성공 여부(`collected`), 남은 항목 수(`items`), 스크립트 통과 조건에 걸려 제외한 수(`filtered`), 이미 실어 제외한 수(`already_seen`)를 남긴다(MUST).

소스 안 개별 요청(스타 조회 등)의 실패는 그 항목만 빼고 소스는 성공으로 남긴다(MUST). 요청 단위 기록은 `enrich` 절에만 남긴다.

`status.json`의 소스 목록은 네 소스로 한정해야 한다(MUST). 이전 실행에서 이어받은 기록에 이 목록 밖의 소스 칸이 들어 있으면 제거하고, 소스 칸 안의 필드도 현재 스키마에 맞춰야 한다(MUST).

#### Scenario: 한 소스가 실패해도 나머지는 수집된다

- **WHEN** 공식 마켓플레이스 수집이 예외로 끝나고 나머지 세 소스는 성공한다
- **THEN** 마켓플레이스 칸은 `collected`가 거짓이고 나머지 셋은 참이다

#### Scenario: 성공했으나 0건인 날과 실패한 날이 구별된다

- **WHEN** 변경 기록은 실패하고 Hacker News는 성공했지만 0건이다
- **THEN** 두 칸의 항목 수는 모두 0이지만 `collected` 값이 다르다

#### Scenario: 이어받은 기록에 옛 reddit 칸이 들어 있음

- **WHEN** 재실행이 읽은 `status.json`에 `sources.reddit` 칸이 남아 있다
- **THEN** 시스템은 해당 칸을 제거한 뒤 기록을 이어 쓴다
- **AND** 발행 여부 판정이 그 칸을 근거로 쓰지 않는다

## ADDED Requirements

### Requirement: 변경 기록 수집

시스템은 `anthropics/claude-code`의 `CHANGELOG.md`와 Releases API로 72시간 창 안에 나온 릴리스의 항목을 수집해야 한다(SHALL). 릴리스 시각은 Releases API의 `published_at`을 쓴다(MUST).

항목 줄은 두 조건을 모두 만족할 때만 통과한다(MUST). 동사가 `Added`, `Changed`, `Improved` 중 하나로 시작하고, 주제 정규식 `\b(skills?|sub-?agents?|agent teams?|plugins?|hooks?)\b|/agents\b`(대소문자 무시)에 걸려야 한다. `agent` 하나로 걸러서는 안 된다(MUST NOT). 통과하지 못한 줄 수는 `filtered`에 남긴다.

항목 ID는 `cl_<버전>_<절 안 순번>`이다. 걸린 키워드로 관련 공식 문서 페이지(`skills`, `sub-agents`, `agent-teams`, `plugins/overview`, `hooks`)를 정해 신호에 남긴다(MUST).

#### Scenario: Fixed는 통과하지 않는다

- **WHEN** 항목 줄이 "Fixed a skill failing to load"다
- **THEN** 시스템은 그 줄을 수집하지 않는다

#### Scenario: Agent Platform은 주제로 걸리지 않는다

- **WHEN** 항목 줄이 "Changed routing on Google Cloud's Agent Platform"이다
- **THEN** 시스템은 그 줄을 수집하지 않는다

#### Scenario: 훅과 스킬이 함께 걸린다

- **WHEN** 항목 줄이 스킬과 훅을 함께 다룬다
- **THEN** 문서 페이지는 `skills`, `hooks` 순서로 붙는다

#### Scenario: 절이 없는 릴리스는 건너뛴다

- **WHEN** 창 안에 릴리스 `v2.1.333`이 있지만 변경 기록에 그 버전 절이 아직 없다
- **THEN** 시스템은 예외 없이 그 릴리스를 건너뛰고 수집을 성공으로 기록한다

### Requirement: 공식 마켓플레이스 수집

시스템은 `anthropics/claude-plugins-official`의 `.claude-plugin/marketplace.json`에서 72시간 창 안에 새로 등재된 플러그인을 수집해야 한다(SHALL). 창 시작 직전에 그 파일을 바꾼 커밋의 판과 현재 판을 플러그인 이름으로 비교한다(MUST). 기준 커밋이 없으면 신규 0건으로 본다.

`renames`에 따라 이름만 바뀐 플러그인은 신규로 보지 않는다(MUST). 설치 명령은 스크립트가 `/plugin install <name>@claude-plugins-official` 형식으로 만든다(MUST).

#### Scenario: 이름 변경은 신규가 아니다

- **WHEN** 이전 판에 `sap-fiori-mcp-server`가 있고 현재 판에 `sap-ux-fiori-tools`와 `renames: {"sap-fiori-mcp-server": "sap-ux-fiori-tools"}`가 있다
- **THEN** 신규 플러그인은 0건이다

#### Scenario: 설치 명령은 스크립트가 만든다

- **WHEN** 신규 플러그인 `c`가 수집된다
- **THEN** 항목 신호의 설치 명령은 `/plugin install c@claude-plugins-official`이다

### Requirement: 커뮤니티 스킬 목록 수집

시스템은 `VoltAgent/awesome-agent-skills` README의 `- **[owner/name](url)** - 설명` 줄을 창 시작 직전 커밋의 README와 비교해 새로 생긴 항목을 수집해야 한다(SHALL). 원본 GitHub 저장소를 확인할 수 있고 스타가 100 이상인 항목만 남긴다(MUST). GitHub이 아닌 URL, 스타 조회 실패, 스타 미달은 `filtered`에 센다.

#### Scenario: 스타 미달은 제외

- **WHEN** 신규 항목의 원본 저장소 스타가 99다
- **THEN** 그 항목은 수집되지 않고 `filtered`가 1 늘어난다

#### Scenario: 스타 조회 한 건이 실패해도 소스는 성공

- **WHEN** 신규 2건 중 1건의 저장소 조회가 HTTP 403으로 실패한다
- **THEN** 나머지 1건은 수집되고 소스는 수집 성공으로 기록된다

### Requirement: 이미 실은 항목 제외

시스템은 이전 브리프에 실은 항목 목록(`seen.json`)을 읽어, 항목 ID나 대상 키가 목록에 있는 항목을 수집 결과에서 빼야 한다(SHALL). 뺀 수를 소스 칸의 `already_seen`에 기록한다(MUST). 파일이 없거나 깨졌으면 빈 목록으로 본다(MUST).

#### Scenario: 이미 실은 항목은 빠지고 건수가 남는다

- **WHEN** `seen.json`에 `sk_a/b`가 있고 오늘 스킬 목록에서 같은 ID가 수집된다
- **THEN** 그 항목은 `items.json`에 없고 `already_seen`이 1이다

#### Scenario: 대상 키로도 빠진다

- **WHEN** `seen.json`에 대상 키 `foo/bar`가 있고 오늘 HN 글이 같은 저장소를 가리킨다
- **THEN** 그 HN 글은 `items.json`에 없다

#### Scenario: seen 파일이 없어도 수집한다

- **WHEN** 첫 실행이라 `seen_prev.json`이 없다
- **THEN** 시스템은 빈 목록으로 보고 수집을 정상 진행한다

### Requirement: 원문 보강 수집

시스템은 섹션에 실릴 대표 항목마다 요약 재료가 될 원문을 받아 `materials.json`에 남겨야 한다(SHALL). 요청은 실행당 40건으로 제한한다(MUST).

| 소스 | 받는 것 |
|---|---|
| 변경 기록 | 관련 공식 문서 `https://code.claude.com/docs/en/<page>.md`에서 키워드가 든 절만, 6,000자 이내 |
| 마켓플레이스 | 플러그인 README |
| 스킬 목록 | `SKILL.md`. 받지 못하면 저장소 README |
| Hacker News | Algolia `items` API의 상위 댓글 8개. 글이 저장소를 가리키면 그 README |

보강 실패는 진행을 막지 않는다(MUST). 요청·성공·실패 수를 `status.json`의 `enrich`에 기록한다.

#### Scenario: 실패해도 계속한다

- **WHEN** 첫 요청이 실패하고 둘째 요청이 성공한다
- **THEN** 둘째 결과가 `materials.json`에 남고 `enrich.failed`가 1이다

#### Scenario: 요청 상한

- **WHEN** 계획된 요청이 60건이다
- **THEN** 시스템은 앞의 40건만 보낸다

#### Scenario: SKILL.md가 없으면 저장소 README로

- **WHEN** 스킬의 `SKILL.md` 요청이 실패한다
- **THEN** 시스템은 같은 저장소의 README를 요청한다
