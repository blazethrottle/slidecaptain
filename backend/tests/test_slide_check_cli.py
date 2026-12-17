"""슬라이드 검사기 연결 (mailbox #396, 2026-12-17 CEO와 CTO 결정: 복사 대신 위치를 설정으로 받는 별도 검사기).

검사기는 이 저장소에 없다. CLI는 하위 프로세스로 부르고 종료 코드를 그대로 전달한다. 검사기가 없으면 통과로 보지
않는다. 공용 내부 표시 목록은 공개 저장소에 넣지 않고 경로만 설정으로 넘긴다.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from export_characterization import write_case
from slidecaptain.__main__ import main
from slidecaptain.export import slide_checker as slide_check

REPO = Path(__file__).resolve().parents[2]


def _fake_checker(tmp_path, code, name="fake_check.py"):
    script = tmp_path / name
    script.write_text(
        "import sys, json, pathlib\n"
        "pathlib.Path(sys.argv[0]).with_suffix('.args.json').write_text(json.dumps(sys.argv[1:]))\n"
        f"print('검사 결과 줄')\nsys.exit({code})\n", encoding="utf-8")
    return script


def _run(capsys, argv):
    code = main(argv)
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def exported(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    assert main(["export", str(deck_path), "--out", str(tmp_path / "out")]) == 0
    capsys.readouterr()
    [pptx] = (tmp_path / "out").glob("*.pptx")
    return pptx


def test_default_checker_location_and_env_override(monkeypatch, tmp_path):
    monkeypatch.delenv("SLIDECAPTAIN_SLIDE_CHECK", raising=False)
    assert slide_check.checker_path(None) == Path("/workspace/design/tools/slide_check/slide_check.py")
    monkeypatch.setenv("SLIDECAPTAIN_SLIDE_CHECK", str(tmp_path / "c.py"))
    assert slide_check.checker_path(None) == tmp_path / "c.py"
    assert slide_check.checker_path(tmp_path / "o.py") == tmp_path / "o.py"  # 옵션이 환경 변수보다 앞선다


def test_check_missing_checker_is_a_failure_not_a_pass(exported, tmp_path, capsys):
    code, result = _run(capsys, ["check", str(exported), "--checker", str(tmp_path / "없는검사기.py"), "--json"])
    assert code == 3
    assert result["reason"] == "checker_missing" and result["slide_check"]["status"] == "checker_missing"


@pytest.mark.parametrize("checker_code,code,status", [(0, 0, "passed"), (1, 3, "failed"), (2, 3, "error")])
def test_check_passes_checker_exit_code_through(exported, tmp_path, capsys, checker_code, code, status):
    checker = _fake_checker(tmp_path, checker_code)
    rc, result = _run(capsys, ["check", str(exported), "--checker", str(checker), "--json"])
    assert rc == code
    check = result["slide_check"]
    assert check["status"] == status and check["checker_exit_code"] == checker_code
    assert "검사 결과 줄" in check["output"]
    args = json.loads(checker.with_suffix(".args.json").read_text(encoding="utf-8"))
    assert args == [str(exported), "--mode", "reading"]


def test_check_forwards_configured_extra_args(exported, tmp_path, capsys, monkeypatch):
    checker = _fake_checker(tmp_path, 0)
    monkeypatch.setenv("SLIDECAPTAIN_SLIDE_CHECK_ARGS", "--markers /비공개/목록.txt")
    _run(capsys, ["check", str(exported), "--checker", str(checker), "--mode", "presenting", "--json"])
    args = json.loads(checker.with_suffix(".args.json").read_text(encoding="utf-8"))
    assert args == [str(exported), "--mode", "presenting", "--markers", "/비공개/목록.txt"]


def test_check_missing_pptx_is_input_error(tmp_path, capsys):
    code, result = _run(capsys, ["check", str(tmp_path / "없음.pptx"), "--checker", str(_fake_checker(tmp_path, 0)),
                                 "--json"])
    assert code == 1 and result["reason"] == "pptx_not_found"


def test_export_with_check_keeps_pptx_and_reports_failure(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    checker = _fake_checker(tmp_path, 1)
    code, result = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json",
                                 "--check", "--checker", str(checker)])
    assert code == 3 and result["reason"] == "slide_check_failed"
    assert Path(result["pptx"]).is_file()
    assert result["slide_check"]["status"] == "failed"


def test_export_with_check_passing(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    code, result = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json",
                                 "--check", "--checker", str(_fake_checker(tmp_path, 0))])
    assert code == 0 and result["reason"] == "exported" and result["slide_check"]["status"] == "passed"


def test_export_with_check_and_missing_checker_fails(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    code, result = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json",
                                 "--check", "--checker", str(tmp_path / "없음.py")])
    assert code == 3 and result["reason"] == "checker_missing"


def test_export_without_check_has_no_slide_check(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    _, result = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    assert result["slide_check"] is None


def test_public_repo_carries_no_checker_or_internal_marker_lists():
    """검사기 사본과 내부 표시 목록 파일이 저장소에 추적되지 않는지 본다."""
    tracked = subprocess.run(["git", "-C", str(REPO), "ls-files"], capture_output=True, text=True,
                             encoding="utf-8", check=True).stdout.splitlines()
    names = [Path(path).name.lower() for path in tracked]
    assert "slide_check.py" not in names
    assert not [name for name in names if name.startswith(("outward-markers", "outward_markers", "banned_phrases",
                                                           "banned-phrases"))]
