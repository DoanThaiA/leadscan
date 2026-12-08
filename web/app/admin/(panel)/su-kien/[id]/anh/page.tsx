"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Field, Icon, Skeleton } from "@/components/admin/ui";
import { useSite } from "@/components/sites/SiteContext";
import { api, errMsg, qs } from "@/lib/admin/api";
import {
  FACE_STATUS_CLASS,
  PHOTO_STATUS_CLASS,
  fmtBytes,
  fmtPoints,
  fromDirectoryInput,
  fromDrop,
  isPhoto,
  photoMime,
  pool,
  sha256Hex,
  type DriveCheck,
  type PhotoAdminList,
  type PhotoSettings,
  type PhotoSource,
  type PickedFile,
} from "@/lib/event-photos";
import { SITES, type SiteKey } from "@/lib/sites";

const BATCH = 50; // số tệp mỗi lần xin link tải lên
const PARALLEL = 4; // số tệp tải lên R2 cùng lúc
const OK_TYPES = ["image/jpeg", "image/png", "image/webp"];
const SOURCE_CLASS: Record<string, string> = { queued: "s-contacted", running: "s-contacted", done: "s-active", failed: "s-rejected" };
const SOURCE_LABEL: Record<string, string> = { queued: "Chờ lấy ảnh", running: "Đang lấy ảnh", done: "Xong", failed: "Lỗi" };

type InitFile = { sha256: string; photo_id?: number; upload_url?: string; content_type?: string; duplicate?: boolean; error?: string };
type Progress = { total: number; hashed: number; uploaded: number; dup: number; failed: string[]; running: boolean; group: string; skipped: number };
type Group = { category: string; create: boolean; files: File[] };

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
  const driveBusy = data?.sources.some((s) => s.status === "queued" || s.status === "running") ?? false;
  useEffect(() => {
    if (!busy && !facesBusy && !driveBusy) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [busy, facesBusy, driveBusy, load]);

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
    const shared = data!.group.length ? " Ảnh cũng mất khỏi thư viện của các trang dùng chung." : "";
    if (action === "delete" && !confirm(`Xoá ${list.length} ảnh? Ảnh gốc trên kho lưu trữ cũng bị xoá, không khôi phục được.${shared}`)) return;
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

      <SharedNote eventId={id} data={data} disabled={!editable} onChange={load} />

      <div className="adm-grid cols-4" style={{ marginBottom: 16 }}>
        <div className="adm-card adm-stat"><small>Ảnh</small><b>{fmtPoints(st.total)}</b><span>{fmtPoints(st.by_status.done ?? 0)} đã xử lý{busy ? ` · ${busy} đang chờ` : ""}{st.by_status.failed ? ` · ${st.by_status.failed} lỗi` : ""}</span></div>
        <div className="adm-card adm-stat"><small>Khuôn mặt</small><b>{fmtPoints(st.faces)}</b><span>đã nhận diện{facesBusy ? ` · ${facesBusy} ảnh đang chờ` : ""}{faceFailed ? ` · ${faceFailed} ảnh lỗi` : ""}</span></div>
        <div className="adm-card adm-stat"><small>Lượt tìm bằng selfie</small><b>{fmtPoints(st.searches)}</b><span>hạn tìm {st.face_until.split("-").reverse().join("/")}</span></div>
        <div className="adm-card adm-stat"><small>Lượt tải ảnh gốc</small><b>{fmtPoints(st.downloads)}</b><span>miễn phí</span></div>
      </div>

      <div className="adm-grid side" style={{ marginBottom: 16 }}>
        <div style={{ display: "grid", gap: 16, alignContent: "start" }}>
          <Uploader eventId={id} categories={data.settings.photo_categories} disabled={!editable || !st.storage_ready} onDone={load} />
          <DriveCard eventId={id} categories={data.settings.photo_categories} sources={data.sources} ready={data.gdrive_ready} account={data.gdrive_account}
            disabled={!editable || !st.storage_ready} onChange={load} />
        </div>
        {/* tải thư mục / lấy từ Drive có thể tạo mục mới → dựng lại thẻ để ô "Mục ảnh" không giữ danh sách cũ (lưu sẽ xoá mục mới) */}
        <SettingsCard key={data.settings.photo_categories.join("|")} eventId={id} initial={data.settings} disabled={!editable} onSaved={load} />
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

/** Sự kiện cùng tên + cùng ngày ở leadscan / c89 / epc dùng chung 1 bộ ảnh (1 thư mục trên R2). */
function SharedNote({ eventId, data, disabled, onChange }: { eventId: string; data: PhotoAdminList; disabled: boolean; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const others = data.group.filter((m) => !m.current);

  async function act(path: "unlink" | "share") {
    if (path === "unlink" && !confirm("Tách riêng? Sự kiện này sẽ có thư viện ảnh riêng (trống). Ảnh đã có ở lại với các trang kia.")) return;
    setBusy(true);
    try {
      await api.post(`/events/${eventId}/photos/${path}`);
      onChange();
    } catch (e) {
      alert(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  if (others.length) {
    return (
      <div className="adm-alert info" style={{ marginBottom: 16, display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <div style={{ flex: 1, minWidth: 260 }}>
          <b>Dùng chung ảnh với </b>
          {others.map((m, i) => {
            const site = (m.site in SITES ? m.site : "leadscan") as SiteKey;
            return (
              <span key={m.id}>
                {i ? ", " : ""}
                <a href={`${SITES[site].url}/su-kien/${m.slug}/anh`} target="_blank" rel="noopener">{m.site_name}</a>
                {m.status === "draft" ? " (bản nháp)" : ""}
              </span>
            );
          })}
          . Sự kiện cùng tên, cùng ngày ở các trang dùng chung 1 bộ ảnh: tải ảnh, lấy từ Drive, cài đặt ở trang nào cũng áp dụng cho cả nhóm.
        </div>
        <button className="adm-btn" disabled={disabled || busy} onClick={() => act("unlink")}>Tách riêng</button>
      </div>
    );
  }
  if (!data.event.photo_shared) {
    return (
      <div className="adm-alert info" style={{ marginBottom: 16, display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <div style={{ flex: 1, minWidth: 260 }}>Thư viện ảnh riêng: đã tách khỏi sự kiện cùng tên, cùng ngày ở trang khác.</div>
        <button className="adm-btn" disabled={disabled || busy} onClick={() => act("share")}>Dùng chung lại</button>
      </div>
    );
  }
  return null;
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

/** Nhóm ảnh theo thư mục con cấp 1 (mỗi thư mục con = 1 mục ảnh, mục chưa có thì server tạo). Ảnh ở thư mục gốc → mục đang chọn. */
function toGroups(items: PickedFile[], split: boolean, category: string): Group[] {
  const by = new Map<string, File[]>();
  for (const it of items) {
    const k = split && it.dir.length ? it.dir[0] : "";
    by.set(k, [...(by.get(k) ?? []), it.file]);
  }
  return [...by].map(([k, files]) => ({ category: k || category, create: !!k, files }));
}

function subfolderCounts(items: PickedFile[]): [string, number][] {
  const m = new Map<string, number>();
  for (const it of items) if (it.dir.length && isPhoto(it.file)) m.set(it.dir[0], (m.get(it.dir[0]) ?? 0) + 1);
  return [...m];
}

function Uploader({ eventId, categories, disabled, onDone }: { eventId: string; categories: string[]; disabled: boolean; onDone: () => void }) {
  const [category, setCategory] = useState("");
  const [drag, setDrag] = useState(false);
  const [p, setP] = useState<Progress | null>(null);
  const [folder, setFolder] = useState<PickedFile[] | null>(null); // thư mục có thư mục con — chờ chọn cách chia mục
  const [split, setSplit] = useState(true);
  const input = useRef<HTMLInputElement>(null);
  const dirInput = useRef<HTMLInputElement>(null);
  const busy = disabled || !!p?.running;

  useEffect(() => {
    if (category && !categories.includes(category)) setCategory("");
  }, [categories, category]);
  useEffect(() => {
    dirInput.current?.setAttribute("webkitdirectory", ""); // chọn cả thư mục (React chưa khai báo thuộc tính này)
  }, []);

  function picked(items: PickedFile[]) {
    if (!items.length) return;
    if (items.some((it) => it.dir.length && isPhoto(it.file))) setFolder(items);
    else run([{ category, create: false, files: items.map((it) => it.file) }]);
  }

  async function run(groups: Group[]) {
    setFolder(null);
    const skipped = groups.flatMap((g) => g.files).filter((f) => !isPhoto(f)).length;
    groups = groups.map((g) => ({ ...g, files: g.files.filter(isPhoto) })).filter((g) => g.files.length);
    const total = groups.reduce((n, g) => n + g.files.length, 0);
    if (!total) {
      alert("Không có ảnh JPG, PNG hoặc WebP nào.");
      return;
    }
    const prog: Progress = {
      total, hashed: 0, uploaded: 0, dup: 0, running: true, group: "", skipped, failed: [],
    };
    const bump = () => setP({ ...prog, failed: [...prog.failed] });
    bump();
    for (const g of groups) {
      prog.group = g.create ? g.category : "";
      for (let i = 0; i < g.files.length; i += BATCH) {
        const part = g.files.slice(i, i + BATCH);
        const shas: string[] = [];
        for (const f of part) {
          shas.push(await sha256Hex(f));
          prog.hashed++;
          bump();
        }
        let res: { files: InitFile[] };
        try {
          res = await api.post<{ files: InitFile[] }>(`/events/${eventId}/photos/init`, {
            category: g.category,
            create_category: g.create,
            files: part.map((f, j) => ({ filename: f.name, size: f.size, sha256: shas[j] })),
          });
        } catch (e) {
          prog.failed.push(`${g.category ? `${g.category}: ` : ""}${errMsg(e)}`);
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
              const put = await fetch(r.upload_url, { method: "PUT", headers: { "Content-Type": r.content_type ?? photoMime(f) }, body: f });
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
    }
    prog.running = false;
    bump();
    onDone();
  }

  const pct = p ? Math.round(((p.uploaded + p.dup + p.failed.length) / Math.max(1, p.total)) * 100) : 0;
  const subs = folder ? subfolderCounts(folder) : [];
  const folderPhotos = folder ? folder.filter((it) => isPhoto(it.file)).length : 0;
  const rootPhotos = folder ? folder.filter((it) => !it.dir.length && isPhoto(it.file)).length : 0;
  const rootCat = category || "Không chia mục";

  return (
    <div className="adm-card">
      <div className="hd"><h2>Tải ảnh lên</h2></div>
      <div className="bd" style={{ display: "grid", gap: 12 }}>
        {categories.length ? (
          <Field label="Mục ảnh" htmlFor="ph-cat">
            <select id="ph-cat" className="adm-input" value={category} onChange={(e) => setCategory(e.target.value)} disabled={busy}>
              <option value="">(Không chia mục)</option>
              {categories.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </Field>
        ) : null}
        <div
          className={`ph-drop${drag ? " on" : ""}${busy ? " off" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            if (busy) return;
            fromDrop(e.dataTransfer).then(picked, () => alert("Không đọc được thư mục — hãy dùng nút “Chọn thư mục”."));
          }}
          onClick={() => !busy && input.current?.click()}
          role="button"
          tabIndex={0}
        >
          <Icon name="plus" size={22} />
          <b>Kéo thả ảnh hoặc cả thư mục vào đây, hoặc bấm để chọn ảnh</b>
          <span>JPG, PNG, WebP · chọn được hàng trăm ảnh một lần · ảnh trùng tự bỏ qua</span>
          <input ref={input} type="file" accept={OK_TYPES.join(",")} multiple hidden
            onChange={(e) => { if (e.target.files) picked(Array.from(e.target.files).map((file) => ({ file, dir: [] }))); e.target.value = ""; }} />
        </div>
        <input ref={dirInput} type="file" multiple hidden
          onChange={(e) => { if (e.target.files) picked(fromDirectoryInput(e.target.files)); e.target.value = ""; }} />
        <div className="adm-actions" style={{ alignItems: "center" }}>
          <button type="button" className="adm-btn sm" disabled={busy} onClick={() => dirInput.current?.click()}>
            <Icon name="layers" size={14} /> Chọn thư mục
          </button>
          <span className="muted" style={{ fontSize: 12.5 }}>Lấy mọi ảnh trong thư mục, kể cả thư mục con.</span>
        </div>
        {folder ? (
          <div className="adm-alert info" style={{ display: "grid", gap: 8 }}>
            <b>{folderPhotos} ảnh · {subs.length} thư mục con{rootPhotos ? ` · ${rootPhotos} ảnh ở thư mục gốc` : ""}</b>
            <ul style={{ margin: 0, paddingLeft: 18, maxHeight: 140, overflow: "auto", fontSize: 13 }}>
              {subs.map(([n, c]) => <li key={n}>{n} — {c} ảnh{split && !categories.includes(n.trim()) ? " · mục mới" : ""}</li>)}
            </ul>
            <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input type="checkbox" checked={split} onChange={(e) => setSplit(e.target.checked)} />
              Mỗi thư mục con là một mục ảnh (mục chưa có sẽ được tạo)
            </label>
            <span className="muted" style={{ fontSize: 12.5 }}>
              {split ? (rootPhotos ? `Ảnh ở thư mục gốc vào mục “${rootCat}”.` : "") : `Tất cả ảnh vào mục “${rootCat}”.`}
            </span>
            <div className="adm-actions">
              <button type="button" className="adm-btn primary sm" onClick={() => run(toGroups(folder, split, category))}>Tải {folderPhotos} ảnh lên</button>
              <button type="button" className="adm-btn sm" onClick={() => setFolder(null)}>Huỷ</button>
            </div>
          </div>
        ) : null}
        {p ? (
          <div className="ph-progress">
            <div className="track"><i style={{ width: `${pct}%` }} /></div>
            <span>
              {p.running ? `Đang tải ${p.uploaded + p.dup + p.failed.length}/${p.total}${p.group ? ` · mục “${p.group}”` : ""}` : `Xong: ${p.uploaded} ảnh mới`}
              {p.dup ? ` · ${p.dup} ảnh trùng bỏ qua` : ""}
              {p.skipped ? ` · ${p.skipped} tệp không phải ảnh JPG/PNG/WebP bỏ qua` : ""}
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

function DriveCard({ eventId, categories, sources, ready, account, disabled, onChange }: {
  eventId: string;
  categories: string[];
  sources: PhotoSource[];
  ready: boolean;
  account: string;
  disabled: boolean;
  onChange: () => void;
}) {
  const [url, setUrl] = useState("");
  const [category, setCategory] = useState("");
  const [split, setSplit] = useState(true);
  const [check, setCheck] = useState<DriveCheck | null>(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    if (category && !categories.includes(category)) setCategory("");
  }, [categories, category]);

  async function act(key: string, fn: () => Promise<void>) {
    setBusy(key);
    setErr("");
    try {
      await fn();
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setBusy("");
    }
  }

  const doCheck = () =>
    act("check", async () => {
      setCheck(null);
      setCheck(await api.post<DriveCheck>(`/events/${eventId}/photos/drive/check`, { url: url.trim() }));
    });
  const doImport = () =>
    act("import", async () => {
      await api.post<PhotoSource>(`/events/${eventId}/photos/drive/import`, {
        url: url.trim(),
        category,
        split_subfolders: split && !!check?.subfolders.length,
      });
      setUrl("");
      setCheck(null);
      onChange();
    });
  const sync = (s: PhotoSource) =>
    act(`sync-${s.id}`, async () => {
      await api.post(`/events/${eventId}/photos/drive/${s.id}/sync`);
      onChange();
    });
  const remove = (s: PhotoSource) => {
    if (!confirm(`Bỏ thư mục “${s.name}”? Ảnh đã lấy về vẫn giữ trên thư viện.`)) return;
    act(`del-${s.id}`, async () => {
      await api.del(`/events/${eventId}/photos/drive/${s.id}`);
      onChange();
    });
  };

  const off = disabled || !ready;
  const splitting = !!check?.subfolders.length && split;
  return (
    <div className="adm-card">
      <div className="hd"><h2>Lấy ảnh từ Google Drive</h2></div>
      <div className="bd" style={{ display: "grid", gap: 12 }}>
        {!ready ? (
          <div className="adm-alert warn">
            Chưa cấu hình Google Drive (LEADSCAN_GDRIVE_SERVICE_ACCOUNT hoặc LEADSCAN_GDRIVE_API_KEY) — chưa lấy ảnh từ link Drive được.
          </div>
        ) : (
          <p className="muted" style={{ fontSize: 12.5, margin: 0 }}>
            Dán link thư mục Drive đã chia sẻ “Bất kỳ ai có đường liên kết đều xem được”
            {account ? <> hoặc chia sẻ cho <b style={{ userSelect: "all" }}>{account}</b> (Người xem)</> : null}. Hệ thống tự tải mọi
            ảnh (cả thư mục con) về thư viện. Đồng bộ lại chỉ lấy ảnh mới; ảnh xoá trên Drive vẫn giữ trên thư viện.
          </p>
        )}
        <div style={{ display: "flex", gap: 8 }}>
          <input className="adm-input" placeholder="https://drive.google.com/drive/folders/…" value={url} disabled={off}
            onChange={(e) => { setUrl(e.target.value); setCheck(null); }}
            onKeyDown={(e) => { if (e.key === "Enter" && url.trim() && !busy) doCheck(); }} />
          <button type="button" className="adm-btn" disabled={off || !url.trim() || !!busy} onClick={doCheck}>
            {busy === "check" ? "Đang kiểm tra…" : "Kiểm tra"}
          </button>
        </div>
        {check ? (
          <div className="adm-alert info" style={{ display: "grid", gap: 8 }}>
            <b>{check.name}</b>
            <span>
              {check.images} ảnh · <b>{check.new} ảnh mới</b>{check.new ? ` (${fmtBytes(check.new_size)})` : ""}
              {check.existing ? ` · ${check.existing} đã có trên thư viện` : ""}
              {check.oversize ? ` · ${check.oversize} ảnh lớn hơn ${check.max_mb} MB (bỏ qua)` : ""}
              {check.other ? ` · ${check.other} tệp không phải ảnh (bỏ qua)` : ""}
            </span>
            {check.subfolders.length ? (
              <>
                <ul style={{ margin: 0, paddingLeft: 18, maxHeight: 140, overflow: "auto", fontSize: 13 }}>
                  {check.root ? <li>(thư mục gốc) — {check.root} ảnh</li> : null}
                  {check.subfolders.map((s) => <li key={s.name}>{s.name} — {s.count} ảnh{split && !categories.includes(s.name.trim()) ? " · mục mới" : ""}</li>)}
                </ul>
                <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <input type="checkbox" checked={split} onChange={(e) => setSplit(e.target.checked)} />
                  Mỗi thư mục con là một mục ảnh (mục chưa có sẽ được tạo)
                </label>
              </>
            ) : null}
            {categories.length && (!splitting || check.root) ? (
              <Field label={splitting ? "Mục cho ảnh ở thư mục gốc" : "Mục ảnh"} htmlFor="gd-cat">
                <select id="gd-cat" className="adm-input" value={category} onChange={(e) => setCategory(e.target.value)}>
                  <option value="">(Không chia mục)</option>
                  {categories.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </Field>
            ) : null}
            {check.source_id ? <span className="muted" style={{ fontSize: 12.5 }}>Thư mục này đã thêm trước đó — lấy ảnh = đồng bộ lại với cài đặt mới.</span> : null}
            <div className="adm-actions">
              <button type="button" className="adm-btn primary sm" disabled={!!busy || !check.new} onClick={doImport}>
                {busy === "import" ? "Đang bắt đầu…" : check.new ? `Lấy ${check.new} ảnh` : "Không có ảnh mới"}
              </button>
              <button type="button" className="adm-btn sm" onClick={() => setCheck(null)}>Huỷ</button>
            </div>
          </div>
        ) : null}
        {err ? <div className="adm-alert">{err}</div> : null}
        {sources.length ? (
          <div style={{ display: "grid", gap: 10 }}>
            {sources.map((s) => {
              const running = s.status === "queued" || s.status === "running";
              const doneN = s.added + s.skipped + s.failed;
              return (
                <div key={s.id} className="ph-progress" style={{ borderTop: "1px solid var(--line-2)", paddingTop: 10 }}>
                  <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                    <a href={s.url} target="_blank" rel="noopener" style={{ fontWeight: 600 }}>{s.name || "Thư mục Drive"}</a>
                    <span className={`adm-badge ${SOURCE_CLASS[s.status] ?? ""}`}>{SOURCE_LABEL[s.status] ?? s.status}</span>
                    {s.split_subfolders || s.category ? (
                      <span className="muted" style={{ fontSize: 12.5 }}>{s.split_subfolders ? "chia mục theo thư mục con" : `mục “${s.category}”`}</span>
                    ) : null}
                    {disabled ? null : (
                      <div className="adm-actions" style={{ marginLeft: "auto" }}>
                        <button type="button" className="adm-btn sm" disabled={running || !!busy || !ready} onClick={() => sync(s)}>
                          <Icon name="refresh" size={14} /> Đồng bộ lại
                        </button>
                        <button type="button" className="adm-btn sm danger" disabled={!!busy} onClick={() => remove(s)} title="Bỏ thư mục (giữ ảnh đã lấy)">
                          <Icon name="trash" size={14} />
                        </button>
                      </div>
                    )}
                  </div>
                  {running && s.found ? <div className="track"><i style={{ width: `${Math.min(100, Math.round((doneN / s.found) * 100))}%` }} /></div> : null}
                  <span>
                    {s.status === "queued" ? "Đang chờ lấy ảnh…" : `${s.found} ảnh trên Drive · ${s.added} ảnh mới${s.skipped ? ` · ${s.skipped} đã có` : ""}`}
                    {s.finished_at && !running ? ` · ${new Date(`${s.finished_at}Z`).toLocaleString("vi-VN")}` : ""}
                  </span>
                  {s.error ? <span className={s.status === "failed" ? "adm-err" : "muted"}>{s.error}</span> : null}
                  {s.failures.length ? (
                    <details>
                      <summary className="adm-err">{s.failed} ảnh lỗi</summary>
                      <ul>{s.failures.map((f) => <li key={f.id}>{f.name}: {f.error}</li>)}</ul>
                    </details>
                  ) : null}
                </div>
              );
            })}
          </div>
        ) : null}
      </div>
    </div>
  );
}
