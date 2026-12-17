"""슬라이드 검사기(slide_check, reading 모드) 기준을 저장소 안에서 재현한다 (monkey-mailbox #395).

검사기 본체는 디자이너 박스 로컬(/workspace/design/tools/slide_check/)에 있어 CI에서 부를 수 없다.
이 시험은 #395에 적힌 기준 가운데 템플릿이 정하는 것만 옮긴다.
- 카드 이름표(배지)와 꼬리 라벨(전년 대비 값 등)은 10.5pt 이상
- 합성 검수 덱(templates) 2장 제목은 「핵심 요약」 같은 주제어가 아니라 그 장의 결론 문장
- 합성 검수 덱 꼬리말에 「예시」를 쓰지 않는다
"""

import importlib.util
from pathlib import Path

from pptx import Presentation

from slidecaptain.export.exporter import export_deck_data
from slidecaptain.layout.templates import build_slide
from slidecaptain.metrics.font_metrics import FontMetrics
from slidecaptain.models.deck import CardsSlots, Chapter
from slidecaptain.models.preset import Preset

LABEL_MIN_PT = 10.5


def _kit():
    script = Path(__file__).resolve().parents[2] / "scripts/prepare_windows_review.py"
    spec = importlib.util.spec_from_file_location("windows_review_kit_criteria", script)
    kit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kit)
    return kit


def test_card_badge_and_tail_are_at_least_the_label_floor():
    preset = Preset()
    slots = CardsSlots.model_validate({"template": "cards", "cards": [
        {"badge": "매출", "heading": "온라인 매출", "bullets": [{"text": "합성 값"}], "tail": "전년 대비 +12%"},
        {"badge": "주문", "heading": "주문 수", "bullets": [{"text": "합성 값"}], "tail": "전년 대비 +8%"},
    ]})
    plan = build_slide(Chapter(id="c1", topic="카드", template="cards"), slots, 1, preset, FontMetrics.load_default())
    labels = [p for f in plan.frames if ":card" in f.name for p in f.paras if p.text in {
        "매출", "주문", "전년 대비 +12%", "전년 대비 +8%"}]
    assert len(labels) == 4
    assert all(p.font_pt >= LABEL_MIN_PT for p in labels), [(p.text, p.font_pt) for p in labels]


def test_review_deck_summary_title_is_a_conclusion_and_footers_drop_example(tmp_path):
    deck = _kit().basic_deck()
    assert deck.structure.chapters[1].topic != "핵심 요약"
    for slide in deck.slides:
        footnote = getattr(slide.slots, "footnote", None) or ""
        assert "예시" not in footnote, (slide.chapter_id, footnote)
    path = export_deck_data(deck, tmp_path)
    pptx = Presentation(path)
    smallest = min(
        run.font.size.pt
        for shape in pptx.slides[7].shapes if shape.has_text_frame
        for para in shape.text_frame.paragraphs for run in para.runs
        if run.font.size is not None and run.text.strip() and not run.text.strip().isdigit()
    )
    assert smallest >= LABEL_MIN_PT
