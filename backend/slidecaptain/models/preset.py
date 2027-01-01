"""프리셋: 모든 시각 수치의 단일 진본.

좌표와 글자 크기는 덱 데이터에 존재하지 않고, 항상 이 프리셋의 수치에서
레이아웃 엔진이 수식으로 계산한다 (설계서 5.4).
"""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

BODY_MIN_PT = 12.0
FOOTNOTE_MIN_PT = 9.0
# eyebrow(제목 위 분류 라벨) 하한. 2026-12-17 mailbox #405(CTO 검토 권고)로 각주 하한 9pt에서 기본값 10.5pt로 올렸다.
# 9pt를 preset_overrides로 다시 만들 수 있던 구멍을 막는다
EYEBROW_MIN_PT = 10.5
_MIN_CONTENT_PT = 100.0  # 표, 카드, 불릿 영역이 실제로 그려질 수 있는 내용 폭과 높이의 하한 (5A A 계획서 태스크 A3)

HexColor = Annotated[str, Field(pattern=r"^[0-9A-Fa-f]{6}$")]


class Fonts(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    korean: str = "Noto Sans KR"
    latin: str = "Noto Sans KR"


class FontRoles(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False)

    # 표지 > 섹션 > 장 제목 위계. 2026-10-20 사용자 결정(회사 PC 이월표 (21) A)으로 28, 24pt에서 키웠다. 장 제목을
    # 28pt로 키우자 표지 제목과 같아지고 섹션 제목이 더 작아졌다
    cover_title_pt: float = Field(default=36.0, gt=0)
    section_title_pt: float = Field(default=32.0, gt=0)
    # 제목 위 분류 라벨 (2026-09-07 DA-3 신설). 기존 크기는 하나도 바꾸지 않는다
    eyebrow_pt: float = Field(default=10.5, gt=0)
    # 장 제목. 2026-10-20 사용자 결정으로 20pt에서 28pt로 키웠다(회사 PC 이월표 (17), 시안 C). 제목 칸 높이(title_height
    # 40pt)에는 28pt 한 줄(행간 1.4배, 39.2pt)이 들어가고, 한 줄 글자 수는 본문 폭에서 한글 약 45자에서 32자로 준다
    title_pt: float = Field(default=28.0, gt=0)
    subtitle_pt: float = Field(default=14.0, gt=0)
    body_pt: float = Field(default=12.0, gt=0)
    box_pt: float = Field(default=12.0, gt=0)
    table_pt: float = Field(default=12.0, gt=0)
    footnote_pt: float = Field(default=9.0, gt=0)
    page_number_pt: float = Field(default=9.0, gt=0)

    @model_validator(mode="after")
    def enforce_floors(self) -> "FontRoles":
        # 하한 규칙: 분량이 넘치면 글자가 아니라 내용을 줄인다 (설계서 1.2)
        for name in ("body_pt", "box_pt", "table_pt"):
            if getattr(self, name) < BODY_MIN_PT:
                raise ValueError(f"{name}은 본문 하한 {BODY_MIN_PT}pt 아래로 내릴 수 없습니다")
        for name in ("footnote_pt", "page_number_pt"):
            if getattr(self, name) < FOOTNOTE_MIN_PT:
                raise ValueError(f"{name}은 각주 하한 {FOOTNOTE_MIN_PT}pt 아래로 내릴 수 없습니다")
        if self.eyebrow_pt < EYEBROW_MIN_PT:
            raise ValueError(f"eyebrow_pt는 라벨 하한 {EYEBROW_MIN_PT}pt 아래로 내릴 수 없습니다")
        return self


class Colors(BaseModel):
    """색상은 알파 없는 6자리 16진수 문자열."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    text: HexColor = "202020"
    accent: HexColor = "1F4E79"
    box_fill: HexColor = "EEF3F9"
    table_header_fill: HexColor = "F2F2F2"
    border: HexColor = "D0D7E2"
    background: HexColor = "FFFFFF"

    # 아래는 역할로 이름 붙인 팔레트다 (2026-09-07 DA-3). 값은 벤치마크 실측이며 괄호는 사용 횟수.
    # 색이 장식이 아니라 슬라이드 안에서 순서와 분류와 상태를 뜻하게 하려면 역할 이름이 필요하다.
    # 위 여섯 개는 기존 6종 템플릿이 쓰므로 기본값을 바꾸지 않는다.
    ink: HexColor = "1B2A3A"  # 채움 7
    ink_soft: HexColor = "24384A"  # 채움 4
    accent1: HexColor = "0E8C7F"  # 채움 5, 테두리 25
    accent2: HexColor = "C8860B"  # 채움 2, 테두리 4
    danger: HexColor = "C0473B"  # 채움 1, 테두리 2
    ok: HexColor = "2E9E5B"  # 채움 1, 테두리 1
    surface1: HexColor = "EAF2F1"  # 채움 18 (최다)
    surface2: HexColor = "F4F6F7"  # 채움 15
    surface3: HexColor = "FBF3E6"  # 채움 2
    surface_danger: HexColor = "FBEEEC"  # 채움 1
    rule: HexColor = "DCE3E5"  # 테두리 42 (최다)


class BulletMarker(BaseModel):
    """불릿 목록 표식. 문자와 표식 전용 폰트 (승격 전에는 라이터의 리터럴이었다)."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    char: str = "•"
    font: str = "Arial"


class Spacing(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False)

    margin_left: float = Field(default=50.0, ge=0)
    margin_right: float = Field(default=50.0, ge=0)
    margin_top: float = Field(default=36.0, ge=0)
    margin_bottom: float = Field(default=34.0, ge=0)
    title_height: float = Field(default=40.0, gt=0)
    title_gap: float = Field(default=16.0, ge=0)
    # 공통 슬롯의 간격 (2026-09-07 DA-4). 높이는 글자 크기와 행간에서 파생한다
    eyebrow_gap: float = Field(default=4.0, ge=0)
    subtitle_gap: float = Field(default=6.0, ge=0)
    footnote_height: float = Field(default=24.0, gt=0)
    footnote_gap: float = Field(default=8.0, ge=0)
    box_height: float = Field(default=56.0, gt=0)
    box_gap: float = Field(default=8.0, ge=0)
    box_padding: float = Field(default=10.0, ge=0)
    summary_box_gap: float = Field(default=12.0, ge=0)
    line_spacing: float = Field(default=1.4, ge=0.5)
    bullet_gap: float = Field(default=6.0, ge=0)
    bullet_indent: float = Field(default=18.0, ge=0)
    card_gap: float = Field(default=20.0, ge=0)
    card_heading_height: float = Field(default=24.0, gt=0)
    card_heading_gap: float = Field(default=8.0, ge=0)
    # cards 템플릿 전용 배지와 꼬리 라벨 (2026-09-07 DB-2). 둘 다 선택 필드라 값이 있을 때만
    # 카드 안에서 이만큼의 높이와 간격을 차지한다(카드 heading_height/heading_gap과 같은 방식).
    card_badge_height: float = Field(default=16.0, gt=0)
    card_badge_gap: float = Field(default=6.0, ge=0)
    card_tail_height: float = Field(default=16.0, gt=0)
    card_tail_gap: float = Field(default=8.0, ge=0)
    cover_indent: float = Field(default=30.0, ge=0)
    table_min_col_width: float = Field(default=60.0, gt=0)
    table_cell_pad_x: float = Field(default=6.0, ge=0)
    table_cell_pad_y: float = Field(default=3.0, ge=0)
    page_number_width: float = Field(default=60.0, gt=0)
    page_number_height: float = Field(default=16.0, gt=0)
    page_number_bottom: float = Field(default=28.0, ge=0)
    safety_ratio: float = Field(default=0.97, gt=0, le=1)
    border_width_pt: float = Field(default=0.75, gt=0)
    # 강조 밴드(callout) 전용 고정 높이와 모서리 반경 (2026-09-07 DB-1). box_height(결론 상자)를
    # 재사용하지 않는다: 그 필드를 키우면 기존 6종의 결론 상자 높이도 따라 바뀐다.
    # 84pt는 3줄 텍스트에 필요한 최소 높이(box_pt(12) x line_spacing(1.4) x 3줄 + box_padding(10) x 2 = 70.4pt)에
    # 여유를 더한 값이다 ("문장 1~3줄"의 하드 상한을 3줄로 잡았다).
    callout_height: float = Field(default=84.0, gt=0)
    callout_radius_pt: float = Field(default=12.0, ge=0)
    # 번호 단계(process) 전용 (2026-09-07 DB-3). card_heading_height 등 cards의 필드를 재사용하지
    # 않는다: DA-4가 box_height를 callout에 재사용하지 않은 것과 같은 이유로, 재사용하면 한
    # 템플릿의 조정이 다른 템플릿의 렌더까지 바꾼다. 행은 세로로 쌓이므로(cards는 가로) 배지와
    # 라벨 칸의 가로 크기는 고정이고, 부제 영역만 행 높이(단계 수)에 따라 늘고 준다.
    process_row_gap: float = Field(default=12.0, ge=0)
    process_badge_size: float = Field(default=28.0, gt=0)  # 정사각형: 반경을 절반으로 주면 정원이 된다
    process_badge_gap: float = Field(default=16.0, ge=0)
    process_heading_height: float = Field(default=20.0, gt=0)
    process_subtitle_gap: float = Field(default=4.0, ge=0)
    # 2026-10-18 C3(회사 PC 이월표 (1), 사용자 결정): 보조 라벨(notes)은 오른쪽 140pt 칸을 떠나 단계 이름과 부제 아래에
    # 한 줄에 하나씩 쌓인다(capacity.process_geometry). 아래 세 필드는 더 쓰지 않지만 지우거나 새 필드를 더하지 않는다:
    # 저장된 preset.json이 이 이름을 담고 있을 수 있고 모델이 모르는 필드를 거절하며(extra="forbid"), 프리셋 전체가
    # 품질 지문과 도식 지문에 들어가 필드를 더하면 번호 단계와 무관한 모든 덱의 내보내기가 낡음으로 표시된다
    process_label_width: float = Field(default=140.0, gt=0)
    process_label_gap: float = Field(default=16.0, ge=0)
    process_label_height: float = Field(default=14.0, gt=0)
    # 행렬(matrix) 전용 (2026-09-07 DB-4). process처럼 세로로 행을 쌓되(단계 수와 같은 원리로
    # 행 수가 늘면 행 높이가 준다) 가로 3칸(분류/대표/나열)의 폭 배분이 다르다: 분류 셀은 행
    # 높이 전체를 채우는 색 블록이라 안쪽 여백은 기존 box_padding을 재사용한다(callout/cards와
    # 같은 "채움 블록 안쪽 여백" 개념). process의 필드를 공유하지 않는 이유는 process_row_gap의
    # 주석과 같다: 재사용하면 한 템플릿의 조정이 다른 템플릿의 렌더까지 바꾼다.
    matrix_row_gap: float = Field(default=12.0, ge=0)
    matrix_category_width: float = Field(default=140.0, gt=0)
    matrix_category_gap: float = Field(default=16.0, ge=0)
    matrix_items_width: float = Field(default=220.0, gt=0)
    matrix_items_gap: float = Field(default=16.0, ge=0)


class Preset(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False)

    fonts: Fonts = Fonts()
    font_roles: FontRoles = FontRoles()
    colors: Colors = Colors()
    spacing: Spacing = Spacing()
    bullet_marker: BulletMarker = BulletMarker()
    page_width_pt: float = Field(default=960.0, gt=0)
    page_height_pt: float = Field(default=540.0, gt=0)
    language: str = "ko-KR"

    @model_validator(mode="after")
    def enforce_content_box(self) -> "Preset":
        # 내용 영역이 무너지면(음수이거나 거의 0이면) 표와 카드와 불릿이 그려질 자리가 없다 (실측: title_height=1000 -> -578pt)
        box = content_box(self)
        if box["content_width"] < _MIN_CONTENT_PT:
            raise ValueError(
                f"내용 폭이 너무 좁습니다({box['content_width']:.1f}pt). "
                f"여백을 줄이거나 페이지 폭을 늘려 주세요(최소 {_MIN_CONTENT_PT:.0f}pt)"
            )
        content_height = box["content_bottom"] - box["content_top"]
        if content_height < _MIN_CONTENT_PT:
            raise ValueError(
                f"내용 높이가 너무 좁습니다({content_height:.1f}pt). "
                f"제목이나 각주 영역을 줄이거나 페이지 높이를 늘려 주세요(최소 {_MIN_CONTENT_PT:.0f}pt)"
            )
        return self


def content_box(preset: Preset) -> dict[str, float]:
    """내용 영역 기하의 진본 산식 (설계서 5.4). 레이아웃 엔진(`_content_geometry`)이 이 함수를 그대로 쓴다."""
    s = preset.spacing
    content_top = s.margin_top + s.title_height + s.title_gap
    footnote_top = preset.page_height_pt - s.margin_bottom - s.footnote_height
    content_bottom = footnote_top - s.footnote_gap
    content_width = preset.page_width_pt - s.margin_left - s.margin_right
    return {
        "content_top": content_top,
        "content_bottom": content_bottom,
        "content_width": content_width,
        "footnote_top": footnote_top,
    }


def _deep_merge(base: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def apply_overrides(base: Preset, overrides: dict[str, Any]) -> Preset:
    """전역 프리셋 위에 덱별 덮어쓰기를 얹는다 (설계서 3.3). 하한 검증이 다시 걸린다."""
    return Preset.model_validate(_deep_merge(base.model_dump(), overrides))
