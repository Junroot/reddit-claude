## REMOVED Requirements

### Requirement: 주제 묶기

**Reason**: 화제 순위 대신 스킬·에이전트 항목의 통과 여부를 가리는 브리프로 바뀌었다. 같은 대상을 합치는 일은 "중복 병합"이 맡는다.

**Migration**: `topics.json` 대신 `judged.json`을 쓴다.

### Requirement: 소스 내 등수 산출

**Reason**: 서로 다른 소스를 한 줄에 세우지 않으므로 소스 간 비교용 등수가 필요 없다.

**Migration**: 섹션 안 정렬은 "섹션별 정렬"이 맡는다.

### Requirement: 주제 점수 계산

**Reason**: 교차 소스 점수를 쓰지 않는다.

**Migration**: 없음.

### Requirement: 주제 정렬 키

**Reason**: 주제 단위 정렬이 사라졌다.

**Migration**: "섹션별 정렬"의 정렬 키를 쓴다.

### Requirement: Reddit 상위권 슬롯 예약

**Reason**: Reddit 소스가 사라졌다.

**Migration**: 없음.

### Requirement: 브리프 주제 수 상한

**Reason**: 상위 8 주제 대신 섹션마다 상한을 둔다.

**Migration**: "섹션당 상한"을 쓴다.

## MODIFIED Requirements

### Requirement: 순위는 결정론적으로 계산한다

시스템은 섹션 배정, 병합 대표 선정, 섹션 안 순서, 상한 적용을 결정론적 계산으로 정해야 한다(SHALL). 순서 결정을 LLM에 위임해서는 안 된다(MUST NOT).

LLM 1차는 통과 여부, 섹션 후보, 병합 대상, 경고 대상만 판정한다. 같은 `items.json`과 같은 판정이면, 판정과 항목의 나열 순서가 달라도 `arranged.json`이 항상 같아야 한다(MUST).

섹션과 항목 순서는 `arranged.json`에서 발행 스크립트가 그대로 조립하므로 LLM 2차가 순서를 바꿀 수 없다.

#### Scenario: 나열 순서를 섞어도 결과가 같다

- **WHEN** 같은 항목과 같은 판정을 순서만 뒤섞어 두 번 정리한다
- **THEN** 두 `arranged.json`이 완전히 같다

## ADDED Requirements

### Requirement: 통과 판정

시스템은 LLM 1차 판정을 다음 규칙으로 해석해야 한다(SHALL).

- 공식 소스(`changelog`, `marketplace`) 항목은 판정과 관계없이 싣고 섹션은 "공식 변경"이다(MUST).
- 커뮤니티 항목(`skill_list`, `hn`) 중 판정이 없는 것은 싣지 않고 `judge.missing`에 센다(MUST).
- 판정의 항목 ID가 `items.json`에 없으면 무시하고 `judge.unknown_refs`에 센다(MUST).
- `reject`와 `already_published`는 싣지 않고 각각 센다(MUST).
- `skill_list` 항목은 "새 스킬"에 싣는다. `hn` 항목이 "새 스킬"로 판정됐지만 원본 저장소 스타를 알 수 없으면 "커뮤니티 논의"로 옮긴다(MUST). 섹션이 비어 있으면 "커뮤니티 논의"로 본다.
- 판정 결함은 실행을 중단시키지 않는다(MUST NOT).

#### Scenario: 공식 항목은 판정 없이 실린다

- **WHEN** 판정 목록이 비어 있고 변경 기록 항목과 마켓플레이스 항목이 있다
- **THEN** 두 항목이 "공식 변경"에 실린다

#### Scenario: 판정이 없는 커뮤니티 항목은 싣지 않는다

- **WHEN** 스킬 목록 항목에 판정이 없다
- **THEN** 그 항목은 실리지 않고 `judge.missing`이 1 늘어난다

#### Scenario: 스타가 없는 스킬은 논의로 간다

- **WHEN** 저장소 스타를 모르는 HN 글이 "새 스킬"로 판정된다
- **THEN** 그 글은 "커뮤니티 논의"에 실린다

### Requirement: 중복 병합

시스템은 판정의 `merge_into`를 따라 같은 대상을 다룬 항목을 한 그룹으로 합쳐야 한다(SHALL). 대상이 없거나, 싣지 않는 항목이거나, 자기 자신이거나, 순환에 속하면 그 지시를 버리고 `judge.invalid_merges`에 센다(MUST). 지시를 버린 항목은 단독으로 실린다(MUST). 어떤 경우에도 실을 항목이 사라져서는 안 된다(MUST NOT).

그룹의 대표는 섹션 순위(공식 변경 > 새 스킬 > 커뮤니티 논의)가 가장 높은 구성원이다. 순위가 같으면 병합 사슬의 뿌리, 뿌리가 그 순위가 아니면 항목 ID가 가장 작은 구성원이다. 나머지 구성원은 대표의 `merged`에 항목 ID 오름차순으로 들어간다.

"커뮤니티 논의"로 실리는 경고 글의 `warns_about`이 가리키는 항목이 실리면, 그 항목이 속한 그룹 대표의 `warned_by`에 경고 글 ID를 넣는다(MUST).

#### Scenario: HN 글이 변경 기록에 합쳐진다

- **WHEN** HN 글이 변경 기록 항목으로 `merge_into`한다
- **THEN** 변경 기록 항목이 "공식 변경"에 실리고 그 `merged`에 HN 글이 들어간다

#### Scenario: 하위 섹션 뿌리에 상위 구성원이 붙으면 상위가 대표

- **WHEN** 스킬 목록 항목이 HN 글로 `merge_into`한다
- **THEN** 대표는 스킬 목록 항목이고 섹션은 "새 스킬"이다

#### Scenario: 잘못된 병합은 단독으로 남는다

- **WHEN** `merge_into`가 자기 자신, 없는 ID, 거절된 항목을 가리키거나 두 항목이 서로를 가리킨다
- **THEN** 각 항목은 단독으로 실리고 `judge.invalid_merges`가 늘어난다

#### Scenario: 경고가 대표에 붙는다

- **WHEN** 경고 글이 병합된 구성원을 가리킨다
- **THEN** 경고 글 ID가 그 그룹 대표의 `warned_by`에 들어간다

### Requirement: 섹션별 정렬

시스템은 섹션 안 대표 항목을 그 섹션 소스의 신호로만 정렬해야 한다(SHALL). 같은 값이면 항목 ID로 가른다(MUST).

| 섹션 | 정렬 |
|---|---|
| 공식 변경 | 마켓플레이스 항목을 이름 오름차순으로 먼저, 그 뒤 변경 기록 항목을 릴리스 최신순·절 안 순번 오름차순 |
| 새 스킬 | 원본 저장소 스타 내림차순 |
| 커뮤니티 논의 | HN 점수 내림차순 |

마켓플레이스 항목을 앞에 두는 것은 신규 플러그인이 한 달에 몇 건뿐이라, 변경 기록과 섞으면 상한에 밀려 72시간 창 내내 빠질 수 있기 때문이다.

#### Scenario: 마켓플레이스가 변경 기록보다 앞선다

- **WHEN** "공식 변경"에 마켓플레이스 항목 둘과 변경 기록 항목 셋이 있다
- **THEN** 마켓플레이스 항목이 이름순으로 먼저 나오고 변경 기록 항목이 최신 릴리스부터 나온다

### Requirement: 섹션당 상한

시스템은 섹션마다 정렬 결과의 앞 5건만 남겨야 한다(SHALL). 잘린 수를 `judge.overflow`에 더한다(MUST).

#### Scenario: 섹션당 5건

- **WHEN** "새 스킬" 대표 항목이 7건이다
- **THEN** 5건만 남고 `judge.overflow`가 2다
