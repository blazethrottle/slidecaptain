"""내보낸 PPTX 의 장별 PNG 와 검토용 정적 HTML (mailbox #396 2단계).

- 렌더는 LibreOffice(soffice)로 PDF 를 만든 뒤 pdftoppm 으로 장마다 PNG 를 뽑는다.
  Windows 전용 PowerPoint 렌더(`render-export`)는 건드리지 않는다.
- 렌더 도구가 없거나 실패하면 PPTX 는 그대로 두고 상태 `unavailable` 과 이유를 남긴다.
- 결과는 내보내기 폴더 안 `<내보낸 이름>.preview/` 에 둔다. 내보내기 이력(.pptx,
  .quality.json 이름만 셈)에는 잡히지 않는다.
- LibreOffice 그림은 PowerPoint 표시와 다를 수 있다. 렌더러 칸에 그렇게 적는다.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from slidecaptain.layout.engine import build_render_plan
from slidecaptain.metrics.font_metrics import FontMetrics
from slidecaptain.models.deck import Deck
from slidecaptain.models.preset import Preset, apply_overrides
from slidecaptain.models.quality import QualityReport

PREVIEW_VERSION = 1
_SOFFICE_TIMEOUT = 180
_PNG_WIDTH = 1600
_MAC_SOFFICE = "/Applications/LibreOffice.app/Contents/MacOS/soffice"


def find_soffice() -> str | None:
    """SLIDECAPTAIN_SOFFICE 가 있으면 그 경로만 쓴다(없는 파일이면 None)."""
    override = os.environ.get("SLIDECAPTAIN_SOFFICE")
    if override:
        return override if Path(override).is_file() else None
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "darwin" and Path(_MAC_SOFFICE).is_file():
        return _MAC_SOFFICE
    return None


def _bundled_font_dir() -> Path | None:
    from slidecaptain.fonts.installer import _bundled_font_paths
    try:
        return _bundled_font_paths()[0].parent
    except (OSError, IndexError):
        return None


def _soffice_version(soffice: str) -> str:
    try:
        out = subprocess.run([soffice, "--version"], capture_output=True, text=True, timeout=60,
                             encoding="utf-8", errors="replace").stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "LibreOffice"
    # 예: "LibreOffice 24.2.7.2 420(Build:2)"
    parts = out.split()
    return " ".join(parts[:2]) if parts and parts[0].startswith("LibreOffice") else "LibreOffice"


def _pdf_fonts(pdf: Path) -> list[str]:
    pdffonts = shutil.which("pdffonts")
    if pdffonts is None:
        return []
    try:
        out = subprocess.run([pdffonts, str(pdf)], capture_output=True, text=True, timeout=60,
                             encoding="utf-8", errors="replace").stdout
    except (OSError, subprocess.SubprocessError):
        return []
    names = set()
    for line in out.splitlines()[2:]:
        if line.strip():
            name = line.split()[0]
            names.add(name.split("+", 1)[-1])
    return sorted(names)


def _render_pngs(pptx: Path, work: Path, dest: Path) -> tuple[list[Path], dict]:
    """PNG 경로 목록과 렌더 정보. 실패하면 RuntimeError(사람이 읽을 이유)."""
    soffice = find_soffice()
    if soffice is None:
        raise RuntimeError("LibreOffice(soffice)를 찾지 못했습니다. LibreOffice 를 설치한 뒤 같은 명령을 다시 실행하면 "
                           "미리보기가 생깁니다.")
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm is None:
        raise RuntimeError("pdftoppm(poppler)을 찾지 못했습니다. poppler 를 설치한 뒤 같은 명령을 다시 실행하면 "
                           "미리보기가 생깁니다.")
    src = work / "deck.pptx"
    shutil.copyfile(pptx, src)
    env = dict(os.environ)
    font_dir = _bundled_font_dir()
    if font_dir is not None and sys.platform.startswith("linux"):
        # 사용자 폰트 폴더에 설치하지 않고 이 렌더에만 동봉 Noto Sans KR 을 보여 준다.
        conf = work / "fonts.conf"
        conf.write_text(
            '<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>'
            '<include ignore_missing="yes">/etc/fonts/fonts.conf</include>'
            f"<dir>{html.escape(str(font_dir))}</dir><cachedir>{html.escape(str(work / 'fc-cache'))}</cachedir>"
            "</fontconfig>", encoding="utf-8")
        env["FONTCONFIG_FILE"] = str(conf)
    profile = (work / "lo-profile").resolve().as_uri()
    cmd = [soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore",
           "--convert-to", "pdf", "--outdir", str(work), str(src)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=_SOFFICE_TIMEOUT, env=env,
                              encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"LibreOffice 변환이 {_SOFFICE_TIMEOUT}초 안에 끝나지 않았습니다.") from exc
    except OSError as exc:
        raise RuntimeError(f"LibreOffice 를 실행하지 못했습니다: {exc}") from exc
    pdf = work / "deck.pdf"
    if not pdf.is_file():
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or [""]
        raise RuntimeError(f"LibreOffice 가 PDF 를 만들지 못했습니다(종료 코드 {proc.returncode}). {tail[0]}".strip())
    try:
        subprocess.run([pdftoppm, "-png", "-scale-to", str(_PNG_WIDTH), str(pdf), str(work / "page")],
                       capture_output=True, timeout=_SOFFICE_TIMEOUT, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"pdftoppm 이 PNG 를 만들지 못했습니다: {exc}") from exc
    pages = sorted(work.glob("page-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
    moved = []
    for i, page in enumerate(pages, start=1):
        target = dest / f"slide-{i:02d}.png"
        shutil.move(str(page), target)
        moved.append(target)
    info = {"renderer": f"{_soffice_version(soffice)} (PDF 변환) + pdftoppm, 가로 {_PNG_WIDTH}px",
            "pdf_fonts": _pdf_fonts(pdf)}
    return moved, info


def _slide_rows(deck: Deck, plan, quality: QualityReport) -> list[dict]:
    chapters = {c.id: c for c in deck.structure.chapters}
    rows = []
    for i, slide_plan in enumerate(plan.slides, start=1):
        chapter = chapters.get(slide_plan.chapter_id)
        slide = next((s for s in deck.slides if s.chapter_id == slide_plan.chapter_id), None)
        title = chapter.topic if chapter else slide_plan.chapter_id
        if slide is not None and getattr(slide.slots, "template", "") == "cover":
            title = slide.slots.title or title
        failed = [c.name for c in quality.checks if c.status == "failed" and slide_plan.chapter_id in c.chapter_ids]
        rows.append({"number": i, "chapter_id": slide_plan.chapter_id, "title": title,
                     "template": slide_plan.template, "layout_warnings": len(slide_plan.warnings),
                     "failed_checks": failed, "image": None})
    return rows


_CSS = """
:root{--bg:#f6f7f9;--card:#fff;--text:#1c2430;--muted:#5b6675;--line:#d9dee5;--bad:#b3261e;--good:#1e6b3a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);
font-family:"Noto Sans KR",system-ui,sans-serif;font-size:15px;line-height:1.5}
main{max-width:1100px;margin:0 auto;padding:24px 16px}h1{font-size:22px;margin:0 0 12px}
table.meta{border-collapse:collapse;margin:0 0 20px;width:100%;background:var(--card)}
table.meta th,table.meta td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top}
table.meta th{width:150px;color:var(--muted);font-weight:500}
section.slide{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px;margin:0 0 16px}
section.slide h2{font-size:17px;margin:0 0 10px}section.slide img{width:100%;height:auto;border:1px solid var(--line)}
.none{padding:40px;text-align:center;color:var(--muted);border:1px dashed var(--line)}
ul.checks{margin:8px 0 0;padding-left:20px}.bad{color:var(--bad)}.good{color:var(--good)}
.muted{color:var(--muted)}
"""


def _write_html(path: Path, *, deck: Deck, pptx: Path, quality: QualityReport, status: str,
                renderer: str | None, reason: str | None, rows: list[dict], pdf_fonts: list[str]) -> None:
    esc = html.escape
    if status == "rendered":
        renderer_cell = (f"{esc(renderer or '')}. PowerPoint 화면과 다를 수 있습니다. "
                         "회사 PC PowerPoint 확인은 따로 합니다.")
    else:
        renderer_cell = f"미리보기 없음: {esc(reason or '')}"
    failed_all = [c for c in quality.checks if c.status == "failed"]
    checks_html = "".join(
        f'<li class="{"bad" if c.status == "failed" else "good" if c.status == "passed" else "muted"}">'
        f"{esc(c.name)}: {esc(c.status)} ({c.failed}/{c.evaluated})</li>" for c in quality.checks)
    parts = [
        "<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\">",
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">",
        f"<title>{esc(deck.meta.title)} 검토</title><style>{_CSS}</style></head><body><main>",
        f"<h1>{esc(deck.meta.title)}</h1><table class=\"meta\">",
        f"<tr><th>PPTX</th><td>{esc(pptx.name)}</td></tr>",
        f"<tr><th>장 수</th><td>{quality.slide_count}</td></tr>",
        f"<tr><th>렌더러</th><td>{renderer_cell}</td></tr>",
    ]
    if pdf_fonts:
        parts.append(f"<tr><th>렌더 글꼴</th><td>{esc(', '.join(pdf_fonts))}</td></tr>")
    parts += [
        f"<tr><th>사전 점검</th><td>실패 {len(failed_all)}건<ul class=\"checks\">{checks_html}</ul></td></tr>",
        "<tr><th>슬라이드 검사기</th><td>이 파일에 기록하지 않습니다. 검사기 결과는 따로 확인합니다.</td></tr>",
        "</table>",
    ]
    for row in rows:
        n = row["number"]
        img = (f'<img src="{esc(Path(row["image"]).name)}" alt="{n}장 미리보기">' if row["image"]
               else '<div class="none">미리보기 없음</div>')
        if row["failed_checks"]:
            q = "".join(f'<li class="bad">{esc(name)}</li>' for name in row["failed_checks"])
            q = f"<ul class=\"checks\">{q}</ul>"
        else:
            q = '<span class="good">이 장에 실패한 사전 점검 항목 없음</span>'
        warn = f", 배치 경고 {row['layout_warnings']}건" if row["layout_warnings"] else ""
        parts.append(
            f'<section class="slide" id="slide-{n}"><h2>{n}. {esc(row["title"])}</h2>{img}'
            f'<p class="muted">장 ID {esc(row["chapter_id"])}, 템플릿 {esc(row["template"])}{warn}</p>'
            f"<div>품질: {q}</div></section>")
    parts.append("</main></body></html>\n")
    path.write_text("".join(parts), encoding="utf-8")


def build_preview(deck: Deck, pptx: Path, quality: QualityReport, global_preset: Preset | None = None,
                  *, sources: dict[str, str] | None = None) -> dict:
    """`<pptx 이름>.preview/` 를 만들고 결과 dict 를 돌려준다. 렌더 실패는 예외가 아니다."""
    pptx = Path(pptx)
    out_dir = pptx.parent
    final = out_dir / f"{pptx.stem}.preview"
    preset = apply_overrides(global_preset or Preset(), deck.meta.preset_overrides)
    plan = build_render_plan(deck, preset, FontMetrics.load_default(), sources=sources)
    rows = _slide_rows(deck, plan, quality)
    staging = Path(tempfile.mkdtemp(prefix=".slidecaptain-preview-", dir=out_dir))
    status, renderer, reason, pdf_fonts = "rendered", None, None, []
    try:
        with tempfile.TemporaryDirectory(prefix="slidecaptain-render-") as work:
            try:
                pngs, info = _render_pngs(pptx, Path(work), staging)
                renderer, pdf_fonts = info["renderer"], info["pdf_fonts"]
                if len(pngs) != len(rows):
                    raise RuntimeError(f"렌더한 그림 수({len(pngs)})가 장 수({len(rows)})와 다릅니다.")
            except RuntimeError as exc:
                for png in staging.glob("slide-*.png"):
                    png.unlink()
                status, reason = "unavailable", str(exc)
        if status == "rendered":
            for row in rows:
                row["image"] = str(final / f"slide-{row['number']:02d}.png")
            if pdf_fonts and not any(name.startswith("NotoSansKR") for name in pdf_fonts):
                reason = "렌더에 Noto Sans KR 이 쓰이지 않았습니다(대체 글꼴). 글자 폭과 줄바꿈이 다를 수 있습니다."
        _write_html(staging / "review.html", deck=deck, pptx=pptx, quality=quality, status=status,
                    renderer=renderer, reason=reason, rows=rows, pdf_fonts=pdf_fonts)
        record = {
            "preview_version": PREVIEW_VERSION, "status": status, "renderer": renderer, "reason": reason,
            "pdf_fonts": pdf_fonts, "pptx": pptx.name,
            "pptx_sha256": hashlib.sha256(pptx.read_bytes()).hexdigest(),
            "slides": [{k: (Path(v).name if k == "image" and v else v) for k, v in row.items()} for row in rows],
        }
        (staging / "preview.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        if final.exists():
            raise OSError(f"미리보기 폴더가 이미 있습니다: {final}")
        os.rename(staging, final)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {"status": status, "renderer": renderer, "reason": reason, "pdf_fonts": pdf_fonts,
            "folder": str(final), "html": str(final / "review.html"), "record": str(final / "preview.json"),
            "slides": rows}
