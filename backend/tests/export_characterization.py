"""내보내기 특성화 기준 기록 (mailbox #396 1단계 작업 1).

같은 deck.json으로 만든 PPTX의 내용이 CLI 계약과 미리보기 작업 전과 같은지 비교한다. 비교 단위는 PPTX 안의
부품(XML 등 zip 항목)이고, 부품마다 바이트 SHA-256을 기록한다.

비교에서 빼는 부품 (매번 달라질 수 있는 값):
- docProps/core.xml: 작성 시각, 수정 시각, 작성자 같은 문서 속성. 2026-12-17 Linux 실측에서는 두 번 내보내도 같았지만
  python-pptx와 실행 환경에 따라 시각이 들어갈 수 있어 뺀다.
- docProps/app.xml: 앱 이름과 판 같은 문서 속성.

기준을 다시 뜨는 때: 엔진(템플릿, 배치, 쓰기)을 의도해서 바꾼 PR이 병합된 뒤 그 결과를 새 기준으로 삼을 때만이다.
`backend` 폴더에서 `.venv/bin/python scripts/record_export_characterization.py`로 다시 뜨고, 바뀐 부품 목록을
PR 본문에 적는다. 이 시험을 통과시키려고 기준을 다시 뜨지 않는다.
"""

import hashlib
import io
import json
import zipfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
GOLDEN = Path(__file__).resolve().parent / "fixtures" / "export-characterization.json"
EXCLUDED_PARTS = ("docProps/core.xml", "docProps/app.xml")

# 저장소 안의 샘플 덱. 슬라이드가 0장인 q2a, q2b, q2c 덱은 내보내기가 거절되므로 특성화 대상이 아니다
# (거절 동작은 test_cli_contract.py가 고정한다).
# sample_deck은 기준을 뜬 때(main 15207cb)의 samples/sample_deck.json을 그대로 얼린 사본이다. 2026-12-17 슬라이드
# 검사기 기준에 맞춰 samples/sample_deck.json의 문구를 고쳤으므로(mailbox #396 CEO 박스 검증), 엔진 불변 비교는
# 이 사본으로 한다.
CASES = {
    "sample_deck": (BACKEND / "tests" / "fixtures" / "export-characterization-sample.json", None),
    "q3b_project": (BACKEND / "tests" / "fixtures" / "q3b-project.json", "deck"),
}


def part_digests(pptx: bytes | Path) -> dict[str, str]:
    data = pptx.read_bytes() if isinstance(pptx, Path) else pptx
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: hashlib.sha256(archive.read(name)).hexdigest()
                for name in sorted(archive.namelist()) if name not in EXCLUDED_PARTS}


def case_input(case: str) -> tuple[dict, dict[str, str]]:
    """(덱 JSON 객체, 자료 파일 이름 -> 본문)."""
    path, key = CASES[case]
    raw = json.loads(path.read_text(encoding="utf-8"))
    if key is None:
        return raw, {}
    return raw[key], dict(raw.get("sources") or {})


def write_case(case: str, folder: Path) -> Path:
    """CLI가 읽는 모양(덱 옆 sources 폴더)으로 사례를 펼친다."""
    deck, sources = case_input(case)
    folder.mkdir(parents=True, exist_ok=True)
    if sources:
        (folder / "sources").mkdir()
        for name, text in sources.items():
            (folder / "sources" / name).write_text(text, encoding="utf-8")
    deck_path = folder / "deck.json"
    deck_path.write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
    return deck_path


def load_golden() -> dict[str, dict[str, str]]:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))["cases"]


def diff(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    names = sorted(set(expected) | set(actual))
    return [name for name in names if expected.get(name) != actual.get(name)]
