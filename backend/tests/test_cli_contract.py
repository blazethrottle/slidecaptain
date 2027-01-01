"""에이전트용 CLI 계약 (mailbox #396 1단계 작업 2, 예외와 경계 표).

`--json`을 주면 표준 출력에 JSON 한 개만 쓴다. 종료 코드는 `--json`이 없을 때와 같다.
계약 문서: docs/agent-cli.md
"""

import json

import pytest

from export_characterization import write_case
from slidecaptain.__main__ import main
from slidecaptain.models.deck import Bullet, BulletBoxSlots, Chapter, Deck, DeckMeta, Slide, Structure

CONTRACT = "slidecaptain-cli-v1"


def _run(capsys, argv):
    code = main(argv)
    captured = capsys.readouterr()
    return code, json.loads(captured.out), captured.err


def _one_slide_deck(tmp_path):
    deck = Deck(
        meta=DeckMeta(title="한 장"),
        structure=Structure(chapters=[Chapter(id="c1", topic="개요", template="bullet_box")]),
        slides=[Slide(chapter_id="c1", slots=BulletBoxSlots(bullets=[Bullet(text="합성 자료")], conclusion="결론"))],
    )
    path = tmp_path / "deck.json"
    path.write_text(deck.model_dump_json(), encoding="utf-8")
    return path


def test_export_json_success_reports_paths_and_quality(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    code, result, _ = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    assert code == 0
    assert result["contract"] == CONTRACT
    assert result["command"] == "export"
    assert result["status"] == "ok" and result["exit_code"] == 0 and result["reason"] == "exported"
    for key in ("pptx", "quality_path", "provenance_path"):
        assert (tmp_path / "out" / result[key].rsplit("/", 1)[-1]).is_file()
    assert result["slide_count"] == 6
    assert result["quality"]["draft_export_allowed"] is True
    assert result["quality"]["final_export_allowed"] is False
    assert result["preview"] is None


def test_export_json_deck_not_found_leaves_no_output(tmp_path, capsys):
    code, result, _ = _run(capsys, ["export", str(tmp_path / "없음.json"), "--out", str(tmp_path / "out"), "--json"])
    assert code == 1
    assert result["status"] == "error" and result["exit_code"] == 1 and result["reason"] == "deck_not_found"
    assert result["message"]
    assert not (tmp_path / "out").exists()


def test_export_json_broken_json_reports_error_and_leaves_no_output(tmp_path, capsys):
    deck_path = tmp_path / "deck.json"
    deck_path.write_text("{망가짐", encoding="utf-8")
    code, result, _ = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    assert code == 1 and result["reason"] == "deck_invalid"
    assert result["errors"] and result["errors"][0]["message"]
    assert not (tmp_path / "out").exists()


def test_export_json_missing_required_field_names_the_field(tmp_path, capsys):
    deck_path = tmp_path / "deck.json"
    deck_path.write_text(json.dumps({"meta": {}}), encoding="utf-8")
    code, result, _ = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    assert code == 1 and result["reason"] == "deck_invalid"
    assert "meta.title" in [error["field"] for error in result["errors"]]
    assert not (tmp_path / "out").exists()


def test_export_json_out_is_a_file(tmp_path, capsys):
    deck_path = _one_slide_deck(tmp_path)
    blocker = tmp_path / "out"
    blocker.write_text("파일", encoding="utf-8")
    code, result, _ = _run(capsys, ["export", str(deck_path), "--out", str(blocker), "--json"])
    assert code == 1 and result["reason"] == "out_not_directory"


def test_export_json_zero_slides_is_quality_blocked_with_report(tmp_path, capsys):
    deck_path = tmp_path / "deck.json"
    deck_path.write_text(Deck(meta=DeckMeta(title="빈 덱")).model_dump_json(), encoding="utf-8")
    code, result, _ = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    assert code == 1 and result["reason"] == "quality_blocked"
    assert result["quality"]["draft_export_allowed"] is False
    assert not list((tmp_path / "out").glob("*.pptx")) if (tmp_path / "out").exists() else True


def test_export_json_final_is_quality_blocked(tmp_path, capsys):
    deck_path = _one_slide_deck(tmp_path)
    code, result, _ = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--final", "--json"])
    assert code == 1 and result["reason"] == "quality_blocked"
    assert result["quality"]["final_export_allowed"] is False


def test_export_json_one_slide_deck_exports(tmp_path, capsys):
    code, result, _ = _run(capsys, ["export", str(_one_slide_deck(tmp_path)), "--out", str(tmp_path / "out"), "--json"])
    assert code == 0 and result["slide_count"] == 1


def test_export_json_twice_into_same_folder_keeps_versions_apart(tmp_path, capsys):
    deck_path = _one_slide_deck(tmp_path)
    _, first, _ = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    _, second, _ = _run(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    assert first["pptx"].endswith("_v001.pptx") and second["pptx"].endswith("_v002.pptx")


def test_quality_json_wraps_report_and_keeps_exit_code(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    code, result, _ = _run(capsys, ["quality", str(deck_path), "--json"])
    # final_export_allowed는 검수 기능이 없어 항상 거짓이므로 quality의 종료 코드는 지금 항상 2다
    assert code == 2
    assert result["contract"] == CONTRACT and result["command"] == "quality"
    assert result["status"] == "ok" and result["exit_code"] == 2 and result["reason"] == "final_export_not_allowed"
    assert result["quality"]["draft_export_allowed"] is True
    assert result["quality"]["slide_count"] == 6


def test_quality_json_deck_not_found(tmp_path, capsys):
    code, result, _ = _run(capsys, ["quality", str(tmp_path / "없음.json"), "--json"])
    assert code == 1 and result["status"] == "error" and result["reason"] == "deck_not_found"


def test_quality_json_invalid_deck_names_the_field(tmp_path, capsys):
    deck_path = tmp_path / "deck.json"
    deck_path.write_text(json.dumps({"meta": {}}), encoding="utf-8")
    code, result, _ = _run(capsys, ["quality", str(deck_path), "--json"])
    assert code == 1 and result["reason"] == "deck_invalid"
    assert "meta.title" in [error["field"] for error in result["errors"]]


def test_quality_without_json_still_prints_bare_report(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    assert main(["quality", str(deck_path)]) == 2
    report = json.loads(capsys.readouterr().out)
    assert "contract" not in report and report["slide_count"] == 6


@pytest.mark.parametrize("command", ["export", "quality"])
def test_json_mode_writes_only_json_to_stdout(tmp_path, capsys, command):
    deck_path = _one_slide_deck(tmp_path)
    argv = [command, str(deck_path), "--json"] + (["--out", str(tmp_path / "out")] if command == "export" else [])
    main(argv)
    out = capsys.readouterr().out
    json.loads(out)  # 표준 출력 전체가 JSON 하나다


@pytest.mark.parametrize("command", ["export", "quality"])
def test_json_slide_for_unknown_chapter_is_deck_invalid(tmp_path, capsys, command):
    deck_path = tmp_path / "deck.json"
    deck_path.write_text(json.dumps({
        "meta": {"title": "덱"},
        "structure": {"chapters": [{"id": "c1", "topic": "개요", "template": "bullet_box"}]},
        "slides": [{"chapter_id": "없는장", "slots": {"template": "bullet_box", "conclusion": "결론"}}],
    }), encoding="utf-8")
    argv = [command, str(deck_path), "--json"] + (["--out", str(tmp_path / "out")] if command == "export" else [])
    code, result, _ = _run(capsys, argv)
    assert code == 1 and result["reason"] == "deck_invalid"
    assert "없는장" in result["message"]


def test_export_and_quality_need_no_ai_login_or_network(tmp_path):
    """작업 6: CLI 경로는 Claude, Codex 구독 로그인과 네트워크 없이 돈다. 빈 홈 폴더와 막힌 프록시로 실행하고
    AI 연결 모듈을 불러오지 않는지 본다."""
    import subprocess
    import sys

    deck_path = write_case("sample_deck", tmp_path / "in")
    home = tmp_path / "home"
    home.mkdir()
    script = (
        "import sys\n"
        "from slidecaptain.__main__ import main\n"
        f"q = main(['quality', {str(deck_path)!r}, '--json'])\n"
        f"e = main(['export', {str(deck_path)!r}, '--out', {str(tmp_path / 'out')!r}, '--json', '--preview'])\n"
        "loaded = [m for m in sys.modules if m.split('.')[0] in ('claude_agent_sdk', 'mcp', 'httpx', 'anthropic')"
        " or m in ('slidecaptain.pipeline.connections', 'slidecaptain.pipeline.subscription')]\n"
        "sys.stderr.write(f'RESULT {q} {e} {loaded}\\n')\n"
    )
    env = {**__import__("os").environ, "HOME": str(home), "USERPROFILE": str(home),
           "HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": ""}
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=300)
    line = [row for row in done.stderr.splitlines() if row.startswith("RESULT ")][-1]
    assert line == "RESULT 2 0 []", done.stderr
