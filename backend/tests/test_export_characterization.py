"""내보내기 특성화 시험 (mailbox #396 1단계 작업 1, 완료 조건 「슬라이드 내용 차이 0건」).

기준(tests/fixtures/export-characterization.json)은 CLI 계약과 미리보기 작업 전 main(15207cb)의 export로 떴다.
뺀 부품과 기준을 다시 뜨는 절차는 tests/export_characterization.py 머리말에 있다.
"""

import json
from pathlib import Path

import pytest

from export_characterization import CASES, case_input, diff, load_golden, part_digests, write_case
from slidecaptain.__main__ import main
from slidecaptain.models.deck import Deck


@pytest.mark.parametrize("case", sorted(CASES))
def test_cli_export_matches_recorded_baseline(case, tmp_path, capsys):
    deck_path = write_case(case, tmp_path / case)
    assert main(["export", str(deck_path), "--out", str(tmp_path / "out")]) == 0
    capsys.readouterr()
    [pptx] = (tmp_path / "out").glob("*.pptx")
    changed = diff(load_golden()[case], part_digests(pptx))
    assert changed == [], f"{case}: 기준과 다른 부품 {changed}"


@pytest.mark.parametrize("case", sorted(CASES))
def test_cli_json_export_matches_recorded_baseline(case, tmp_path, capsys):
    deck_path = write_case(case, tmp_path / case)
    assert main(["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    changed = diff(load_golden()[case], part_digests(Path(result["pptx"])))
    assert changed == [], f"{case}: 기준과 다른 부품 {changed}"


@pytest.mark.parametrize("case", sorted(CASES))
def test_web_export_route_matches_cli_export(case, tmp_path, store, client, capsys):
    deck_json, sources = case_input(case)
    store.create_project("p1")
    store.save_deck("p1", Deck.model_validate(deck_json))
    for name, text in sources.items():
        store.write_source("p1", name, text)
    response = client.post("/api/projects/p1/export")
    assert response.status_code == 200, response.text
    web = part_digests(Path(response.json()["path"]))

    deck_path = write_case(case, tmp_path / "cli")
    assert main(["export", str(deck_path), "--out", str(tmp_path / "cli-out")]) == 0
    capsys.readouterr()
    [pptx] = (tmp_path / "cli-out").glob("*.pptx")
    assert diff(web, part_digests(pptx)) == []
