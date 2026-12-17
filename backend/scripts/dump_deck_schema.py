"""deck.json 형식의 JSON Schema를 모델 코드에서 뽑아 docs/deck-format/deck.schema.json에 쓴다 (mailbox #396).

모델(slidecaptain/models/deck.py)을 바꾸면 같은 커밋에서 다시 실행한다. tests/test_deck_json_schema.py가 대조한다.
실행: backend 폴더에서 `.venv/bin/python scripts/dump_deck_schema.py`
"""

import json
import sys
from pathlib import Path

from slidecaptain.models.deck import Deck

OUT = Path(__file__).resolve().parents[2] / "docs" / "deck-format" / "deck.schema.json"


def generate() -> dict:
    schema = Deck.model_json_schema(mode="validation")
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$comment": "backend/scripts/dump_deck_schema.py가 slidecaptain/models/deck.py에서 뽑는다. 손으로 고치지 않는다.",
        **schema,
    }


def main() -> int:
    OUT.write_text(json.dumps(generate(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"썼습니다: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
