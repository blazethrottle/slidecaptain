"""deck.json 형식의 JSON Schema 파일 (mailbox #396 2단계 작업 3).

스키마 파일 docs/deck-format/deck.schema.json은 backend/scripts/dump_deck_schema.py가 모델 코드
(slidecaptain/models/deck.py)에서 뽑는다. 모델을 바꾸면 같은 커밋에서 다시 뽑아야 이 시험이 통과한다.
"""

import json
from pathlib import Path

import jsonschema
import pytest

from slidecaptain.models.deck import Deck

REPO = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO / "docs" / "deck-format" / "deck.schema.json"
BACKEND = REPO / "backend"

# 저장소 안의 deck.json 샘플 전부: (파일, 덱이 들어 있는 키)
SAMPLES = [
    ("backend/samples/sample_deck.json", None),
    ("backend/tests/fixtures/q2a-story-deck.json", "deck"),
    ("backend/tests/fixtures/q2b-story-deck.json", "deck"),
    ("backend/tests/fixtures/q2c-derived-deck.json", "deck"),
    ("backend/tests/fixtures/q3b-project.json", "deck"),
]


def _schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def test_schema_file_is_generated_from_current_model():
    import importlib.util

    spec = importlib.util.spec_from_file_location("dump_deck_schema", BACKEND / "scripts" / "dump_deck_schema.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert _schema() == module.generate(), "모델이 바뀌었습니다. backend에서 scripts/dump_deck_schema.py를 실행해 주세요"


def test_schema_is_valid_draft_2020_12():
    jsonschema.Draft202012Validator.check_schema(_schema())


@pytest.mark.parametrize("path,key", SAMPLES)
def test_every_repository_sample_passes_schema(path, key):
    raw = json.loads((REPO / path).read_text(encoding="utf-8"))
    deck = raw[key] if key else raw
    errors = [f"{list(e.absolute_path)}: {e.message}" for e in jsonschema.Draft202012Validator(_schema()).iter_errors(deck)]
    assert errors == []
    Deck.model_validate(deck)  # 스키마 통과와 앱의 실제 읽기가 같은 판정인지 함께 본다


@pytest.mark.parametrize("bad", [
    {},                                                   # meta 없음
    {"meta": {}},                                         # 제목 없음
    {"meta": {"title": "t"}, "slides": [{"chapter_id": "c1", "slots": {"template": "없는틀"}}]},
])
def test_schema_rejects_decks_the_app_rejects(bad):
    assert list(jsonschema.Draft202012Validator(_schema()).iter_errors(bad))
    with pytest.raises(ValueError):
        Deck.model_validate(bad)
