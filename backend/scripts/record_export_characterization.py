"""내보내기 특성화 기준(tests/fixtures/export-characterization.json)을 다시 뜬다.

엔진을 의도해서 바꾼 PR이 병합된 뒤에만 쓴다. 바뀐 부품 목록을 출력하므로 그 목록을 PR 본문에 적는다.
실행: backend 폴더에서 `.venv/bin/python scripts/record_export_characterization.py`
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

from export_characterization import CASES, GOLDEN, diff, part_digests, write_case  # noqa: E402
from slidecaptain.export.exporter import export_deck  # noqa: E402


def main() -> int:
    old = json.loads(GOLDEN.read_text(encoding="utf-8"))["cases"] if GOLDEN.exists() else {}
    cases = {}
    with tempfile.TemporaryDirectory() as tmp:
        for case in CASES:
            deck_path = write_case(case, Path(tmp) / case)
            cases[case] = part_digests(export_deck(deck_path, Path(tmp) / case / "exports"))
            changed = diff(old.get(case, {}), cases[case])
            print(f"{case}: 부품 {len(cases[case])}개, 바뀐 부품 {len(changed)}개 {changed}")
    GOLDEN.write_text(json.dumps({"note": "scripts/record_export_characterization.py가 쓴다. 손으로 고치지 않는다.",
                                  "cases": cases}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
