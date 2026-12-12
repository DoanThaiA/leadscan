"use client";

import { useEffect, useState } from "react";
import { api, errMsg } from "@/lib/admin/api";

type Staff = { id: number; name: string; email: string; chapter_ids: number[] };
type Data = { items: Staff[]; chapters: { id: number; name: string }[] };

export default function EpcStaffPage() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => { api.get<Data>("/epc/staff").then(setData, (e) => setError(errMsg(e))); }, []);
  if (!data) return <p className="adm-empty">{error || "Đang tải nhân viên EPC…"}</p>;
  return (
    <>
      <div className="adm-head"><div><h1>Phân quyền theo Chi hội</h1><p>Chọn các Chi hội mà từng nhân viên EPC được vận hành.</p></div></div>
      {error ? <p className="adm-alert" role="alert">{error}</p> : null}
      {message ? <p className="adm-alert ok" role="status">{message}</p> : null}
      {!data.items.length ? <p className="adm-empty">Chưa có tài khoản nhân viên EPC.</p> : null}
      {data.items.map((u) => (
        <form className="adm-card" key={u.id} onSubmit={async (e) => {
          e.preventDefault();
          setError("");
          setMessage("");
          const ids = new FormData(e.currentTarget).getAll("chapter").map(Number);
          try { await api.put(`/epc/staff/${u.id}`, { chapter_ids: ids }); setMessage(`Đã lưu phân quyền cho ${u.name}.`); }
          catch (e) { setError(errMsg(e)); }
        }}>
          <div className="hd"><h2>{u.name}</h2><button className="adm-btn primary">Lưu</button></div>
          <div className="bd" style={{ display: "grid", gap: 8 }}><p>{u.email}</p>
            {data.chapters.map((c) => <label key={c.id}><input type="checkbox" name="chapter" value={c.id}
              defaultChecked={u.chapter_ids.includes(c.id)} /> {c.name}</label>)}
          </div>
        </form>
      ))}
    </>
  );
}
