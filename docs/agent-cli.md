# 에이전트용 CLI 계약 (slidecaptain-cli-v1, 2026-12-17, mailbox #396 1단계)

에이전트와 스크립트가 로컬 서버와 AI 로그인 없이 `quality`와 `export`를 부르고, 종료 코드와 JSON으로 결과를 읽는 약속입니다.
웹앱과 같은 엔진(`backend/slidecaptain/export/exporter.py`)을 부르며, 같은 deck.json이면 웹앱 내보내기와 PPTX 내용이 같습니다(`backend/tests/test_export_characterization.py`).

실행 위치는 `backend` 폴더, 파이썬은 `.venv/bin/python`(Windows `.venv\Scripts\python.exe`)입니다.

## 명령

```
python -m slidecaptain quality <deck.json> [--json]
python -m slidecaptain export  <deck.json> [--out 폴더] [--final] [--json] [--preview] [--check] [--checker 경로] [--check-mode reading]
python -m slidecaptain check   <pptx> [--checker 경로] [--mode reading] [--json]
```

- `--json`: 표준 출력에 JSON 한 개만 씁니다. 사람이 읽는 안내는 표준 오류로 갑니다. 종료 코드는 `--json`이 없을 때와 같습니다.
- `--preview`: PPTX 옆 `<PPTX 이름>.preview/` 폴더에 장별 PNG(`slide-01.png`…), 검토용 `index.html`, `preview.json`을 만듭니다.
- `--check`: 만든 PPTX에 팀 슬라이드 검사기를 하위 프로세스로 실행합니다. `check`는 이미 있는 PPTX에 같은 검사만 합니다. 자세한 것은 아래 「슬라이드 검사기」.
- `--out`을 빼면 덱 옆 `exports/`에 씁니다. 같은 폴더에 다시 내보내면 `_v002`처럼 새 판으로 쓰고 이전 파일을 덮지 않습니다.
- 덱 옆에 `sources/` 폴더가 있으면 근거 자료로 읽습니다. 프리셋은 기본값에 덱의 `meta.preset_overrides`를 더합니다(웹앱의 전역 프리셋 파일은 읽지 않습니다).
- `--json` 없는 출력과 인자는 종전과 같습니다. `quality`는 지금처럼 점검 결과 JSON을 그대로 출력합니다.

## 종료 코드

| 명령 | 종료 코드 | reason | 뜻 |
|---|---|---|---|
| quality | 0 | `final_export_allowed` | 제출본 조건 충족. 검수 기능이 아직 없어 지금은 나오지 않습니다 |
| quality | 2 | `final_export_not_allowed` | 점검은 끝났고 제출본 조건은 미충족. 지금은 늘 2입니다. 초안 내보내기 가능 여부는 `quality.draft_export_allowed`로 봅니다 |
| quality | 1 | `deck_not_found`, `unsupported_project_format`, `deck_invalid`, `quality_failed` | 점검을 하지 못함 |
| export | 0 | `exported` | PPTX와 점검 기록, 출처 기록을 만듦. 미리보기 실패는 종료 코드를 바꾸지 않습니다 |
| export | 1 | `deck_not_found`, `unsupported_project_format`, `deck_invalid`, `out_not_directory` | 입력 문제. 출력 파일을 만들지 않습니다 |
| export | 1 | `quality_blocked` | 슬라이드 0장, 또는 `--final`인데 제출본 조건 미충족. 출력 파일을 만들지 않습니다. JSON에 `quality`가 있습니다 |
| export | 1 | `export_failed` | 쓰기 실패(권한, 공간, 잠금) |
| export | 3 | `slide_check_failed`, `slide_check_error`, `checker_missing` | `--check`일 때 검사 불통과. PPTX와 기록은 만들어 둡니다 |
| check | 0 | `slide_check_passed` | 검사기 종료 코드 0 |
| check | 3 | `slide_check_failed`, `slide_check_error`, `checker_missing` | 검사기 종료 코드 1, 그 밖의 코드나 실행 실패, 검사기 없음 |
| check | 1 | `pptx_not_found` | 검사할 PPTX가 없음 |
| 둘 다 | 2 | 없음 | 인자 오류(argparse). JSON 없이 사용법만 표준 오류로 나옵니다 |

주의: 종전 동작을 지키느라 `export`의 품질 차단은 2가 아니라 1입니다. 실패 이유는 `reason`으로 가립니다.
`quality`의 2와 인자 오류의 2는 숫자가 같으므로, `--json`을 쓸 때는 표준 출력의 JSON 유무로 가립니다.

## JSON 결과

공통 칸: `contract`(`"slidecaptain-cli-v1"`), `command`, `status`(`"ok"` 또는 종료 코드 1일 때 `"error"`), `exit_code`, `reason`.

- 실패(`status: "error"`): `message`(사람이 읽는 문장), `errors`(`[{"field": "meta.title", "message": "..."}]`, 덱 칸 문제일 때 채움), 품질 차단이면 `quality`.
- `quality` 성공: `quality`(사전 점검 보고, 웹앱의 `.quality.json`과 같은 모양).
- `export` 성공: `pptx`, `quality_path`, `provenance_path`, `slide_count`, `quality`, `preview`(`--preview`가 없으면 `null`).
- `export`의 `slide_check`(`--check`가 없으면 `null`)와 `check`의 `slide_check`: `status`(`passed`, `failed`, `error`, `checker_missing`), `checker`(쓴 경로), `mode`, `checker_exit_code`, `output`(검사기 출력).
- `preview`: `status`(`"rendered"` 또는 `"unavailable"`), `reason`(없음일 때 이유), `renderer`(렌더러와 판), `folder`, `html`, `images`(PNG 경로 목록, 장 순서), `slide_count`.

## 미리보기 렌더러

- Linux와 macOS: LibreOffice(`soffice --headless`)로 PDF를 만든 뒤 poppler의 `pdftoppm`으로 96dpi PNG(1280x720)를 만듭니다. Linux에서는 앱에 든 Noto Sans KR을 임시 글꼴 설정으로 LibreOffice에 알려 줍니다(사용자 글꼴 폴더에 설치하지 않음). macOS LibreOffice는 이 설정을 쓰지 않으므로 Noto Sans KR이 설치돼 있지 않으면 다른 글꼴로 그려질 수 있습니다.
- 도구가 없거나 실패하면 PPTX는 그대로 만들고 `preview.status`를 `"unavailable"`로, 이유를 `reason`과 HTML에 남깁니다. 도구를 설치하고 같은 명령을 다시 실행하면 새 판과 함께 미리보기가 만들어집니다.
- 도구 경로를 바꾸려면 환경 변수 `SLIDECAPTAIN_SOFFICE`, `SLIDECAPTAIN_PDFTOPPM`을 씁니다.
- 이 그림은 LibreOffice 그림이라 PowerPoint와 다를 수 있습니다(예: 숫자와 한글 사이 간격). PowerPoint 판정은 회사 PC의 `render-export`와 사람 검토가 합니다. 어떤 렌더러로 그렸는지는 HTML의 렌더러 칸에 적힙니다.

## 슬라이드 검사기

- 검사기는 이 저장소에 없습니다. 위치는 `--checker` 옵션, 환경 변수 `SLIDECAPTAIN_SLIDE_CHECK`, 기본값 `/workspace/design/tools/slide_check/slide_check.py` 순서로 정합니다.
- 실행 모양: `<파이썬> <검사기> <pptx> --mode <모드>`. 팀 박스에서는 이 기본 호출(`--mode reading`)만 쓰면 됩니다. 검사기가 `.py`가 아니면 직접 실행합니다. 제한 시간은 300초입니다.
- `SLIDECAPTAIN_SLIDE_CHECK_ARGS`는 검사기에 인자를 더 붙여야 할 때만 쓰는 선택 설정입니다. 지금 팀 검사기가 받는 옵션은 `--mode {reading,speaking}`과 `--json`뿐이라 보통은 비워 둡니다.
- 검사기가 없으면 통과로 치지 않고 `checker_missing`(종료 코드 3)으로 실패합니다.
- 내부 표시 목록(외부 표시어, 금지 문구 같은 목록)과 그 내용은 이 공개 저장소에 넣지 않습니다. 팀 검사기가 그 목록을 자기 안의 고정 경로로 읽으므로 이 저장소는 목록 경로를 넘기지 않습니다. 이 저장소에 목록 파일이나 검사기가 추적되지 않는지 `test_slide_check_cli.py`가 확인합니다.
- 검사기 자체는 이 저장소에서 고치지 않습니다.

## 로그인과 네트워크

`quality`, `export`, `--preview`, `check`는 Claude, ChatGPT(Codex) 로그인과 네트워크를 쓰지 않습니다. 빈 홈 폴더와 막힌 프록시에서 돌려 AI 연결 모듈을 불러오지 않는지 `test_cli_contract.py`가 확인합니다. 로그인이 필요한 곳은 웹앱의 AI 생성 경로(`serve`)뿐입니다.
