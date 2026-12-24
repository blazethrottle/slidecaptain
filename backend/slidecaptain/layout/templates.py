"""템플릿 6종: 슬롯 내용 → 프레임 목록. 좌표는 전부 프리셋 수치의 수식 결과다 (설계서 5.4).

같은 역할은 모든 장에서 같은 위치: 수식에 슬롯 내용이 들어가지 않는다
(내용은 프레임 안에 담길 뿐, 프레임을 움직이지 못한다).
"""

from collections.abc import Callable

from slidecaptain.metrics.capacity import (
    _content_geometry,
    content_geometry,
    callout_geometry,
    card_geometry,
    cards_geometry,
    TITLE_FIT_FLOORS,
    cover_geometry,
    divider_geometry,
    line_height_pt,
    matrix_geometry,
    max_lines,
    measure_bullets,
    measure_lines,
    process_geometry,
)
from slidecaptain.metrics.color import readable_text_color
from slidecaptain.metrics.line_breaker import break_paragraph
from slidecaptain.models.deck import (
    Bullet,
    BulletBoxSlots,
    CalloutSlots,
    CardItem,
    CardsSlots,
    Chapter,
    CompareSlots,
    CoverSlots,
    DividerSlots,
    MatrixSlots,
    ProcessSlots,
    SummarySlots,
    TableSlots,
)
from slidecaptain.models.preset import Preset
from slidecaptain.models.render import CapacityWarning, Frame, Para, SlidePlan, TablePlan

FontPresets = Callable[[str], Preset]  # 요소 열쇠 -> 그 요소의 글자 배율을 곱한 프리셋 (D3c-2)


def _font_preset(preset: Preset, scale: float) -> Preset:
    """글자 역할 크기에만 배율을 곱한 프리셋 사본 (D3c-2, 계획 4.4).

    요소 하나의 문단과 용량 경고에만 쓴다. 위치와 높이(slide_geometry, 템플릿별 기하)는 원래 프리셋으로 계산하므로
    바뀌지 않는다(재리뷰 RR2). 문단 크기는 OOXML의 저장 단위인 1/100pt로 반올림한다. 검증을 거치지 않는
    사본이라 프리셋의 글자 하한 규칙에 걸리지 않는다(하한 아래는 엔진이 경고로 알린다)."""
    if scale == 1:
        return preset
    roles = preset.font_roles
    scaled = {name: round(value * scale, 2) for name, value in roles.model_dump().items()
              if isinstance(value, (int, float)) and not isinstance(value, bool) and name.endswith("_pt")}
    return preset.model_copy(update={"font_roles": roles.model_copy(update=scaled)})


# 제목 맞춤 (2026-10-20 사용자 결정: 회사 PC 이월표 (22) A, (21) A). 장 제목 28pt, 표지 제목 36pt, 섹션 제목 32pt가 칸에
# 들어가지 않으면 1pt씩 줄이되, 키우기 전의 기본 크기(capacity.TITLE_FIT_FLOORS) 아래로는 줄이지 않는다. 종전 크기에서
# 칸에 들어가던 제목은 반드시 들어가므로 업데이트 뒤에 넘침 경고나 도식 장의 렌더 막힘이 새로 생기지 않는다(리뷰 TCR-01,
# TCR-06). 어느 크기도 들어가지 않으면 하한 크기로 그리고 넘침 경고는 종전처럼 난다. 직접 수정으로 크기를 정한 제목은
# 맞추지 않고 맞춤 전 크기에 배율을 곱해 그린다(build_slide, 확인 리뷰 TFR-01)


def fitted_font_pt(text: str, width_pt: float, height_pt: float, font_pt: float, floor_pt: float, bold: bool,
                   preset: Preset, metrics) -> float:
    """높이가 고정된 칸에 줄바꿈 결과가 들어가는 가장 큰 글자 크기. 판정은 넘침 경고(_fixed_height_warning)와 같다."""
    floor = min(font_pt, floor_pt)
    if not text:
        return font_pt
    s = preset.spacing
    size = font_pt
    while size > floor:
        if measure_lines(text, width_pt, size, metrics.face(bold), s) <= max_lines(height_pt, size, s.line_spacing):
            return size
        size = round(max(floor, size - 1), 2)
    return floor


def fit_title_preset(preset: Preset, key: str, text: str, metrics) -> Preset:
    """제목 요소(key: title, cover_title, section_title)의 글자 크기를 칸에 맞춘 프리셋."""
    role, floor = TITLE_FIT_FLOORS[key]
    if key == "title":
        width, height = slide_geometry(preset)["content_width"], preset.spacing.title_height
    else:
        geo = cover_geometry(preset) if key == "cover_title" else divider_geometry(preset)
        width, height = geo["w"], geo["fields"][key][1]
    start = getattr(preset.font_roles, role)
    size = fitted_font_pt(text, width, height, start, floor, True, preset, metrics)
    if size == start:
        return preset
    return preset.model_copy(update={"font_roles": preset.font_roles.model_copy(update={role: size})})


def _para_lines(
    text: str, width_pt: float, font_pt: float, bold: bool, preset: Preset, metrics
) -> list[str]:
    """미리보기가 그대로 그릴 줄바꿈 결과. 분량 실측(measure_lines)과 같은 규칙이다."""
    return break_paragraph(text, width_pt, font_pt, metrics.face(bold), preset.spacing.safety_ratio)


def _bullet_paras(
    bullets: list[Bullet], area_width_pt: float, preset: Preset, metrics, color: str | None = None
) -> list[Para]:
    """color를 생략하면 기본 본문색(c.text)이다. cards 템플릿의 emphasis 카드처럼 어두운
    배경 위에서는 호출자가 휘도로 계산한 색을 넘긴다 (2026-09-07 DB-2)."""
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    text_color = color if color is not None else c.text
    return [
        Para(
            text=b.text, level=b.level, font_pt=r.body_pt, color=text_color, bullet=True,
            lines=_para_lines(
                b.text, area_width_pt - s.bullet_indent * (b.level + 1), r.body_pt, False, preset, metrics
            ),
        )
        for b in bullets
    ]


def slide_geometry(preset: Preset, eyebrow: str = "", subtitle: str = "") -> dict[str, float]:
    """이 슬라이드의 세로 좌표. 공통 슬롯 유무에 따라 제목과 본문이 내려간다 (2026-09-07 DA-4).

    본문 상단을 빌더마다 따로 계산하면 새 슬롯이 어느 템플릿에서만 누락된다. 계산은 여기 하나뿐이고
    `_content_geometry` 를 직접 부르는 곳도 이 함수뿐이다(테스트가 강제한다).
    슬롯이 둘 다 비면 결과가 종전 값과 완전히 같아야 한다.
    """

    s, r = preset.spacing, preset.font_roles
    # 오프셋 산식의 진본은 capacity.common_slot_offset 이다. 레이아웃과 계약이 같은 값을 써야
    # 카드 높이와 계약 상한이 어긋나지 않는다 (2026-09-07 재작업)
    g = content_geometry(preset, eyebrow, subtitle)
    eyebrow_h = r.eyebrow_pt * s.line_spacing if eyebrow else 0.0
    subtitle_h = r.subtitle_pt * s.line_spacing if subtitle else 0.0
    g["eyebrow_y"] = s.margin_top
    g["eyebrow_h"] = eyebrow_h
    g["title_y"] = s.margin_top + (eyebrow_h + s.eyebrow_gap if eyebrow else 0.0)
    g["subtitle_y"] = g["title_y"] + s.title_height + s.subtitle_gap
    g["subtitle_h"] = subtitle_h
    return g


def common_slot_warnings(chapter: Chapter, g: dict, eyebrow: str, subtitle: str,
                         preset: Preset, metrics, fp: FontPresets | None = None) -> list[CapacityWarning]:
    """제목과 각주에는 있던 넘침 경고를 이 두 슬롯에도 건다 (2026-09-07 최종 리뷰 major).

    프레임 높이는 한 줄로 고정인데 텍스트는 폭에 따라 여러 줄로 꺾이므로, 경고가 없으면
    긴 문구가 아래 요소를 소리 없이 침범한다.
    """

    warnings: list[CapacityWarning] = []
    for slot, text, role, bold, height in (
        ("eyebrow", eyebrow, "eyebrow_pt", True, g["eyebrow_h"]),
        ("subtitle", subtitle, "subtitle_pt", False, g["subtitle_h"]),
    ):
        font_pt = getattr((fp(slot) if fp else preset).font_roles, role)
        warning = _fixed_height_warning(
            chapter, slot, text, g["content_width"], height, font_pt, bold, preset, metrics
        )
        if warning is not None:
            warnings.append(warning)
    return warnings


def _common_slot_frames(chapter: Chapter, g: dict, eyebrow: str, subtitle: str,
                        preset: Preset, metrics, fp: FontPresets | None = None) -> list[Frame]:
    """값이 있을 때만 프레임을 만든다. 비어 있으면 편집 진입은 속성 패널이 맡는다 (DA-4 결정)."""

    c = preset.colors
    fp = fp or (lambda _key: preset)
    frames: list[Frame] = []
    if eyebrow:
        r = fp("eyebrow").font_roles
        frames.append(Frame(
            name=f"{chapter.id}:eyebrow",
            x=preset.spacing.margin_left, y=g["eyebrow_y"], w=g["content_width"], h=g["eyebrow_h"],
            paras=[Para(
                text=eyebrow, font_pt=r.eyebrow_pt, bold=True, color=c.accent1,
                lines=_para_lines(eyebrow, g["content_width"], r.eyebrow_pt, True, preset, metrics),
            )],
        ))
    if subtitle:
        r = fp("subtitle").font_roles
        frames.append(Frame(
            name=f"{chapter.id}:subtitle",
            x=preset.spacing.margin_left, y=g["subtitle_y"], w=g["content_width"], h=g["subtitle_h"],
            paras=[Para(
                text=subtitle, font_pt=r.subtitle_pt, color=c.ink_soft,
                lines=_para_lines(subtitle, g["content_width"], r.subtitle_pt, False, preset, metrics),
            )],
        ))
    return frames


def _title_frame(chapter: Chapter, preset: Preset, metrics, g: dict | None = None) -> Frame:
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    g = g if g is not None else slide_geometry(preset)
    return Frame(
        name=f"{chapter.id}:title",
        x=s.margin_left,
        y=g["title_y"],
        w=g["content_width"],
        h=s.title_height,
        paras=[Para(
            text=chapter.topic, font_pt=r.title_pt, bold=True, color=c.text,
            lines=_para_lines(chapter.topic, g["content_width"], r.title_pt, True, preset, metrics),
        )],
    )


def _footnote_frame(chapter: Chapter, text: str, preset: Preset, metrics) -> Frame:
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    g = slide_geometry(preset)
    return Frame(
        name=f"{chapter.id}:footnote",
        x=s.margin_left,
        y=g["footnote_top"],
        w=g["content_width"],
        h=s.footnote_height,
        paras=[Para(
            text=text, font_pt=r.footnote_pt, color=c.text,
            lines=_para_lines(text, g["content_width"], r.footnote_pt, False, preset, metrics),
        )],
    )


def _page_number_frame(chapter: Chapter, page_no: int, preset: Preset) -> Frame:
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    return Frame(
        name=f"{chapter.id}:page_number",
        x=preset.page_width_pt - s.margin_right - s.page_number_width,
        y=preset.page_height_pt - s.page_number_bottom,
        w=s.page_number_width,
        h=s.page_number_height,
        paras=[Para(
            text=str(page_no), font_pt=r.page_number_pt, color=c.text, align="right",
            lines=[str(page_no)],
        )],
    )


def _conclusion_box_frame(chapter: Chapter, text: str, y: float, preset: Preset, metrics) -> Frame:
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    g = slide_geometry(preset)
    inner_w = g["content_width"] - 2 * s.box_padding
    return Frame(
        name=f"{chapter.id}:conclusion",
        x=s.margin_left,
        y=y,
        w=g["content_width"],
        h=s.box_height,
        fill=c.box_fill,
        border=c.border,
        paras=[Para(
            text=text, font_pt=r.box_pt, bold=True, color=c.accent,
            lines=_para_lines(text, inner_w, r.box_pt, True, preset, metrics),
        )],
    )


def _measure_warning(
    chapter: Chapter, slot: str, needed: float, available: float
) -> CapacityWarning:
    return CapacityWarning(
        chapter_id=chapter.id,
        slot=slot,
        message=f"{slot} 분량이 영역을 {needed - available:.0f}pt 넘습니다. 내용을 줄이거나 장을 나누세요",
        needed_pt=needed,
        available_pt=available,
    )


def _conclusion_warning(chapter: Chapter, text: str, preset: Preset, metrics) -> CapacityWarning | None:
    """결론 박스는 높이가 고정이므로, 굵은 글꼴 폭으로 실측해 초과를 잡는다."""
    s, r = preset.spacing, preset.font_roles
    g = slide_geometry(preset)
    inner_w = g["content_width"] - 2 * s.box_padding
    inner_h = s.box_height - 2 * s.box_padding
    capacity = max_lines(inner_h, r.box_pt, s.line_spacing)
    lines = measure_lines(text, inner_w, r.box_pt, metrics.face(True), s)
    if lines <= capacity:
        return None
    lh = line_height_pt(r.box_pt, s.line_spacing)
    return _measure_warning(chapter, "conclusion", lines * lh, inner_h)


def _fixed_height_warning(
    chapter: Chapter, slot: str, text: str,
    width_pt: float, height_pt: float, font_pt: float, bold: bool,
    preset: Preset, metrics,
) -> CapacityWarning | None:
    """높이가 고정된 한 줄성 영역(제목, 각주, 카드 소제목)의 초과를 실측으로 잡는다."""
    if not text:
        return None
    s = preset.spacing
    capacity = max_lines(height_pt, font_pt, s.line_spacing)
    lines = measure_lines(text, width_pt, font_pt, metrics.face(bold), s)
    if lines <= capacity:
        return None
    lh = line_height_pt(font_pt, s.line_spacing)
    return _measure_warning(chapter, slot, lines * lh, height_pt)


def _title_warning(chapter: Chapter, preset: Preset, metrics) -> CapacityWarning | None:
    s, r = preset.spacing, preset.font_roles
    g = slide_geometry(preset)
    return _fixed_height_warning(
        chapter, "title", chapter.topic, g["content_width"], s.title_height, r.title_pt, True,
        preset, metrics,
    )


def _footnote_warning(chapter: Chapter, text: str, preset: Preset, metrics) -> CapacityWarning | None:
    s, r = preset.spacing, preset.font_roles
    g = slide_geometry(preset)
    return _fixed_height_warning(
        chapter, "footnote", text, g["content_width"], s.footnote_height, r.footnote_pt, False,
        preset, metrics,
    )


def _build_cover(chapter: Chapter, slots: CoverSlots, preset: Preset, metrics, presenter: str,
                 fp: FontPresets | None = None) -> SlidePlan:
    c = preset.colors
    fp = fp or (lambda _key: preset)
    geo = cover_geometry(preset)
    x, w, f = geo["x"], geo["w"], geo["fields"]
    # 칸별 (텍스트, 폭, 글꼴 크기, 굵기). 높이가 고정된 한 줄성 영역이라 넘침을 실측으로 잡는다
    # (2026-09-02 Critical 묶음 태스크 C: 종전에는 표지에 경고 함수가 없어 4줄 제목도 경고 0건이었다)
    specs = {
        "cover_title": (slots.title, w, "cover_title_pt", True, c.text),
        "subtitle": (slots.subtitle, w, "subtitle_pt", False, c.accent),
        "date": (slots.date, w / 2, "body_pt", False, c.text),
        # 보고자는 메타에서 온다 (장 제목을 chapter.topic에서 그리는 것과 같은 방식). 피보고자는 그리지 않는다
        "presenter": (presenter, w / 2, "body_pt", False, c.text),
    }
    frames = []
    warnings = []
    for slot, (text, width, role, bold, color) in specs.items():
        font_pt = getattr(fp(slot).font_roles, role)
        y, h = f[slot]
        frames.append(Frame(
            name=f"{chapter.id}:{slot}", x=x, y=y, w=width, h=h,
            paras=[Para(
                text=text, font_pt=font_pt, bold=bold, color=color,
                lines=_para_lines(text, width, font_pt, bold, preset, metrics),
            )],
        ))
        if (fw := _fixed_height_warning(chapter, slot, text, width, h, font_pt, bold, preset, metrics)) is not None:
            warnings.append(fw)
    return SlidePlan(chapter_id=chapter.id, template="cover", frames=frames, warnings=warnings)


def _build_divider(
    chapter: Chapter, slots: DividerSlots, page_no: int, preset: Preset, metrics, fp: FontPresets | None = None,
) -> SlidePlan:
    c = preset.colors
    fp = fp or (lambda _key: preset)
    geo = divider_geometry(preset)
    x, w, f = geo["x"], geo["w"], geo["fields"]
    specs = {
        "section_no": (slots.section_no, "subtitle_pt", False, c.accent),
        "section_title": (slots.section_title, "section_title_pt", True, c.text),
    }
    frames = []
    warnings = []
    for slot, (text, role, bold, color) in specs.items():
        font_pt = getattr(fp(slot).font_roles, role)
        y, h = f[slot]
        frames.append(Frame(
            name=f"{chapter.id}:{slot}", x=x, y=y, w=w, h=h,
            paras=[Para(
                text=text, font_pt=font_pt, bold=bold, color=color,
                lines=_para_lines(text, w, font_pt, bold, preset, metrics),
            )],
        ))
        if (fw := _fixed_height_warning(chapter, slot, text, w, h, font_pt, bold, preset, metrics)) is not None:
            warnings.append(fw)
    return SlidePlan(chapter_id=chapter.id, template="divider", frames=frames, warnings=warnings)


def _build_bullet_box(
    chapter: Chapter, slots: BulletBoxSlots, page_no: int, preset: Preset, metrics,
    eyebrow: str = "", subtitle: str = "", fp: FontPresets | None = None,
) -> SlidePlan:
    fp = fp or (lambda _key: preset)  # D3c-2: 요소마다 글자 배율을 곱한 프리셋
    s = preset.spacing
    g = slide_geometry(preset, eyebrow, subtitle)
    bullets_h = g["content_bottom"] - g["content_top"] - s.box_height - s.box_gap
    warnings = []
    if (tw := _title_warning(chapter, fp("title"), metrics)) is not None:
        warnings.append(tw)
    measure = measure_bullets(
        slots.bullets, g["content_width"], fp("bullets").font_roles.body_pt, metrics.face(False), s
    )
    if measure.total_height_pt > bullets_h:
        warnings.append(_measure_warning(chapter, "bullets", measure.total_height_pt, bullets_h))
    if (cw := _conclusion_warning(chapter, slots.conclusion, fp("conclusion"), metrics)) is not None:
        warnings.append(cw)
    if (fw := _footnote_warning(chapter, slots.footnote, fp("footnote"), metrics)) is not None:
        warnings.append(fw)
    frames = [
        _title_frame(chapter, fp("title"), metrics, g),
        Frame(
            name=f"{chapter.id}:bullets",
            x=s.margin_left, y=g["content_top"], w=g["content_width"], h=bullets_h,
            paras=_bullet_paras(slots.bullets, g["content_width"], fp("bullets"), metrics),
        ),
        _conclusion_box_frame(chapter, slots.conclusion, g["content_bottom"] - s.box_height, fp("conclusion"), metrics),
        _page_number_frame(chapter, page_no, preset),
    ]
    if slots.footnote:
        frames.insert(3, _footnote_frame(chapter, slots.footnote, fp("footnote"), metrics))
    return SlidePlan(chapter_id=chapter.id, template="bullet_box", frames=frames, warnings=warnings)


def _build_summary(
    chapter: Chapter, slots: SummarySlots, page_no: int, preset: Preset, metrics,
    eyebrow: str = "", subtitle: str = "", fp: FontPresets | None = None,
) -> SlidePlan:
    fp = fp or (lambda _key: preset)  # D3c-2: 요소마다 글자 배율을 곱한 프리셋
    s = preset.spacing
    g = slide_geometry(preset, eyebrow, subtitle)
    points_top = g["content_top"] + s.box_height + s.summary_box_gap
    points_h = g["content_bottom"] - points_top
    warnings = []
    if (tw := _title_warning(chapter, fp("title"), metrics)) is not None:
        warnings.append(tw)
    measure = measure_bullets(
        slots.points, g["content_width"], fp("points").font_roles.body_pt, metrics.face(False), s
    )
    if measure.total_height_pt > points_h:
        warnings.append(_measure_warning(chapter, "points", measure.total_height_pt, points_h))
    if (cw := _conclusion_warning(chapter, slots.conclusion, fp("conclusion"), metrics)) is not None:
        warnings.append(cw)
    frames = [
        _title_frame(chapter, fp("title"), metrics, g),
        _conclusion_box_frame(chapter, slots.conclusion, g["content_top"], fp("conclusion"), metrics),
        Frame(
            name=f"{chapter.id}:points",
            x=s.margin_left, y=points_top, w=g["content_width"], h=points_h,
            paras=_bullet_paras(slots.points, g["content_width"], fp("points"), metrics),
        ),
        _page_number_frame(chapter, page_no, preset),
    ]
    return SlidePlan(chapter_id=chapter.id, template="summary", frames=frames, warnings=warnings)


def _table_col_widths(slots: TableSlots, frame_w: float, preset: Preset, metrics) -> list[float]:
    """열 폭은 열 내용의 최대 실측 폭에 비례 배분하되, 최소 폭을 보장하고 합을 프레임 폭에 맞춘다.

    열이 많으면 `table_min_col_width`(기본 60pt) 그대로는 열 수 * 최소 폭이 프레임 폭을 넘을 수 있다
    (실측 n=40 -> -1480pt). 그래서 최소 폭 자체를 `frame_w / n`으로도 낮춘다(그러면 열 수만큼 채워도
    프레임 폭을 넘지 않는다). 그래도 비례 배분 뒤 보정으로 합이 넘치면, 넘친 만큼을 한 열에서 몰아
    빼지 않고 최소 폭을 넘는 여유(slack)에 비례해 여러 열에서 나눠 회수한다: 최소 폭이 frame_w/n
    이하이므로 여유의 합은 항상 초과분 이상이라, 회수 뒤에도 모든 열이 최소 폭 이상으로 남는다.
    """
    s, r = preset.spacing, preset.font_roles
    n = len(slots.columns)
    min_w = min(s.table_min_col_width, frame_w / n)
    raw: list[float] = []
    for col_idx, col_name in enumerate(slots.columns):
        header_w = metrics.face(True).width_pt(col_name, r.table_pt)  # 머리글은 굵은 글꼴
        cell_w = max(
            (metrics.face(False).width_pt(row[col_idx], r.table_pt) for row in slots.rows),
            default=0.0,
        )
        raw.append(max(header_w, cell_w) + 2 * s.table_cell_pad_x)
    scale = frame_w / sum(raw)
    widths = [max(w * scale, min_w) for w in raw]
    excess = sum(widths) - frame_w
    if excess > 0:
        slack = [w - min_w for w in widths]
        total_slack = sum(slack)
        widths = [w - excess * (sl / total_slack) for w, sl in zip(widths, slack)]
    return widths


def _build_table(
    chapter: Chapter, slots: TableSlots, page_no: int, preset: Preset, metrics,
    eyebrow: str = "", subtitle: str = "", fp: FontPresets | None = None,
) -> SlidePlan:
    fp = fp or (lambda _key: preset)  # D3c-2: 요소마다 글자 배율을 곱한 프리셋
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    g = slide_geometry(preset, eyebrow, subtitle)
    table_h = g["content_bottom"] - g["content_top"]
    col_widths = _table_col_widths(slots, g["content_width"], preset, metrics)
    lh = line_height_pt(r.table_pt, s.line_spacing)

    def row_lines(cells: list[str], bold: bool) -> list[list[str]]:
        face = metrics.face(bold)
        return [
            break_paragraph(cell, col_widths[i] - 2 * s.table_cell_pad_x, r.table_pt, face, s.safety_ratio)
            for i, cell in enumerate(cells)
        ]

    header_lines = row_lines(slots.columns, True)
    cell_lines = [row_lines(row, False) for row in slots.rows]

    def row_height(lines_by_cell: list[list[str]]) -> float:
        return max(len(lines) for lines in lines_by_cell) * lh + 2 * s.table_cell_pad_y

    row_heights = [row_height(header_lines)] + [row_height(c) for c in cell_lines]
    warnings = []
    if (tw := _title_warning(chapter, fp("title"), metrics)) is not None:
        warnings.append(tw)
    total_h = sum(row_heights)
    if total_h > table_h:
        warnings.append(_measure_warning(chapter, "table", total_h, table_h))
    if (fw := _footnote_warning(chapter, slots.footnote, fp("footnote"), metrics)) is not None:
        warnings.append(fw)
    frames = [
        _title_frame(chapter, fp("title"), metrics, g),
        Frame(
            name=f"{chapter.id}:table",
            x=s.margin_left, y=g["content_top"], w=g["content_width"], h=table_h,
            table=TablePlan(
                col_widths_pt=col_widths,
                header=slots.columns,
                rows=slots.rows,
                font_pt=r.table_pt,
                header_fill=c.table_header_fill,
                row_heights_pt=row_heights,
                header_lines=header_lines,
                cell_lines=cell_lines,
            ),
        ),
        _page_number_frame(chapter, page_no, preset),
    ]
    if slots.footnote:
        frames.insert(2, _footnote_frame(chapter, slots.footnote, fp("footnote"), metrics))
    return SlidePlan(chapter_id=chapter.id, template="table", frames=frames, warnings=warnings)


def _build_compare2(
    chapter: Chapter, slots: CompareSlots, page_no: int, preset: Preset, metrics,
    eyebrow: str = "", subtitle: str = "", fp: FontPresets | None = None,
) -> SlidePlan:
    fp = fp or (lambda _key: preset)  # D3c-2: 요소마다 글자 배율을 곱한 프리셋
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    g = slide_geometry(preset, eyebrow, subtitle)
    card = card_geometry(preset, eyebrow, subtitle)  # 계약(capacity_contract)과 같은 기하 함수를 쓴다 (2026-09-02 태스크 A)
    card_h, card_w, inner_w = card["card_h"], card["card_w"], card["inner_w"]
    warnings = []
    if (tw := _title_warning(chapter, fp("title"), metrics)) is not None:
        warnings.append(tw)
    if (cw := _conclusion_warning(chapter, slots.conclusion, fp("conclusion"), metrics)) is not None:
        warnings.append(cw)

    def card_frame(name: str, card_slots, x: float) -> Frame:
        pk = fp(name)
        rk = pk.font_roles
        paras = [Para(
            text=card_slots.heading, font_pt=rk.body_pt, bold=True, color=c.accent,
            lines=_para_lines(card_slots.heading, inner_w, rk.body_pt, True, preset, metrics),
        )]
        paras += _bullet_paras(card_slots.bullets, inner_w, pk, metrics)
        if (hw := _fixed_height_warning(
            chapter, f"{name}_heading", card_slots.heading,
            inner_w, s.card_heading_height, rk.body_pt, True,
            preset, metrics,
        )) is not None:
            warnings.append(hw)
        bullets_h_available = card["bullets_h"]
        measure = measure_bullets(card_slots.bullets, inner_w, rk.body_pt, metrics.face(False), s)
        if measure.total_height_pt > bullets_h_available:
            warnings.append(_measure_warning(chapter, name, measure.total_height_pt, bullets_h_available))
        return Frame(
            name=f"{chapter.id}:{name}",
            x=x, y=g["content_top"], w=card_w, h=card_h,
            border=c.border,
            paras=paras,
        )

    frames = [
        _title_frame(chapter, fp("title"), metrics, g),
        card_frame("left_card", slots.left, s.margin_left),
        card_frame("right_card", slots.right, s.margin_left + card_w + s.card_gap),
        _conclusion_box_frame(chapter, slots.conclusion, g["content_bottom"] - s.box_height, fp("conclusion"), metrics),
        _page_number_frame(chapter, page_no, preset),
    ]
    return SlidePlan(chapter_id=chapter.id, template="compare2", frames=frames, warnings=warnings)


def _build_callout(
    chapter: Chapter, slots: CalloutSlots, page_no: int, preset: Preset, metrics,
    eyebrow: str = "", subtitle: str = "", fp: FontPresets | None = None,
) -> SlidePlan:
    """전폭 강조 밴드 하나가 본문의 전부다 (2026-09-07 DB-1, 벤치마크 원형 2: 슬라이드 절반에서 관측).

    글자색은 채움색(tone 역할)의 상대 휘도로 정한다: 역할 이름 대 글자색의 고정 매핑표를 쓰지
    않는 이유는 DA-3처럼 프리셋 색값 자체가 나중에 바뀔 수 있어서다(metrics.color 참고).
    가운데 정렬(align, valign)은 작은 결론 상자와 달리 밴드가 슬라이드에서 가장 큰 시각 요소라
    내용 길이와 무관하게 균형 잡힌 배너로 보이게 하는 판단이다.
    """
    fp = fp or (lambda _key: preset)  # D3c-2: 요소마다 글자 배율을 곱한 프리셋
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    g = slide_geometry(preset, eyebrow, subtitle)
    band = callout_geometry(preset, eyebrow, subtitle)
    warnings = []
    if (tw := _title_warning(chapter, fp("title"), metrics)) is not None:
        warnings.append(tw)
    box_pt = fp("text").font_roles.box_pt
    lines = measure_lines(slots.text, band["inner_w"], box_pt, metrics.face(True), s)
    if lines > max_lines(band["inner_h"], box_pt, s.line_spacing):
        lh = line_height_pt(box_pt, s.line_spacing)
        warnings.append(_measure_warning(chapter, "text", lines * lh, band["inner_h"]))
    fill = getattr(c, slots.tone)
    text_color = readable_text_color(fill, light=c.background, dark=c.text)
    frames = [
        _title_frame(chapter, fp("title"), metrics, g),
        Frame(
            name=f"{chapter.id}:text",
            x=s.margin_left, y=band["band_y"], w=g["content_width"], h=band["band_h"],
            fill=fill,
            radius_pt=s.callout_radius_pt,
            valign="middle",
            paras=[Para(
                text=slots.text, font_pt=box_pt, bold=True, color=text_color, align="center",
                lines=_para_lines(slots.text, band["inner_w"], box_pt, True, preset, metrics),
            )],
        ),
        _page_number_frame(chapter, page_no, preset),
    ]
    return SlidePlan(chapter_id=chapter.id, template="callout", frames=frames, warnings=warnings)


def _build_cards(
    chapter: Chapter, slots: CardsSlots, page_no: int, preset: Preset, metrics,
    eyebrow: str = "", subtitle: str = "", fp: FontPresets | None = None,
) -> SlidePlan:
    """카드 2~4개를 가로로 나눈 프레임 (2026-09-07 DB-2). compare2와 달리 결론 상자가
    없어 카드 높이는 본문 영역 전체다. 배지와 꼬리 라벨은 선택이라, 카드마다 실제로 있는
    만큼만 본문 가용 높이에서 뺀다: 용량 계약(capacity.cards_geometry)은 둘 다 항상
    있다고 가정한 안전한 하한이라, 실제 렌더가 계약이 약속한 것보다 좁아지는 일은 없다.

    강조 카드는 어두운 채움(ink)과 강조 테두리 색(accent1)으로 구분한다. 테두리 굵기는
    다른 카드와 같다: border_width_pt를 명시하지 않아 공통 기본값을 그대로 쓴다(계획서가
    강조를 굵기가 아니라 색으로 하라고 명시했다). 글자색은 DB-1이 만든 휘도 판단 함수로
    카드 배경에 맞게 다시 고른다.
    """
    fp = fp or (lambda _key: preset)  # D3c-2: 요소마다 글자 배율을 곱한 프리셋
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    g = slide_geometry(preset, eyebrow, subtitle)
    n = len(slots.cards)
    cg = cards_geometry(preset, n, eyebrow, subtitle)  # 계약(capacity_contract)과 같은 기하 함수를 쓴다
    card_w, card_h, inner_w = cg["card_w"], cg["card_h"], cg["inner_w"]
    warnings: list[CapacityWarning] = []
    if (tw := _title_warning(chapter, fp("title"), metrics)) is not None:
        warnings.append(tw)

    def card_frame(card: CardItem, name: str, x: float) -> Frame:
        pk = fp(name)
        r = pk.font_roles  # 이 카드의 글자 배율 (D3c-2)
        fill = c.ink if card.emphasis else None
        border = c.accent1 if card.emphasis else c.rule
        text_color = readable_text_color(fill, light=c.background, dark=c.text) if fill else c.text
        paras: list[Para] = []
        reserved = s.card_heading_height + s.card_heading_gap
        # 배지와 꼬리 라벨은 읽는 글자라 각주(9pt)가 아니라 라벨 크기(eyebrow_pt, 10.5pt)를 쓴다
        # (2026-12-17 슬라이드 검사기 이름표 하한 10.5pt, monkey-mailbox #395)
        if card.badge:
            paras.append(Para(
                text=card.badge, font_pt=r.eyebrow_pt, bold=True, color=text_color,
                lines=_para_lines(card.badge, inner_w, r.eyebrow_pt, True, preset, metrics),
            ))
            reserved += s.card_badge_height + s.card_badge_gap
            if (bw := _fixed_height_warning(
                chapter, f"{name}_badge", card.badge, inner_w, s.card_badge_height,
                r.eyebrow_pt, True, preset, metrics,
            )) is not None:
                warnings.append(bw)
        paras.append(Para(
            text=card.heading, font_pt=r.body_pt, bold=True, color=text_color,
            lines=_para_lines(card.heading, inner_w, r.body_pt, True, preset, metrics),
        ))
        if (hw := _fixed_height_warning(
            chapter, f"{name}_heading", card.heading, inner_w, s.card_heading_height,
            r.body_pt, True, preset, metrics,
        )) is not None:
            warnings.append(hw)
        if card.tail:
            reserved += s.card_tail_height + s.card_tail_gap
        bullets_h = card_h - 2 * s.box_padding - reserved
        paras.extend(_bullet_paras(card.bullets, inner_w, pk, metrics, color=text_color))
        measure = measure_bullets(card.bullets, inner_w, r.body_pt, metrics.face(False), s)
        if measure.total_height_pt > bullets_h:
            warnings.append(_measure_warning(chapter, name, measure.total_height_pt, bullets_h))
        if card.tail:
            paras.append(Para(
                text=card.tail, font_pt=r.eyebrow_pt, color=text_color,
                lines=_para_lines(card.tail, inner_w, r.eyebrow_pt, False, preset, metrics),
            ))
            if (twn := _fixed_height_warning(
                chapter, f"{name}_tail", card.tail, inner_w, s.card_tail_height,
                r.eyebrow_pt, False, preset, metrics,
            )) is not None:
                warnings.append(twn)
        return Frame(
            name=f"{chapter.id}:{name}", x=x, y=g["content_top"], w=card_w, h=card_h,
            fill=fill, border=border, paras=paras,
        )

    frames = [_title_frame(chapter, fp("title"), metrics, g)]
    for i, card in enumerate(slots.cards):
        frames.append(card_frame(card, f"card{i}", s.margin_left + i * (card_w + s.card_gap)))
    frames.append(_page_number_frame(chapter, page_no, preset))
    return SlidePlan(chapter_id=chapter.id, template="cards", frames=frames, warnings=warnings)


def _build_process(
    chapter: Chapter, slots: ProcessSlots, page_no: int, preset: Preset, metrics,
    eyebrow: str = "", subtitle: str = "", fp: FontPresets | None = None,
) -> SlidePlan:
    """번호 단계 3~6개를 전폭 행으로 쌓는다 (2026-09-07 DB-3). 사용자가 요구한 "플로우차트"의
    실제 형태다. 번호는 데이터가 아니라 렌더 순서(i+1)에서 나온다: 장 제목이 슬롯이 아니라
    구조안 순서(chapter.topic)에서 오는 것과 같은 원칙이다.

    행마다 배지(둥근 사각형, 조정값 0.5)/제목+부제(선택)/보조 라벨(선택, 최대 2개)이 프레임 셋으로 나뉜다.
    배지는 왼쪽 칸이고, 보조 라벨은 단계 글자와 같은 칸에서 그 아래에 쌓인다(2026-10-18 C3, 회사 PC 이월표 (1).
    종전에는 오른쪽 140pt 칸이었다). 라벨을 단계 글자 프레임에 합치지 않는 이유는 직접 수정 기록과 화면의
    편집 대응이 라벨 프레임 이름(step{i}_labels)과 그 안의 문단 번호로 라벨을 찾기 때문이다.
    """
    fp = fp or (lambda _key: preset)  # D3c-2: 요소마다 글자 배율을 곱한 프리셋
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    g = slide_geometry(preset, eyebrow, subtitle)
    n = len(slots.steps)
    pg = process_geometry(preset, n, eyebrow, subtitle)  # 계약(capacity_contract)과 같은 기하 함수를 쓴다
    row_h, row_gap = pg["row_h"], pg["row_gap"]
    warnings: list[CapacityWarning] = []
    if (tw := _title_warning(chapter, fp("title"), metrics)) is not None:
        warnings.append(tw)

    badge_fill = c.accent1
    badge_text_color = readable_text_color(badge_fill, light=c.background, dark=c.text)

    frames = [_title_frame(chapter, fp("title"), metrics, g)]
    for i, step in enumerate(slots.steps):
        name = f"step{i}"
        row_y = pg["content_top"] + i * (row_h + row_gap)
        frames.append(Frame(
            name=f"{chapter.id}:{name}_badge",
            x=pg["badge_x"], y=row_y, w=s.process_badge_size, h=s.process_badge_size,
            fill=badge_fill, radius_pt=s.process_badge_size / 2, valign="middle",
            paras=[Para(
                text=str(i + 1), font_pt=preset.font_roles.footnote_pt, bold=True, color=badge_text_color, align="center",
                lines=[str(i + 1)],
            )],
        ))
        r = fp(name).font_roles  # 단계 본문의 글자 배율 (D3c-2). 번호는 글자 배율을 받지 않는다
        text_paras = [Para(
            text=step.heading, font_pt=r.body_pt, bold=True, color=c.text,
            lines=_para_lines(step.heading, pg["text_w"], r.body_pt, True, preset, metrics),
        )]
        if (hw := _fixed_height_warning(
            chapter, f"{name}_heading", step.heading, pg["text_w"], s.process_heading_height,
            r.body_pt, True, preset, metrics,
        )) is not None:
            warnings.append(hw)
        if step.subtitle:
            text_paras.append(Para(
                text=step.subtitle, font_pt=r.subtitle_pt, color=c.ink_soft,
                lines=_para_lines(step.subtitle, pg["text_w"], r.subtitle_pt, False, preset, metrics),
            ))
            if (sw := _fixed_height_warning(
                chapter, f"{name}_subtitle", step.subtitle, pg["text_w"],
                pg["subtitle_h"] if step.notes else pg["subtitle_h_without_notes"],
                r.subtitle_pt, False, preset, metrics,
            )) is not None:
                warnings.append(sw)
        frames.append(Frame(
            name=f"{chapter.id}:{name}", x=pg["text_x"], y=row_y, w=pg["text_w"], h=row_h,
            paras=text_paras,
        ))
        if step.notes:
            # 라벨은 단계 이름과 부제의 실제 줄 바로 아래에 붙인다. 행 아래 끝에 두면 부제가 짧은 3단계 행에서 큰 빈칸이
            # 생긴다. 부제가 넘치는 경우에도 라벨 자리를 지키도록 예약 높이(제목, 간격, 부제 자리)에서 멈춘다 (C3)
            text_h = sum(len(p.lines) * p.font_pt * s.line_spacing for p in text_paras)
            reserved_h = s.process_heading_height + s.process_subtitle_gap + pg["subtitle_h"]
            labels_y = row_y + min(text_h, reserved_h) + s.process_subtitle_gap
            labels_h = row_y + row_h - labels_y
            r = fp(f"{name}_labels").font_roles
            note_h = line_height_pt(r.body_pt, s.line_spacing)  # 라벨 글자 배율(D3c-2)을 받은 한 줄
            label_paras, used_h = [], 0.0
            for j, note in enumerate(step.notes):
                lines = _para_lines(note, pg["label_w"], r.body_pt, False, preset, metrics)
                label_paras.append(Para(text=note, font_pt=r.body_pt, color=c.ink_soft, lines=lines))
                used_h += max(1, len(lines)) * note_h
                if (lw := _fixed_height_warning(
                    # slot은 라벨 프레임 자신의 slot("{name}_labels")과 같은 접두어로 시작해야
                    # Preview.tsx의 isWarned()가 이 경고를 그 프레임에 매칭한다(DB-3 리뷰 발견 1)
                    chapter, f"{name}_labels_{j}", note, pg["label_w"], note_h, r.body_pt, False, preset, metrics,
                )) is not None:
                    warnings.append(lw)
                elif used_h > labels_h + 0.01:
                    # 행에 이 라벨의 줄이 남지 않았다(6단계의 둘째 라벨). 기본 크기에서는 줄 수 계약(step_notes_max_lines)과 같은 판정이다
                    warnings.append(_measure_warning(chapter, f"{name}_labels_{j}", used_h, labels_h))
            frames.append(Frame(
                name=f"{chapter.id}:{name}_labels", x=pg["label_x"], y=labels_y, w=pg["label_w"],
                h=labels_h, paras=label_paras,
            ))
    frames.append(_page_number_frame(chapter, page_no, preset))
    return SlidePlan(chapter_id=chapter.id, template="process", frames=frames, warnings=warnings)


def _build_matrix(
    chapter: Chapter, slots: MatrixSlots, page_no: int, preset: Preset, metrics,
    eyebrow: str = "", subtitle: str = "", fp: FontPresets | None = None,
) -> SlidePlan:
    """분류 행 3~6개를 전폭 행으로 쌓는다 (2026-09-07 DB-4). 왼쪽 분류 셀(채움 블록)/가운데
    대표 항목/오른쪽 나열이 서로 다른 가로 칸에 있어 프레임 셋으로 나뉜다: process가 배지/
    제목/라벨을 칸으로 나누는 것과 같은 이유다(하나의 세로 텍스트 상자로는 "왼쪽 분류, 가운데
    대표 항목, 오른쪽 나열"을 표현할 수 없다). 표(TableSlots)와 다른 점은 deck.py MatrixRow
    주석에 있다.

    분류 셀은 행 높이 전체를 채우는 색 블록이다(process의 작은 원형 배지와 달리, 행을 대표
    하는 라벨이라 더 크게 강조한다). 대표 항목과 나열은 선택이라, 실제로 값이 있는 행만
    그 칸의 프레임을 만든다(cards의 배지/꼬리 라벨과 같은 규칙).
    """
    fp = fp or (lambda _key: preset)  # D3c-2: 요소마다 글자 배율을 곱한 프리셋
    s, r, c = preset.spacing, preset.font_roles, preset.colors
    g = slide_geometry(preset, eyebrow, subtitle)
    n = len(slots.rows)
    mg = matrix_geometry(preset, n, eyebrow, subtitle)  # 계약(capacity_contract)과 같은 기하 함수를 쓴다
    row_h, row_gap = mg["row_h"], mg["row_gap"]
    warnings: list[CapacityWarning] = []
    if (tw := _title_warning(chapter, fp("title"), metrics)) is not None:
        warnings.append(tw)

    category_fill = c.accent1
    category_text_color = readable_text_color(category_fill, light=c.background, dark=c.text)
    category_inner_w = s.matrix_category_width - 2 * s.box_padding
    category_inner_h = row_h - 2 * s.box_padding

    frames = [_title_frame(chapter, fp("title"), metrics, g)]
    for i, row in enumerate(slots.rows):
        name = f"row{i}"
        row_y = mg["content_top"] + i * (row_h + row_gap)
        r = fp(f"{name}_category").font_roles  # 칸마다 글자 배율 (D3c-2)
        frames.append(Frame(
            name=f"{chapter.id}:{name}_category",
            x=mg["category_x"], y=row_y, w=s.matrix_category_width, h=row_h,
            fill=category_fill, valign="middle",
            paras=[Para(
                text=row.category, font_pt=r.body_pt, bold=True, color=category_text_color, align="center",
                lines=_para_lines(row.category, category_inner_w, r.body_pt, True, preset, metrics),
            )],
        ))
        if (cwarn := _fixed_height_warning(
            chapter, f"{name}_category", row.category, category_inner_w, category_inner_h,
            r.body_pt, True, preset, metrics,
        )) is not None:
            warnings.append(cwarn)
        if row.primary:
            r = fp(f"{name}_primary").font_roles
            frames.append(Frame(
                name=f"{chapter.id}:{name}_primary",
                x=mg["primary_x"], y=row_y, w=mg["primary_w"], h=row_h,
                valign="middle",
                paras=[Para(
                    text=row.primary, font_pt=r.body_pt, bold=True, color=c.text,
                    lines=_para_lines(row.primary, mg["primary_w"], r.body_pt, True, preset, metrics),
                )],
            ))
            if (pwarn := _fixed_height_warning(
                chapter, f"{name}_primary", row.primary, mg["primary_w"], row_h,
                r.body_pt, True, preset, metrics,
            )) is not None:
                warnings.append(pwarn)
        if row.items:
            r = fp(f"{name}_items").font_roles
            item_bullets = [Bullet(text=item, level=0) for item in row.items]
            frames.append(Frame(
                name=f"{chapter.id}:{name}_items",
                # 분류 셀과 대표 항목처럼 행 가운데에 둔다. 위에 붙이면 같은 행의 글자가 서로 다른 높이에 놓인다
                # (2026-10-16 회사 PC 사람 확인)
                x=mg["items_x"], y=row_y, w=mg["items_w"], h=row_h, valign="middle",
                paras=_bullet_paras(item_bullets, mg["items_w"], fp(f"{name}_items"), metrics),
            ))
            measure = measure_bullets(item_bullets, mg["items_w"], r.body_pt, metrics.face(False), s)
            if measure.total_height_pt > row_h:
                warnings.append(_measure_warning(chapter, f"{name}_items", measure.total_height_pt, row_h))
    frames.append(_page_number_frame(chapter, page_no, preset))
    return SlidePlan(chapter_id=chapter.id, template="matrix", frames=frames, warnings=warnings)


def build_slide(
    chapter: Chapter, slots, page_no: int, preset: Preset, metrics, presenter: str = "",
    eyebrow: str = "", subtitle: str = "", font_scales: dict[str, float] | None = None,
) -> SlidePlan:
    """font_scales: 요소 열쇠마다 글자 배율 (D3c-2). 그 요소의 문단과 용량 경고가 같은 배율을 쓴다(재리뷰 RR26)."""
    scales = font_scales or {}
    presets: dict[float, Preset] = {}
    titles = {"title": chapter.topic}
    if isinstance(slots, CoverSlots):
        titles = {"cover_title": slots.title}
    elif isinstance(slots, DividerSlots):
        titles = {"section_title": slots.section_title}
    fitted: dict[str, Preset] = {}

    def fp(key: str) -> Preset:
        scale = scales.get(key, 1.0)
        if scale not in presets:
            presets[scale] = _font_preset(preset, scale)
        if key not in titles:
            return presets[scale]
        # 제목 요소는 배율이 없으면 칸에 맞춘 크기를 쓴다. 문단과 넘침 경고가 같은 프리셋을 받으므로 둘이 어긋나지 않는다.
        # 직접 정한 크기(배율)는 맞춤 전 크기에 곱해 그대로 그린다. 화면은 입력한 pt를 맞춤 전 크기에 대한 배율로 저장하므로
        # (direct_edits.font_limit의 base_pt), 맞춘 크기에 곱하면 제목 문구를 고칠 때 크기가 바뀐다(확인 리뷰 TFR-01).
        # 키운 제목이 넘치면 경고로 알린다
        if key not in fitted:
            fitted[key] = presets[scale] if scale != 1 else fit_title_preset(preset, key, titles[key], metrics)
        return fitted[key]

    plan = _dispatch(chapter, slots, page_no, preset, metrics, presenter, eyebrow, subtitle, fp)
    # 표지와 간지는 그 자체가 제목 슬라이드라 공통 슬롯을 그리지 않는다
    if (eyebrow or subtitle) and not isinstance(slots, (CoverSlots, DividerSlots)):
        g = slide_geometry(preset, eyebrow, subtitle)
        plan.frames = _common_slot_frames(chapter, g, eyebrow, subtitle, preset, metrics, fp) + plan.frames
        plan.warnings = plan.warnings + common_slot_warnings(
            chapter, g, eyebrow, subtitle, preset, metrics, fp
        )
    return plan


def _dispatch(
    chapter: Chapter, slots, page_no: int, preset: Preset, metrics, presenter: str,
    eyebrow: str, subtitle: str, fp: FontPresets,
) -> SlidePlan:
    if isinstance(slots, CoverSlots):
        return _build_cover(chapter, slots, preset, metrics, presenter, fp=fp)
    if isinstance(slots, DividerSlots):
        return _build_divider(chapter, slots, page_no, preset, metrics, fp=fp)
    if isinstance(slots, SummarySlots):
        return _build_summary(chapter, slots, page_no, preset, metrics, eyebrow, subtitle, fp=fp)
    if isinstance(slots, BulletBoxSlots):
        return _build_bullet_box(chapter, slots, page_no, preset, metrics, eyebrow, subtitle, fp=fp)
    if isinstance(slots, TableSlots):
        return _build_table(chapter, slots, page_no, preset, metrics, eyebrow, subtitle, fp=fp)
    if isinstance(slots, CompareSlots):
        return _build_compare2(chapter, slots, page_no, preset, metrics, eyebrow, subtitle, fp=fp)
    if isinstance(slots, CalloutSlots):
        return _build_callout(chapter, slots, page_no, preset, metrics, eyebrow, subtitle, fp=fp)
    if isinstance(slots, CardsSlots):
        return _build_cards(chapter, slots, page_no, preset, metrics, eyebrow, subtitle, fp=fp)
    if isinstance(slots, ProcessSlots):
        return _build_process(chapter, slots, page_no, preset, metrics, eyebrow, subtitle, fp=fp)
    if isinstance(slots, MatrixSlots):
        return _build_matrix(chapter, slots, page_no, preset, metrics, eyebrow, subtitle, fp=fp)
    raise ValueError(f"알 수 없는 슬롯 유형: {type(slots).__name__}")
