"use client";

import { type ReactNode, useEffect, useId } from "react";

import { Field, Icon } from "@/components/admin/ui";
import { ApiError, errMsg } from "@/lib/admin/api";
import type { EpcLink } from "@/lib/epc";

/** Ô chữ 1 dòng / nhiều dòng có nhãn */
export function Text({ label, value, onChange, rows, full, hint, max, placeholder, list }: {
  label: string; value: string; onChange: (v: string) => void; rows?: number; full?: boolean; hint?: string; max?: number; placeholder?: string; list?: string;
}) {
  const id = useId();
  const p = { id, className: "adm-input", value, maxLength: max, placeholder, onChange: (e: { target: { value: string } }) => onChange(e.target.value) };
  return (
    <Field label={label} full={full} htmlFor={id}>
      {rows ? <textarea {...p} rows={rows} /> : <input {...p} list={list} />}
      {hint ? <small className="ec-hint">{hint}</small> : null}
    </Field>
  );
}

/** Danh sách có thêm / xoá / đổi thứ tự */
export function Repeater<T>({ items, onChange, make, add, max, name, children }: {
  items: T[]; onChange: (v: T[]) => void; make: () => T; add: string; max: number;
  name: (it: T, i: number) => string; children: (it: T, set: (patch: Partial<T>) => void, i: number) => ReactNode;
}) {
  const move = (i: number, d: number) => {
    const next = [...items];
    [next[i], next[i + d]] = [next[i + d], next[i]];
    onChange(next);
  };
  return (
    <div className="ec-list">
      {items.map((it, i) => (
        <div className="ec-item" key={i}>
          <div className="ec-item-hd">
            <b>{name(it, i)}</b>
            <span>
              <button type="button" className="adm-btn sm ghost" disabled={!i} onClick={() => move(i, -1)} aria-label={`Đưa lên: ${name(it, i)}`} title="Đưa lên">↑</button>
              <button type="button" className="adm-btn sm ghost" disabled={i === items.length - 1} onClick={() => move(i, 1)} aria-label={`Đưa xuống: ${name(it, i)}`} title="Đưa xuống">↓</button>
              <button type="button" className="adm-btn sm ghost danger" onClick={() => onChange(items.filter((_, j) => j !== i))} aria-label={`Xoá: ${name(it, i)}`} title="Xoá"><Icon name="trash" size={14} /></button>
            </span>
          </div>
          {children(it, (patch) => onChange(items.map((x, j) => (j === i ? { ...x, ...patch } : x))), i)}
        </div>
      ))}
      {items.length < max ? <button type="button" className="adm-btn sm" onClick={() => onChange([...items, make()])}><Icon name="plus" size={14} /> {add}</button> : null}
    </div>
  );
}

/** Gợi ý đường dẫn các trang cho ô link (dùng chung 1 datalist: <PathList/>) */
export const PATHS_ID = "epc-paths";
export const PathList = ({ pages }: { pages: { path: string; title: string }[] }) => (
  <datalist id={PATHS_ID}>{pages.map((p) => <option key={p.path} value={p.path}>{p.title}</option>)}</datalist>
);

export function LinkFields({ value, onChange }: { value: EpcLink; onChange: (p: Partial<EpcLink>) => void }) {
  return (
    <div className="adm-form">
      <Text label="Chữ hiện" value={value.label} max={80} onChange={(label) => onChange({ label })} />
      <Text label="Link tới" value={value.href} max={300} list={PATHS_ID} placeholder="/gia-nhap hoặc https://…" onChange={(href) => onChange({ href })} />
    </div>
  );
}

const PART: Record<string, string> = { sections: "Mục", items: "ý", buttons: "Nút", menu: "Menu", children: "mục con", footer: "Cột chân trang" };
const NAMES: Record<string, string> = {
  title: "tiêu đề", label: "chữ hiện", href: "link", text: "nội dung", image: "ảnh", path: "đường dẫn", lead: "mô tả", email: "email", notify_email: "email nhận đơn", consent_text: "câu đồng ý",
};

/** Lỗi của máy chủ "content.sections.2.items.0.href" → "Mục 3, ý 1, link: …" */
export function saveError(e: unknown): string {
  const f = e instanceof ApiError ? Object.entries(e.fields) : [];
  if (!f.length) return errMsg(e);
  return f.slice(0, 5).map(([k, m]) => {
    const p = k.split(".").filter((x) => x !== "content");
    const where = p.map((x, i) => (/^\d+$/.test(x) ? null : PART[x] && p[i + 1] !== undefined ? `${PART[x]} ${Number(p[i + 1]) + 1}` : (NAMES[x] ?? x))).filter(Boolean).join(", ");
    return `${where}: ${m}`;
  }).join("\n");
}

/** Nhắc khi đóng trang mà chưa lưu */
export function useUnsaved(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
}

export const CmsTabs = ({ on }: { on: "trang" | "cai-dat" }) => (
  <div className="adm-tabs" style={{ padding: 0, marginBottom: 16 }}>
    <a href="/admin/noi-dung" className={on === "trang" ? "on" : undefined}>Các trang</a>
    <a href="/admin/noi-dung/cai-dat" className={on === "cai-dat" ? "on" : undefined}>Cài đặt chung (phí, liên hệ, menu)</a>
  </div>
);
