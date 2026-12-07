"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Field, Icon, Skeleton } from "@/components/admin/ui";
import { useSite } from "@/components/sites/SiteContext";
import { api, errMsg, qs } from "@/lib/admin/api";
import { FACE_STATUS_CLASS, PHOTO_STATUS_CLASS, fmtPoints, pool, sha256Hex, type PhotoAdminList, type PhotoSettings } from "@/lib/event-photos";
import { SITES, type SiteKey } from "@/lib/sites";

const BATCH = 50; // số tệp mỗi lần xin link tải lên
const PARALLEL = 4; // số tệp tải lên R2 cùng lúc
const OK_TYPES = ["image/jpeg", "image/png", "image/webp"];

type InitFile = { sha256: string; photo_id?: number; upload_url?: string; content_type?: string; duplicate?: boolean; error?: string };
type Progress = { total: number; hashed: number; uploaded: number; dup: number; failed: string[]; running: boolean };

export default function EventPhotosAdminPage() {
  const { id } = useParams<{ id: string }>();
  const { can } = useAdmin();
  const editable = can("events.edit");
  const here = useSite().key;
  const [data, setData] = useState<PhotoAdminList | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Set<number>>(new Set());

  const load = useCallback(async () => {
    try {
      setData(await api.get<PhotoAdminList>(`/events/${id}/photos${qs({ status, page })}`));
    } catch (e) {
      setError(errMsg(e));
    }
  }, [id, status, page]);

  useEffect(() => {
    load();
  }, [load]);

  // còn ảnh đang chờ / đang xử lý / chờ nhận diện → tự làm mới mỗi 4 giây
  const busy = data ? (data.stats.by_status.pending ?? 0) + (data.stats.by_status.processing ?? 0) : 0;
  const facesBusy = data?.stats.face_ready ? data.stats.by_face.pending ?? 0 : 0;
  useEffect(() => {
    if (!busy && !facesBusy) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [busy, facesBusy, load]);

  useEffect(() => {
    if (data) document.title = `Ảnh · ${data.event.title}`;
  }, [data]);

  if (error) return <div className="adm-card adm-empty">{error}</div>;
  if (!data) return <Skeleton h={400} />;

  const st = data.stats;
  const faceFailed = st.by_face.failed ?? 0;
  // thư viện mở trên đúng trang của sự kiện (sự kiện EPC → epc.leadscan.net)
  const evSite = (data.event.site in SITES ? data.event.site : "leadscan") as SiteKey;
  const galleryUrl = `${evSite === here ? "" : SITES[evSite].url}/su-kien/${data.event.slug}/anh`;
  const toggle = (pid: number) =>
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(pid)) n.delete(pid);
      else n.add(pid);
      return n;
    });

  async function bulk(action: "delete" | "reindex", ids?: number[], failedOnly = false) {
    const list = ids ?? [...selected];
    if (action === "delete" && !confirm(`Xoá ${list.length} ảnh? Ảnh gốc trên kho lưu trữ cũng bị xoá, không khôi phục được.`)) return;
    try {
      await api.post(`/events/${id}/photos/${action}`, { ids: list, failed_only: failedOnly });
      setSelected(new Set());
      load();
    } catch (e) {
      alert(errMsg(e));
    }
  }

  return (
    <>
      <Link href={`/admin/su-kien/${id}`} className="muted" style={{ display: "inline-flex", gap: 6, alignItems: "center", marginBottom: 10 }}>
        <Icon name="back" size={16} /> {data.event.title}
      </Link>
      <div className="adm-head">
        <div>
          <h1>Ảnh sự kiện</h1>
          <p>Thư viện ảnh công khai: khách xem, tìm ảnh bằng selfie và tải ảnh gốc miễn phí, không cần đăng nhập.</p>
        </div>
        <div className="adm-actions">
          {data.settings.photos_enabled && data.event.status !== "draft" ? (
            <a className="adm-btn" href={galleryUrl} target="_blank" rel="noopener"><Icon name="external" size={14} /> Xem thư viện</a>
          ) : null}
        </div>
      </div>

      {!st.storage_ready ? <div className="adm-alert warn" style={{ marginBottom: 16 }}>Chưa cấu hình Cloudflare R2 — chưa tải ảnh lên được.</div> : null}
      {!st.face_ready ? (
        <div className="adm-alert warn" style={{ marginBottom: 16 }}>
          Chưa bật dịch vụ nhận diện khuôn mặt (LEADSCAN_FACE_SVC_URL). Ảnh vẫn lên thư viện; khi bật xong bấm “Nhận diện lại tất cả”.
        </div>
      ) : st.face_off ? (
        <div className="adm-alert warn" style={{ marginBottom: 16 }}>{st.face_off}</div>
      ) : null}

      <div className="adm-grid cols-4" style={{ marginBottom: 16 }}>
        <div className="adm-card adm-stat"><small>Ảnh</small><b>{fmtPoints(st.total)}</b><span>{fmtPoints(st.by_status.done ?? 0)} đã xử lý{busy ? ` · ${busy} đang chờ` : ""}{st.by_status.failed ? ` · ${st.by_status.failed} lỗi` : ""}</span></div>
        <div className="adm-card adm-stat"><small>Khuôn mặt</small><b>{fmtPoints(st.faces)}</b><span>đã nhận diện{facesBusy ? ` · ${facesBusy} ảnh đang chờ` : ""}{faceFailed ? ` · ${faceFailed} ảnh lỗi` : ""}</span></div>
        <div className="adm-card adm-stat"><small>Lượt tìm bằng selfie</small><b>{fmtPoints(st.searches)}</b><span>hạn tìm {st.face_until.split("-").reverse().join("/")}</span></div>
        <div className="adm-card adm-stat"><small>Lượt tải ảnh gốc</small><b>{fmtPoints(st.downloads)}</b><span>miễn phí</span></div>
      </div>

      <div className="adm-grid side" style={{ marginBottom: 16 }}>
        <Uploader eventId={id} categories={data.settings.photo_categories} disabled={!editable || !st.storage_ready} onDone={load} />
        <SettingsCard eventId={id} initial={data.settings} disabled={!editable} onSaved={load} />
      </div>

      <div className="adm-card">
        <div className="adm-tabs">
          {[
            ["", "Tất cả", st.total],
            ...Object.entries(data.statuses).map(([k, v]) => [k, v, st.by_status[k] ?? 0]),
            ...(faceFailed ? [["face_failed", "Lỗi nhận diện", faceFailed]] : []),
          ].map(([k, label, n]) => (
            <button key={k as string} className={status === k ? "on" : ""} onClick={() => { setStatus(k as string); setPage(1); setSelected(new Set()); }}>
              {label} <span>{n}</span>
            </button>
          ))}
        </div>
        {editable ? (
          <div className="adm-toolbar">
            <span className="muted">{selected.size ? `Đã chọn ${selected.size} ảnh` : "Bấm vào ảnh để chọn"}</span>
            <div className="adm-actions" style={{ marginLeft: "auto" }}>
              {selected.size ? (
                <>
                  <button className="adm-btn sm" onClick={() => setSelected(new Set())}>Bỏ chọn</button>
                  <button className="adm-btn sm" onClick={() => bulk("reindex")}><Icon name="refresh" size={14} /> Nhận diện lại</button>
                  <button className="adm-btn sm danger" onClick={() => bulk("delete")}><Icon name="trash" size={14} /> Xoá</button>
                </>
              ) : (
                <>
                  <button className="adm-btn sm" onClick={() => setSelected(new Set(data.items.map((p) => p.id)))} disabled={!data.items.length}>Chọn cả trang</button>
                  {st.by_status.failed || faceFailed ? <button className="adm-btn sm" onClick={() => bulk("reindex", [], true)}><Icon name="refresh" size={14} /> Xử lý lại ảnh lỗi</button> : null}
                  <button className="adm-btn sm" onClick={() => confirm("Nhận diện lại khuôn mặt cho toàn bộ ảnh của sự kiện?") && bulk("reindex", [])} disabled={!st.total}>
                    <Icon name="refresh" size={14} /> Nhận diện lại tất cả
                  </button>
                </>
              )}
            </div>
          </div>
        ) : null}
        {data.items.length ? (
          <div className="ph-grid">
            {data.items.map((p) => (
              <button
                key={p.id}
                type="button"
                className={`ph-cell${selected.has(p.id) ? " on" : ""}`}
                onClick={() => editable && toggle(p.id)}
                title={p.error || p.face_error || p.filename}
              >
                {p.thumb ? <img src={p.thumb} alt={p.filename} loading="lazy" /> : <span className="ph-ph"><Icon name="layers" size={22} /></span>}
                <span className="ph-meta">
                  <span className={`adm-badge ${PHOTO_STATUS_CLASS[p.status] ?? ""}`}>{data.statuses[p.status] ?? p.status}</span>
                  {p.status === "done" ? (
                    p.face_status === "done" ? <span className="ph-faces">{p.face_count} mặt</span>
                      : <span className={`adm-badge ${FACE_STATUS_CLASS[p.face_status] ?? ""}`}>{data.face_statuses[p.face_status] ?? p.face_status}</span>
                  ) : null}
                </span>
                <span className="ph-name">{p.category ? `${p.category} · ` : ""}{p.filename}</span>
                {p.status === "failed" ? <span className="ph-err">{p.error}</span> : p.status === "done" && p.face_status === "failed" ? <span className="ph-err">{p.face_error}</span> : null}
                {selected.has(p.id) ? <span className="ph-check"><Icon name="check" size={14} /></span> : null}
              </button>
            ))}
          </div>
        ) : (
          <div className="adm-empty">Chưa có ảnh{status ? " ở trạng thái này" : ""}.</div>
        )}
        {data.pages > 1 ? (
          <div className="adm-pager">
            <span>Trang {data.page}/{data.pages} · {data.total} ảnh</span>
            <div>
              <button className="adm-btn sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Trước</button>
              <button className="adm-btn sm" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Sau</button>
            </div>
          </div>
        ) : null}
      </div>
    </>
  );
}

function SettingsCard({ eventId, initial, disabled, onSaved }: { eventId: string; initial: PhotoSettings; disabled: boolean; onSaved: () => void }) {
  const [s, setS] = useState(initial);
  const [cats, setCats] = useState(initial.photo_categories.join("\n"));
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  async function save() {
    setErr("");
    try {
      const body = { ...s, photo_categories: cats.split("\n").map((c) => c.trim()).filter(Boolean) };
      const saved = await api.put<PhotoSettings & { queued: number }>(`/events/${eventId}/photos/settings`, body);
      setS(saved);
      setCats(saved.photo_categories.join("\n"));
      setMsg(saved.queued ? `Đã lưu · nhận diện ${saved.queued} ảnh` : "Đã lưu");
      setTimeout(() => setMsg(""), 2000);
      onSaved();
    } catch (e) {
      setErr(errMsg(e));
    }
  }

  return (
    <div className="adm-card">
      <div className="hd"><h2>Cài đặt</h2>{msg ? <span className="adm-badge s-active">{msg}</span> : null}</div>
      <div className="bd" style={{ display: "grid", gap: 14 }}>
        <label style={{ display: "flex", gap: 8, alignItems: "center", fontWeight: 500 }}>
          <input type="checkbox" checked={s.photos_enabled} disabled={disabled} onChange={(e) => setS({ ...s, photos_enabled: e.target.checked })} />
          Mở thư viện ảnh cho khách
        </label>
        <Field label="Hạn tìm ảnh bằng khuôn mặt" htmlFor="ph-until">
          <input id="ph-until" className="adm-input" type="date" value={s.face_search_until ?? ""} disabled={disabled}
            onChange={(e) => setS({ ...s, face_search_until: e.target.value || null })} />
        </Field>
        <p className="muted" style={{ fontSize: 12.5, marginTop: -8 }}>
          Trống = ngày kết thúc sự kiện + 30 ngày. Sau hạn 7 ngày, dữ liệu khuôn mặt tự xoá (ảnh vẫn giữ để xem và tải).
          Tắt thư viện thì dữ liệu khuôn mặt bị xoá ngay; bật lại sẽ nhận diện lại.
        </p>
        <Field label="Mục ảnh (mỗi dòng 1 mục)" htmlFor="ph-cats">
          <textarea id="ph-cats" className="adm-input" rows={4} placeholder={"Phiên sáng\nTiệc tối"} value={cats} disabled={disabled} onChange={(e) => setCats(e.target.value)} />
        </Field>
        {err ? <div className="adm-alert">{err}</div> : null}
        {disabled ? null : <div className="adm-actions"><button className="adm-btn primary" onClick={save}>Lưu cài đặt</button></div>}
      </div>
    </div>
  );
}

function Uploader({ eventId, categories, disabled, onDone }: { eventId: string; categories: string[]; disabled: boolean; onDone: () => void }) {
  const [category, setCategory] = useState("");
  const [drag, setDrag] = useState(false);
  const [p, setP] = useState<Progress | null>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (category && !categories.includes(category)) setCategory("");
  }, [categories, category]);

  async function run(fileList: FileList | File[]) {
    const files = Array.from(fileList).filter((f) => OK_TYPES.includes(f.type));
    const skipped = Array.from(fileList).length - files.length;
    if (!files.length) {
      alert("Chỉ nhận ảnh JPG, PNG hoặc WebP.");
      return;
    }
    const prog: Progress = { total: files.length, hashed: 0, uploaded: 0, dup: 0, failed: skipped ? [`${skipped} tệp không phải ảnh JPG/PNG/WebP`] : [], running: true };
    const bump = () => setP({ ...prog, failed: [...prog.failed] });
    bump();
    for (let i = 0; i < files.length; i += BATCH) {
      const part = files.slice(i, i + BATCH);
      const shas: string[] = [];
      for (const f of part) {
        shas.push(await sha256Hex(f));
        prog.hashed++;
        bump();
      }
      let res: { files: InitFile[] };
      try {
        res = await api.post<{ files: InitFile[] }>(`/events/${eventId}/photos/init`, {
          category,
          files: part.map((f, j) => ({ filename: f.name, size: f.size, sha256: shas[j] })),
        });
      } catch (e) {
        prog.failed.push(errMsg(e));
        bump();
        continue;
      }
      const done: number[] = [];
      await pool(res.files, PARALLEL, async (r, j) => {
        const f = part[j];
        if (r.duplicate) {
          prog.dup++;
        } else if (r.error || !r.upload_url || !r.photo_id) {
          prog.failed.push(`${f.name}: ${r.error ?? "lỗi"}`);
        } else {
          try {
            const put = await fetch(r.upload_url, { method: "PUT", headers: { "Content-Type": r.content_type ?? f.type }, body: f });
            if (!put.ok) throw new Error(String(put.status));
            done.push(r.photo_id);
            prog.uploaded++;
          } catch {
            prog.failed.push(`${f.name}: không tải lên được`);
          }
        }
        bump();
      });
      if (done.length) {
        try {
          await api.post(`/events/${eventId}/photos/complete`, { ids: done });
        } catch (e) {
          prog.failed.push(errMsg(e));
        }
      }
      onDone();
    }
    prog.running = false;
    bump();
    onDone();
  }

  const pct = p ? Math.round(((p.uploaded + p.dup + p.failed.length) / Math.max(1, p.total)) * 100) : 0;

  return (
    <div className="adm-card">
      <div className="hd"><h2>Tải ảnh lên</h2></div>
      <div className="bd" style={{ display: "grid", gap: 12 }}>
        {categories.length ? (
          <Field label="Mục ảnh" htmlFor="ph-cat">
            <select id="ph-cat" className="adm-input" value={category} onChange={(e) => setCategory(e.target.value)} disabled={disabled || p?.running}>
              <option value="">(Không chia mục)</option>
              {categories.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </Field>
        ) : null}
        <div
          className={`ph-drop${drag ? " on" : ""}${disabled || p?.running ? " off" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); if (!disabled && !p?.running) run(e.dataTransfer.files); }}
          onClick={() => !disabled && !p?.running && input.current?.click()}
          role="button"
          tabIndex={0}
        >
          <Icon name="plus" size={22} />
          <b>Kéo thả ảnh vào đây hoặc bấm để chọn</b>
          <span>JPG, PNG, WebP · chọn được hàng trăm ảnh một lần · ảnh trùng tự bỏ qua</span>
          <input ref={input} type="file" accept={OK_TYPES.join(",")} multiple hidden onChange={(e) => { if (e.target.files) run(e.target.files); e.target.value = ""; }} />
        </div>
        {p ? (
          <div className="ph-progress">
            <div className="track"><i style={{ width: `${pct}%` }} /></div>
            <span>
              {p.running ? `Đang tải ${p.uploaded + p.dup + p.failed.length}/${p.total}` : `Xong: ${p.uploaded} ảnh mới`}
              {p.dup ? ` · ${p.dup} ảnh trùng bỏ qua` : ""}
              {p.running && p.hashed < p.total ? ` · đã kiểm tra ${p.hashed}` : ""}
            </span>
            {p.failed.length ? (
              <details>
                <summary className="adm-err">{p.failed.length} lỗi</summary>
                <ul>{p.failed.slice(0, 50).map((m, i) => <li key={i}>{m}</li>)}</ul>
              </details>
            ) : null}
            {!p.running ? <span className="muted">Ảnh đang được xử lý nền (ảnh nhỏ, watermark, nhận diện khuôn mặt) — danh sách tự cập nhật.</span> : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
