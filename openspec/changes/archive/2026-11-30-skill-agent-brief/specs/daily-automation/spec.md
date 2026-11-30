## MODIFIED Requirements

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

수집 앞에는 gh-pages의 `seen.json`을 `seen_prev.json`으로 받아 두는 단계가 있어야 한다(MUST). 발행 단계가 gh-pages의 기존 파일을 모두 지우고 새로 쓰므로 지우기 전 판을 미리 읽어야 한다. 받지 못하면 빈 목록으로 시작한다(MUST).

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
