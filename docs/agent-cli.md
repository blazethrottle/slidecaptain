# 에이전트용 CLI 계약과 deck.json 형식 (2026-12-17, mailbox #396 1~2단계)

웹앱과 이 CLI 는 같은 엔진(`slidecaptain.export.exporter.export_deck_data`)을 부르는 두 입구다. CLI 경로는 로컬 서버와 Claude, ChatGPT 구독 로그인 없이 돈다. 모든 명령은 `backend` 폴더에서 `.venv/bin/python -m slidecaptain ...` (Windows `.venv\Scripts\python.exe -m slidecaptain ...`)로 부른다.

## 1. 명령

| 명령 | 하는 일 |
|---|---|
| `quality <deck.json> [--json]` | AI 호출 없이 사전 점검. `--json` 이 없으면 기존처럼 품질 보고(QualityReport) JSON 만 낸다 |
| `export <deck.json> [--out DIR] [--final] [--preview] [--json]` | 새 버전 PPTX(`<제목>_v001.pptx`), `.quality.json`, `.provenance.json` 을 만든다 |
| `schema` | deck.json 의 JSON Schema 를 표준 출력에 낸다(`backend/slidecaptain/schemas/deck.schema.json` 과 같다) |

- `--json`: 표준 출력에 JSON 한 개만 낸다(사람용 문구와 표준 오류 출력 없음). 성공과 실패 모두 같은 봉투다.
- `--preview`: PPTX 를 게시한 뒤 `<내보낸 이름>.preview/` 폴더에 `slide-01.png`... `review.html`, `preview.json` 을 만든다.
- 기존 호출(`export <deck>`, `export <deck> --out DIR`, `quality <deck>`)의 출력과 종료 코드는 바꾸지 않았다(기존 `tests/test_cli.py` 와 특성화 시험 `tests/test_cli_characterization.py`).

## 2. 종료 코드 (2026-12-17 실측, `tests/test_agent_cli.py` 가 고정)

| 명령 | 코드 | reason (`--json`) | 뜻 |
|---|---|---|---|
| export | 0 | `exported` | PPTX 를 만들었다. 미리보기가 실패해도 0 이고 `preview.status` 로 알린다 |
| export | 1 | `deck_not_found` | deck.json 경로가 없다 |
| export | 1 | `deck_invalid_json` | JSON 문법 오류. 출력 폴더를 만들지 않는다 |
| export | 1 | `deck_invalid` | 필수 칸 누락 등 형식 오류. `errors[].loc` 이 칸 위치(예: `meta.title`). 출력 폴더를 만들지 않는다 |
| export | 1 | `export_blocked` | 슬라이드 0장, 또는 `--final`(완성본 검수 미구현이라 늘 거절). `quality` 에 이유 |
| export | 1 | `out_not_directory` | `--out` 이 파일이다 |
| export | 1 | `deck_unsupported_format` | 프로젝트 폴더의 형식 기록이 더 새 판이거나 읽을 수 없다 |
| export | 1 | `io_error` | 쓰기 실패, 다른 내보내기가 잠금 중 등 |
| quality | 2 | `not_final` | 점검을 마쳤고 완성본 제출 조건은 아직 아니다. 완성본 검수가 미구현이라 **지금은 정상 덱도 늘 2** 다 |
| quality | 0 | `final_allowed` | 완성본 제출 가능(현재 코드에서는 나오지 않음) |
| quality | 1 | `deck_not_found`, `deck_invalid_json`, `deck_invalid`, `io_error`, `deck_unsupported_format` | 점검을 하지 못했다 |

- export 는 2 를 쓰지 않는다. quality 의 2 는 「초안 내보내기 금지」가 아니라 「완성본 아님」이다. 초안 export 를 막는 것은 슬라이드 0장뿐이다(그때 export 는 1, `export_blocked`).
- 에이전트는 quality 0 을 기다리지 말고 `quality.draft_export_allowed` 와 `checks[].status == "failed"` 를 본다.

## 3. `--json` 결과 봉투

```json
{
  "result_version": 1,
  "command": "export",
  "ok": true,
  "exit_code": 0,
  "reason": "exported",
  "message": "...",
  "outputs": {"pptx": ".../제목_v001.pptx", "quality": "....quality.json", "provenance": "....provenance.json"},
  "quality": {"status": "draft", "slide_count": 6, "draft_export_allowed": true, "final_export_allowed": false,
              "input_fingerprint": "...", "artifact_sha256": "...",
              "checks": [{"name": "layout_capacity", "status": "passed", "evaluated": 6, "failed": 0, "chapter_ids": []}]},
  "preview": {"status": "rendered", "renderer": "LibreOffice 24.2.7.2 (PDF 변환) + pdftoppm, 가로 1600px",
              "reason": null, "pdf_fonts": ["NotoSansKR-Bold", "NotoSansKR-Regular"],
              "folder": ".../제목_v001.preview", "html": ".../review.html", "record": ".../preview.json",
              "slides": [{"number": 1, "chapter_id": "ch01", "title": "...", "template": "cover",
                          "layout_warnings": 0, "failed_checks": [], "image": ".../slide-01.png"}]},
  "errors": []
}
```

- `quality --json` 은 `outputs`, `preview` 가 없고 `quality` 에 품질 보고 전체가 들어간다. `ok` 는 점검을 마쳤으면 true(종료 코드 2 포함).
- `errors` 는 형식 오류일 때 `{"loc": "meta.title", "type": "missing", "message": "Field required"}` 목록이다.

## 4. 미리보기 (Mac, Linux 에이전트)

- 렌더러: LibreOffice(`soffice --headless --convert-to pdf`) 뒤 poppler `pdftoppm -png -scale-to 1600`. Linux 에서는 동봉 Noto Sans KR 을 이 렌더에만 보이게 한다(사용자 폰트 폴더에 설치하지 않음). 사용한 글꼴은 `pdf_fonts` 에 남는다(`pdffonts` 가 있을 때).
- 찾는 순서: 환경 변수 `SLIDECAPTAIN_SOFFICE`(지정하면 그 경로만), `soffice`, `libreoffice`, macOS `/Applications/LibreOffice.app/Contents/MacOS/soffice`.
- 도구가 없거나 실패하면: PPTX 는 그대로 만들고 종료 코드 0, `preview.status = "unavailable"`, `reason` 에 이유. `review.html` 은 「미리보기 없음」으로 만든다. 도구를 설치하고 같은 명령을 다시 부르면 새 버전(v002)과 그 미리보기가 생긴다.
- LibreOffice 그림은 PowerPoint 표시와 다를 수 있다. `review.html` 렌더러 칸에 그렇게 적고, 회사 PC PowerPoint 확인(Windows `render-export`)을 대신하지 않는다.
- 미리보기 폴더는 내보내기 이력에 잡히지 않는다(이력은 `.pptx`, `.quality.json` 이름만 센다).
- 설치: macOS `brew install --cask libreoffice && brew install poppler`, Debian/Ubuntu `apt install libreoffice-impress poppler-utils`.

## 5. deck.json 형식

정본은 모델 코드 `backend/slidecaptain/models/deck.py` 이고, JSON Schema 는 거기서 뽑은 `backend/slidecaptain/schemas/deck.schema.json` 이다(`tests/test_agent_cli.py` 가 둘이 같은지 본다. 모델을 바꾸면 `python -m slidecaptain schema > slidecaptain/schemas/deck.schema.json` 로 다시 만든다).

| 칸 | 필수 | 내용 |
|---|---|---|
| `schema_version` | 아니오(기본 1) | 형식 판 |
| `meta` | 예 | `title`(필수, PPTX 파일 이름에도 쓰임), `report_type`, `audience`, `presenter`(표지 표기), `preset_overrides`(색 등 덮어쓰기) |
| `structure.chapters[]` | 아니오 | 장 목록. `id`, `topic`(장 제목), `conclusion`, `template`, `source_refs` |
| `slides[]` | 아니오(0장이면 export 거절) | `chapter_id`(장 id), `slots`(템플릿별 칸, `slots.template` 이 장의 `template` 과 같아야 함), 선택 `eyebrow`, `subtitle`, `chart`, `text_spans` |

- 템플릿과 `slots`: `cover`(title, subtitle, date), `summary`(conclusion, points), `divider`(section_title), `bullet_box`(bullets, conclusion, footnote), `table`(columns, rows), `compare2`(left, right, conclusion), `callout`, `cards`(2~4개), `process`(3~6단계), `matrix`(3~6줄), `diagram`. 자세한 칸은 스키마의 `$defs`.
- `bullets[].level` 은 0 또는 1.
- 자료 파일(`sources/`)은 deck.json 옆 `sources/` 폴더에서 읽는다.
- **스키마 통과는 필요조건일 뿐이다.** 장 id 참조, 차트는 표 장에만 같은 교차 규칙은 모델 검증기에 있어 JSON Schema 로 표현되지 않는다. 최종 판정은 `quality --json` 이다.
- 저장소의 슬라이드가 있는 덱(`samples/sample_deck.json`, `tests/fixtures/*.json` 의 `deck`)은 모두 스키마를 통과한다(`tests/test_agent_cli.py`).
