## MODIFIED Requirements

### Requirement: 요약문 작성

시스템은 섹션과 순서가 확정된 항목마다 요약을 작성해야 한다(SHALL). LLM 2차는 `brief.json`에 항목별로 `summary`, `usage`, `shell_or_network`, `risk_note` 네 값만 쓴다(MUST). 섹션 제목, 항목 제목, 순서, 설치 명령, 신뢰 정보 줄, 출처 줄은 쓰지 않는다(MUST NOT).

`summary`는 한국어 2~3문장으로 무엇을 하는지와 어떤 상황에 쓰는지를 서술한다. `shell_or_network`는 `SKILL.md`나 README가 셸 실행이나 외부 전송을 지시하면 `yes`, 읽었는데 없으면 `no`, 재료가 없으면 `unknown`이다. 변경 기록 항목은 언제나 `unknown`이다.

섹션과 항목 순서는 발행 스크립트가 `arranged.json`에서 조립하므로 LLM 2차가 바꿀 수 없다. 요약이 없는 항목도 빠지지 않고 대체 문구로 실린다.

#### Scenario: 섹션과 항목 순서를 지킨다

- **WHEN** `arranged.json`의 "새 스킬"에 항목 A, B가 이 순서로 있다
- **THEN** 요약 입력과 발행 페이지 모두 A, B 순서다

#### Scenario: 요약이 없으면 대체 문구와 건수

- **WHEN** `brief.json`에 어떤 대표 항목의 요약이 없다
- **THEN** 그 항목은 "요약을 만들지 못했다."와 함께 실린다
- **AND** `status.json`의 `publish.missing_summaries`가 1 늘어난다

#### Scenario: 요약 입력에 URL과 시각이 없다

- **WHEN** 요약 입력을 만든다
- **THEN** 입력에는 원문 URL과 게시 시각이 들어 있지 않다

### Requirement: 페이지 조립

시스템은 브리프 페이지를 조립할 때 항목별 요약 문장만 LLM 출력에서 가져오고, 나머지 구성 요소는 기계가 채워야 한다(SHALL).

| 구성 요소 | 출처 |
|---|---|
| 제목 "Claude Code 스킬·에이전트 브리프", 기준 시각 | 스크립트 |
| 수집 상태 배너 | 스크립트 (`status.json`) |
| 섹션 "공식 변경", "새 스킬", "커뮤니티 논의"와 그 순서 | 스크립트 (`arranged.json`) |
| 항목 제목, 설치 명령(마켓플레이스), 신뢰 정보 줄, 출처 줄 | 스크립트 |
| 항목별 요약과 사용법 문장 | LLM |
| 항목 원문 링크와 게시 시각 | 스크립트 (`items.json` 자리표시자 치환) |

빈 섹션은 숨기지 않고 "오늘은 없음"으로 표시한다(MUST). 세 섹션이 모두 비면 맨 위에 "오늘은 통과한 항목이 없다."를 표시한다(MUST).

LLM은 원문 URL과 게시 시각을 직접 써서는 안 된다(MUST NOT). 항목을 가리킬 때는 `[[item:<항목 ID>]]` 자리표시자만 쓰고(MUST), 발행 스크립트가 이를 `items.json`의 원문 URL·제목·게시 시각으로 치환한다(MUST).

발행 스크립트는 치환해 넣는 제3자 유래 문자열(항목 제목, `href`의 URL, 게시 시각 표기)을 HTML 컨텍스트에 맞게 이스케이프해야 한다(MUST). 텍스트 자리에서는 `&`, `<`, `>`를, 속성값 자리에서는 추가로 `"`와 `'`를 엔티티로 바꾸고, `&`를 먼저 치환한다(MUST). 이스케이프는 발행 단계에서만 적용하고 `items.json`에는 원문을 보존한다(MUST). `href`의 URL이 `http://` 또는 `https://`로 시작하지 않으면 링크를 만들지 않고 평문으로 남기며 `publish.unsafe_links`에 센다(MUST).

LLM이 쓴 요약·사용법 조각은 허용 태그 필터를 통과해야 한다(MUST). 허용 태그는 `p`, `ul`, `li`, `blockquote`, `code`이며 `a`와 제목 태그를 넣어서는 안 된다(MUST NOT). 필터는 허용 목록 밖의 태그를 제거하고 통과시키는 태그의 속성을 **전부** 제거하며, 건수를 `publish.filtered_tags`와 `publish.filtered_attrs`에 기록한다(MUST). 자리표시자를 거치지 않은 원시 링크 수를 `publish.raw_links`에, 없는 항목을 가리킨 자리표시자 수를 `publish.unresolved_refs`에 기록한다(MUST). 어느 위반도 발행을 중단시키지 않는다(MUST NOT).

요약 입력에는 누구나 쓸 수 있는 HN 글과 서드파티 `SKILL.md`·README가 들어가므로, 이 필터가 LLM 출력 경로의 유일한 관문이다.

#### Scenario: 섹션 순서가 고정이다

- **WHEN** 세 섹션에 모두 항목이 있다
- **THEN** 페이지에 "공식 변경", "새 스킬", "커뮤니티 논의"가 이 순서로 나온다

#### Scenario: 빈 섹션은 오늘은 없음

- **WHEN** "공식 변경"에만 항목이 있다
- **THEN** 나머지 두 섹션에 "오늘은 없음"이 표시된다

#### Scenario: 전부 비면 통과 항목 없음 문구

- **WHEN** 세 섹션이 모두 비어 있다
- **THEN** 페이지 맨 위에 "오늘은 통과한 항목이 없다."가 표시된다

#### Scenario: LLM 요약의 script는 제거된다

- **WHEN** 요약에 `<script>`와 `<h2>`가 들어 있다
- **THEN** 두 태그가 제거되고 `script`의 내용도 함께 사라진다
- **AND** `publish.filtered_tags`가 2 늘어난다

#### Scenario: 제목에 스크립트 삽입 시도가 들어 있음

- **WHEN** 치환할 항목 제목이 `<img src=x onerror=alert(1)>`를 포함한다
- **THEN** 시스템은 이를 태그가 아니라 문자 그대로 표시한다

#### Scenario: 항목 URL의 스킴이 http/https가 아님

- **WHEN** 치환할 항목의 원문 URL이 `javascript:`로 시작한다
- **THEN** 링크 없는 평문으로 남고 `publish.unsafe_links`가 1 늘어난다

### Requirement: 수집 상태 배너

시스템은 소스별 수집 상태를 페이지에 항상 표시해야 한다(SHALL). 문제가 있을 때만 표시해서는 안 된다(MUST NOT).

배너가 표시하는 소스는 변경 기록, 공식 마켓플레이스, 커뮤니티 스킬 목록, Hacker News 넷으로 한정한다(MUST). 더 이상 수집하지 않는 소스의 행을 표시해서는 안 된다(MUST NOT). 원문 보강에 실패한 요청이 있으면 "원문 보강 부분 실패"를 표시한다.

#### Scenario: 모든 소스 성공

- **WHEN** 네 소스의 수집이 모두 성공한다
- **THEN** 배너에 네 소스가 모두 정상으로 표시된다

#### Scenario: 일부 소스 실패

- **WHEN** 커뮤니티 스킬 목록 수집이 실패한다
- **THEN** 배너에 "커뮤니티 스킬 목록 수집 실패"가 강조되어 표시된다

#### Scenario: 제거된 소스는 배너에 나오지 않는다

- **WHEN** 이어받은 기록에 `sources.reddit` 칸이 있다
- **THEN** 배너에 Reddit 행이 나오지 않는다

#### Scenario: 자리표시자 규약 위반이 있는 날

- **WHEN** `publish.unresolved_refs`, `publish.raw_links`, `publish.unsafe_links` 중 하나가 0이 아니다
- **THEN** 배너에 그 건수가 표시된다

### Requirement: Discord 알림

시스템은 실행 결과를 Discord 웹훅으로 알려야 한다(SHALL). 성공한 날, 통과 항목이 없는 날, 실패한 날 모두 알린다(MUST). 알림 문구는 한국어로 쓴다.

발행에 성공하면 머리말 "📰 **오늘의 Claude Code 스킬·에이전트 브리프**" 아래에 `arranged.json`에서 센 "실은 항목 N건 (공식 a · 새 스킬 b · 논의 c)"을 쓰고, 0건이면 "통과한 항목 없음"을 쓴다(MUST). 소스별 수집 상태와 판정 보정 건수(판정 없음, 없는 항목 참조, 버린 병합 지시)를 함께 쓴다.

#### Scenario: 항목 수 요약

- **WHEN** 공식 2건, 새 스킬 1건, 논의 3건을 발행한다
- **THEN** 알림에 "실은 항목 6건 (공식 2 · 새 스킬 1 · 논의 3)"이 들어간다

#### Scenario: 0건이면 통과 항목 없음

- **WHEN** 통과 항목이 0건인 페이지를 발행한다
- **THEN** 알림에 "통과한 항목 없음"이 들어간다

#### Scenario: 실패한 소스를 적는다

- **WHEN** 공식 마켓플레이스 수집이 실패했으나 발행에는 성공한다
- **THEN** 알림에 그 소스가 수집 실패로 명시된다

#### Scenario: 단계 실패 알림

- **WHEN** 어느 단계에서 오류가 발생해 실행이 중단된다
- **THEN** Discord로 실패가 알려진다

## ADDED Requirements

### Requirement: 항목 상세 형식

시스템은 항목마다 제목, 요약, 설치·적용, 신뢰 정보, 출처를 이 순서로 표시해야 한다(SHALL).

신뢰 정보 줄은 마켓플레이스 항목, 스킬 목록 항목, "새 스킬"에 실린 HN 항목에만 붙인다(MUST). 출처 종류(공식 마켓플레이스 등재 / 커뮤니티 목록 / 개인 저장소), 작성자, 스타 수, 셸 실행·네트워크 전송 판정과 "(자동 판정이며 설치 전 원문 확인)", 경고를 담는다. 경고는 `warned_by`의 글을 링크로 보여 주고, 없으면 "최근 72시간 HN에서 관련 경고를 찾지 못함"이라고 쓴다(MUST). 실제로 검사한 범위보다 넓게 읽히는 "경고 없음"을 써서는 안 된다(MUST NOT).

출처 줄에는 대표와 `merged` 구성원의 원문 링크·게시 시각과 신호(HN 점수, 스타)를 함께 적는다(MUST).

#### Scenario: 경고가 없으면 72시간 문구

- **WHEN** 스킬 목록 항목에 경고 글이 없다
- **THEN** 신뢰 줄에 "최근 72시간 HN에서 관련 경고를 찾지 못함"과 "자동 판정이며 설치 전 원문 확인"이 나온다

#### Scenario: 출처 줄에 병합된 출처가 함께 나온다

- **WHEN** 변경 기록 항목에 HN 글이 병합됐다
- **THEN** 출처 줄에 두 항목의 링크와 HN 점수가 나온다

### Requirement: 설치 방법을 지어내지 않는다

LLM 2차의 `usage`에는 보강 단계가 받은 원문(`materials`)에 적힌 설치·설정·사용 방법만 옮겨야 한다(SHALL). 재료에 없는 명령, 경로, 설정 키를 써서는 안 된다(MUST NOT). 방법이 없으면 빈 문자열이고, 발행 스크립트가 "원문 참고"로 표시한다(MUST).

마켓플레이스 항목의 설치·적용 칸은 LLM 출력과 관계없이 스크립트가 만든 `/plugin install <name>@claude-plugins-official`만 표시한다(MUST).

#### Scenario: 마켓플레이스 설치 명령은 스크립트 값

- **WHEN** 마켓플레이스 항목의 LLM `usage`에 다른 명령이 들어 있다
- **THEN** 페이지에는 스크립트가 만든 설치 명령만 나온다

#### Scenario: 설치 방법이 없으면 원문 참고

- **WHEN** 스킬 항목의 `usage`가 비어 있다
- **THEN** 설치·적용 칸에 "원문 참고"가 나온다

### Requirement: seen.json 갱신

발행할 때 시스템은 이전 `seen.json`에 오늘 실은 대표와 `merged` 구성원 전부를 `{item_id, target_key, title, published_on}`으로 더해 발행 디렉터리에 `seen.json`을 써야 한다(SHALL). 날짜는 KST 기준이다(MUST). 같은 항목 ID는 새 날짜로 바꾸고, 30일이 지난 항목은 지운다(MUST). 발행하지 않는 날에는 쓰지 않는다(MUST).

브리프 본문이 아니라 항목 목록만 남기므로 "과거 브리프를 보관하지 않는다"는 원칙과 충돌하지 않는다.

#### Scenario: 발행하면 seen.json을 쓴다

- **WHEN** UTC 2026-11-29T20:00Z에 대표 1건과 병합 1건을 발행한다
- **THEN** `seen.json`에 두 항목이 `published_on` 2026-11-30으로 들어간다

#### Scenario: 발행하지 않으면 seen.json을 쓰지 않는다

- **WHEN** 모든 소스가 실패해 발행하지 않는다
- **THEN** 발행 디렉터리에 `seen.json`이 생기지 않는다
