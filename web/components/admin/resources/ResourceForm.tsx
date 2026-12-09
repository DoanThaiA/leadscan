"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";


import { CoverImageField } from "@/components/admin/CoverImageField";
import AiPanel from "@/components/admin/resources/AiPanel";
import AssetsEditor from "@/components/admin/resources/AssetsEditor";
import ContentEditor, { ClockInput, cleanContent } from "@/components/admin/resources/ContentEditor";
import { Field, Icon } from "@/components/admin/ui";
import { errFields, errMsg } from "@/lib/admin/api";
import { fmtPoints } from "@/lib/resources";
import {
  type AiDraft, attachFlags, emptyForm, fromLocalInput, type PlaybookFlag, type ResourceAdmin, type ResourceAssetAdmin, type ResourceFormValues, type ResourceMeta,
  toLocalInput,
} from "@/lib/resources-admin";

const COVER_HINT = "JPG, PNG, WebP · tỉ lệ 16:9. Để trống với video YouTube = dùng ảnh của video.";

function pick(r: ResourceAdmin | undefined, meta: ResourceMeta): ResourceFormValues {
  const base = emptyForm(meta);
  if (!r) return base;
  const out = { ...base };
  for (const k of Object.keys(base) as (keyof ResourceFormValues)[]) if (r[k] !== undefined) (out as Record<string, unknown>)[k] = r[k];
  if (out.access === "free") out.price_points = base.price_points; // chuyển sang trả điểm thì có sẵn giá mặc định
  return out;
}

/** Form soạn tài liệu thư viện. Có `initial` → đang sửa (cho tải tệp, ghi chú thay đổi). Nạp bản cũ: trang cha đổi `key` + `initial`. */
export default function ResourceForm({
  initial, meta, canPublish, onSubmit, submitLabel,
}: {
  initial?: ResourceAdmin;
  meta: ResourceMeta;
  canPublish: boolean;
  onSubmit: (body: ResourceFormValues & { revision_note?: string; playbook_id?: number }) => Promise<void>;
  submitLabel: string;
}) {
  const [v, setV] = useState<ResourceFormValues>(() => pick(initial, meta));
  const [note, setNote] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [assets, setAssets] = useState<ResourceAssetAdmin[]>(initial?.assets ?? []);
  const [playbookId, setPlaybookId] = useState<number | null>(null); // bản AI đã nạp vào form → lưu kèm để đánh dấu "Đã dùng"
  const [contentVer, setContentVer] = useState(0); // đổi → dựng lại ô soạn nội dung (ô mốc giờ giữ chữ riêng)
  const linked = !!initial?.article;
  const rid = initial?.id;

  const set = <K extends keyof ResourceFormValues>(k: K, val: ResourceFormValues[K]) => {
    setV((s) => ({ ...s, [k]: val }));
    if (errors[k]) setErrors(({ [k]: _, ...rest }) => rest);
  };
  const text = (k: keyof ResourceFormValues) => (e: { target: { value: string } }) => set(k, e.target.value as never);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setErrors({});
    setMsg("");
    try {
      await onSubmit({ ...v, content: cleanContent(v.content), ...(rid ? { revision_note: note } : {}), ...(playbookId ? { playbook_id: playbookId } : {}) });
      setNote("");
    } catch (err) {
      setMsg(errMsg(err));
      setErrors(errFields(err));
    } finally {
      setBusy(false);
    }
  }

  const input = (k: keyof ResourceFormValues, label: string, opts: { full?: boolean; max?: number; placeholder?: string } = {}) => (
    <Field label={label} error={errors[k]} full={opts.full} htmlFor={`r-${k}`}>
      <input id={`r-${k}`} className="adm-input" value={String(v[k] ?? "")} onChange={text(k)} maxLength={opts.max} placeholder={opts.placeholder} aria-invalid={!!errors[k]} />
    </Field>
  );

  /** Nạp bản AI soạn (hộp xem bản AI đã báo là thay): tóm tắt + nội dung trang, thêm thẻ gợi ý, mô tả ngắn nếu đang trống.
   *  Chưa lưu tới khi bấm Lưu; muốn bỏ thì tải lại trang. */
  function loadDraft(d: AiDraft, pid: number, flags: PlaybookFlag[]) {
    setV((s) => ({
      ...s, summary: d.summary, content: attachFlags(d.content, flags), subtitle: s.subtitle || d.subtitle,
      tag_ids: [...new Set([...s.tag_ids, ...d.tag_ids])],
    }));
    setPlaybookId(pid);
    setContentVer((x) => x + 1);
  }

  const toggleTag = (id: number) => set("tag_ids", v.tag_ids.includes(id) ? v.tag_ids.filter((x) => x !== id) : [...v.tag_ids, id]);
  const freePeople = meta.people.filter((p) => !v.people.some((x) => x.person_id === p.id));
  const isVideo = !!v.youtube.trim();
  const statusLocked = !canPublish && (initial?.status === "published") !== (v.status === "published");

  return (
    <form onSubmit={submit} noValidate className="adm-grid">
      {msg ? <div className="adm-alert">{msg}{errors._ ? <> — {errors._}</> : null}</div> : null}
      <div className="adm-grid side">
        <div className="adm-grid">
          {linked ? (
            <div className="adm-alert ok">
              Thẻ này trỏ sang bài viết <b>{initial?.article?.title}</b> — người đọc bấm thẻ sẽ mở bài viết. Nội dung sửa ở{" "}
              <Link href={`/admin/bai-viet/${initial?.article?.id}`} style={{ color: "var(--brand-600)" }}>trang soạn bài viết</Link>; ở đây chỉ chỉnh thẻ hiển thị trong thư viện.
            </div>
          ) : null}

          <section className="adm-card">
            <div className="hd"><h2>Thông tin tài liệu</h2></div>
            <div className="bd adm-form">
              {input("title", "Tiêu đề *", { full: true, max: 200, placeholder: "VD: Bán hàng cho doanh nghiệp FDI: 7 bài học từ giám đốc mua hàng" })}
              <Field label="Đường dẫn" error={errors.slug} full htmlFor="r-slug">
                <div className="job-slug">
                  <span>/tai-nguyen/</span>
                  <input id="r-slug" className="adm-input" value={v.slug} onChange={text("slug")} maxLength={160} disabled={initial?.slug_locked}
                    placeholder="Để trống = tự tạo từ tiêu đề" />
                </div>
                {initial?.slug_locked ? <span className="muted" style={{ fontSize: 12.5 }}>Đã đăng nên đường dẫn được giữ cố định (link đã chia sẻ, Google đã ghi nhận).</span> : null}
              </Field>
              <Field label="Định dạng *" error={errors.kind} htmlFor="r-kind">
                <select id="r-kind" className="adm-input" value={v.kind} onChange={text("kind")}>
                  {Object.entries(meta.kinds).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
              </Field>
              {input("seo_title", "Tiêu đề SEO (tuỳ chọn)", { max: 200, placeholder: "Để trống = dùng tiêu đề" })}
              {input("subtitle", "Mô tả ngắn trên thẻ", { full: true, max: 300, placeholder: "1 câu: người xem học được gì" })}
              <Field label="Tóm tắt" error={errors.summary} full htmlFor="r-summary">
                <textarea id="r-summary" className="adm-input" value={v.summary} onChange={text("summary")} maxLength={5000} placeholder="2–3 đoạn: bối cảnh, vì sao đáng xem. Dòng trống = đoạn mới." />
              </Field>
              <CoverImageField id="r-cover" endpoint="/resources/covers" value={v.cover_image} error={errors.cover_image} onChange={(url) => set("cover_image", url)} hint={COVER_HINT} placeholder="Hoặc dán đường dẫn ảnh https://…" />
              {!linked ? (
                <>
                  {input("youtube", "Video YouTube", { max: 300, placeholder: "https://www.youtube.com/watch?v=…" })}
                  <Field label="Thời lượng video" error={errors.duration_sec}>
                    <ClockInput value={v.duration_sec || null} onChange={(s) => set("duration_sec", s ?? 0)} label="Thời lượng video" />
                  </Field>
                  <Field label="Số slide" error={errors.slide_count} htmlFor="r-slides">
                    <input id="r-slides" className="adm-input" type="number" min={0} max={2000} value={v.slide_count || ""} onChange={(e) => set("slide_count", Number(e.target.value) || 0)} />
                  </Field>
                </>
              ) : null}
            </div>
          </section>

          <section className="adm-card">
            <div className="hd"><div><h2>Doanh nghiệp & diễn giả</h2><p className="muted" style={{ fontSize: 12.5 }}>Hiện trên thẻ và đầu trang; dùng cho bộ lọc “Quy mô”</p></div></div>
            <div className="bd adm-form">
              {input("company_name", "Tên doanh nghiệp", { max: 200 })}
              {input("company_mst", "Mã số thuế", { max: 20, placeholder: "10 số" })}
              <Field label="Quy mô doanh thu" error={errors.revenue_band} htmlFor="r-band">
                <select id="r-band" className="adm-input" value={v.revenue_band} onChange={text("revenue_band")}>
                  <option value="">— Không ghi —</option>
                  {Object.entries(meta.bands).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
              </Field>
              {input("company_logo", "Logo (đường dẫn ảnh)", { max: 500, placeholder: "https://… hoặc /logos/ten.png" })}
              <Field label="Diễn giả / tác giả" error={errors.people} full>
                <div className="rs-people">
                  {v.people.map((x, i) => {
                    const p = meta.people.find((y) => y.id === x.person_id);
                    return (
                      <div key={x.person_id}>
                        <b>{p?.name ?? `#${x.person_id}`}</b>{p?.title ? <span className="muted"> · {p.title}</span> : null}
                        <select className="adm-input" value={x.role} aria-label="Vai trò" onChange={(e) => set("people", v.people.map((y, j) => (j === i ? { ...y, role: e.target.value } : y)))}>
                          {Object.entries(meta.person_roles).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                        </select>
                        <button type="button" className="adm-btn sm ghost danger" onClick={() => set("people", v.people.filter((_, j) => j !== i))} aria-label="Bỏ"><Icon name="trash" size={13} /></button>
                      </div>
                    );
                  })}
                  {freePeople.length ? (
                    <select className="adm-input" value="" aria-label="Thêm diễn giả" onChange={(e) => e.target.value && set("people", [...v.people, { person_id: Number(e.target.value), role: "speaker" }])}>
                      <option value="">+ Thêm diễn giả…</option>
                      {freePeople.map((p) => <option key={p.id} value={p.id}>{p.name}{p.company_name ? ` (${p.company_name})` : ""}</option>)}
                    </select>
                  ) : null}
                  <Link href="/admin/tai-nguyen/dien-gia" className="muted" style={{ fontSize: 12.5 }}>Quản lý danh sách diễn giả →</Link>
                </div>
              </Field>
            </div>
          </section>

          <section className="adm-card">
            <div className="hd"><div><h2>Thẻ phân loại</h2><p className="muted" style={{ fontSize: 12.5 }}>Kỹ năng đầu tiên được chọn hiện trên thẻ; dùng cho bộ lọc và “Học tiếp kỹ năng này”</p></div>
              <Link href="/admin/tai-nguyen/the" className="adm-btn sm">Quản lý thẻ</Link></div>
            <div className="bd" style={{ display: "grid", gap: 12 }}>
              {Object.entries(meta.tag_kinds).map(([kind, label]) => {
                const tags = meta.tags.filter((t) => t.kind === kind && (t.is_active || v.tag_ids.includes(t.id)));
                return tags.length ? (
                  <div key={kind}>
                    <div className="lbl" style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>{label}</div>
                    <div className="adm-checks">
                      {tags.map((t) => (
                        <label key={t.id}><input type="checkbox" checked={v.tag_ids.includes(t.id)} onChange={() => toggleTag(t.id)} />{t.name}</label>
                      ))}
                    </div>
                  </div>
                ) : null;
              })}
              {!meta.tags.length ? <p className="muted">Chưa có thẻ nào. <Link href="/admin/tai-nguyen/the" style={{ color: "var(--brand-600)" }}>Tạo thẻ →</Link></p> : null}
            </div>
          </section>

          {!linked ? (
            <section className="adm-card">
              <div className="hd"><div><h2>Nội dung trang</h2><p className="muted" style={{ fontSize: 12.5 }}>Chữ thường, không cần định dạng — xuống dòng = đoạn mới. Mục để trống sẽ không hiện.</p></div></div>
              <div className="bd">
                {rid ? <AiPanel rid={rid} assets={assets} loadedId={playbookId} onLoad={loadDraft} onTitle={(t) => set("title", t)} /> : null}
                <ContentEditor key={contentVer} value={v.content} onChange={(c) => set("content", c)} errors={errors} video={isVideo} />
              </div>
            </section>
          ) : null}

          {!linked ? (
            <section className="adm-card">
              <div className="hd"><div><h2>Tệp tải về</h2><p className="muted" style={{ fontSize: 12.5 }}>Slide, mẫu, báo cáo — cần đăng nhập để tải{v.access === "points" ? "; tài liệu trả điểm: chỉ doanh nghiệp đã mở khoá" : ""}</p></div></div>
              <div className="bd">
                {rid ? <AssetsEditor rid={rid} initial={initial?.assets ?? []} maxMb={meta.file_max_mb} onChange={setAssets} /> : <p className="muted">Lưu tài liệu lần đầu để tải tệp lên.</p>}
              </div>
            </section>
          ) : null}
        </div>

        <div className="adm-grid" style={{ position: "sticky", top: 16, alignSelf: "start" }}>
          <section className="adm-card">
            <div className="hd"><h2>Đăng</h2></div>
            <div className="bd" style={{ display: "grid", gap: 14 }}>
              <Field label="Trạng thái" error={errors.status} htmlFor="r-status">
                <select id="r-status" className="adm-input" value={v.status} onChange={text("status")}>
                  {Object.entries(meta.statuses).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
              </Field>
              {statusLocked ? <p className="adm-err" style={{ marginTop: -8 }}>Vai trò của bạn chưa được đăng / gỡ tài liệu — hãy giữ trạng thái cũ.</p> : null}
              <Field label="Ngày đăng (để trống = đăng ngay)" error={errors.published_at} htmlFor="r-pub">
                <input id="r-pub" className="adm-input" type="datetime-local" value={toLocalInput(v.published_at)} onChange={(e) => set("published_at", fromLocalInput(e.target.value))} />
              </Field>
              <div className="adm-checks">
                <label><input type="checkbox" checked={v.is_featured} onChange={(e) => set("is_featured", e.target.checked)} />Nổi bật (lên đầu thư viện)</label>
              </div>
            </div>
          </section>

          {!linked ? (
            <section className="adm-card">
              <div className="hd"><h2>Truy cập</h2></div>
              <div className="bd" style={{ display: "grid", gap: 14 }}>
                <div className="job-seg" role="radiogroup" aria-label="Truy cập">
                  {Object.entries(meta.access).map(([k, l]) => (
                    <button key={k} type="button" role="radio" aria-checked={v.access === k} className={v.access === k ? "on" : undefined} onClick={() => set("access", k)}>{l}</button>
                  ))}
                </div>
                {v.access === "points" ? (
                  <>
                    <Field label="Giá mở khoá (điểm)" error={errors.price_points || errors._} htmlFor="r-price">
                      <input id="r-price" className="adm-input" type="number" min={1000} step={1000} value={v.price_points} onChange={(e) => set("price_points", Number(e.target.value) || 0)} />
                    </Field>
                    <Field label="Số bài học xem trước (công khai)" error={errors.preview_lessons} htmlFor="r-preview">
                      <input id="r-preview" className="adm-input" type="number" min={0} max={20} value={v.preview_lessons} onChange={(e) => set("preview_lessons", Number(e.target.value) || 0)} />
                    </Field>
                    <p className="muted" style={{ fontSize: 12.5, marginTop: -6 }}>
                      Công khai: tóm tắt, ý chính, {v.preview_lessons} bài học đầu. Mở khoá {fmtPoints(v.price_points)}: toàn bộ bài học, con số, khi nào không áp dụng, tệp tải về.
                      Mở 1 lần, cả doanh nghiệp dùng. Đổi giá không ảnh hưởng doanh nghiệp đã mở.
                    </p>
                  </>
                ) : <p className="muted" style={{ fontSize: 12.5, marginTop: -6 }}>Ai cũng xem được toàn bộ; tải tệp cần đăng nhập.</p>}
              </div>
            </section>
          ) : null}

          <section className="adm-card">
            <div className="bd" style={{ display: "grid", gap: 12 }}>
              {rid ? (
                <Field label="Ghi chú thay đổi (tuỳ chọn)" htmlFor="r-note">
                  <input id="r-note" className="adm-input" value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} placeholder="VD: sửa số liệu bài 3" />
                </Field>
              ) : null}
              <button className="adm-btn primary" type="submit" disabled={busy || statusLocked}>{busy ? "Đang lưu…" : submitLabel}</button>
            </div>
          </section>
        </div>
      </div>
    </form>
  );
}
