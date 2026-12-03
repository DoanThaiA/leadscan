"use client";

import { type ChangeEvent, type DragEvent, useRef, useState } from "react";

import { putToR2 } from "@/components/admin/AttachmentsEditor";
import { ApiError, api, errMsg } from "@/lib/admin/api";

import { Field, Icon } from "./ui";

const ACCEPT = "image/jpeg,image/png,image/webp";

const JOB_HINT = "JPG, PNG, WebP · nên dùng tỉ lệ 16:9 (vd 1672×941). Ảnh hiện ở đầu bài, thẻ danh sách và khi chia sẻ link.";

/** Tải 1 ảnh lên R2 qua luồng ảnh bìa (init → PUT thẳng lên R2 → complete) → đường dẫn công khai WebP. */
export async function uploadImage(endpoint: string, file: File, onProgress: (p: number) => void = () => {}): Promise<string> {
  const init = await api.post<{ upload_id: string; upload_url: string; content_type: string }>(`${endpoint}/init`, { filename: file.name, size: file.size });
  await putToR2(init.upload_url, file, init.content_type, onProgress);
  const done = await api.post<{ url: string }>(`${endpoint}/${init.upload_id}/complete`);
  return done.url;
}

/** Lỗi tải ảnh → câu báo cho người dùng (lỗi PUT lên R2 là Error thường, không phải ApiError). */
export const uploadErr = (e: unknown) => (e instanceof Error && !(e instanceof ApiError) ? e.message : errMsg(e));

/** Ảnh bìa (banner): chọn / kéo-thả ảnh → tải thẳng lên Cloudflare R2 → lưu đường dẫn công khai.
 *  Vẫn cho dán đường dẫn sẵn có (vd ảnh trong web/public: /careers/ten-vi-tri.webp, hoặc URL https).
 *  Mặc định cho bài tuyển dụng; banner khuyến mãi truyền endpoint="/promos/banners". */
export function CoverImageField({
  value,
  error,
  onChange,
  endpoint = "/jobs/covers",
  label = "Ảnh bìa (banner)",
  hint = JOB_HINT,
  id = "j-cover_image",
  placeholder = "Hoặc dán đường dẫn: /careers/ten-vi-tri.webp hoặc https://…",
}: {
  value: string;
  error?: string;
  onChange: (url: string) => void;
  endpoint?: string;
  label?: string;
  hint?: string;
  id?: string;
  placeholder?: string;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  const [over, setOver] = useState(false);
  const [broken, setBroken] = useState(""); // đường dẫn đã dán nhưng trình duyệt không tải được ảnh
  const url = value.trim();
  const brokenMsg = url && broken === url
    ? "Không tải được ảnh từ đường dẫn này. Kiểm tra lại đường dẫn (vd /su-kien/ten-anh.webp hoặc https://…) hoặc bấm Chọn ảnh để tải ảnh lên."
    : "";

  async function upload(file: File) {
    setMsg("");
    setProgress(0);
    try {
      onChange(await uploadImage(endpoint, file, setProgress));
    } catch (e) {
      setMsg(uploadErr(e));
    } finally {
      setProgress(null);
    }
  }

  const pick = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (f) void upload(f);
  };
  const drop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) void upload(f);
  };

  return (
    <Field label={label} error={error || msg || brokenMsg} full htmlFor={id}>
      <div className="job-cover">
        <div
          className={over ? "job-cover-box over" : "job-cover-box"}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={drop}
        >
          {url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={url}
              alt="Xem trước ảnh bìa"
              onError={() => setBroken(url)}
              onLoad={() => setBroken((b) => (b === url ? "" : b))}
            />
          ) : (
            <p>Kéo-thả ảnh vào đây hoặc bấm <b>Chọn ảnh</b>.<br />{hint}</p>
          )}
          {progress !== null ? <div className="job-cover-prog" role="status">Đang tải lên… {progress}%</div> : null}
        </div>
        <div className="job-cover-actions">
          <button type="button" className="adm-btn sm" onClick={() => fileRef.current?.click()} disabled={progress !== null}>
            <Icon name="plus" size={14} /> {url ? "Đổi ảnh" : "Chọn ảnh"}
          </button>
          {url ? (
            <button type="button" className="adm-btn sm ghost danger" onClick={() => onChange("")} disabled={progress !== null}>
              <Icon name="trash" size={13} /> Bỏ ảnh bìa
            </button>
          ) : null}
          <input ref={fileRef} type="file" accept={ACCEPT} hidden onChange={pick} />
        </div>
        <input
          id={id}
          className="adm-input"
          value={value}
          onChange={(e) => { setMsg(""); onChange(e.target.value); }}
          maxLength={500}
          placeholder={placeholder}
          aria-invalid={!!error}
        />
      </div>
    </Field>
  );
}
