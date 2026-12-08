"use client";

import "./editor.css";

import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Icon, Skeleton } from "@/components/admin/ui";
import { api, errFields, errMsg } from "@/lib/admin/api";
import { fmtDateTime } from "@/lib/admin/format";
import {
  BLOCK_TYPES, PREVIEW_KEY, emptyBlock,
  type Block, type BlockType, type CalloutBlock, type CardsBlock, type CycleBlock, type FanoutBlock, type FunnelBlock,
  type PageDoc, type PointsBlock, type RoadmapBlock, type Section, type StepsBlock, type TableBlock,
} from "@/lib/site-page";

/* Trình sửa trang Mô hình (/gioi-thieu/mo-hinh): soạn theo mục → khối, xem trước trực tiếp, sửa JSON, khôi phục bản cũ.
   Lưu = PUT /api/admin/pages/mo-hinh (backend kiểm tra cấu trúc, giữ 30 bản trước). */

const KEY = "mo-hinh";
const PUBLIC_PATH = "/gioi-thieu/mo-hinh";

interface Revision { id: number; note: string; actor: string | null; created_at: string }
interface PageResp {
  key: string;
  name: string;
  path: string;
  content: PageDoc;
  is_default: boolean;
  updated_at: string | null;
  updated_by: string | null;
  revisions: Revision[];
}

type Tab = "soan" | "xem" | "json" | "lich-su";

const typeLabel = (t: BlockType) => BLOCK_TYPES.find((b) => b.type === t)?.label ?? t;

/** Đổi chỗ / xoá / chèn phần tử mảng (không sửa mảng gốc) */
function move<T>(arr: T[], i: number, d: -1 | 1): T[] {
  const j = i + d;
  if (j < 0 || j >= arr.length) return arr;
  const a = arr.slice();
  [a[i], a[j]] = [a[j], a[i]];
  return a;
}
const without = <T,>(arr: T[], i: number) => arr.filter((_, k) => k !== i);
const setAt = <T,>(arr: T[], i: number, v: T) => arr.map((x, k) => (k === i ? v : x));

/** "content.sections.3.blocks.1.rows" → "Mục 4 › khối 2 › rows" */
function humanPath(path: string, doc: PageDoc | null): string {
  const p = path.split(".").filter((x) => x !== "content");
  const out: string[] = [];
  for (let i = 0; i < p.length; i++) {
    if (p[i] === "sections" && /^\d+$/.test(p[i + 1] ?? "")) {
      const n = Number(p[++i]);
      out.push(`Mục ${n + 1}${doc?.sections[n]?.title ? ` (${doc.sections[n].title})` : ""}`);
    } else if (p[i] === "blocks" && /^\d+$/.test(p[i + 1] ?? "")) {
      out.push(`khối ${Number(p[++i]) + 1}`);
    } else if (/^\d+$/.test(p[i])) out.push(`#${Number(p[i]) + 1}`);
    else if (p[i] === "hero") out.push("Đầu trang");
    else if (!/^(text|points|table|callout|cards|steps|funnel|cycle|fanout|roadmap|heading)$/.test(p[i])) out.push(p[i]);
  }
  return out.join(" › ") || "Nội dung";
}

export default function SitePageEditor() {
  const { can } = useAdmin();
  const canEdit = can("pages.edit");
  const [data, setData] = useState<PageResp | null>(null);
  const [doc, setDoc] = useState<PageDoc | null>(null);
  const [saved, setSaved] = useState(""); // JSON đã lưu, để biết có thay đổi chưa
  const [tab, setTab] = useState<Tab>("soan");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const [openSec, setOpenSec] = useState<number | null>(null);

  const dirty = !!doc && JSON.stringify(doc) !== saved;

  const apply = useCallback((r: PageResp) => {
    setData(r);
    setDoc(r.content);
    setSaved(JSON.stringify(r.content));
  }, []);

  useEffect(() => {
    document.title = "Trang Mô hình · Quản trị LeadScan";
    api.get<PageResp>(`/pages/${KEY}`).then(apply, (e) => setErr(errMsg(e)));
  }, [apply]);

  // bản nháp → localStorage để khung xem trước (và tab "Mở xem trước") hiển thị đúng bản đang soạn
  useEffect(() => {
    if (!doc) return;
    const t = setTimeout(() => {
      try { localStorage.setItem(PREVIEW_KEY(KEY), JSON.stringify(doc)); } catch {}
    }, 250);
    return () => clearTimeout(t);
  }, [doc]);

  useEffect(() => {
    if (!dirty) return;
    const h = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [dirty]);

  async function save() {
    if (!doc) return;
    setBusy(true); setErr(""); setFields({}); setMsg("");
    try {
      const r = await api.put<PageResp>(`/pages/${KEY}`, { content: doc, note: note.trim() });
      apply(r);
      setNote("");
      setMsg("Đã lưu — trang công khai cập nhật trong khoảng 1 phút.");
    } catch (e) {
      setErr(errMsg(e));
      setFields(errFields(e));
    } finally {
      setBusy(false);
    }
  }

  function load(content: PageDoc, what: string) {
    if (dirty && !confirm("Bản đang soạn có thay đổi chưa lưu. Thay bằng " + what + "?")) return;
    setDoc(content);
    setOpenSec(null);
    setTab("soan");
    setMsg(`Đã nạp ${what} vào trình sửa — bấm Lưu & đăng để đăng lên trang.`);
    setErr(""); setFields({});
  }

  if (!doc || !data) {
    return (
      <>
        <div className="adm-head"><div><h1>Trang Mô hình</h1></div></div>
        {err ? <div className="adm-alert">{err}</div> : <div className="adm-card"><div className="bd" style={{ display: "grid", gap: 10 }}><Skeleton h={20} w="40%" /><Skeleton h={120} /><Skeleton h={120} /></div></div>}
      </>
    );
  }

  const ro = !canEdit;
  const setSection = (i: number, s: Section) => setDoc({ ...doc, sections: setAt(doc.sections, i, s) });
  const fieldList = Object.entries(fields);

  return (
    <div className="pe">
      <div className="adm-head">
        <div>
          <h1>Trang Mô hình</h1>
          <p>
            Nội dung trang <a href={PUBLIC_PATH} target="_blank" rel="noopener" style={{ color: "var(--brand-600)" }}>{PUBLIC_PATH}</a> (menu Giới thiệu › Mô hình).{" "}
            {data.is_default
              ? "Đang dùng nội dung mặc định, chưa ai sửa."
              : <>Sửa lần cuối {fmtDateTime(data.updated_at)}{data.updated_by ? <> bởi <b>{data.updated_by}</b></> : null}.</>}
          </p>
        </div>
        <div className="adm-actions">
          <a className="adm-btn" href={PUBLIC_PATH} target="_blank" rel="noopener"><Icon name="external" size={15} /> Xem trang</a>
        </div>
      </div>

      {ro ? <div className="adm-alert info" style={{ marginBottom: 12 }}>Bạn chỉ có quyền xem. Cần quyền <b>Sửa nội dung trang giới thiệu</b> để lưu.</div> : null}

      <div className="pe-bar">
        <div className="adm-tabs" role="tablist">
          {([["soan", "Soạn nội dung"], ["xem", "Xem trước"], ["json", "JSON"], ["lich-su", "Lịch sử"]] as const).map(([k, l]) => (
            <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : undefined} onClick={() => setTab(k)}>
              {l}{k === "lich-su" && data.revisions.length ? <span>{data.revisions.length}</span> : null}
            </button>
          ))}
        </div>
        {canEdit ? (
          <div className="pe-save">
            {dirty ? <span className="pe-dirty">Có thay đổi chưa lưu</span> : null}
            <input className="adm-input" placeholder="Ghi chú lần sửa (không bắt buộc)" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} />
            {dirty ? <button className="adm-btn" onClick={() => load(JSON.parse(saved), "bản đã lưu")}>Huỷ thay đổi</button> : null}
            <button className="adm-btn primary" disabled={!dirty || busy} onClick={save}>{busy ? "Đang lưu…" : "Lưu & đăng"}</button>
          </div>
        ) : null}
      </div>

      {msg ? <div className="adm-alert ok" style={{ margin: "12px 0" }}>{msg}</div> : null}
      {err ? (
        <div className="adm-alert" style={{ margin: "12px 0" }}>
          {err}
          {fieldList.length ? (
            <ul className="pe-errs">
              {fieldList.slice(0, 12).map(([k, v]) => <li key={k}><b>{humanPath(k, doc)}</b>: {v}</li>)}
            </ul>
          ) : null}
        </div>
      ) : null}

      {tab === "soan" ? (
        <div className="pe-form">
          <HeroEditor doc={doc} onChange={setDoc} />

          <div className="pe-sec-head">
            <h2>Các mục ({doc.sections.length})</h2>
            <p>Mỗi mục là một phần của trang, có tên ngắn ở mục lục bên trái. Bấm vào mục để mở và sửa các khối bên trong.</p>
          </div>

          {doc.sections.map((s, i) => (
            <SectionEditor
              key={i}
              index={i}
              total={doc.sections.length}
              section={s}
              open={openSec === i}
              onToggle={() => setOpenSec(openSec === i ? null : i)}
              onChange={(v) => setSection(i, v)}
              onMove={(d) => { setDoc({ ...doc, sections: move(doc.sections, i, d) }); if (openSec === i) setOpenSec(i + d); }}
              onRemove={() => {
                if (!confirm(`Xoá mục "${s.title || s.nav}" cùng ${s.blocks.length} khối bên trong?`)) return;
                setDoc({ ...doc, sections: without(doc.sections, i) });
                setOpenSec(null);
              }}
            />
          ))}
          <button
            className="adm-btn pe-add"
            onClick={() => {
              const used = new Set(doc.sections.map((s) => s.id));
              let n = doc.sections.length + 1;
              while (used.has(`muc-${n}`)) n++;
              setDoc({ ...doc, sections: [...doc.sections, { id: `muc-${n}`, nav: "Mục mới", title: "Mục mới", lead: "", blocks: [emptyBlock("text")] }] });
              setOpenSec(doc.sections.length);
            }}
          >
            <Icon name="plus" size={15} /> Thêm mục
          </button>
        </div>
      ) : null}

      {tab === "xem" ? <PreviewFrame /> : null}
      {tab === "json" ? <JsonTab doc={doc} ro={ro} onApply={(d) => { setDoc(d); setMsg("Đã áp dụng JSON vào trình sửa — bấm Lưu & đăng để đăng lên trang."); }} /> : null}
      {tab === "lich-su" ? (
        <HistoryTab
          data={data}
          ro={ro}
          onLoad={async (id, label) => {
            try { load(await api.get<PageDoc>(id === null ? `/pages/${KEY}/default` : `/pages/${KEY}/revisions/${id}`), label); }
            catch (e) { setErr(errMsg(e)); }
          }}
        />
      ) : null}
    </div>
  );
}

/* ───────────── ô nhập dùng chung ───────────── */

function TextIn({ label, value, onChange, area, rows, full, hint, placeholder }: {
  label: string; value: string; onChange: (v: string) => void; area?: boolean; rows?: number; full?: boolean; hint?: string; placeholder?: string;
}) {
  return (
    <label className={full ? "adm-field full" : "adm-field"}>
      <span className="lbl">{label}</span>
      {area
        ? <textarea className="adm-input" rows={rows ?? 3} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
        : <input className="adm-input" value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />}
      {hint ? <small className="pe-hint">{hint}</small> : null}
    </label>
  );
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="pe-check"><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /> {label}</label>
  );
}

function Tools({ i, total, onMove, onRemove, label }: { i: number; total: number; onMove: (d: -1 | 1) => void; onRemove: () => void; label: string }) {
  return (
    <span className="pe-tools">
      <button type="button" className="adm-btn ghost sm" title="Lên" aria-label={`Đưa ${label} lên`} disabled={i === 0} onClick={() => onMove(-1)}>↑</button>
      <button type="button" className="adm-btn ghost sm" title="Xuống" aria-label={`Đưa ${label} xuống`} disabled={i === total - 1} onClick={() => onMove(1)}>↓</button>
      <button type="button" className="adm-btn ghost sm danger" title="Xoá" aria-label={`Xoá ${label}`} onClick={onRemove}><Icon name="trash" size={14} /></button>
    </span>
  );
}

/** Danh sách phần tử lặp (ý, thẻ, bước…): mỗi phần tử một khung nhỏ có nút lên/xuống/xoá */
function ListEd<T>({ items, onChange, make, render, itemLabel, addLabel, min = 0 }: {
  items: T[]; onChange: (v: T[]) => void; make: () => T; render: (it: T, set: (v: T) => void, i: number) => ReactNode;
  itemLabel: (it: T, i: number) => string; addLabel: string; min?: number;
}) {
  return (
    <div className="pe-list">
      {items.map((it, i) => (
        <div className="pe-item" key={i}>
          <div className="pe-item-hd">
            <b>{itemLabel(it, i)}</b>
            <Tools i={i} total={items.length} label={itemLabel(it, i)} onMove={(d) => onChange(move(items, i, d))} onRemove={() => { if (items.length > min) onChange(without(items, i)); }} />
          </div>
          <div className="adm-form">{render(it, (v) => onChange(setAt(items, i, v)), i)}</div>
        </div>
      ))}
      <button type="button" className="adm-btn sm" onClick={() => onChange([...items, make()])}><Icon name="plus" size={14} /> {addLabel}</button>
    </div>
  );
}

/** Danh sách chuỗi đơn (gạch đầu dòng): mỗi dòng một ý */
function LinesIn({ label, value, onChange, hint }: { label: string; value: string[]; onChange: (v: string[]) => void; hint?: string }) {
  const [text, setText] = useState(value.join("\n"));
  const last = useRef(value);
  useEffect(() => {
    if (last.current !== value && value.join("\n") !== text.split("\n").map((x) => x.trim()).filter(Boolean).join("\n")) setText(value.join("\n"));
    last.current = value;
  }, [value, text]);
  return (
    <TextIn
      label={label}
      full
      area
      rows={Math.min(8, Math.max(3, value.length + 1))}
      value={text}
      hint={hint ?? "Mỗi dòng một ý"}
      onChange={(t) => { setText(t); onChange(t.split("\n").map((x) => x.trim()).filter(Boolean)); }}
    />
  );
}

/* ───────────── đầu trang ───────────── */

function HeroEditor({ doc, onChange }: { doc: PageDoc; onChange: (d: PageDoc) => void }) {
  const h = doc.hero;
  const setH = (p: Partial<PageDoc["hero"]>) => onChange({ ...doc, hero: { ...h, ...p } });
  return (
    <div className="adm-card pe-card">
      <div className="hd"><h2>Đầu trang & SEO</h2></div>
      <div className="bd">
        <div className="adm-form">
          <TextIn label="Dòng nhỏ trên tiêu đề" value={h.eyebrow} onChange={(v) => setH({ eyebrow: v })} />
          <TextIn label="Ngày / phiên bản" value={h.date} onChange={(v) => setH({ date: v })} />
          <TextIn label="Tiêu đề trang" full value={h.title} onChange={(v) => setH({ title: v })} />
          <TextIn label="Đoạn mở đầu" full area value={h.lead} onChange={(v) => setH({ lead: v })} hint="**chữ đậm**, [chữ](link)" />
        </div>
        <h3 className="pe-sub">Số liệu nổi bật (khung bên phải)</h3>
        <ListEd
          items={h.stats}
          onChange={(stats) => setH({ stats })}
          make={() => ({ value: "", label: "" })}
          itemLabel={(s, i) => s.value || `Số liệu ${i + 1}`}
          addLabel="Thêm số liệu"
          render={(s, set) => (
            <>
              <TextIn label="Con số" value={s.value} onChange={(v) => set({ ...s, value: v })} />
              <TextIn label="Ý nghĩa" value={s.label} onChange={(v) => set({ ...s, label: v })} />
            </>
          )}
        />
        <div className="adm-form" style={{ marginTop: 12 }}>
          <TextIn label="Chú thích dưới số liệu" full value={h.stats_note} onChange={(v) => setH({ stats_note: v })} />
          <TextIn label="Tiêu đề SEO (thẻ title)" value={doc.seo.title} onChange={(v) => onChange({ ...doc, seo: { ...doc.seo, title: v } })} hint="Để trống = dùng tiêu đề trang" />
          <TextIn label="Mô tả SEO" area rows={2} value={doc.seo.description} onChange={(v) => onChange({ ...doc, seo: { ...doc.seo, description: v } })} hint={`${doc.seo.description.length}/160 ký tự nên dùng`} />
        </div>
      </div>
    </div>
  );
}

/* ───────────── mục ───────────── */

function SectionEditor({ index, total, section: s, open, onToggle, onChange, onMove, onRemove }: {
  index: number; total: number; section: Section; open: boolean; onToggle: () => void;
  onChange: (s: Section) => void; onMove: (d: -1 | 1) => void; onRemove: () => void;
}) {
  const [addType, setAddType] = useState<BlockType>("text");
  const setB = (i: number, b: Block) => onChange({ ...s, blocks: setAt(s.blocks, i, b) });
  return (
    <div className={open ? "adm-card pe-card pe-secc open" : "adm-card pe-card pe-secc"}>
      <div className="hd">
        <button type="button" className="pe-sec-toggle" onClick={onToggle} aria-expanded={open}>
          <span className="pe-num">{String(index + 1).padStart(2, "0")}</span>
          <span className="pe-sec-t">
            <b>{s.title || "(chưa có tiêu đề)"}</b>
            <small>Mục lục: {s.nav || "—"} · {s.blocks.length} khối · {s.blocks.map((b) => typeLabel(b.type)).slice(0, 4).join(", ")}{s.blocks.length > 4 ? "…" : ""}</small>
          </span>
          <span className="pe-caret" aria-hidden>▾</span>
        </button>
        <Tools i={index} total={total} label={`mục ${index + 1}`} onMove={onMove} onRemove={onRemove} />
      </div>
      {open ? (
        <div className="bd">
          <div className="adm-form">
            <TextIn label="Tiêu đề mục" full value={s.title} onChange={(v) => onChange({ ...s, title: v })} />
            <TextIn label="Tên ngắn ở mục lục" value={s.nav} onChange={(v) => onChange({ ...s, nav: v })} />
            <TextIn label="Mã neo (#)" value={s.id} onChange={(v) => onChange({ ...s, id: v.toLowerCase().replace(/[^a-z0-9-]/g, "-") })} hint={`Link: /gioi-thieu/mo-hinh#${s.id}`} />
            <TextIn label="Câu dẫn dưới tiêu đề" full area rows={2} value={s.lead} onChange={(v) => onChange({ ...s, lead: v })} />
          </div>

          <div className="pe-blocks">
            {s.blocks.map((b, i) => (
              <div className={`pe-block t-${b.type}`} key={i}>
                <div className="pe-block-hd">
                  <span className="pe-type">{typeLabel(b.type)}</span>
                  <small>{BLOCK_TYPES.find((x) => x.type === b.type)?.hint}</small>
                  <Tools
                    i={i}
                    total={s.blocks.length}
                    label={`khối ${i + 1}`}
                    onMove={(d) => onChange({ ...s, blocks: move(s.blocks, i, d) })}
                    onRemove={() => { if (confirm(`Xoá khối "${typeLabel(b.type)}"?`)) onChange({ ...s, blocks: without(s.blocks, i) }); }}
                  />
                </div>
                <BlockEditor block={b} onChange={(v) => setB(i, v)} />
              </div>
            ))}
          </div>
          <div className="pe-addblock">
            <select className="adm-input" value={addType} onChange={(e) => setAddType(e.target.value as BlockType)} aria-label="Loại khối">
              {BLOCK_TYPES.map((t) => <option key={t.type} value={t.type}>{t.label}</option>)}
            </select>
            <button type="button" className="adm-btn" onClick={() => onChange({ ...s, blocks: [...s.blocks, emptyBlock(addType)] })}><Icon name="plus" size={15} /> Thêm khối</button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

/* ───────────── khối ───────────── */

function BlockEditor({ block: b, onChange }: { block: Block; onChange: (b: Block) => void }) {
  switch (b.type) {
    case "text":
      return <div className="adm-form"><TextIn label="Nội dung" full area rows={Math.min(14, 3 + Math.ceil(b.text.length / 110))} value={b.text} onChange={(v) => onChange({ ...b, text: v })} /></div>;
    case "heading":
      return <div className="adm-form"><TextIn label="Tiêu đề nhỏ" full value={b.text} onChange={(v) => onChange({ ...b, text: v })} /></div>;
    case "callout":
      return <CalloutEd b={b} onChange={onChange} />;
    case "points":
      return <PointsEd b={b} onChange={onChange} />;
    case "table":
      return <TableEd b={b} onChange={onChange} />;
    case "cards":
      return <CardsEd b={b} onChange={onChange} />;
    case "steps":
      return <StepsEd b={b} onChange={onChange} />;
    case "funnel":
      return <FunnelEd b={b} onChange={onChange} />;
    case "cycle":
      return <CycleEd b={b} onChange={onChange} />;
    case "fanout":
      return <FanoutEd b={b} onChange={onChange} />;
    case "roadmap":
      return <RoadmapEd b={b} onChange={onChange} />;
  }
}

function Sel<V extends string | number>({ label, value, options, onChange }: { label: string; value: V; options: [V, string][]; onChange: (v: V) => void }) {
  return (
    <label className="adm-field">
      <span className="lbl">{label}</span>
      <select className="adm-input" value={String(value)} onChange={(e) => onChange(options.find(([v]) => String(v) === e.target.value)![0])}>
        {options.map(([v, l]) => <option key={String(v)} value={String(v)}>{l}</option>)}
      </select>
    </label>
  );
}

function CalloutEd({ b, onChange }: { b: CalloutBlock; onChange: (b: Block) => void }) {
  return (
    <div className="adm-form">
      <Sel label="Màu" value={b.tone} options={[["info", "Xanh – thông tin"], ["gold", "Vàng – điểm nhấn"], ["warn", "Cam – lưu ý"]]} onChange={(tone) => onChange({ ...b, tone })} />
      <TextIn label="Tiêu đề" value={b.title} onChange={(v) => onChange({ ...b, title: v })} />
      <TextIn label="Nội dung" full area value={b.text} onChange={(v) => onChange({ ...b, text: v })} />
    </div>
  );
}

function PointsEd({ b, onChange }: { b: PointsBlock; onChange: (b: Block) => void }) {
  return (
    <>
      <div className="adm-form" style={{ marginBottom: 10 }}>
        <Sel label="Kiểu" value={b.style} options={[["numbered", "Đánh số 1, 2, 3"], ["check", "Dấu tích"], ["bullets", "Chấm tròn"]]} onChange={(style) => onChange({ ...b, style })} />
      </div>
      <ListEd
        items={b.items}
        onChange={(items) => onChange({ ...b, items })}
        make={() => ({ title: "", text: "" })}
        itemLabel={(it, i) => it.title || `Ý ${i + 1}`}
        addLabel="Thêm ý"
        min={1}
        render={(it, set) => (
          <>
            <TextIn label="Chữ đậm đầu ý (không bắt buộc)" full value={it.title} onChange={(v) => set({ ...it, title: v })} />
            <TextIn label="Nội dung" full area rows={2} value={it.text} onChange={(v) => set({ ...it, text: v })} />
          </>
        )}
      />
    </>
  );
}

function TableEd({ b, onChange }: { b: TableBlock; onChange: (b: Block) => void }) {
  const n = b.columns.length;
  const setCols = (columns: string[], rows: string[][]) => onChange({ ...b, columns, rows });
  return (
    <>
      <div className="adm-form" style={{ marginBottom: 10 }}>
        <TextIn label="Tiêu đề bảng" value={b.title} onChange={(v) => onChange({ ...b, title: v })} />
        <Sel label="Cách hiển thị" value={b.display} options={[["table", "Bảng"], ["cards", "Thẻ (hợp bảng nhiều cột)"]]} onChange={(display) => onChange({ ...b, display })} />
      </div>
      <div className="pe-table-wrap">
        <table className="pe-table">
          <thead>
            <tr>
              {b.columns.map((c, ci) => (
                <th key={ci}>
                  <div className="pe-col">
                    <input className="adm-input" value={c} aria-label={`Tên cột ${ci + 1}`} onChange={(e) => setCols(setAt(b.columns, ci, e.target.value), b.rows)} />
                    <button type="button" className="adm-btn ghost sm" title="Xoá cột" disabled={n <= 1}
                      onClick={() => setCols(without(b.columns, ci), b.rows.map((r) => (r.length === 1 ? r : without(r, ci))))}>×</button>
                  </div>
                </th>
              ))}
              <th className="pe-tcol-act">
                <button type="button" className="adm-btn sm" title="Thêm cột" disabled={n >= 8}
                  onClick={() => setCols([...b.columns, `Cột ${n + 1}`], b.rows.map((r) => (r.length === 1 ? r : [...r, ""])))}>+ Cột</button>
              </th>
            </tr>
          </thead>
          <tbody>
            {b.rows.map((r, ri) => {
              const group = r.length === 1 && n > 1;
              const setRow = (row: string[]) => onChange({ ...b, rows: setAt(b.rows, ri, row) });
              return (
                <tr key={ri} className={group ? "group" : undefined}>
                  {group ? (
                    <td colSpan={n}>
                      <input className="adm-input" value={r[0]} placeholder="Tên nhóm" aria-label={`Dòng nhóm ${ri + 1}`} onChange={(e) => setRow([e.target.value])} />
                    </td>
                  ) : r.map((cell, ci) => (
                    <td key={ci}>
                      <textarea className="adm-input" rows={Math.min(6, Math.max(1, Math.ceil(cell.length / 24)))} value={cell}
                        aria-label={`${b.columns[ci]} – dòng ${ri + 1}`} onChange={(e) => setRow(setAt(r, ci, e.target.value))} />
                    </td>
                  ))}
                  <td className="pe-tcol-act">
                    <div className="pe-row-tools">
                      {n > 1 ? (
                        <button type="button" className="adm-btn ghost sm" title={group ? "Đổi thành dòng thường" : "Đổi thành dòng nhóm (1 ô trải cả bảng)"}
                          onClick={() => setRow(group ? [r[0], ...Array(n - 1).fill("")] : [r.filter(Boolean).join(" ")])}>{group ? "Thường" : "Nhóm"}</button>
                      ) : null}
                      <Tools i={ri} total={b.rows.length} label={`dòng ${ri + 1}`}
                        onMove={(d) => onChange({ ...b, rows: move(b.rows, ri, d) })}
                        onRemove={() => onChange({ ...b, rows: without(b.rows, ri) })} />
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div style={{ display: "flex", gap: 8, margin: "8px 0 12px" }}>
        <button type="button" className="adm-btn sm" onClick={() => onChange({ ...b, rows: [...b.rows, Array(n).fill("")] })}><Icon name="plus" size={14} /> Thêm dòng</button>
        {n > 1 ? <button type="button" className="adm-btn sm" onClick={() => onChange({ ...b, rows: [...b.rows, [""]] })}><Icon name="plus" size={14} /> Thêm dòng nhóm</button> : null}
      </div>
      <div className="adm-form">
        <TextIn label="Ghi chú dưới bảng" full value={b.note} onChange={(v) => onChange({ ...b, note: v })} />
      </div>
    </>
  );
}

function CardsEd({ b, onChange }: { b: CardsBlock; onChange: (b: Block) => void }) {
  return (
    <>
      <div className="adm-form" style={{ marginBottom: 10 }}>
        <Sel label="Số cột" value={b.columns} options={[[1, "1 cột"], [2, "2 cột"], [3, "3 cột"], [4, "4 cột"]]} onChange={(columns) => onChange({ ...b, columns })} />
      </div>
      <ListEd
        items={b.items}
        onChange={(items) => onChange({ ...b, items })}
        make={() => ({ tag: "", title: "", meta: "", text: "", bullets: [] })}
        itemLabel={(it, i) => it.title || `Thẻ ${i + 1}`}
        addLabel="Thêm thẻ"
        min={1}
        render={(it, set) => (
          <>
            <TextIn label="Nhãn nhỏ" value={it.tag} onChange={(v) => set({ ...it, tag: v })} />
            <TextIn label="Dòng phụ" value={it.meta} onChange={(v) => set({ ...it, meta: v })} />
            <TextIn label="Tiêu đề" full value={it.title} onChange={(v) => set({ ...it, title: v })} />
            <TextIn label="Nội dung" full area rows={2} value={it.text} onChange={(v) => set({ ...it, text: v })} />
            <LinesIn label="Gạch đầu dòng" value={it.bullets} onChange={(bullets) => set({ ...it, bullets })} />
          </>
        )}
      />
    </>
  );
}

function StepsEd({ b, onChange }: { b: StepsBlock; onChange: (b: Block) => void }) {
  return (
    <>
      <div className="adm-form" style={{ marginBottom: 10 }}>
        <TextIn label="Nhãn cho phần nội dung" value={b.text_label} placeholder="vd. Nội dung hỗ trợ" onChange={(v) => onChange({ ...b, text_label: v })} />
        <TextIn label="Nhãn cho dòng phụ" value={b.meta_label} placeholder="vd. Điểm" onChange={(v) => onChange({ ...b, meta_label: v })} />
      </div>
      <ListEd
        items={b.items}
        onChange={(items) => onChange({ ...b, items })}
        make={() => ({ label: `Bước ${b.items.length + 1}`, title: "", text: "", meta: "" })}
        itemLabel={(it, i) => [it.label, it.title].filter(Boolean).join(" · ") || `Bước ${i + 1}`}
        addLabel="Thêm bước"
        min={1}
        render={(it, set) => (
          <>
            <TextIn label="Nhãn (vd. Ngày 1)" value={it.label} onChange={(v) => set({ ...it, label: v })} />
            <TextIn label="Tiêu đề" value={it.title} onChange={(v) => set({ ...it, title: v })} />
            <TextIn label="Nội dung" full area rows={2} value={it.text} onChange={(v) => set({ ...it, text: v })} />
            <TextIn label="Dòng phụ" full value={it.meta} onChange={(v) => set({ ...it, meta: v })} />
          </>
        )}
      />
    </>
  );
}

function FunnelEd({ b, onChange }: { b: FunnelBlock; onChange: (b: Block) => void }) {
  return (
    <>
      <div className="adm-form" style={{ marginBottom: 10 }}>
        <TextIn label="Tiêu đề phễu" full value={b.title} onChange={(v) => onChange({ ...b, title: v })} />
      </div>
      <ListEd
        items={b.stages}
        onChange={(stages) => onChange({ ...b, stages })}
        make={() => ({ label: "", metric: "", rate: "", target: "" })}
        itemLabel={(it, i) => it.label || `Tầng ${i + 1}`}
        addLabel="Thêm tầng"
        min={1}
        render={(it, set) => (
          <>
            <TextIn label="Tầng" value={it.label} onChange={(v) => set({ ...it, label: v })} />
            <TextIn label="Chỉ số" value={it.metric} onChange={(v) => set({ ...it, metric: v })} />
            <TextIn label="Tỷ lệ chuyển đổi" value={it.rate} onChange={(v) => set({ ...it, rate: v })} />
            <TextIn label="Mục tiêu (số)" value={it.target} hint="Độ dài thanh tính theo số này" onChange={(v) => set({ ...it, target: v })} />
          </>
        )}
      />
    </>
  );
}

function CycleEd({ b, onChange }: { b: CycleBlock; onChange: (b: Block) => void }) {
  return (
    <>
      <div className="adm-form" style={{ marginBottom: 10 }}>
        <TextIn label="Tiêu đề sơ đồ" value={b.title} onChange={(v) => onChange({ ...b, title: v })} />
        <TextIn label="Chữ ở giữa vòng" value={b.center} onChange={(v) => onChange({ ...b, center: v })} />
        <TextIn label="Mô tả ngắn" full value={b.subtitle} onChange={(v) => onChange({ ...b, subtitle: v })} />
      </div>
      <ListEd
        items={b.nodes}
        onChange={(nodes) => onChange({ ...b, nodes: nodes.slice(0, 8) })}
        make={() => ({ title: "", text: "", highlight: false })}
        itemLabel={(it, i) => `${i + 1}. ${it.title || "Nút"}`}
        addLabel="Thêm nút (tối đa 8)"
        min={3}
        render={(it, set) => (
          <>
            <TextIn label="Tên nút" value={it.title} onChange={(v) => set({ ...it, title: v })} />
            <TextIn label="Mô tả" value={it.text} onChange={(v) => set({ ...it, text: v })} />
            <Check label="Tô vàng (điểm then chốt)" checked={it.highlight} onChange={(v) => set({ ...it, highlight: v })} />
          </>
        )}
      />
    </>
  );
}

function FanoutEd({ b, onChange }: { b: FanoutBlock; onChange: (b: Block) => void }) {
  return (
    <>
      <div className="adm-form" style={{ marginBottom: 10 }}>
        <TextIn label="Tiêu đề sơ đồ" value={b.title} onChange={(v) => onChange({ ...b, title: v })} />
        <TextIn label="Mô tả ngắn" value={b.subtitle} onChange={(v) => onChange({ ...b, subtitle: v })} />
        <TextIn label="Nguồn – tên" value={b.source_title} onChange={(v) => onChange({ ...b, source_title: v })} />
        <TextIn label="Nguồn – mô tả" value={b.source_text} onChange={(v) => onChange({ ...b, source_text: v })} />
      </div>
      <ListEd
        items={b.outputs}
        onChange={(outputs) => onChange({ ...b, outputs })}
        make={() => ({ title: "", channel: "", highlight: false })}
        itemLabel={(it, i) => it.title || `Đầu ra ${i + 1}`}
        addLabel="Thêm đầu ra"
        min={1}
        render={(it, set) => (
          <>
            <TextIn label="Đầu ra" value={it.title} onChange={(v) => set({ ...it, title: v })} />
            <TextIn label="Kênh" value={it.channel} onChange={(v) => set({ ...it, channel: v })} />
            <Check label="Tô vàng" checked={it.highlight} onChange={(v) => set({ ...it, highlight: v })} />
          </>
        )}
      />
    </>
  );
}

function RoadmapEd({ b, onChange }: { b: RoadmapBlock; onChange: (b: Block) => void }) {
  return (
    <>
      <div className="adm-form" style={{ marginBottom: 10 }}>
        <TextIn label="Tiêu đề lộ trình" value={b.title} onChange={(v) => onChange({ ...b, title: v })} />
        <TextIn label="Mô tả ngắn" value={b.subtitle} onChange={(v) => onChange({ ...b, subtitle: v })} />
      </div>
      <h3 className="pe-sub">Giai đoạn</h3>
      <ListEd
        items={b.phases}
        onChange={(phases) => onChange({ ...b, phases })}
        make={() => ({ title: "", period: "", items: [], active: false })}
        itemLabel={(it, i) => it.title || `Giai đoạn ${i + 1}`}
        addLabel="Thêm giai đoạn"
        min={1}
        render={(it, set) => (
          <>
            <TextIn label="Tên giai đoạn" value={it.title} onChange={(v) => set({ ...it, title: v })} />
            <TextIn label="Thời gian" value={it.period} onChange={(v) => set({ ...it, period: v })} />
            <LinesIn label="Việc chính" value={it.items} onChange={(items) => set({ ...it, items })} />
            <Check label="Đang ở giai đoạn này (tô nổi)" checked={it.active} onChange={(v) => set({ ...it, active: v })} />
          </>
        )}
      />
      <h3 className="pe-sub">Cổng kiểm tra giữa các giai đoạn</h3>
      <ListEd
        items={b.gates}
        onChange={(gates) => onChange({ ...b, gates })}
        make={() => ({ title: "", text: "" })}
        itemLabel={(it, i) => it.title || `Cổng ${i + 1}`}
        addLabel="Thêm cổng"
        render={(it, set) => (
          <>
            <TextIn label="Tên cổng" value={it.title} onChange={(v) => set({ ...it, title: v })} />
            <TextIn label="Điều kiện qua cổng" value={it.text} onChange={(v) => set({ ...it, text: v })} />
          </>
        )}
      />
    </>
  );
}

/* ───────────── xem trước / JSON / lịch sử ───────────── */

function PreviewFrame() {
  const [device, setDevice] = useState<"desktop" | "mobile">("desktop");
  return (
    <div className="pe-preview">
      <div className="pe-preview-bar">
        <span>Bản đang soạn (chưa lưu cũng hiện ở đây)</span>
        <div className="pe-seg">
          <button type="button" className={device === "desktop" ? "on" : undefined} onClick={() => setDevice("desktop")}>Máy tính</button>
          <button type="button" className={device === "mobile" ? "on" : undefined} onClick={() => setDevice("mobile")}>Điện thoại</button>
        </div>
        <a className="adm-btn sm" href={`${PUBLIC_PATH}/xem-truoc`} target="_blank" rel="noopener"><Icon name="external" size={14} /> Mở tab mới</a>
      </div>
      <div className={`pe-frame ${device}`}>
        <iframe src={`${PUBLIC_PATH}/xem-truoc`} title="Xem trước trang Mô hình" />
      </div>
    </div>
  );
}

function JsonTab({ doc, ro, onApply }: { doc: PageDoc; ro: boolean; onApply: (d: PageDoc) => void }) {
  const pretty = useMemo(() => JSON.stringify(doc, null, 2), [doc]);
  const [text, setText] = useState(pretty);
  const [err, setErr] = useState("");
  useEffect(() => setText(pretty), [pretty]);
  return (
    <div className="adm-card pe-card">
      <div className="hd">
        <h2>Nội dung dạng JSON</h2>
        <div className="adm-actions">
          <button type="button" className="adm-btn sm" onClick={() => navigator.clipboard.writeText(text)}><Icon name="copy" size={14} /> Chép</button>
          {!ro ? (
            <button type="button" className="adm-btn sm primary" disabled={text === pretty} onClick={() => {
              try {
                const d = JSON.parse(text) as PageDoc;
                if (!d || typeof d !== "object" || !d.hero || !Array.isArray(d.sections)) throw new Error("Thiếu hero hoặc sections");
                setErr("");
                onApply(d);
              } catch (e) {
                setErr("JSON không hợp lệ: " + (e instanceof Error ? e.message : String(e)));
              }
            }}>Áp dụng</button>
          ) : null}
        </div>
      </div>
      <div className="bd">
        <p className="pe-hint" style={{ marginBottom: 8 }}>Dành cho sửa hàng loạt / sao lưu. Áp dụng xong vẫn cần bấm <b>Lưu & đăng</b>; máy chủ kiểm tra cấu trúc khi lưu.</p>
        {err ? <div className="adm-alert" style={{ marginBottom: 8 }}>{err}</div> : null}
        <textarea className="adm-input pe-json" spellCheck={false} value={text} readOnly={ro} onChange={(e) => setText(e.target.value)} />
      </div>
    </div>
  );
}

function HistoryTab({ data, ro, onLoad }: { data: PageResp; ro: boolean; onLoad: (id: number | null, label: string) => void }) {
  return (
    <div className="adm-card pe-card">
      <div className="hd">
        <h2>Lịch sử sửa</h2>
        {!ro ? <button type="button" className="adm-btn sm" onClick={() => onLoad(null, "nội dung mặc định")}><Icon name="refresh" size={14} /> Nạp nội dung mặc định</button> : null}
      </div>
      <div className="bd">
        <p className="pe-hint" style={{ marginBottom: 10 }}>
          Mỗi lần lưu, bản <b>trước đó</b> được giữ lại (tối đa 30 bản). Nạp một bản vào trình sửa để xem / sửa tiếp, rồi bấm <b>Lưu & đăng</b> nếu muốn khôi phục.
        </p>
        {data.revisions.length ? (
          <table className="adm-table">
            <thead><tr><th>Bị thay lúc</th><th>Người lưu</th><th>Ghi chú</th><th /></tr></thead>
            <tbody>
              {data.revisions.map((r) => (
                <tr key={r.id}>
                  <td>{fmtDateTime(r.created_at)}</td>
                  <td>{r.actor ?? "—"}</td>
                  <td>{r.note || <span style={{ color: "var(--muted)" }}>—</span>}</td>
                  <td style={{ textAlign: "right" }}>
                    <button type="button" className="adm-btn sm" onClick={() => onLoad(r.id, `bản trước ngày ${fmtDateTime(r.created_at)}`)}>{ro ? "Xem" : "Nạp bản này"}</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p style={{ color: "var(--muted)" }}>Chưa có lần sửa nào.</p>}
      </div>
    </div>
  );
}
