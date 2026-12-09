"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import ResourcesNav from "@/components/admin/resources/ResourcesNav";
import { Dialog, Icon, Skeleton } from "@/components/admin/ui";
import { api, errMsg, qs } from "@/lib/admin/api";
import { fmtDateTime, fmtNum, fromNow } from "@/lib/admin/format";
import { coverOf, fmtPoints, RESOURCE_KIND } from "@/lib/resources";
import { RESOURCE_STATUS_CLASS, type ResourceListItem, type ResourceMeta } from "@/lib/resources-admin";

interface Resp {
  counts: Record<string, number>;
  items: ResourceListItem[];
}

/** Thư viện tài nguyên: danh sách tài liệu (video, slide, mẫu, báo cáo, cẩm nang) trên /tai-nguyen */
export default function ResourcesAdminPage() {
  const { can } = useAdmin();
  const [meta, setMeta] = useState<ResourceMeta | null>(null);
  const [status, setStatus] = useState("");
  const [kind, setKind] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [d, setD] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [picking, setPicking] = useState(false);

  useEffect(() => {
    document.title = "Thư viện tài nguyên · Quản trị LeadScan";
    api.get<ResourceMeta>("/resources/meta").then(setMeta, (e) => setError(errMsg(e)));
  }, []);

  useEffect(() => {
    const t = setTimeout(() => setQ(search.trim()), 300);
    return () => clearTimeout(t);
  }, [search]);

  const load = useCallback(() => {
    api.get<Resp>("/resources" + qs({ status, kind, q })).then(setD, (e) => setError(errMsg(e)));
  }, [status, kind, q]);

  useEffect(() => {
    setD(null);
    load();
  }, [load]);

  const all = d ? Object.values(d.counts).reduce((a, b) => a + b, 0) : null;

  return (
    <>
      <div className="adm-head">
        <div>
          <h1>Thư viện tài nguyên</h1>
          <p>
            Tài liệu trên trang <a href="/tai-nguyen" target="_blank" rel="noopener" style={{ color: "var(--brand-600)" }}>/tai-nguyen</a>: xem tự do, tải tệp cần đăng nhập,
            tài liệu trả điểm mở khoá bằng điểm của doanh nghiệp.
          </p>
        </div>
        {can("resources.edit") ? (
          <div className="adm-actions">
            <button className="adm-btn" onClick={() => setPicking(true)}><Icon name="note" size={14} /> Thêm từ bài viết</button>
            <Link className="adm-btn primary" href="/admin/tai-nguyen/moi"><Icon name="plus" size={14} /> Thêm tài liệu</Link>
          </div>
        ) : null}
      </div>
      <ResourcesNav />
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}

      <section className="adm-card">
        <div className="adm-tabs">
          <button className={!status ? "on" : undefined} onClick={() => setStatus("")}>Tất cả{all !== null ? <span>{fmtNum(all)}</span> : null}</button>
          {Object.entries(meta?.statuses ?? {}).map(([k, v]) => (
            <button key={k} className={status === k ? "on" : undefined} onClick={() => setStatus(k)}>{v}{d ? <span>{fmtNum(d.counts[k] ?? 0)}</span> : null}</button>
          ))}
        </div>
        <div className="adm-toolbar">
          <div className="adm-search">
            <Icon name="search" />
            <input className="adm-input" type="search" placeholder="Tìm theo tiêu đề, doanh nghiệp, diễn giả… (không dấu cũng được)" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Tìm tài liệu" />
          </div>
          <select className="adm-input" style={{ width: "auto" }} value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Định dạng">
            <option value="">Mọi định dạng</option>
            {Object.entries(meta?.kinds ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        {!d ? (
          <div className="bd" style={{ display: "grid", gap: 12 }}>{[1, 2, 3, 4].map((i) => <Skeleton key={i} h={40} />)}</div>
        ) : !d.items.length ? (
          <div className="adm-empty">{q || status || kind ? "Không có tài liệu khớp bộ lọc." : "Chưa có tài liệu nào. Bấm “Thêm tài liệu” để bắt đầu."}</div>
        ) : (
          <div className="adm-table-wrap">
            <table className="adm-table">
              <thead><tr><th /><th>Tài liệu</th><th>Định dạng</th><th>Truy cập</th><th>Trạng thái</th><th>Mở khoá</th><th>Lượt tải</th><th>Cập nhật</th></tr></thead>
              <tbody>
                {d.items.map((r) => {
                  const cover = coverOf(r);
                  return (
                    <tr key={r.id}>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <td>{cover ? <img className="rs-thumb" src={cover} alt="" loading="lazy" /> : <span className="rs-thumb" />}</td>
                      <td>
                        <Link className="name" href={`/admin/tai-nguyen/${r.id}`}>{r.title}</Link>
                        <div className="sub mono">
                          {r.is_live ? <a href={r.url} target="_blank" rel="noopener">{r.url}</a> : r.url}
                          {r.article_id ? " · trỏ sang bài viết" : ""}{r.is_featured ? " · ★ nổi bật" : ""}
                        </div>
                      </td>
                      <td>{RESOURCE_KIND[r.kind] ?? r.kind}</td>
                      <td style={{ whiteSpace: "nowrap" }}>{r.access === "points" ? fmtPoints(r.price_points) : "Miễn phí"}</td>
                      <td>
                        <span className={`adm-badge ${RESOURCE_STATUS_CLASS[r.status] ?? ""}`}>{meta?.statuses[r.status] ?? r.status}</span>
                        {r.status === "published" && !r.is_live ? <div className="sub">Hẹn đăng {fmtDateTime(r.published_at)}</div> : null}
                      </td>
                      <td>{r.access === "points" ? fmtNum(r.unlocks) : "—"}</td>
                      <td>{fmtNum(r.downloads)}</td>
                      <td style={{ whiteSpace: "nowrap" }} title={fmtDateTime(r.updated_at)}>{fromNow(r.updated_at)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {d && d.items.length >= 300 ? <div className="adm-pager"><span>Hiện 300 tài liệu cập nhật gần nhất — dùng ô tìm để lọc.</span></div> : null}
      </section>

      {picking ? <FromArticleDialog onClose={() => setPicking(false)} /> : null}
    </>
  );
}

interface ArticleRow {
  id: number;
  title: string;
  status: string;
  section_name: string;
}

/** Đưa bài viết có sẵn (Cẩm nang, Đào tạo…) vào thư viện: tạo thẻ nháp trỏ sang bài, không chép nội dung. */
function FromArticleDialog({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [items, setItems] = useState<ArticleRow[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(0);

  useEffect(() => {
    const t = setTimeout(() => {
      api.get<{ items: ArticleRow[] }>("/articles" + qs({ status: "published", q: search.trim() })).then((x) => setItems(x.items.slice(0, 30)), (e) => setError(errMsg(e)));
    }, 250);
    return () => clearTimeout(t);
  }, [search]);

  async function add(a: ArticleRow) {
    setBusy(a.id);
    setError("");
    try {
      const r = await api.post<{ id: number }>("/resources/from-article", { article_id: a.id });
      router.push(`/admin/tai-nguyen/${r.id}`);
    } catch (e) {
      setError(errMsg(e));
      setBusy(0);
    }
  }

  return (
    <Dialog open title="Thêm từ bài viết" onClose={onClose} footer={<button className="adm-btn" onClick={onClose}>Đóng</button>}>
      <p className="muted" style={{ marginTop: 0 }}>Tạo thẻ trong thư viện trỏ sang bài viết đã đăng (bản nháp — gắn thẻ, diễn giả rồi đăng). Nội dung vẫn sửa ở bài viết.</p>
      {error ? <div className="adm-alert">{error}</div> : null}
      <input className="adm-input" type="search" autoFocus placeholder="Tìm bài viết…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Tìm bài viết" />
      <div style={{ display: "grid", gap: 6, marginTop: 10, maxHeight: 360, overflow: "auto" }}>
        {!items ? <Skeleton h={36} /> : !items.length ? <p className="muted">Không có bài viết đã đăng khớp.</p> : items.map((a) => (
          <div key={a.id} style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid var(--line)" }}>
            <span>{a.title}<span className="muted"> · {a.section_name}</span></span>
            <button className="adm-btn sm" onClick={() => add(a)} disabled={!!busy}>{busy === a.id ? "Đang thêm…" : "Thêm"}</button>
          </div>
        ))}
      </div>
    </Dialog>
  );
}
