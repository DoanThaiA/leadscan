"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Dialog, Icon, Skeleton } from "@/components/admin/ui";
import { CmsTabs, saveError, Text } from "@/components/epc/admin/fields";
import { api, errMsg } from "@/lib/admin/api";

interface Row { path: string; title: string; visible: boolean; builtin: boolean; edited: boolean; updated_at: string | null; updated_by: string | null }

const editUrl = (path: string) => `/admin/noi-dung/sua?path=${encodeURIComponent(path)}`;

export default function EpcPagesAdmin() {
  const { can } = useAdmin();
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const [n, setN] = useState({ path: "/", title: "" });
  const [msg, setMsg] = useState("");
  const [news, setNews] = useState(false);

  useEffect(() => {
    document.title = "Nội dung website · Quản trị";
    setNews(new URLSearchParams(window.location.search).get("nhom") === "tin-tuc");
    api.get<{ items: Row[] }>("/epc/pages").then((r) => setRows(r.items), (e) => setError(errMsg(e)));
  }, []);

  async function create(e: FormEvent) {
    e.preventDefault();
    setMsg("");
    try {
      await api.put("/epc/pages", { create: true, content: { path: n.path.trim(), title: n.title, visible: false, sections: [{ kind: "text" }] } });
      router.push(editUrl(n.path.trim()));
    } catch (x) {
      setMsg(saveError(x));
    }
  }

  return (
    <>
      <div className="adm-head">
        <div><h1>{news ? "Tin tức EPC" : "Nội dung website"}</h1><p>Chọn nội dung để sửa hoặc xuất bản.</p><a href={news ? "/admin/trang" : "/admin/bai-viet"}>{news ? "Xem tất cả trang" : "Quản lý tin tức"}</a></div>
        {can("epc_site.edit") ? <button className="adm-btn primary" onClick={() => { setN({ path: news ? "/tin-tuc/" : "/", title: "" }); setAdding(true); }}><Icon name="plus" /> {news ? "Thêm bài viết" : "Thêm trang"}</button> : null}
      </div>
      <CmsTabs on="trang" />
      {!news ? <p><a className="adm-btn sm" href={editUrl("/hoi-vien-sang-lap")}>Biên tập danh sách hội viên sáng lập</a></p> : null}
      {error ? <div className="adm-alert">{error}</div> : null}
      <div className="adm-card adm-table-wrap">
        {!rows && !error ? <div className="bd"><Skeleton h={240} /></div> : (
          <table className="adm-table">
            <thead><tr><th>Trang</th><th>Trạng thái</th><th>Sửa lần cuối</th><th /></tr></thead>
            <tbody>
              {rows?.filter((r) => !news || r.path === "/tin-tuc" || r.path.startsWith("/tin-tuc/")).map((r) => (
                <tr key={r.path}>
                  <td><a className="name" href={editUrl(r.path)}>{r.path === "/" ? "Trang chủ" : r.title}</a><div className="sub">{r.path}</div></td>
                  <td><span className={`adm-badge ${r.visible ? "s-active" : "s-suspended"}`}>{r.visible ? "Đang hiện" : "Đang ẩn"}</span></td>
                  <td>{r.updated_at ? <>{new Date(r.updated_at).toLocaleString("vi-VN")}<div className="sub">{r.updated_by}</div></> : <span className="sub">Nội dung mặc định</span>}</td>
                  <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>{r.visible ? <a className="adm-btn sm" href={r.path} target="_blank" rel="noopener">Xem trang</a> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <Dialog open={adding} title="Thêm trang" onClose={() => setAdding(false)} footer={<button className="adm-btn primary" form="new-page">Tạo trang</button>}>
        <form id="new-page" onSubmit={create} style={{ display: "grid", gap: 14 }}>
          {msg ? <div className="adm-alert" style={{ whiteSpace: "pre-line" }}>{msg}</div> : null}
          <Text label="Tiêu đề" value={n.title} max={200} onChange={(title) => setN({ ...n, title })} />
          <Text label="Đường dẫn" value={n.path} max={36} placeholder="/nha-tai-tro" hint="Chữ thường không dấu, nối bằng gạch ngang. Không đổi được sau khi tạo." onChange={(path) => setN({ ...n, path })} />
          <p className="ec-hint">Trang mới ở trạng thái ẩn cho tới khi bạn bật hiện.</p>
        </form>
      </Dialog>
    </>
  );
}
