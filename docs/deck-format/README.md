# deck.json 형식 (2026-12-17, mailbox #396 2단계)

deck.json은 보고 슬라이드 한 벌의 내용입니다. 좌표와 글자 크기는 넣지 않습니다. 배치는 엔진이 계산합니다.

- 기계용 정본: [`deck.schema.json`](./deck.schema.json) (JSON Schema 2020-12). `backend/scripts/dump_deck_schema.py`가 모델 코드 `backend/slidecaptain/models/deck.py`에서 뽑습니다. 손으로 고치지 않습니다.
- 견본: [`backend/samples/sample_deck.json`](../../backend/samples/sample_deck.json) (6장: 표지, 요약, 간지, 글머리 상자, 표, 2단 비교).
- 저장소의 샘플 덱 5개가 이 스키마를 통과하는지 `backend/tests/test_deck_json_schema.py`가 확인합니다.

## 스키마 통과와 앱 판정의 차이

스키마는 필요조건입니다. 스키마로 표현하지 못하는 규칙이 몇 개 더 있으므로, 마지막 판정은 `python -m slidecaptain quality <deck.json> --json`입니다. 이 명령이 `reason: "deck_invalid"`를 내면 `errors[].field`가 문제 칸입니다. 스키마 밖의 규칙 예:

- 표(`table`)의 각 행 칸 수는 열 수와 같아야 하고, 칸 안에 줄바꿈을 넣을 수 없습니다.
- `schema_version`은 1~3만 읽습니다. 4 이상은 더 새 앱이 쓴 덱이라 거절합니다. 새로 쓸 때는 1을 씁니다(앱이 내용에 맞춰 정합니다).
- `slides[].chapter_id`는 `structure.chapters[].id` 가운데 하나여야 합니다.

## 맨 위 칸

| 칸 | 필수 | 뜻 |
|---|---|---|
| `schema_version` | 아니요 (기본 1) | 형식 판 |
| `meta` | 예 | 덱 정보. `title`(필수, 파일 이름에도 씀), `presenter`(표지에 적는 보고자), `report_type`, `audience`(문체 기준, 문서에 적지 않음), `preset_overrides`(색, 글꼴 크기 덮어쓰기) |
| `structure` | 아니요 | `chapters`: 장 목록. 장마다 `id`, `topic`(본문 장의 제목), `template`, `conclusion` |
| `slides` | 아니요 | 장마다 하나. `chapter_id`와 `slots`(틀별 내용) |
| `document_review` | 아니요 | 앱이 쓰는 검토 기록. 에이전트는 비워 둡니다 |

장 순서는 `structure.chapters` 순서입니다. `slides` 배열 순서는 결과에 영향이 없습니다.
본문 장의 제목은 `slots`가 아니라 `chapters[].topic`에서 옵니다. 표지는 `slots.title`, 간지는 `slots.section_title`이 제목입니다.

## 틀(template)별 slots

| template | 필수 칸 | 선택 칸 |
|---|---|---|
| `cover` 표지 | `title` | `subtitle`, `date` |
| `summary` 요약 | `conclusion` | `points`(글머리 목록) |
| `bullet_box` 글머리 상자 | `conclusion` | `bullets`, `footnote` |
| `table` 표 | `columns`, `rows` | `footnote` |
| `compare2` 2단 비교 | `left`, `right`(각각 `heading`, `bullets`), `conclusion` | |
| `divider` 간지 | `section_title` | `section_no` |
| `callout` 강조 띠 | `text` | `tone`(색 역할 이름) |
| `cards` 카드 | `cards`(각각 `heading`, 선택 `badge`, `bullets`, `tail`, `emphasis`) | |
| `process` 단계 | `steps`(각각 `heading`, 선택 `subtitle`, `notes`) | |
| `matrix` 분류표 | `rows`(각각 `category`, 선택 `primary`, `items`) | |
| `diagram` 도식 | `diagram` | `footnote` |

글머리 한 줄은 `{"text": "...", "level": 0}`입니다. `level`은 0 또는 1입니다.
도식, 차트, 근거 연결 같은 세부 모양은 `deck.schema.json`의 `$defs`를 봅니다.

## 근거 자료

덱 옆에 `sources/` 폴더가 있으면 그 안의 글 파일을 근거 자료로 읽습니다(수치 대조, 도식 근거). 없어도 내보낼 수 있습니다.
