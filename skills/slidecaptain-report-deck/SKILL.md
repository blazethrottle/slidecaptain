---
name: slidecaptain-report-deck
description: deck.json으로 편집 가능한 보고서 PPTX와 장별 PNG, 검토용 HTML을 만들고 사전 점검과 사람 검토 요청까지 이어 갈 때 쓴다. SlideCaptain 저장소의 CLI를 로그인, 서버 없이 부른다.
---

# SlideCaptain 보고서 덱 만들기

SlideCaptain 엔진으로 deck.json에서 PPTX를 만든다. 배치(좌표, 글자 크기)는 엔진이 계산하므로 에이전트는 내용만 쓴다.
명령과 결과의 계약은 저장소의 `docs/agent-cli.md`, deck.json 형식은 `docs/deck-format/README.md`가 정본이다.

## 준비 (한 번)

`backend` 폴더에서 가상 환경을 만들고 설치한다.

```
python3 -m venv .venv && .venv/bin/pip install -e .
```

미리보기 그림이 필요하면 LibreOffice와 poppler(`pdftoppm`)를 설치한다. 없어도 PPTX는 만들어진다.

## 순서

1. **deck.json 쓰기.** `docs/deck-format/README.md`의 틀(template)별 칸을 따른다. 견본은 `backend/samples/sample_deck.json`이다.
   - 덱 하나는 폴더 하나에 둔다. 근거 자료가 있으면 그 폴더의 `sources/`에 글 파일로 둔다.
   - 회사 자료 원문, 비밀값, 개인정보를 저장소에 커밋하지 않는다. 작업 폴더는 저장소 밖에 둔다.
2. **형식과 사전 점검.** `python -m slidecaptain quality <deck.json> --json`
   - 종료 코드 1이면 `reason`과 `errors[].field`를 보고 deck.json을 고친 뒤 다시 돈다.
   - 종료 코드 2는 정상이다(제출본 검수 기능이 아직 없어 늘 2). `quality.draft_export_allowed`가 `true`인지, `checks` 가운데 `status: "failed"`가 있는지 본다. 실패 항목의 `chapter_ids`가 고칠 장이다.
3. **내보내기와 미리보기.** `python -m slidecaptain export <deck.json> --out <출력 폴더> --json --preview`
   - 종료 코드 0이면 `pptx`, `preview.html`, `preview.images` 경로를 기록한다.
   - `preview.status`가 `"unavailable"`이면 `preview.reason`을 그대로 보고한다. 미리보기 없이 PPTX만 넘겨도 된다.
   - 같은 폴더에 다시 내보내면 새 판(`_v002`)이 생긴다. 이전 판을 지우지 않는다.
4. **그림 확인.** `preview.images`의 PNG를 열어 글자 넘침, 겹침, 빈 장이 없는지 본다. 이 그림은 LibreOffice 그림이라 PowerPoint와 다를 수 있다. 문제가 보이면 1로 돌아가 내용을 줄이거나 장을 나눈다. 배치 수치를 deck.json에 넣어 맞추려 하지 않는다.
5. **슬라이드 검사기.** `export`에 `--check`를 붙이거나, 이미 만든 PPTX에 `python -m slidecaptain check <pptx> --json`을 실행한다. 검사기 위치는 `SLIDECAPTAIN_SLIDE_CHECK`(기본 `/workspace/design/tools/slide_check/slide_check.py`), 호출은 기본(`--mode reading`)으로 충분하다. 내부 목록은 검사기가 스스로 읽으므로 따로 넘기지 않는다(`SLIDECAPTAIN_SLIDE_CHECK_ARGS`는 보통 비워 둔다). 종료 코드 0만 통과다. `checker_missing`이면 통과로 보고하지 말고 「검사기 없음」과 PPTX 경로를 보고한다. 검사기와 내부 목록은 고치지도 저장소에 복사하지도 않는다.
6. **사람 검토 요청.** 통과 판정은 사람이 한다. PPTX 경로, 검토용 HTML 경로, 사전 점검 요약(실패 항목), 렌더러, 검사기 결과를 보고하고 검토를 요청한다. 에이전트가 스스로 점수를 매겨 완료로 치지 않는다.

## 하지 말 것

- 생성 성공이나 종료 코드 0을 제출 승인으로 보고하지 않는다.
- `--final`로 제출본을 만들려 하지 않는다(검수 기능이 없어 거절된다).
- 웹앱 서버(`serve`)를 띄우거나 AI 로그인을 요구하지 않는다. 이 순서에는 필요 없다.
