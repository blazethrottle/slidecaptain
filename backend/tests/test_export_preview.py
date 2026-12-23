"""장별 PNG와 검토용 HTML 미리보기 (mailbox #396 2단계 작업 4).

렌더러는 LibreOffice(PDF 변환)와 pdftoppm(PNG)이다. 둘이 없으면 PPTX는 만들고 미리보기 없음과 이유를 남긴다.
CI(Windows, macOS)에는 LibreOffice가 없어 실제 렌더 시험은 건너뛰고, 없음 경로 시험은 늘 돈다.
"""

import json
import re
import shutil
from pathlib import Path

import pytest

from export_characterization import diff, load_golden, part_digests, write_case
from slidecaptain.__main__ import main
from slidecaptain.export import preview

HAS_RENDERER = preview.find_renderer().available

needs_renderer = pytest.mark.skipif(not HAS_RENDERER, reason="LibreOffice와 pdftoppm이 없어 실제 렌더를 시험하지 않는다")


def _export(capsys, deck_path, out, *extra):
    code = main(["export", str(deck_path), "--out", str(out), "--json", "--preview", *extra])
    return code, json.loads(capsys.readouterr().out)


def test_export_without_preview_flag_makes_no_preview(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    assert main(["export", str(deck_path), "--out", str(tmp_path / "out")]) == 0
    capsys.readouterr()
    assert not list((tmp_path / "out").glob("*.preview"))


@needs_renderer
def test_preview_renders_one_png_per_slide_and_html(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    code, result = _export(capsys, deck_path, tmp_path / "out")
    assert code == 0
    p = result["preview"]
    assert p["status"] == "rendered", p
    folder = Path(p["folder"])
    assert folder.parent == tmp_path / "out" and folder.name == Path(result["pptx"]).stem + ".preview"
    assert len(p["images"]) == 6 and len(list(folder.glob("*.png"))) == 6
    assert all(Path(image).is_file() for image in p["images"])
    assert "LibreOffice" in p["renderer"] and "pdftoppm" in p["renderer"]
    html = Path(p["html"]).read_text(encoding="utf-8")
    for number, image in enumerate(p["images"], start=1):
        assert f'id="slide-{number}"' in html and Path(image).name in html
    assert "핵심 요약" in html  # 장 제목
    assert p["renderer"] in html  # 렌더러 칸
    assert (folder / "preview.json").is_file()


@needs_renderer
def test_preview_does_not_change_the_pptx(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    _, result = _export(capsys, deck_path, tmp_path / "out")
    assert diff(load_golden()["sample_deck"], part_digests(Path(result["pptx"]))) == []


@needs_renderer
def test_preview_twice_into_same_folder_keeps_runs_apart(tmp_path, capsys):
    deck_path = write_case("sample_deck", tmp_path / "in")
    _, first = _export(capsys, deck_path, tmp_path / "out")
    _, second = _export(capsys, deck_path, tmp_path / "out")
    assert first["preview"]["folder"] != second["preview"]["folder"]
    assert len(list(Path(second["preview"]["folder"]).glob("*.png"))) == 6


def test_missing_renderer_still_exports_and_explains(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SLIDECAPTAIN_SOFFICE", str(tmp_path / "없는-soffice"))
    deck_path = write_case("sample_deck", tmp_path / "in")
    code, result = _export(capsys, deck_path, tmp_path / "out")
    assert code == 0 and result["reason"] == "exported"
    assert Path(result["pptx"]).is_file()
    p = result["preview"]
    assert p["status"] == "unavailable" and p["images"] == []
    assert "LibreOffice" in p["reason"]
    html = Path(p["html"]).read_text(encoding="utf-8")
    assert "미리보기 없음" in html and p["reason"] in html
    assert html.count('class="slide"') == 6  # 그림이 없어도 장 번호, 제목, 품질은 장마다 보인다


def test_failing_renderer_still_exports_and_explains(tmp_path, capsys, monkeypatch):
    fake = tmp_path / "fake-soffice"
    fake.write_text("#!/bin/sh\necho broken >&2\nexit 3\n", encoding="utf-8")
    fake.chmod(0o755)
    if shutil.which("sh") is None:
        pytest.skip("sh가 없는 환경")
    monkeypatch.setenv("SLIDECAPTAIN_SOFFICE", str(fake))
    monkeypatch.setenv("SLIDECAPTAIN_PDFTOPPM", str(fake))
    deck_path = write_case("sample_deck", tmp_path / "in")
    code, result = _export(capsys, deck_path, tmp_path / "out")
    assert code == 0 and Path(result["pptx"]).is_file()
    assert result["preview"]["status"] == "unavailable" and result["preview"]["reason"]


def test_preview_html_escapes_deck_text(tmp_path):
    html = preview.build_html(
        title="<b>덱</b>", slides=[preview.SlideEntry(number=1, title="<script>x</script>", chapter_id="c1",
                                                      image=None, issues=[])],
        renderer="없음", status="unavailable", reason="이유 <i>", checks=[])
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html
    assert not re.search(r"<b>덱</b>", html)
