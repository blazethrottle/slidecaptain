"""eyebrow(제목 위 분류 라벨) 글자 하한 (2026-12-17, mailbox #405, CTO 검토 권고).

기본값 10.5pt보다 작은 eyebrow를 preset_overrides로 다시 만들 수 없어야 한다.
각주 하한 9pt를 함께 쓰던 때는 9pt eyebrow가 통과했다.
"""

import pytest
from pydantic import ValidationError

from slidecaptain.models.preset import EYEBROW_MIN_PT, Preset


def test_eyebrow_floor_is_default_size():
    assert EYEBROW_MIN_PT == 10.5
    assert Preset().font_roles.eyebrow_pt == EYEBROW_MIN_PT


@pytest.mark.parametrize("pt", [9.0, 10.0, 10.4])
def test_eyebrow_below_floor_is_rejected(pt):
    with pytest.raises(ValidationError, match="eyebrow_pt"):
        Preset(font_roles={"eyebrow_pt": pt})


@pytest.mark.parametrize("pt", [10.5, 12.0])
def test_eyebrow_at_or_above_floor_is_accepted(pt):
    assert Preset(font_roles={"eyebrow_pt": pt}).font_roles.eyebrow_pt == pt


def test_preset_overrides_in_deck_cannot_shrink_eyebrow(tmp_path):
    """덱의 meta.preset_overrides로 9pt를 주면 CLI가 덱 오류로 거절하고 PPTX를 만들지 않는다."""

    import json
    import subprocess
    import sys
    from pathlib import Path

    sample = Path(__file__).resolve().parents[1] / "samples" / "sample_deck.json"
    deck = json.loads(sample.read_text(encoding="utf-8"))
    deck.setdefault("meta", {})["preset_overrides"] = {"font_roles": {"eyebrow_pt": 9}}
    path = tmp_path / "deck.json"
    path.write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    proc = subprocess.run([sys.executable, "-m", "slidecaptain", "export", str(path), "--out", str(out)],
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 1
    assert not list(out.glob("*.pptx"))
