"""특성화 시험: 에이전트 CLI 계약 작업(mailbox #396) 전 export가 만든 PPTX 내용을 고정한다.

기준 기록 `fixtures/characterization/export-parts.json` 은 main 15207cb 의 코드로
만든 PPTX 의 부품(zip 항목)별 SHA-256 이다. 이 시험은 같은 deck.json 으로
(1) 지금 CLI export, (2) 웹앱 경로(POST /api/projects/{name}/export) 가 만든 PPTX 가
기준과 부품 단위로 같은지 본다.

매번 달라질 수 있어 비교에서 빼는 부품(제외 목록):
- docProps/core.xml : 만든 시각·수정 시각·작성자 같은 문서 속성 칸
"""

import hashlib
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from slidecaptain.__main__ import main
from slidecaptain.models.deck import Deck
from slidecaptain.server.app import create_app
from slidecaptain.storage.file_store import FileProjectStore

ROOT = Path(__file__).resolve().parent
GOLDEN = ROOT / "fixtures" / "characterization" / "export-parts.json"
EXCLUDED_PARTS = {"docProps/core.xml"}


def _cases() -> dict[str, tuple[dict, dict[str, str]]]:
    """이름 → (deck dict, sources). 저장소의 슬라이드가 있는 덱 전부."""
    cases = {"sample_deck": (json.loads((ROOT.parent / "samples" / "sample_deck.json").read_text(encoding="utf-8")), {})}
    for name in ("q2d-numeric-review", "q3b-project"):
        data = json.loads((ROOT / "fixtures" / f"{name}.json").read_text(encoding="utf-8"))
        cases[name] = (data["deck"], data.get("sources") or {})
    return cases


def part_hashes(pptx: Path) -> dict[str, str]:
    with zipfile.ZipFile(pptx) as z:
        return {n: hashlib.sha256(z.read(n)).hexdigest() for n in sorted(z.namelist()) if n not in EXCLUDED_PARTS}


def _write_case(folder: Path, deck: dict, sources: dict[str, str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    deck_path = folder / "deck.json"
    deck_path.write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
    if sources:
        (folder / "sources").mkdir()
        for filename, text in sources.items():
            (folder / "sources" / filename).write_text(text, encoding="utf-8")
    return deck_path


def _cli_export(tmp_path: Path, name: str) -> Path:
    deck, sources = _cases()[name]
    deck_path = _write_case(tmp_path / "cli" / name, deck, sources)
    out = tmp_path / "cli-out" / name
    assert main(["export", str(deck_path), "--out", str(out)]) == 0
    (pptx,) = out.glob("*.pptx")
    return pptx


def _web_export(tmp_path: Path, name: str) -> Path:
    deck, sources = _cases()[name]
    store = FileProjectStore(tmp_path / "projects")
    client = TestClient(create_app(store), headers={"X-Requested-With": "SlideCaptain"})
    store.create_project("p1", title="t")
    for filename, text in sources.items():
        store.write_source("p1", filename, text)
    store.save_deck("p1", Deck.model_validate(deck))
    r = client.post("/api/projects/p1/export")
    assert r.status_code == 200, r.text
    return Path(r.json()["path"])


@pytest.mark.parametrize("name", sorted(_cases()))
def test_cli_export_matches_recorded_baseline(tmp_path, name):
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert part_hashes(_cli_export(tmp_path, name)) == golden[name]


@pytest.mark.parametrize("name", sorted(_cases()))
def test_web_export_matches_cli_export(tmp_path, name):
    assert part_hashes(_web_export(tmp_path, name)) == part_hashes(_cli_export(tmp_path, name))


def test_baseline_covers_every_repository_deck_with_slides():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert set(golden) == set(_cases())
    for name, (deck, _) in _cases().items():
        slides = len(deck["slides"])
        assert slides > 0
        assert sum(1 for part in golden[name] if part.startswith("ppt/slides/slide")) == slides, name


if __name__ == "__main__":  # 기준 기록을 다시 만들 때만 쓴다(사람 확인 뒤).
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        result = {n: part_hashes(_cli_export(Path(d), n)) for n in sorted(_cases())}
    GOLDEN.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {GOLDEN}")
