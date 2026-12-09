"use client";

import { useEffect, useState } from "react";

import ResourceView from "@/components/resources/ResourceView";
import type { ResourceDetail } from "@/lib/resources";

/** Tài liệu không còn đăng công khai: chỉ doanh nghiệp đã mở khoá còn xem được (máy chủ kiểm bằng cookie đăng nhập). */
export default function WithdrawnResource({ slug }: { slug: string }) {
  const [r, setR] = useState<ResourceDetail | null | undefined>(undefined);

  useEffect(() => {
    fetch(`/api/resources/${encodeURIComponent(slug)}`, { credentials: "same-origin", cache: "no-store" })
      .then((res) => (res.ok ? res.json() : null))
      .then(setR, () => setR(null));
  }, [slug]);

  if (r === undefined) return <p className="blog-empty">Đang tải tài liệu…</p>;
  if (!r) {
    return (
      <div className="blog-empty">
        <h1 className="rs-h2">Không tìm thấy tài liệu</h1>
        <p>Tài liệu có thể đã được gỡ khỏi thư viện. <a className="link-arrow" href="/tai-nguyen">Về thư viện tài nguyên →</a></p>
      </div>
    );
  }
  return (
    <>
      <div className="rs-head">
        <span className="pill-tag">{r.kind_label} · đã gỡ khỏi thư viện</span>
        <h1>{r.title}</h1>
        {r.subtitle ? <p className="lead">{r.subtitle}</p> : null}
      </div>
      <div className="rs-layout"><ResourceView initial={r} /></div>
    </>
  );
}
