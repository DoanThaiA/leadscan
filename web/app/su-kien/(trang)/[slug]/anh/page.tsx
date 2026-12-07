import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";

import PhotoGallery from "@/components/events/PhotoGallery";
import { fmtRange } from "@/lib/events";
import { fetchEvent } from "@/lib/events-server";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ slug: string }> };

const getEvent = cache(fetchEvent);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const e = await getEvent((await params).slug);
  if (!e?.photos_enabled) return { title: "Không tìm thấy thư viện ảnh" };
  // ảnh có khuôn mặt khách tham dự → không cho máy tìm kiếm lập chỉ mục
  return { title: `Ảnh sự kiện – ${e.title}`, description: `Thư viện ảnh ${e.title}. Tìm ảnh của bạn bằng selfie.`, robots: { index: false, follow: false } };
}

export default async function EventPhotosPage({ params }: Props) {
  const { slug } = await params;
  const e = await getEvent(slug);
  if (!e?.photos_enabled) notFound();
  const when = fmtRange(e.starts_at, e.ends_at);

  return (
    <>
      <section className="pg-hero">
        <div className="container">
          <nav className="cr-crumb" aria-label="Breadcrumb">
            <a href="/">Trang chủ</a><span aria-hidden="true">/</span><a href="/su-kien">Sự kiện</a><span aria-hidden="true">/</span>
            <a href={`/su-kien/${e.slug}`}>{e.title}</a><span aria-hidden="true">/</span><span aria-current="page">Ảnh</span>
          </nav>
          <h1 className="h-display">Ảnh sự kiện</h1>
          <p className="cr-sub">{e.title}{when ? ` · ${when}` : ""}{e.venue ? ` · ${e.venue}` : ""}</p>
        </div>
      </section>
      <section className="pg-body">
        <div className="container">
          <PhotoGallery slug={e.slug} title={e.title} />
        </div>
      </section>
    </>
  );
}
