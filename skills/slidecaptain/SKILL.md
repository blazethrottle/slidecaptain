---
name: slidecaptain
description: deck.json 으로 편집 가능한 보고서 PPTX 와 장별 PNG, 검토용 HTML 을 만들고, 사전 점검과 슬라이드 검사기 결과를 확인한 뒤 사람 검토를 요청할 때 쓴다. 로컬 서버와 AI 구독 로그인이 필요 없다.
---

# SlideCaptain 보고서 PPTX 만들기 (초안, mailbox #396)

계약의 정본은 저장소 `docs/agent-cli.md` 다. 이 파일은 부르는 순서만 적는다. 통과 판정은 사람이 한다. 에이전트가 점수를 매겨 완료로 치지 않는다.

## 준비 (한 번)

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -e .
# 미리보기용: macOS  brew install --cask libreoffice && brew install poppler
#             Linux  apt install libreoffice-impress poppler-utils
```

## 순서

1. **deck.json 작성.** 형식은 `.venv/bin/python -m slidecaptain schema` 와 `docs/agent-cli.md` 5절. 견본 `backend/samples/sample_deck.json` 을 복사해 고치는 것이 가장 안전하다. 자료 파일은 deck.json 옆 `sources/` 에 둔다. 회사 자료를 공개 저장소에 넣지 않는다.
2. **사전 점검.**
   ```bash
   .venv/bin/python -m slidecaptain quality path/to/deck.json --json
   ```
   - 종료 코드 1: `reason` 과 `errors[].loc` 을 보고 deck.json 을 고친 뒤 다시 부른다.
   - 종료 코드 2: 정상이다(완성본 검수 미구현이라 늘 2). `quality.checks` 에서 `status == "failed"` 인 항목과 `chapter_ids` 를 고친다.
3. **내보내기와 미리보기.**
   ```bash
   .venv/bin/python -m slidecaptain export path/to/deck.json --out OUT_DIR --preview --json
   ```
   - 종료 코드 0 이면 `outputs.pptx` 가 결과다. 1 이면 `reason` 을 본다.
   - `preview.status` 가 `unavailable` 이면 `preview.reason` 을 사람에게 그대로 전하고 PPTX 로 계속한다. 도구 설치 뒤 같은 명령을 다시 부르면 새 버전과 미리보기가 생긴다.
   - `preview.reason` 에 대체 글꼴 안내가 있으면 사람에게 알린다(글자 폭이 다를 수 있음).
   - PNG 를 직접 열어 겹침, 잘림, 빈 장이 없는지 눈으로 본다. 이상이 보이면 deck.json 을 고쳐 다시 내보낸다.
4. **슬라이드 검사기.** 검사기는 팀 공용 박스에만 있다.
   ```bash
   python3 /workspace/design/tools/slide_check/slide_check.py OUT_DIR/<제목>_v00N.pptx --mode reading ; echo "exit=$?"
   ```
   - 0 통과, 1 실패, 2 사용 오류. 경로가 없는 환경이면 검사기를 복사하거나 흉내 내지 말고 「검사기 실행 필요」와 PPTX 경로를 보고한다.
5. **사람 검토 요청.** 아래를 한 번에 보낸다: PPTX 경로, `review.html` 경로, 렌더러(`preview.renderer`, PowerPoint 표시와 다를 수 있음), quality 실패 항목, 검사기 종료 코드(또는 「검사기 실행 필요」). 회사 PC PowerPoint 확인은 사람이 따로 한다.

## 하지 않는 것

- `--final` 로 완성본을 주장하지 않는다(지금은 늘 거절된다).
- 생성 성공, 테스트 개수, quality 결과를 보고서 품질 통과로 바꿔 말하지 않는다.
- 기존 내보내기 파일을 지우거나 덮어쓰지 않는다(새 버전이 생긴다).
