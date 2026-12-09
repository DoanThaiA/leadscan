"use client";

import { type DragEvent, useEffect, useRef, useState } from "react";

import { putToR2 } from "@/components/admin/AttachmentsEditor";
import { uploadErr } from "@/components/admin/CoverImageField";
import { Icon } from "@/components/admin/ui";
import { api, errMsg } from "@/lib/admin/api";
import { fmtSize } from "@/lib/resources";
import type { ResourceAssetAdmin } from "@/lib/resources-admin";

const ACCEPT = ".pdf,.ppt,.pptx,.doc,.docx,.xls,.xlsx,.csv,.txt,.zip"; // khớp FILE_TYPES (backend/app/services/attachments.py)

/**
 * Tệp tải về của tài liệu (slide, mẫu, báo cáo): tải thẳng lên Cloudflare R2 (thư mục RESOURCES/), lưu ngay — không chờ nút Lưu.
 * Tài liệu miễn phí: ai đăng nhập cũng tải được; trả điểm: chỉ doanh nghiệp đã mở khoá.
 */
export default function AssetsEditor({ rid, initial, maxMb, onChange }: {
  rid: number; initial: ResourceAssetAdmin[]; maxMb: number; onChange?: (items: ResourceAssetAdmin[]) => void;
}) {
  const [items, setItems] = useState(initial);
  const [uploading, setUploading] = useState<{ name: string; progress: number } | null>(null);
  const [msg, setMsg] = useState("");
  const [over, setOver] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const base = `/resources/${rid}/assets`;
  useEffect(() => onChange?.(items), [items, onChange]);

  async function upload(files: File[]) {
    setMsg("");
    for (const f of files) {
      if (f.size > maxMb * 1024 * 1024) {
        setMsg(`“${f.name}” vượt ${maxMb} MB.`);
        continue;
      }
      setUploading({ name: f.name, progress: 0 });
      try {
        const init = await api.post<{ id: number; upload_url: string; content_type: string }>(`${base}/init`, { filename: f.name, size: f.size });
        await putToR2(init.upload_url, f, init.content_type, (progress) => setUploading({ name: f.name, progress }));
        const a = await api.post<ResourceAssetAdmin>(`${base}/${init.id}/complete`);
        setItems((xs) => [...xs, a]);
      } catch (e) {
        setMsg(`“${f.name}”: ${uploadErr(e)}`);
      }
    }
    setUploading(null);
  }

  async function rename(a: ResourceAssetAdmin, title: string) {
    if (title === a.title) return;
    try {
      const out = await api.put<ResourceAssetAdmin>(`${base}/${a.id}`, { title, sort_order: items.indexOf(a) });
      setItems((xs) => xs.map((x) => (x.id === a.id ? { ...x, ...out } : x)));
    } catch (e) {
      setMsg(errMsg(e));
    }
  }

  async function remove(a: ResourceAssetAdmin) {
    if (!confirm(`Xoá tệp “${a.title}”? Tệp bị xoá khỏi kho lưu trữ, không khôi phục được.`)) return;
    try {
      await api.del(`${base}/${a.id}`);
      setItems((xs) => xs.filter((x) => x.id !== a.id));
    } catch (e) {
      setMsg(errMsg(e));
    }
  }

  const drop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setOver(false);
    if (!uploading) void upload(Array.from(e.dataTransfer.files));
  };

  return (
    <div className="rs-assets">
      {msg ? <div className="adm-alert">{msg}</div> : null}
      {items.length ? (
        <ul>
          {items.map((a) => (
            <li key={a.id}>
              <span className="ext">{a.ext}</span>
              <input className="adm-input" defaultValue={a.title} maxLength={200} aria-label={`Tên hiển thị của ${a.filename}`} onBlur={(e) => rename(a, e.target.value.trim())} />
              <small>{fmtSize(a.size)} · {a.downloads} lượt tải{a.status !== "ready" ? " · chưa tải xong" : ""}</small>
              <button type="button" className="adm-btn sm ghost danger" onClick={() => remove(a)} aria-label={`Xoá ${a.filename}`}><Icon name="trash" size={13} /></button>
            </li>
          ))}
        </ul>
      ) : null}
      <div
        className={over ? "rs-drop over" : "rs-drop"}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
      >
        {uploading ? <span role="status">Đang tải “{uploading.name}”… {uploading.progress}%</span> : (
          <span>Kéo-thả tệp vào đây hoặc{" "}
            <button type="button" className="adm-btn sm" onClick={() => fileRef.current?.click()}><Icon name="plus" size={14} /> Chọn tệp</button>
            {" "}· PDF, PowerPoint, Word, Excel, CSV, ZIP · tối đa {maxMb} MB/tệp
          </span>
        )}
        <input ref={fileRef} type="file" accept={ACCEPT} multiple hidden onChange={(e) => { const fs = Array.from(e.target.files ?? []); e.target.value = ""; void upload(fs); }} />
      </div>
    </div>
  );
}
