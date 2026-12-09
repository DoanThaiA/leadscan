"use client";

import { type ReactNode, useState } from "react";

import { Field, Icon } from "@/components/admin/ui";
import { fmtClock, type ResourceContent } from "@/lib/resources";
import { EMPTY_LESSON, type Flagged, parseClock } from "@/lib/resources-admin";

type Errors = Record<string, string>;

const LIMITS = { takeaways: 12, lessons: 20, numbers: 20, caveats: 10 } as const;

/** Ô mốc thời gian video: gõ "12:30" / "1:02:03" / "95" (giây). Gõ dở / sai dạng thì giữ giá trị cũ và báo đỏ. */
export function ClockInput({ value, onChange, label }: { value: number | null | undefined; onChange: (v: number | null) => void; label: string }) {
  const [text, setText] = useState(value != null ? fmtClock(value) : "");
  const bad = Number.isNaN(parseClock(text));
  return (
    <input
      className="adm-input rs-num"
      value={text}
      placeholder="mm:ss"
      aria-label={label}
      aria-invalid={bad}
      title={bad ? "Nhập dạng 12:30 hoặc 1:02:03" : undefined}
      onChange={(e) => {
        setText(e.target.value);
        const s = parseClock(e.target.value);
        if (!Number.isNaN(s)) onChange(s);
      }}
    />
  );
}

function SlideInput({ value, onChange, label }: { value: number | null | undefined; onChange: (v: number | null) => void; label: string }) {
  return (
    <input className="adm-input rs-num" type="number" min={1} max={2000} value={value ?? ""} placeholder="slide" aria-label={label}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)} />
  );
}

/** Khung 1 mục trong danh sách: số thứ tự + nút lên / xuống / xoá + cờ AI (chỗ không khớp nguồn) */
function Row({ n, total, item, onMove, onRemove, children }: {
  n: number; total: number; item: object; onMove: (d: -1 | 1) => void; onRemove: () => void; children: ReactNode;
}) {
  const flags = (item as Flagged)._flags;
  return (
    <div className={flags?.length ? "rs-row flagged" : "rs-row"}>
      <span className="rs-n">{n + 1}</span>
      <div className="rs-row-bd">
        {flags?.map((f) => <div key={f} className="rs-flag">⚠ {f} — kiểm lại với nguồn, sửa xong cờ tự mất.</div>)}
        {children}
      </div>
      <div className="rs-row-tools">
        <button type="button" className="adm-btn sm ghost" onClick={() => onMove(-1)} disabled={n === 0} aria-label="Lên">↑</button>
        <button type="button" className="adm-btn sm ghost" onClick={() => onMove(1)} disabled={n === total - 1} aria-label="Xuống">↓</button>
        <button type="button" className="adm-btn sm ghost danger" onClick={onRemove} aria-label="Xoá"><Icon name="trash" size={13} /></button>
      </div>
    </div>
  );
}

const move = <T,>(xs: T[], i: number, d: -1 | 1): T[] => {
  const j = i + d;
  if (j < 0 || j >= xs.length) return xs;
  const out = [...xs];
  [out[i], out[j]] = [out[j], out[i]];
  return out;
};

/**
 * Soạn nội dung trang chi tiết theo bố cục Founderpath: ý chính (gắn mốc video / số slide), bài học (giải thích, các bước,
 * trích dẫn có nguồn, cách áp dụng), con số đáng nhớ, khi nào không áp dụng. Chữ thường — xuống dòng = đoạn mới.
 */
export default function ContentEditor({ value, onChange, errors, video }: { value: ResourceContent; onChange: (c: ResourceContent) => void; errors: Errors; video: boolean }) {
  const set = <K extends keyof ResourceContent>(k: K, v: ResourceContent[K]) => onChange({ ...value, [k]: v });
  const patch = <K extends "takeaways" | "lessons" | "numbers">(k: K, i: number, p: Partial<ResourceContent[K][number]>) =>
    set(k, value[k].map((x, j) => (j === i ? { ...x, ...p, _flags: undefined } : x)) as ResourceContent[K]);
  const err = (path: string) => errors[`content.${path}`];
  const anchor = (k: "takeaways" | "numbers", i: number) => (
    <span className="rs-anchor">
      {video ? <ClockInput value={value[k][i].at} onChange={(at) => patch(k, i, { at })} label="Mốc video" /> : null}
      <SlideInput value={value[k][i].slide} onChange={(slide) => patch(k, i, { slide })} label="Số slide" />
    </span>
  );
  const add = (label: string, k: keyof typeof LIMITS, make: () => void) =>
    value[k].length < LIMITS[k] ? <button type="button" className="adm-btn sm" onClick={make}><Icon name="plus" size={14} /> {label}</button>
      : <span className="muted">Tối đa {LIMITS[k]} mục.</span>;

  return (
    <div className="rs-content">
      <section>
        <h3>Ý chính <small>hiện công khai · {video ? "gắn mốc video để bấm nhảy tới đúng chỗ" : "gắn số slide nếu có"}</small></h3>
        {value.takeaways.map((t, i) => (
          <Row key={i} n={i} total={value.takeaways.length} item={t} onMove={(d) => set("takeaways", move(value.takeaways, i, d))} onRemove={() => set("takeaways", value.takeaways.filter((_, j) => j !== i))}>
            <div className="rs-line">
              <input className="adm-input" value={t.text} maxLength={500} placeholder="Một ý chính, 1–2 câu" aria-label={`Ý chính ${i + 1}`} aria-invalid={!!err(`takeaways.${i}.text`)}
                onChange={(e) => patch("takeaways", i, { text: e.target.value })} />
              {anchor("takeaways", i)}
            </div>
            {err(`takeaways.${i}.text`) ? <span className="adm-err">{err(`takeaways.${i}.text`)}</span> : null}
          </Row>
        ))}
        {add("Thêm ý chính", "takeaways", () => set("takeaways", [...value.takeaways, { text: "" }]))}
      </section>

      <section>
        <h3>Bài học <small>bài đầu (theo “Số bài xem trước”) hiện công khai; phần còn lại chỉ hiện khi đã mở khoá nếu tài liệu trả điểm</small></h3>
        {value.lessons.map((l, i) => (
          <Row key={i} n={i} total={value.lessons.length} item={l} onMove={(d) => set("lessons", move(value.lessons, i, d))} onRemove={() => set("lessons", value.lessons.filter((_, j) => j !== i))}>
            <div className="adm-form">
              <Field label="Tiêu đề bài học *" error={err(`lessons.${i}.title`)} full>
                <input className="adm-input" value={l.title} maxLength={200} placeholder="VD: Tìm đúng người quyết định mua" onChange={(e) => patch("lessons", i, { title: e.target.value })} />
              </Field>
              <Field label="Giải thích" error={err(`lessons.${i}.body`)} full>
                <textarea className="adm-input" value={l.body} maxLength={4000} onChange={(e) => patch("lessons", i, { body: e.target.value })} />
              </Field>
              <Field label="Các bước (mỗi dòng 1 bước, tối đa 12)" error={err(`lessons.${i}.steps`)} full>
                <textarea className="adm-input" value={l.steps.join("\n")} onChange={(e) => patch("lessons", i, { steps: e.target.value.split("\n") })} />
              </Field>
              <Field label="Trích dẫn nguyên văn" error={err(`lessons.${i}.quote`)} full>
                <textarea className="adm-input" style={{ minHeight: 60 }} value={l.quote} maxLength={600} onChange={(e) => patch("lessons", i, { quote: e.target.value.replace(/\n/g, " ") })} />
              </Field>
              <Field label="Người nói" error={err(`lessons.${i}.quote_by`)}>
                <input className="adm-input" value={l.quote_by} maxLength={120} placeholder="VD: Nguyễn Văn A, Giám đốc mua hàng" onChange={(e) => patch("lessons", i, { quote_by: e.target.value })} />
              </Field>
              <Field label="Mốc trích dẫn">
                <span className="rs-anchor">
                  {video ? <ClockInput value={l.quote_at} onChange={(quote_at) => patch("lessons", i, { quote_at })} label="Mốc video của trích dẫn" /> : null}
                  <SlideInput value={l.quote_slide} onChange={(quote_slide) => patch("lessons", i, { quote_slide })} label="Slide của trích dẫn" />
                </span>
              </Field>
              <Field label="Cách áp dụng · gợi ý của LeadScan" error={err(`lessons.${i}.apply`)} full>
                <textarea className="adm-input" value={l.apply} maxLength={2000} placeholder="Doanh nghiệp Việt áp dụng thế nào, bắt đầu từ đâu" onChange={(e) => patch("lessons", i, { apply: e.target.value })} />
              </Field>
            </div>
          </Row>
        ))}
        {add("Thêm bài học", "lessons", () => set("lessons", [...value.lessons, { ...EMPTY_LESSON }]))}
      </section>

      <section>
        <h3>Con số đáng nhớ <small>chỉ hiện khi đã mở khoá nếu tài liệu trả điểm</small></h3>
        {value.numbers.map((n, i) => (
          <Row key={i} n={i} total={value.numbers.length} item={n} onMove={(d) => set("numbers", move(value.numbers, i, d))} onRemove={() => set("numbers", value.numbers.filter((_, j) => j !== i))}>
            <div className="rs-line">
              <input className="adm-input rs-val" value={n.value} maxLength={40} placeholder="40.000 thùng" aria-label="Con số" aria-invalid={!!err(`numbers.${i}.value`)}
                onChange={(e) => patch("numbers", i, { value: e.target.value })} />
              <input className="adm-input" value={n.label} maxLength={300} placeholder="Ý nghĩa của con số" aria-label="Diễn giải" aria-invalid={!!err(`numbers.${i}.label`)}
                onChange={(e) => patch("numbers", i, { label: e.target.value })} />
              {anchor("numbers", i)}
            </div>
            {err(`numbers.${i}.value`) || err(`numbers.${i}.label`) ? <span className="adm-err">{err(`numbers.${i}.value`) || err(`numbers.${i}.label`)}</span> : null}
          </Row>
        ))}
        {add("Thêm con số", "numbers", () => set("numbers", [...value.numbers, { value: "", label: "" }]))}
      </section>

      <Field label={`Khi nào không áp dụng (mỗi dòng 1 ý, tối đa ${LIMITS.caveats})`} error={err("caveats")} full>
        <textarea className="adm-input" value={value.caveats.join("\n")} placeholder="VD: Sản phẩm bán lẻ cho người tiêu dùng cuối" onChange={(e) => set("caveats", e.target.value.split("\n"))} />
      </Field>
    </div>
  );
}

/** Dọn trước khi gửi: bỏ cờ AI, bỏ dòng trống của các bước / khi nào không áp dụng (đếm giới hạn sau khi bỏ). */
export function cleanContent(c: ResourceContent): ResourceContent {
  const lines = (xs: string[]) => xs.map((s) => s.trim()).filter(Boolean);
  const bare = <T extends object>(x: T): T => {
    const { _flags: _, ...rest } = x as T & Flagged;
    return rest as T;
  };
  return {
    takeaways: c.takeaways.map(bare),
    lessons: c.lessons.map((l) => ({ ...bare(l), steps: lines(l.steps) })),
    numbers: c.numbers.map(bare),
    caveats: lines(c.caveats),
  };
}
