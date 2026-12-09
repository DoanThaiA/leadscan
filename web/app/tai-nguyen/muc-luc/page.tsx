import type { Metadata } from "next";

import { fetchResourceIndex, type ResourceCard } from "@/lib/resources";
import { breadcrumbLd, ldJson } from "@/lib/seo";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Mục lục thư viện tài nguyên – LeadScan",
  description: "Toàn bộ tài liệu trong thư viện LeadScan theo định dạng: video phỏng vấn, slide, mẫu tài liệu, báo cáo, cẩm nang, khoá học.",
  alternates: { canonical: "/tai-nguyen/muc-luc" },
};

/** Mục lục toàn bộ thư viện (như /resources/sitemap của Founderpath): để người đọc và Google đi hết mọi tài liệu. */
export default async function ResourceIndexPage() {
  const items = (await fetchResourceIndex()) ?? [];
  const groups = new Map<string, ResourceCard[]>();
  for (const r of items) groups.set(r.kind_label, [...(groups.get(r.kind_label) ?? []), r]);
  const ld = ldJson([breadcrumbLd([["Trang chủ", "/"], ["Tài nguyên", "/tai-nguyen"], ["Mục lục", "/tai-nguyen/muc-luc"]])]);
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ld }} />
      <section className="blog-hero rs-hero">
        <div className="container">
          <a className="rs-back" href="/tai-nguyen">← Thư viện tài nguyên</a>
          <h1 className="h-display">Mục lục <b>thư viện tài nguyên</b></h1>
          <p>{items.length.toLocaleString("vi-VN")} tài liệu, xếp theo định dạng, mới nhất trước.</p>
        </div>
      </section>
      <section className="blog-list">
        <div className="container rs-sitemap">
          {[...groups].map(([kind, rows]) => (
            <div key={kind}>
              <h2 className="rs-h2">{kind} ({rows.length})</h2>
              <ul>{rows.map((r) => <li key={r.slug}><a href={r.url}>{r.title}</a>{r.company.name ? <span> · {r.company.name}</span> : null}</li>)}</ul>
            </div>
          ))}
          {!items.length ? <p className="blog-empty">Thư viện đang được biên soạn — quay lại sau nhé.</p> : null}
        </div>
      </section>
    </>
  );
}
