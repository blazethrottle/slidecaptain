"""에이전트용 CLI 계약 시험 (mailbox #396 1~2단계).

- export/quality 의 --json 결과와 종료 코드
- export --preview 의 장별 PNG 와 검토용 HTML, 렌더 도구가 없을 때의 동작
- deck.json JSON Schema 와 저장소 덱 검증
- 로그인·네트워크 없이 도는지
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

from slidecaptain.__main__ import main
from slidecaptain.export import preview as preview_mod
from slidecaptain.models.deck import Deck

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT.parent / "samples" / "sample_deck.json"
SCHEMA = ROOT.parent / "slidecaptain" / "schemas" / "deck.schema.json"

HAS_RENDERER = preview_mod.find_soffice() is not None and shutil.which("pdftoppm") is not None
needs_renderer = pytest.mark.skipif(not HAS_RENDERER, reason="LibreOffice(soffice)와 pdftoppm 이 없는 환경")


def _copy_sample(tmp_path: Path) -> Path:
    deck_path = tmp_path / "deck" / "deck.json"
    deck_path.parent.mkdir()
    shutil.copyfile(SAMPLE, deck_path)
    return deck_path


def _run_json(capsys, argv) -> tuple[int, dict]:
    rc = main(argv)
    out = capsys.readouterr().out
    return rc, json.loads(out)


# -- export --json ---------------------------------------------------------

def test_export_json_success(tmp_path, capsys):
    deck_path = _copy_sample(tmp_path)
    rc, result = _run_json(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    assert rc == 0
    assert result["result_version"] == 1
    assert result["command"] == "export"
    assert result["ok"] is True and result["exit_code"] == 0 and result["reason"] == "exported"
    pptx = Path(result["outputs"]["pptx"])
    assert pptx.is_file() and pptx.suffix == ".pptx"
    assert Path(result["outputs"]["quality"]).is_file()
    assert Path(result["outputs"]["provenance"]).is_file()
    assert result["quality"]["slide_count"] == 6
    assert result["quality"]["draft_export_allowed"] is True
    assert result["quality"]["final_export_allowed"] is False
    assert {c["name"] for c in result["quality"]["checks"]} >= {"nonempty_output", "layout_capacity"}
    assert result["preview"] is None
    assert result["errors"] == []


def test_export_json_keeps_stdout_machine_readable(tmp_path, capsys):
    deck_path = _copy_sample(tmp_path)
    main(["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    captured = capsys.readouterr()
    json.loads(captured.out)  # 사람용 안내 문구가 섞이지 않는다
    assert captured.err == ""


def test_export_json_missing_deck(tmp_path, capsys):
    rc, result = _run_json(capsys, ["export", str(tmp_path / "없음.json"), "--json"])
    assert rc == 1
    assert result["ok"] is False and result["exit_code"] == 1 and result["reason"] == "deck_not_found"
    assert "없음.json" in result["message"]


def test_export_json_broken_json_leaves_no_output(tmp_path, capsys):
    deck_path = tmp_path / "deck.json"
    deck_path.write_text("{망가짐", encoding="utf-8")
    out = tmp_path / "out"
    rc, result = _run_json(capsys, ["export", str(deck_path), "--out", str(out), "--json"])
    assert rc == 1 and result["reason"] == "deck_invalid_json"
    assert not out.exists()


def test_export_json_reports_missing_field_location(tmp_path, capsys):
    deck_path = tmp_path / "deck.json"
    deck_path.write_text(json.dumps({"meta": {}}), encoding="utf-8")
    out = tmp_path / "out"
    rc, result = _run_json(capsys, ["export", str(deck_path), "--out", str(out), "--json"])
    assert rc == 1 and result["reason"] == "deck_invalid"
    assert {"loc": "meta.title", "type": "missing"}.items() <= result["errors"][0].items()
    assert not out.exists()


def test_export_json_zero_slides_is_blocked(tmp_path, capsys):
    deck_path = tmp_path / "deck.json"
    deck_path.write_text(json.dumps({"meta": {"title": "빈 덱"}}), encoding="utf-8")
    rc, result = _run_json(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    assert rc == 1 and result["reason"] == "export_blocked"
    assert result["quality"]["draft_export_allowed"] is False
    assert not list((tmp_path / "out").glob("*.pptx")) if (tmp_path / "out").exists() else True


def test_export_json_final_is_blocked_with_reason(tmp_path, capsys):
    deck_path = _copy_sample(tmp_path)
    rc, result = _run_json(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--final", "--json"])
    assert rc == 1 and result["reason"] == "export_blocked"
    assert result["quality"]["final_export_allowed"] is False


def test_export_json_out_is_a_file(tmp_path, capsys):
    deck_path = _copy_sample(tmp_path)
    blocker = tmp_path / "out"
    blocker.write_text("파일", encoding="utf-8")
    rc, result = _run_json(capsys, ["export", str(deck_path), "--out", str(blocker), "--json"])
    assert rc == 1 and result["reason"] == "out_not_directory"


def test_export_single_slide_deck(tmp_path, capsys):
    deck = json.loads(SAMPLE.read_text(encoding="utf-8"))
    deck["structure"]["chapters"] = deck["structure"]["chapters"][:1]
    deck["slides"] = deck["slides"][:1]
    deck_path = tmp_path / "deck.json"
    deck_path.write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
    rc, result = _run_json(capsys, ["export", str(deck_path), "--out", str(tmp_path / "out"), "--json"])
    assert rc == 0 and result["quality"]["slide_count"] == 1


# -- quality --json --------------------------------------------------------

def test_quality_json_envelope(tmp_path, capsys):
    rc, result = _run_json(capsys, ["quality", str(SAMPLE), "--json"])
    assert rc == 2  # 완성본 검수가 아직 없어 늘 2(제출 가능 아님)
    assert result["command"] == "quality" and result["exit_code"] == 2 and result["reason"] == "not_final"
    assert result["ok"] is True  # 점검 자체는 끝났다
    assert result["quality"]["slide_count"] == 6


def test_quality_json_invalid_deck(tmp_path, capsys):
    deck_path = tmp_path / "deck.json"
    deck_path.write_text(json.dumps({"meta": {}}), encoding="utf-8")
    rc, result = _run_json(capsys, ["quality", str(deck_path), "--json"])
    assert rc == 1 and result["ok"] is False and result["reason"] == "deck_invalid"
    assert result["errors"][0]["loc"] == "meta.title"


def test_quality_json_missing_deck(tmp_path, capsys):
    rc, result = _run_json(capsys, ["quality", str(tmp_path / "없음.json"), "--json"])
    assert rc == 1 and result["reason"] == "deck_not_found"


def test_quality_without_json_keeps_report_output(capsys):
    rc = main(["quality", str(SAMPLE)])
    assert rc == 2
    report = json.loads(capsys.readouterr().out)
    assert report["gate_version"] == "preflight-v2" and "command" not in report


# -- 미리보기 --------------------------------------------------------------

@needs_renderer
def test_export_preview_creates_png_per_slide_and_review_html(tmp_path, capsys):
    deck_path = _copy_sample(tmp_path)
    out = tmp_path / "out"
    rc, result = _run_json(capsys, ["export", str(deck_path), "--out", str(out), "--preview", "--json"])
    assert rc == 0
    preview = result["preview"]
    assert preview["status"] == "rendered", preview
    assert preview["renderer"].startswith("LibreOffice")
    folder = Path(preview["folder"])
    assert folder.parent == out
    pngs = sorted(folder.glob("slide-*.png"))
    assert [p.name for p in pngs] == [f"slide-{i:02d}.png" for i in range(1, 7)]
    assert all(p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" for p in pngs)
    assert [Path(s["image"]).name for s in preview["slides"]] == [p.name for p in pngs]
    html = (folder / "review.html").read_text(encoding="utf-8")
    assert Path(preview["html"]) == folder / "review.html"
    for i, title in enumerate(["시장 진입 검토", "핵심 요약", "1부: 시장 현황", "시장 규모와 성장률",
                               "시장별 지표 비교", "진입 방식 비교"], start=1):
        assert f'id="slide-{i}"' in html
        assert title in html
        assert f'src="slide-{i:02d}.png"' in html
    assert "LibreOffice" in html and "PowerPoint" in html  # 렌더러 칸
    assert "layout_capacity" in html
    for word in ("예시", "초안"):
        assert word not in html
    # 미리보기 기록 파일
    record = json.loads((folder / "preview.json").read_text(encoding="utf-8"))
    assert record["status"] == "rendered" and record["pptx_sha256"] == result["quality"]["artifact_sha256"]


@needs_renderer
def test_export_preview_twice_keeps_versions_apart(tmp_path, capsys):
    deck_path = _copy_sample(tmp_path)
    out = tmp_path / "out"
    _, first = _run_json(capsys, ["export", str(deck_path), "--out", str(out), "--preview", "--json"])
    _, second = _run_json(capsys, ["export", str(deck_path), "--out", str(out), "--preview", "--json"])
    assert first["outputs"]["pptx"].endswith("_v001.pptx") and second["outputs"]["pptx"].endswith("_v002.pptx")
    assert first["preview"]["folder"] != second["preview"]["folder"]
    assert len(list(Path(first["preview"]["folder"]).glob("*.png"))) == 6
    assert len(list(Path(second["preview"]["folder"]).glob("*.png"))) == 6


def test_export_preview_without_renderer_still_writes_pptx(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SLIDECAPTAIN_SOFFICE", str(tmp_path / "no-soffice"))
    deck_path = _copy_sample(tmp_path)
    out = tmp_path / "out"
    rc, result = _run_json(capsys, ["export", str(deck_path), "--out", str(out), "--preview", "--json"])
    assert rc == 0 and result["ok"] is True
    assert Path(result["outputs"]["pptx"]).is_file()
    preview = result["preview"]
    assert preview["status"] == "unavailable"
    assert "LibreOffice" in preview["reason"]
    assert preview["slides"] == [] or all(s["image"] is None for s in preview["slides"])
    html = Path(preview["html"]).read_text(encoding="utf-8")
    assert "미리보기 없음" in html
    assert not list(Path(preview["folder"]).glob("*.png"))


def test_export_preview_human_output_mentions_preview(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SLIDECAPTAIN_SOFFICE", str(tmp_path / "no-soffice"))
    deck_path = _copy_sample(tmp_path)
    rc = main(["export", str(deck_path), "--out", str(tmp_path / "out"), "--preview"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "검수 전 초안 내보내기 완료" in out
    assert "미리보기 없음" in out


@needs_renderer
def test_preview_recovers_after_renderer_is_available(tmp_path, capsys, monkeypatch):
    deck_path = _copy_sample(tmp_path)
    out = tmp_path / "out"
    monkeypatch.setenv("SLIDECAPTAIN_SOFFICE", str(tmp_path / "no-soffice"))
    _, first = _run_json(capsys, ["export", str(deck_path), "--out", str(out), "--preview", "--json"])
    assert first["preview"]["status"] == "unavailable"
    monkeypatch.delenv("SLIDECAPTAIN_SOFFICE")
    _, second = _run_json(capsys, ["export", str(deck_path), "--out", str(out), "--preview", "--json"])
    assert second["preview"]["status"] == "rendered"


@needs_renderer
def test_export_history_ignores_preview_folders(tmp_path, capsys):
    from slidecaptain.export.history import read_export_history

    deck_path = _copy_sample(tmp_path)
    out = tmp_path / "out"
    main(["export", str(deck_path), "--out", str(out), "--preview", "--json"])
    capsys.readouterr()
    history = read_export_history(out, current_fingerprint=None, current_error=None)
    assert len(history.items) == 1


# -- JSON Schema -----------------------------------------------------------

def _repository_decks() -> dict[str, dict]:
    decks = {"samples/sample_deck.json": json.loads(SAMPLE.read_text(encoding="utf-8"))}
    for path in sorted((ROOT / "fixtures").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("deck"), dict):
            decks[f"tests/fixtures/{path.name}#deck"] = data["deck"]
    return decks


def test_schema_file_matches_model():
    assert json.loads(SCHEMA.read_text(encoding="utf-8")) == Deck.model_json_schema()


def test_schema_is_valid_json_schema():
    jsonschema.Draft202012Validator.check_schema(json.loads(SCHEMA.read_text(encoding="utf-8")))


@pytest.mark.parametrize("name", sorted(_repository_decks()))
def test_every_repository_deck_passes_schema(name):
    validator = jsonschema.Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    errors = sorted(validator.iter_errors(_repository_decks()[name]), key=str)
    assert errors == []


def test_schema_rejects_missing_title():
    validator = jsonschema.Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    assert list(validator.iter_errors({"meta": {}}))


def test_schema_command_prints_schema(capsys):
    assert main(["schema"]) == 0
    assert json.loads(capsys.readouterr().out) == Deck.model_json_schema()


# -- 로그인·네트워크 없이 -----------------------------------------------------

def test_cli_paths_run_without_login_or_network(tmp_path):
    deck_path = _copy_sample(tmp_path)
    home = tmp_path / "empty-home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("ANTHROPIC", "CLAUDE", "OPENAI", "CODEX"))}
    env.update(HOME=str(home), USERPROFILE=str(home), HTTPS_PROXY="http://127.0.0.1:9",
               HTTP_PROXY="http://127.0.0.1:9", NO_PROXY="", SLIDECAPTAIN_SOFFICE=str(tmp_path / "none"))
    code = (
        "import sys, json\n"
        "from slidecaptain.__main__ import main\n"
        f"rcs = [main(['quality', {str(deck_path)!r}, '--json']),\n"
        f"       main(['export', {str(deck_path)!r}, '--out', {str(tmp_path / 'out')!r}, '--preview', '--json'])]\n"
        "loaded = sorted(m for m in sys.modules if m.split('.')[0] in ('claude_agent_sdk', 'mcp', 'httpx', 'uvicorn'))\n"
        "print('RESULT', json.dumps({'rcs': rcs, 'loaded': loaded}))\n"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT.parent, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=120)
    line = [ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT ")][-1]
    result = json.loads(line[len("RESULT "):])
    assert result["rcs"] == [2, 0], proc.stderr
    assert result["loaded"] == []
