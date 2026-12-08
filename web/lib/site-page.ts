/** Trang nội dung sửa được trên quản trị (hiện có trang Mô hình /gioi-thieu/mo-hinh).
 *  Cấu trúc khớp backend/app/schemas_pages.py — sửa một bên thì sửa cả bên kia. */

export type PointStyle = "numbered" | "check" | "bullets";
export type Tone = "info" | "gold" | "warn";

export type TextBlock = { type: "text"; text: string };
export type HeadingBlock = { type: "heading"; text: string };
export type PointsBlock = { type: "points"; style: PointStyle; items: { title: string; text: string }[] };
export type TableBlock = { type: "table"; title: string; display: "table" | "cards"; columns: string[]; rows: string[][]; note: string };
export type CalloutBlock = { type: "callout"; tone: Tone; title: string; text: string };
export type CardItem = { tag: string; title: string; meta: string; text: string; bullets: string[] };
export type CardsBlock = { type: "cards"; columns: number; items: CardItem[] };
export type StepItem = { label: string; title: string; text: string; meta: string };
export type StepsBlock = { type: "steps"; text_label: string; meta_label: string; items: StepItem[] };
export type FunnelStage = { label: string; metric: string; rate: string; target: string };
export type FunnelBlock = { type: "funnel"; title: string; stages: FunnelStage[] };
export type DiagramNode = { title: string; text: string; highlight: boolean };
export type CycleBlock = { type: "cycle"; title: string; subtitle: string; center: string; nodes: DiagramNode[] };
export type FanoutOutput = { title: string; channel: string; highlight: boolean };
export type FanoutBlock = { type: "fanout"; title: string; subtitle: string; source_title: string; source_text: string; outputs: FanoutOutput[] };
export type Phase = { title: string; period: string; items: string[]; active: boolean };
export type Gate = { title: string; text: string };
export type RoadmapBlock = { type: "roadmap"; title: string; subtitle: string; phases: Phase[]; gates: Gate[] };

export type Block =
  | TextBlock | HeadingBlock | PointsBlock | TableBlock | CalloutBlock | CardsBlock | StepsBlock | FunnelBlock
  | CycleBlock | FanoutBlock | RoadmapBlock;
export type BlockType = Block["type"];

export type Section = { id: string; nav: string; title: string; lead: string; blocks: Block[] };
export type Stat = { value: string; label: string };
export type Hero = { eyebrow: string; title: string; lead: string; date: string; stats: Stat[]; stats_note: string };
export type PageDoc = { seo: { title: string; description: string }; hero: Hero; sections: Section[] };

/** Tên loại khối (trình sửa quản trị) */
export const BLOCK_TYPES: { type: BlockType; label: string; hint: string }[] = [
  { type: "text", label: "Đoạn văn", hint: "Chữ thường; **đậm**, [chữ](link); dòng trống = đoạn mới" },
  { type: "heading", label: "Tiêu đề nhỏ", hint: "Tiêu đề phụ trong mục" },
  { type: "points", label: "Danh sách ý", hint: "Đánh số / dấu tích / chấm tròn" },
  { type: "table", label: "Bảng", hint: "Dòng chỉ 1 ô = dòng nhóm; dạng thẻ cho bảng nhiều cột" },
  { type: "callout", label: "Hộp nhấn", hint: "Ghi chú nổi bật" },
  { type: "cards", label: "Lưới thẻ", hint: "Thẻ có nhãn, tiêu đề, gạch đầu dòng" },
  { type: "steps", label: "Các bước", hint: "Bước / ngày theo thứ tự" },
  { type: "funnel", label: "Phễu số liệu", hint: "Thanh ngang theo mục tiêu" },
  { type: "cycle", label: "Sơ đồ vòng quay", hint: "3–8 nút chạy vòng" },
  { type: "fanout", label: "Sơ đồ 1 → nhiều", hint: "1 nguồn ra nhiều đầu ra" },
  { type: "roadmap", label: "Lộ trình", hint: "Giai đoạn + cổng" },
];

export function emptyBlock(type: BlockType): Block {
  switch (type) {
    case "text": return { type, text: "" };
    case "heading": return { type, text: "" };
    case "points": return { type, style: "bullets", items: [{ title: "", text: "" }] };
    case "table": return { type, title: "", display: "table", columns: ["Cột 1", "Cột 2"], rows: [["", ""]], note: "" };
    case "callout": return { type, tone: "info", title: "", text: "" };
    case "cards": return { type, columns: 3, items: [{ tag: "", title: "", meta: "", text: "", bullets: [] }] };
    case "steps": return { type, text_label: "", meta_label: "", items: [{ label: "Bước 1", title: "", text: "", meta: "" }] };
    case "funnel": return { type, title: "", stages: [{ label: "", metric: "", rate: "", target: "" }] };
    case "cycle": return { type, title: "", subtitle: "", center: "", nodes: [1, 2, 3].map((i) => ({ title: `Bước ${i}`, text: "", highlight: false })) };
    case "fanout": return { type, title: "", subtitle: "", source_title: "", source_text: "", outputs: [{ title: "", channel: "", highlight: false }] };
    case "roadmap": return { type, title: "", subtitle: "", phases: [{ title: "", period: "", items: [], active: true }], gates: [] };
  }
}

/** "200.000" / "1.000" / "15" → số (để vẽ phễu); không đọc được → NaN */
export function parseNum(s: string): number {
  const d = s.replace(/[^\d]/g, "");
  return d ? Number(d) : NaN;
}

/** Khoá localStorage chứa bản nháp cho trang xem trước (/gioi-thieu/<trang>/xem-truoc) */
export const PREVIEW_KEY = (key: string) => `ls-page-draft:${key}`;
