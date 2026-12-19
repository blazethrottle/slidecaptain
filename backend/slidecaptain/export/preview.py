"""내보낸 PPTX의 장별 PNG와 검토용 정적 HTML (mailbox #396 2단계 작업 4).

렌더 경로: LibreOffice(soffice --headless)로 PDF를 만들고 pdftoppm으로 장마다 PNG를 만든다. 둘 중 하나라도 없거나
실패하면 예외를 올리지 않고 status="unavailable"과 이유를 돌려준다. PPTX는 이 모듈이 만들거나 고치지 않는다.

이 그림은 LibreOffice가 그린 것이라 PowerPoint 표시와 다를 수 있다. 회사 PC PowerPoint 판정(render-export)을
대신하지 않으며, 어떤 렌더러로 그렸는지는 HTML의 렌더러 칸과 preview.json에 남긴다.

렌더 도구 경로는 환경 변수 SLIDECAPTAIN_SOFFICE, SLIDECAPTAIN_PDFTOPPM으로 바꿀 수 있다.
"""

import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from slidecaptain.models.deck import Deck
from slidecaptain.models.quality import QualityReport

TIMEOUT_SECONDS = 180
DPI = 96  # 13.333in x 7.5in 슬라이드가 1280x720 PNG가 된다


@dataclass
class Renderer:
    available: bool
    soffice: str | None
    pdftoppm: str | None
    reason: str = ""


@dataclass
class SlideEntry:
    number: int
    title: str
    chapter_id: str
    image: str | None  # 미리보기 폴더 안의 파일 이름
    issues: list[str] = field(default_factory=list)


def _locate(env: str, names: tuple[str, ...]) -> str | None:
    override = os.environ.get(env)
    if override:
        return override if Path(override).is_file() else None
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "darwin":
        app = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
        if "soffice" in names and app.is_file():
            return str(app)
    return None


def find_renderer() -> Renderer:
    soffice = _locate("SLIDECAPTAIN_SOFFICE", ("soffice", "libreoffice"))
    pdftoppm = _locate("SLIDECAPTAIN_PDFTOPPM", ("pdftoppm",))
    missing = []
    if soffice is None:
        missing.append("LibreOffice(soffice)")
    if pdftoppm is None:
        missing.append("pdftoppm(poppler)")
    reason = ("미리보기 도구를 찾지 못했습니다: " + ", ".join(missing)
              + ". 설치한 뒤 같은 명령을 다시 실행하면 미리보기가 만들어집니다.") if missing else ""
    return Renderer(available=not missing, soffice=soffice, pdftoppm=pdftoppm, reason=reason)


def _version(command: list[str]) -> str:
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = (done.stdout or done.stderr).strip().splitlines()
    return lines[0].strip() if lines else ""


def renderer_label(renderer: Renderer) -> str:
    if not renderer.available:
        return "없음"
    office = _version([renderer.soffice, "--version"]) or "LibreOffice"
    office = " ".join(office.split()[:2]) if office.startswith("LibreOffice") else f"LibreOffice ({office})"
    poppler = _version([renderer.pdftoppm, "-v"]).replace(" version ", " ") or "pdftoppm"
    return f"{office} PDF 변환 + {poppler} PNG, {DPI}dpi"


def _fontconfig(folder: Path) -> Path:
    """앱에 든 Noto Sans KR을 LibreOffice가 찾게 한다(사용자 글꼴 폴더에 설치하지 않는다). Linux fontconfig용이다."""
    from slidecaptain.fonts.installer import _bundled_font_paths

    font_dir = _bundled_font_paths()[0].parent
    conf = folder / "fonts.conf"
    conf.write_text(
        '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n<fontconfig>\n'
        '  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>\n'
        f"  <dir>{html.escape(str(font_dir))}</dir>\n"
        f"  <cachedir>{html.escape(str(folder / 'fc-cache'))}</cachedir>\n"
        "</fontconfig>\n", encoding="utf-8")
    return conf


def _run(command: list[str], env: dict) -> str | None:
    """실패하면 이유 문자열, 성공하면 None."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, env=env,
                              encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return f"{Path(command[0]).name}이(가) {TIMEOUT_SECONDS}초 안에 끝나지 않았습니다"
    except OSError as exc:
        return f"{Path(command[0]).name}을(를) 실행하지 못했습니다: {exc}"
    if done.returncode != 0:
        tail = (done.stderr or done.stdout).strip().splitlines()[-1:] or [""]
        return f"{Path(command[0]).name}이(가) 종료 코드 {done.returncode}로 끝났습니다 {tail[0]}".strip()
    return None


def render_pngs(pptx: Path, folder: Path, slide_count: int, renderer: Renderer) -> tuple[list[str], str]:
    """(PNG 파일 이름 목록, 실패 이유). 실패하면 목록은 비고 폴더에 PNG를 남기지 않는다."""
    if not renderer.available:
        return [], renderer.reason
    with tempfile.TemporaryDirectory(prefix="slidecaptain-preview-") as tmp:
        work = Path(tmp)
        source = work / "deck.pptx"  # 한글, 공백이 든 이름을 LibreOffice 명령줄에 넘기지 않는다
        shutil.copyfile(pptx, source)
        env = dict(os.environ)
        if sys.platform.startswith("linux"):
            env["FONTCONFIG_FILE"] = str(_fontconfig(work))
        failure = _run([renderer.soffice, f"-env:UserInstallation={(work / 'profile').as_uri()}", "--headless",
                        "--norestore", "--convert-to", "pdf", "--outdir", str(work / "pdf"), str(source)], env)
        pdf = work / "pdf" / "deck.pdf"
        if failure is None and not pdf.is_file():
            failure = "LibreOffice가 PDF를 만들지 않았습니다"
        if failure is None:
            failure = _run([renderer.pdftoppm, "-r", str(DPI), "-png", str(pdf), str(work / "page")], env)
        if failure is not None:
            return [], f"미리보기를 만들지 못했습니다: {failure}"
        pages = sorted(work.glob("page-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
        if len(pages) != slide_count:
            return [], f"미리보기 쪽수({len(pages)})가 슬라이드 수({slide_count})와 달라 그림을 쓰지 않았습니다"
        names = []
        for number, page in enumerate(pages, start=1):
            name = f"slide-{number:02d}.png"
            shutil.copyfile(page, folder / name)
            names.append(name)
        return names, ""


def slide_entries(deck: Deck, plan_slides, quality: QualityReport) -> list[SlideEntry]:
    """PPTX의 장 순서(렌더 계획 순서)대로 장 번호, 제목, 그 장에 걸린 품질 문제를 모은다."""
    chapters = {chapter.id: chapter for chapter in deck.structure.chapters}
    slots = {slide.chapter_id: slide.slots for slide in deck.slides}
    entries = []
    for number, plan in enumerate(plan_slides, start=1):
        slot = slots.get(plan.chapter_id)
        title = (getattr(slot, "title", "") if plan.template == "cover" else
                 getattr(slot, "section_title", "") if plan.template == "divider" else "")
        if not title and plan.chapter_id in chapters:
            title = chapters[plan.chapter_id].topic
        issues = [f"{check.name}: {check.detail}" for check in quality.checks
                  if check.status == "failed" and plan.chapter_id in check.chapter_ids]
        issues += [f"용량 경고: {warning.message}" for warning in plan.warnings]
        entries.append(SlideEntry(number=number, title=title or plan.chapter_id, chapter_id=plan.chapter_id,
                                  image=None, issues=issues))
    return entries


_STATUS_KO = {"passed": "통과", "failed": "실패", "not_run": "실행 안 함"}

_STYLE = """
body{font-family:"Noto Sans KR","Malgun Gothic","Apple SD Gothic Neo",sans-serif;margin:24px;color:#1f2933;background:#f5f7fa}
h1{font-size:22px;margin:0 0 4px}
.meta{color:#52606d;font-size:14px;margin-bottom:16px}
table{border-collapse:collapse;background:#fff;font-size:13px;margin-bottom:24px}
th,td{border:1px solid #d9e2ec;padding:6px 10px;text-align:left;vertical-align:top}
.slide{background:#fff;border:1px solid #d9e2ec;border-radius:6px;padding:16px;margin-bottom:20px}
.slide h2{font-size:17px;margin:0 0 10px}
.slide img{width:100%;max-width:960px;border:1px solid #cbd2d9;display:block}
.none{border:1px dashed #9aa5b1;padding:40px;color:#52606d;max-width:880px}
.issues{color:#ab091e;font-size:13px}
.ok{color:#2f8132;font-size:13px}
"""


def build_html(*, title: str, slides: list[SlideEntry], renderer: str, status: str, reason: str,
               checks: list) -> str:
    e = html.escape
    rows = "".join(
        f"<tr><td>{e(check.name)}</td><td>{e(_STATUS_KO.get(check.status, check.status))}</td>"
        f"<td>{check.failed}/{check.evaluated}</td><td>{e(check.detail)}</td></tr>" for check in checks)
    parts = [
        "<!DOCTYPE html>\n<html lang=\"ko\"><head><meta charset=\"utf-8\">",
        f"<title>{e(title)} 미리보기</title><style>{_STYLE}</style></head><body>",
        f"<h1>{e(title)}</h1>",
        f"<div class=\"meta\">슬라이드 {len(slides)}장 | 렌더러: {e(renderer)}"
        + (f" | 미리보기 없음: {e(reason)}" if status != "rendered" else "") + "</div>",
        "<table><thead><tr><th>사전 점검</th><th>결과</th><th>실패/평가</th><th>설명</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>",
        "<table><thead><tr><th>장</th><th>제목</th><th>렌더러</th></tr></thead><tbody>"
        + "".join(f"<tr><td><a href=\"#slide-{s.number}\">{s.number}</a></td><td>{e(s.title)}</td>"
                  f"<td>{e(renderer)}</td></tr>" for s in slides)
        + "</tbody></table>",
    ]
    for s in slides:
        picture = (f"<img src=\"{e(s.image)}\" alt=\"{s.number}장 미리보기\">" if s.image
                   else f"<div class=\"none\">미리보기 없음: {e(reason)}</div>")
        quality = ("<ul class=\"issues\">" + "".join(f"<li>{e(i)}</li>" for i in s.issues) + "</ul>"
                   if s.issues else "<p class=\"ok\">이 장에 걸린 사전 점검 실패와 용량 경고가 없습니다.</p>")
        parts.append(f"<section class=\"slide\" id=\"slide-{s.number}\"><h2>{s.number}. {e(s.title)}</h2>"
                     f"{picture}{quality}<p class=\"meta\">렌더러: {e(renderer)}</p></section>")
    parts.append("</body></html>\n")
    return "\n".join(parts)


def make_preview(pptx: Path, deck: Deck, plan_slides, quality: QualityReport) -> dict:
    """pptx 옆에 `<pptx 이름>.preview/` 폴더를 만들고 PNG, index.html, preview.json을 쓴다. 결과 요약을 돌려준다."""
    pptx = Path(pptx)
    folder = pptx.with_name(pptx.stem + ".preview")
    folder.mkdir(exist_ok=True)
    entries = slide_entries(deck, plan_slides, quality)
    renderer = find_renderer()
    images, reason = render_pngs(pptx, folder, len(entries), renderer)
    for entry, image in zip(entries, images):
        entry.image = image
    status = "rendered" if images else "unavailable"
    label = renderer_label(renderer) if status == "rendered" else "없음"
    index = folder / "index.html"
    index.write_text(build_html(title=deck.meta.title, slides=entries, renderer=label, status=status,
                                reason=reason, checks=quality.checks), encoding="utf-8")
    summary = {
        "status": status,
        "reason": reason,
        "renderer": label,
        "folder": str(folder),
        "html": str(index),
        "images": [str(folder / image) for image in images],
        "slide_count": len(entries),
    }
    (folder / "preview.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary
