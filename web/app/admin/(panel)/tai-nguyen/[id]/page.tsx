"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Editable } from "@/components/admin/Can";
import ResourceForm from "@/components/admin/resources/ResourceForm";
import { Dialog, Icon, Skeleton } from "@/components/admin/ui";
import { api, errMsg } from "@/lib/admin/api";
import { fmtDateTime } from "@/lib/admin/format";
import { RESOURCE_STATUS_CLASS, type ResourceAdmin, type ResourceFormValues, type ResourceMeta } from "@/lib/resources-admin";

interface Revision {
  id: number;
  note: string;
  actor: string;
  created_at: string;
}

export default function EditResourcePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { can } = useAdmin();
  const [r, setR] = useState<ResourceAdmin | null>(null);
  const [meta, setMeta] = useState<ResourceMeta | null>(null);
  const [ver, setVer] = useState(0); // đổi → dựng lại form (sau khi lưu / nạp bản cũ)
  const [restored, setRestored] = useState("");
  const [flash, setFlash] = useState("");
  const [error, setError] = useState("");
  const [history, setHistory] = useState(false);

  useEffect(() => {
    api.get<ResourceAdmin>(`/resources/${id}`).then(setR, (e) => setError(errMsg(e)));
    api.get<ResourceMeta>("/resources/meta").then(setMeta, (e) => setError(errMsg(e)));
    if (new URLSearchParams(location.search).has("saved")) {
      setFlash("Đã lưu");
      window.history.replaceState(null, "", location.pathname);
      setTimeout(() => setFlash(""), 2500);
    }
  }, [id]);
  useEffect(() => {
    if (r) document.title = `${r.title} · Thư viện tài nguyên`;
  }, [r]);

  async function remove() {
    if (!r) return;
    if (!confirm(`Xoá vĩnh viễn “${r.title}” cùng các tệp tải về? Không khôi phục được.\n\nMuốn gỡ khỏi thư viện nhưng giữ dữ liệu, hãy đổi trạng thái sang “Đã ẩn”.`)) return;
    try {
      await api.del(`/resources/${id}`);
      router.replace("/admin/tai-nguyen");
    } catch (e) {
      alert(errMsg(e));
    }
  }

  async function restore(rev: Revision) {
    try {
      const values = await api.get<ResourceFormValues>(`/resources/${id}/revisions/${rev.id}`);
      // giữ trạng thái + đường dẫn hiện tại: khôi phục chỉ đưa nội dung cũ vào form, bấm Lưu mới ghi
      setR((cur) => (cur ? { ...cur, ...values, status: cur.status, slug: cur.slug } : cur));
      setRestored(`Đã nạp bản trước lần lưu ${fmtDateTime(rev.created_at)} vào form — kiểm tra rồi bấm Lưu để khôi phục.`);
      setVer((x) => x + 1);
      setHistory(false);
    } catch (e) {
      alert(errMsg(e));
    }
  }

  if (error) return <div className="adm-card adm-empty">{error}</div>;
  if (!r || !meta) return <Skeleton h={400} />;

  return (
    <>
      <Link href="/admin/tai-nguyen" className="muted" style={{ display: "inline-flex", gap: 6, alignItems: "center", marginBottom: 10 }}><Icon name="back" size={16} /> Thư viện tài nguyên</Link>
      <div className="adm-head">
        <div>
          <h1>{r.title}</h1>
          <p>
            <span className={`adm-badge ${RESOURCE_STATUS_CLASS[r.status] ?? ""}`}>{meta.statuses[r.status]}</span>{" "}
            {r.status === "published" && !r.is_live ? <>Hẹn đăng {fmtDateTime(r.published_at)} · </> : null}
            Cập nhật {fmtDateTime(r.updated_at)}{r.access === "points" ? <> · {r.unlocks} lượt mở khoá</> : null}
            {flash ? <b style={{ color: "var(--ok)", marginLeft: 8 }}>✓ {flash}</b> : null}
          </p>
        </div>
        <div className="adm-actions">
          {r.is_live ? <a className="adm-btn" href={r.url} target="_blank" rel="noopener"><Icon name="external" size={14} /> Xem trang</a> : null}
          <button className="adm-btn" onClick={() => setHistory(true)}><Icon name="refresh" size={14} /> Lịch sử</button>
          {r.access === "points" && r.unlocks ? <Link className="adm-btn" href={`/admin/tai-nguyen/mo-khoa?tai-lieu=${r.id}`}>Lượt mở khoá</Link> : null}
          {can("resources.delete") && !r.unlocks ? <button className="adm-btn danger" onClick={remove}><Icon name="trash" size={14} /> Xoá</button> : null}
        </div>
      </div>
      {restored ? <div className="adm-alert warn" style={{ marginBottom: 16 }}>{restored}</div> : null}
      <Editable perm="resources.edit">
        <ResourceForm
          key={ver}
          initial={r}
          meta={meta}
          canPublish={can("resources.publish")}
          submitLabel="Lưu thay đổi"
          onSubmit={async (body) => {
            setR(await api.put<ResourceAdmin>(`/resources/${id}`, body));
            setRestored("");
            setVer((x) => x + 1);
            setFlash("Đã lưu");
            setTimeout(() => setFlash(""), 2500);
            window.scrollTo({ top: 0, behavior: "smooth" });
          }}
        />
      </Editable>
      {history ? <HistoryDialog rid={r.id} onClose={() => setHistory(false)} onRestore={restore} /> : null}
    </>
  );
}

function HistoryDialog({ rid, onClose, onRestore }: { rid: number; onClose: () => void; onRestore: (rev: Revision) => void }) {
  const [items, setItems] = useState<Revision[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.get<{ items: Revision[] }>(`/resources/${rid}/revisions`).then((x) => setItems(x.items), (e) => setError(errMsg(e)));
  }, [rid]);
  return (
    <Dialog open title="Lịch sử chỉnh sửa" onClose={onClose} footer={<button className="adm-btn" onClick={onClose}>Đóng</button>}>
      <p className="muted" style={{ marginTop: 0 }}>Mỗi lần lưu có thay đổi giữ lại bản trước đó (30 bản gần nhất).</p>
      {error ? <div className="adm-alert">{error}</div> : null}
      {!items ? <Skeleton h={36} /> : !items.length ? <p className="muted">Chưa có bản cũ nào.</p> : (
        <div style={{ display: "grid", gap: 6 }}>
          {items.map((x) => (
            <div key={x.id} style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid var(--line)" }}>
              <span>Trước lần lưu {fmtDateTime(x.created_at)}{x.actor ? ` · ${x.actor}` : ""}{x.note ? <span className="muted"> — {x.note}</span> : null}</span>
              <button className="adm-btn sm" onClick={() => onRestore(x)}>Nạp vào form</button>
            </div>
          ))}
        </div>
      )}
    </Dialog>
  );
}
