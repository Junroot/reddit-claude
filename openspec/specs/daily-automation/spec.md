## Purpose

GitHub Actions 스케줄 실행, Claude 구독 인증, 부분 실패 처리와 재실행 경로를 규정한다.
## Requirements
### Requirement: 일간 스케줄 실행

시스템은 GitHub Actions 스케줄로 하루 1회 실행되어야 한다(SHALL). 상시 가동 서버를 두어서는 안 된다(MUST NOT).

실행 시각은 UTC 20:40, 한국 시간 05:40이다. 전체 실행에 15~20분이 걸리므로 브리프는 한국 시간 06:00경 도착한다. cron 시각은 발행 시각이 아니라 시작 시각이다.

정각을 피한 것은 GitHub Actions 스케줄이 정각에 몰려 지연이 커지기 때문이다.

#### Scenario: 스케줄 실행

- **WHEN** UTC 20:40이 된다
- **THEN** 브리프 워크플로가 시작된다

#### Scenario: 스케줄 지연

- **WHEN** GitHub Actions가 스케줄 실행을 수십 분 지연시킨다
- **THEN** 워크플로는 지연된 시각에 정상 수행된다
- **AND** 지연 자체를 실패로 취급하지 않는다

### Requirement: 파이프라인 단계 구성

시스템은 다음 여섯 단계를 순서대로 수행해야 한다(SHALL). 각 단계는 산출물을 파일로 남겨야 한다(MUST).

| 단계 | 수행 주체 | 산출물 |
|---|---|---|
| 수집 | 스크립트 | `items.json`, `status.json` |
| 통과 판정 | LLM | `judged.json` |
| 섹션 정리 | 스크립트 | `arranged.json` |
| 원문 보강 | 스크립트 | `materials.json` |
| 요약 작성 | LLM | `brief.json` |
| 발행 | 스크립트 | 발행된 페이지, `seen.json`, Discord 알림 |

수집 앞에는 gh-pages의 `seen.json`을 `seen_prev.json`으로 받아 두는 단계가 있어야 한다(MUST). 발행 단계가 gh-pages의 기존 파일을 모두 지우고 새로 쓰므로 지우기 전 판을 미리 읽어야 한다. gh-pages 브랜치나 파일이 없으면 빈 목록으로 시작하고(MUST), 가져오기 자체가 실패하면 실행을 멈춘다(MUST). 실패를 첫 실행으로 보면 30일치 기록이 오늘 실은 항목만으로 조용히 덮어써진다.

`judged.json`은 LLM 원본 출력으로 보존하며 덮어써서는 안 된다(MUST NOT). 판정 해석·병합·정렬·상한은 섹션 정리 단계가 `arranged.json` 하나에 담는다(MUST). 원문 보강은 `arranged.json`의 대표 항목만 대상으로 한다(MUST).

단계 사이의 값 전달은 파일로만 한다. 파일이 남아야 재실행 경로가 성립한다.

#### Scenario: 단계별 산출물 생성

- **WHEN** 각 단계가 성공적으로 끝난다
- **THEN** 해당 단계의 산출물 파일이 작업 디렉터리에 존재한다

#### Scenario: 판단과 실행의 분리

- **WHEN** 파이프라인이 수행된다
- **THEN** 수집, 정렬, 상한, 설치 명령 생성, 발행은 스크립트가 수행한다
- **AND** 통과 판정과 요약 작성만 LLM이 수행한다

#### Scenario: 첫 실행에는 빈 seen으로 시작한다

- **WHEN** gh-pages에 `seen.json`이 없다
- **THEN** 시스템은 빈 목록으로 `seen_prev.json`을 만들고 수집을 진행한다

#### Scenario: gh-pages를 가져오지 못하면 멈춘다

- **WHEN** gh-pages 조회가 네트워크나 인증 오류로 실패한다
- **THEN** 시스템은 실행을 멈추고 Discord로 실패를 알린다
- **AND** gh-pages의 `seen.json`을 덮어쓰지 않는다

### Requirement: 발행 여부 판정

시스템은 수집에 성공한 소스가 하나라도 있으면 발행해야 한다(SHALL). 통과 항목이 0건이어도 발행한다(MUST). 모든 소스가 실패한 경우에만 발행하지 않는다(MUST).

발행을 거르면 고정 주소에 어제 페이지가 그대로 남아 독자가 그것을 오늘 브리프로 읽게 된다. 빈 날에도 발행하고 알리는 것은, 알림이 없으면 조용한 날과 멈춘 날을 구분할 수 없기 때문이다.

판정은 현재 수집 대상 소스의 `collected` 값만 근거로 해야 한다(MUST). 이전 실행에서 이어받은 기록에 남은, 더 이상 수집하지 않는 소스의 칸을 근거로 삼아서는 안 된다(MUST NOT).

#### Scenario: 한 소스만 성공

- **WHEN** 네 소스 중 Hacker News만 성공한다
- **THEN** 시스템은 브리프를 발행한다
- **AND** 실패한 소스를 페이지와 Discord 알림에 명시한다

#### Scenario: 성공했으나 전부 0건이어도 발행한다

- **WHEN** 네 소스가 모두 성공했지만 남은 항목이 0건이다
- **THEN** 시스템은 "오늘은 통과한 항목이 없다." 페이지를 발행한다

#### Scenario: 모든 소스 실패

- **WHEN** 네 소스의 수집이 모두 실패한다
- **THEN** 시스템은 발행하지 않고 기존 페이지와 `seen.json`을 변경하지 않는다
- **AND** Discord로 실패를 알린다

#### Scenario: 보강 실패는 발행을 막지 않음

- **WHEN** 수집은 성공했으나 원문 보강이 모두 실패한다
- **THEN** 시스템은 브리프를 정상 발행한다

### Requirement: LLM 출력 검증

시스템은 LLM 1차의 `judged.json`을 섹션 정리로 넘기기 전에 형식을 검증해야 한다(SHALL). 형식 검증에 실패하면 그 단계에서 실행을 중단한다(MUST).

중단 대상은 형식 붕괴로 한정한다(MUST): 유효한 JSON이 아님, 최상위가 객체가 아님, `decisions`가 배열이 아님, 원소가 객체가 아님, `item_id`가 문자열이 아님, `decision`이 `accept`·`reject`·`already_published` 밖임, `section`이 `skills`·`discussion`·null 밖임, `merge_into`가 문자열·null 밖임, `warns_about`이 문자열 배열이 아님, 같은 `item_id`의 판정이 두 번 나옴. `warns_about`이 빠졌으면 빈 배열로 본다.

판단의 결함(빠진 판정, 없는 항목 ID, 이상한 병합 지시)은 결정론적으로 복구할 수 있으므로 실행을 중단시켜서는 안 된다(MUST NOT). 섹션 정리 단계가 보정하고 건수를 `status.json`의 `judge`에 기록한다(MUST).

LLM 2차의 `brief.json`은 형식 검증으로 실행을 중단하지 않는다. 없거나 깨졌으면 모든 항목을 요약 없이 발행하고, 요약 조각은 발행 단계의 허용 태그 필터를 거친다(MUST).

#### Scenario: 판정 출력이 깨짐

- **WHEN** `judged.json`이 유효한 JSON이 아니다
- **THEN** 시스템은 해당 단계에서 실행을 중단하고 Discord로 실패를 알린다

#### Scenario: item_id가 중복이면 실패

- **WHEN** 같은 `item_id`의 판정이 두 번 나온다
- **THEN** 형식 검증이 실패한다

#### Scenario: 판정이 빠진 항목은 중단 사유가 아니다

- **WHEN** 커뮤니티 항목 하나에 판정이 없다
- **THEN** 실행이 계속되고 `judge.missing`이 1 늘어난다

### Requirement: 재실행 경로

시스템은 이전 실행의 산출물을 재사용해 요약 단계부터 다시 실행할 수 있어야 한다(SHALL). 이를 위해 매 실행의 중간 산출물을 Actions artifact로 업로드한다(MUST).

요약 문장이 마음에 들지 않는다는 이유로 수집과 판정을 다시 하면 결과가 달라지고 구독 한도를 쓴다. 재실행은 이전 실행의 `seen_prev.json`을 그대로 쓴다(MUST).

#### Scenario: 산출물 업로드

- **WHEN** 실행이 끝난다
- **THEN** 작업 디렉터리의 산출물이 artifact로 업로드된다

#### Scenario: 요약부터 재실행

- **WHEN** 이전 실행 ID를 입력으로 지정해 수동 실행한다
- **THEN** 시스템은 해당 실행의 artifact를 내려받는다
- **AND** seen 받기, 수집, 통과 판정, 섹션 정리, 원문 보강을 건너뛰고 요약 단계부터 수행한다

#### Scenario: 전체 재실행

- **WHEN** 이전 실행 ID 없이 수동 실행한다
- **THEN** 시스템은 스케줄 실행과 동일하게 seen 받기부터 수행한다

### Requirement: 구독 인증 기반 LLM 실행

시스템은 Claude 구독 인증으로 LLM을 실행해야 한다(SHALL). 별도 API 과금이 발생하는 인증 수단을 사용해서는 안 된다(MUST NOT).

주제 묶기와 요약문 작성 단계는 `anthropics/claude-code-action`으로 실행해야 한다(SHALL). 인증은 저장소 시크릿 `CLAUDE_CODE_OAUTH_TOKEN`에 담긴 구독 OAuth 토큰을 액션의 `claude_code_oauth_token` 입력으로 넘겨 수행한다(SHALL). API 키 입력(`anthropic_api_key`)을 사용해서는 안 된다(MUST NOT).

구독 인증 토큰은 만료된다. 만료를 감지할 수단은 실패 알림뿐이다. 토큰은 발급한 개인 계정에 묶이므로 그 계정의 구독 한도를 공유한다.

#### Scenario: 정상 인증

- **WHEN** 유효한 구독 OAuth 토큰이 `CLAUDE_CODE_OAUTH_TOKEN` 시크릿에 등록되어 있다
- **THEN** LLM 단계가 정상 수행된다
- **AND** 호출당 API 과금이 발생하지 않는다

#### Scenario: 구독 한도 소진

- **WHEN** 실행 시각에 토큰이 묶인 계정의 구독 한도가 이미 소진되어 LLM 단계가 실패한다
- **THEN** 시스템은 실행을 중단하고 Discord로 실패를 알린다
- **AND** 실행이 조용히 종료되지 않는다

#### Scenario: 토큰 만료

- **WHEN** 구독 인증 토큰이 만료되어 LLM 단계가 실패한다
- **THEN** 시스템은 실행을 중단하고 Discord로 실패를 알린다
- **AND** 실행이 조용히 종료되지 않는다

### Requirement: 스케줄 비활성화 방지

시스템은 공개 저장소의 스케줄 워크플로가 활동 부재로 자동 비활성화되지 않도록 해야 한다(SHALL).

과거 브리프를 저장소에 남기지 않으므로 평소 커밋이 발생하지 않는다. 발행을 브랜치 push로 수행하면 매일 커밋이 생겨 이 문제가 해소된다.

#### Scenario: 발행이 저장소 활동을 만듦

- **WHEN** 브리프를 발행한다
- **THEN** 발행 대상 브랜치에 커밋이 생성된다

#### Scenario: 발행하지 않는 날

- **WHEN** 두 소스가 모두 실패해 발행하지 않는다
- **THEN** 커밋이 생성되지 않는다
- **AND** 이런 날이 연속되면 스케줄 비활성화 위험이 생기므로 실패 알림으로 대응한다

### Requirement: 외부 의존 최소화

시스템의 수집·순위 계산·발행 스크립트는 GitHub Actions 러너에 기본 설치된 도구만으로 동작해야 한다(SHALL). 이 세 단계를 위한 패키지 설치 단계를 두지 않는다(MUST NOT).

스크립트 경로에 의존성 설치가 없으면 이 경로의 실행 실패 원인에서 패키지 저장소 장애와 버전 충돌이 빠진다.

주제 묶기와 요약문 작성 단계에서 Claude를 실행하는 도구(`anthropics/claude-code-action`)는 이 제약의 예외이며 설치를 허용한다(MAY). 러너 기본 이미지에 포함되지 않으므로 설치 없이 실행할 방법이 없다. 다만 액션 참조를 커밋 SHA로 고정해야 한다(MUST). 부동 태그(`@v1`, `@main`, `@latest`)를 사용해서는 안 된다(MUST NOT).

버전을 고정해도 패키지 저장소 장애 자체는 막지 못한다. 그날은 브리프가 발행되지 않고 실패 알림만 나간다.

#### Scenario: 스크립트 실행

- **WHEN** 수집, 순위 계산, 발행 스크립트가 실행된다
- **THEN** Python 3 표준 라이브러리 외의 패키지를 요구하지 않는다

#### Scenario: 워크플로 구성

- **WHEN** 워크플로가 실행된다
- **THEN** 수집, 순위 계산, 발행 단계를 위한 패키지 설치 단계가 포함되지 않는다

#### Scenario: LLM 실행 도구 버전 고정

- **WHEN** 워크플로가 `anthropics/claude-code-action`을 참조한다
- **THEN** 참조가 커밋 SHA로 고정되어 있다
- **AND** `@v1`, `@main`, `@latest` 같은 부동 태그를 사용하지 않는다

#### Scenario: LLM 실행 도구 설치 실패

- **WHEN** LLM 실행 도구의 설치가 저장소 장애로 실패한다
- **THEN** 시스템은 그날 브리프를 발행하지 않고 Discord로 실패를 알린다
- **AND** 실행이 조용히 종료되지 않는다

