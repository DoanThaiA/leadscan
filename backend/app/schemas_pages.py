"""Cấu trúc nội dung trang sửa được (SitePage.content). Web render ở web/components/pages/ModelPage.tsx.

Chữ trong các ô văn bản là chữ thường, có thể dùng **đậm** và [chữ](https://link); xuống dòng trống = đoạn mới.
Một trang = phần đầu (hero) + nhiều mục (section); mỗi mục gồm nhiều khối (block) theo loại:

  text      đoạn văn
  heading   tiêu đề nhỏ trong mục
  points    danh sách ý (đánh số / dấu tích / chấm), mỗi ý có tiêu đề đậm + nội dung
  table     bảng (dòng chỉ 1 ô = dòng nhóm); display "cards" = mỗi dòng thành 1 thẻ (bảng nhiều cột dễ đọc hơn)
  callout   hộp nhấn (info / gold / warn)
  cards     lưới thẻ (tiêu đề, nhãn, nội dung, gạch đầu dòng)
  steps     các bước theo thứ tự (nhãn bước, tiêu đề, nội dung, ghi chú bên phải)
  funnel    phễu số liệu (tầng, chỉ số, tỷ lệ chuyển, mục tiêu)
  cycle     sơ đồ vòng quay (các nút chạy một chiều quanh chữ ở giữa)
  fanout    sơ đồ 1 nguồn → nhiều đầu ra
  roadmap   lộ trình theo giai đoạn + các cổng chuyển giai đoạn
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

S = Annotated[str, Field(max_length=300)]
M = Annotated[str, Field(max_length=2000)]
L = Annotated[str, Field(max_length=8000)]


class _B(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TextBlock(_B):
    type: Literal["text"]
    text: L


class HeadingBlock(_B):
    type: Literal["heading"]
    text: S


class PointItem(_B):
    title: S = ""
    text: M = ""


class PointsBlock(_B):
    type: Literal["points"]
    style: Literal["numbered", "check", "bullets"] = "numbered"
    items: list[PointItem] = Field(default_factory=list, max_length=40)


class TableBlock(_B):
    type: Literal["table"]
    title: S = ""
    display: Literal["table", "cards"] = "table"
    columns: list[S] = Field(min_length=1, max_length=8)
    rows: list[list[M]] = Field(default_factory=list, max_length=80)
    note: M = ""

    @field_validator("rows")
    @classmethod
    def _rows(cls, rows, info):
        n = len(info.data.get("columns") or [])
        for r in rows:
            if len(r) != 1 and n and len(r) != n:
                raise ValueError(f"Mỗi dòng phải có {n} ô (hoặc 1 ô nếu là dòng nhóm).")
        return rows


class CalloutBlock(_B):
    type: Literal["callout"]
    tone: Literal["info", "gold", "warn"] = "info"
    title: S = ""
    text: L = ""


class CardItem(_B):
    tag: S = ""
    title: S = ""
    meta: S = ""
    text: M = ""
    bullets: list[M] = Field(default_factory=list, max_length=20)


class CardsBlock(_B):
    type: Literal["cards"]
    columns: int = Field(3, ge=1, le=4)
    items: list[CardItem] = Field(default_factory=list, max_length=24)


class StepItem(_B):
    label: S = ""
    title: S = ""
    text: M = ""
    meta: S = ""


class StepsBlock(_B):
    type: Literal["steps"]
    text_label: S = ""  # nhãn nhỏ trước nội dung từng bước (vd "Nội dung hỗ trợ")
    meta_label: S = ""  # nhãn của ghi chú bên phải (vd "Điểm")
    items: list[StepItem] = Field(default_factory=list, max_length=20)


class FunnelStage(_B):
    label: S
    metric: S = ""
    rate: S = ""
    target: S = ""


class FunnelBlock(_B):
    type: Literal["funnel"]
    title: S = ""
    stages: list[FunnelStage] = Field(default_factory=list, max_length=12)


class DiagramNode(_B):
    title: S
    text: S = ""
    highlight: bool = False


class CycleBlock(_B):
    type: Literal["cycle"]
    title: S = ""
    subtitle: S = ""
    center: S = ""
    nodes: list[DiagramNode] = Field(min_length=3, max_length=8)


class FanoutOutput(_B):
    title: S
    channel: S = ""
    highlight: bool = False


class FanoutBlock(_B):
    type: Literal["fanout"]
    title: S = ""
    subtitle: S = ""
    source_title: S = ""
    source_text: S = ""
    outputs: list[FanoutOutput] = Field(min_length=1, max_length=12)


class Phase(_B):
    title: S
    period: S = ""
    items: list[S] = Field(default_factory=list, max_length=12)
    active: bool = False


class Gate(_B):
    title: S
    text: S = ""


class RoadmapBlock(_B):
    type: Literal["roadmap"]
    title: S = ""
    subtitle: S = ""
    phases: list[Phase] = Field(min_length=1, max_length=6)
    gates: list[Gate] = Field(default_factory=list, max_length=5)


Block = Annotated[
    TextBlock | HeadingBlock | PointsBlock | TableBlock | CalloutBlock | CardsBlock | StepsBlock | FunnelBlock
    | CycleBlock | FanoutBlock | RoadmapBlock,
    Field(discriminator="type"),
]


class Section(_B):
    id: Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[a-z0-9-]+$")]  # neo #id trên trang
    nav: S = ""  # tên ngắn ở mục lục (trống = dùng title)
    title: S
    lead: M = ""
    blocks: list[Block] = Field(default_factory=list, max_length=40)


class Stat(_B):
    value: S
    label: S = ""


class Hero(_B):
    eyebrow: S = ""
    title: S
    lead: M = ""
    date: S = ""
    stats: list[Stat] = Field(default_factory=list, max_length=6)
    stats_note: S = ""


class Seo(_B):
    title: S = ""
    description: Annotated[str, Field(max_length=400)] = ""


class PageDoc(_B):
    seo: Seo = Field(default_factory=Seo)
    hero: Hero
    sections: list[Section] = Field(min_length=1, max_length=30)

    @field_validator("sections")
    @classmethod
    def _unique_ids(cls, v):
        ids = [s.id for s in v]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise ValueError(f"Mã mục bị trùng: {', '.join(sorted(dup))}")
        return v
