import "../tlc.css";

import type { Metadata } from "next";
import { notFound } from "next/navigation";

import TlcLanding from "@/components/tlc/TlcLanding";
import { fetchTlcClass } from "@/lib/tlc";

/* Trang ghi danh lớp AI cho Tập đoàn TLC — chỉ mở trên tlc.leadscan.net (web/proxy.ts chuyển / và /<slug> vào đây).
   Nội dung + số ghế sửa ở leadscan.net/admin/dao-tao?tab=tlc; ghi danh lưu qua POST /api/tlc/classes/<slug>/enroll. */

type Props = { params: Promise<{ slug?: string[] }> };

async function load(params: Props["params"]) {
  const { slug } = await params;
  if (slug && slug.length > 1) return null;
  return fetchTlcClass(slug?.[0]);
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const c = await load(params).catch(() => null);
  if (!c) return { title: "Không tìm thấy lớp", robots: { index: false } };
  const title = `Ghi danh lớp ${c.content.title} – TLC`;
  return {
    title,
    description: c.content.intro,
    robots: { index: false, follow: false }, // trang nội bộ cho nhân sự TLC
    openGraph: { type: "website", locale: "vi_VN", title, description: c.content.intro },
  };
}

export default async function TlcClassPage({ params }: Props) {
  let c;
  try {
    c = await load(params);
  } catch (e) {
    console.error("Không tải được lớp TLC:", e);
    return (
      <main className="tlc-err">
        <p>Trang ghi danh tạm thời chưa tải được. Vui lòng thử lại sau ít phút.</p>
      </main>
    );
  }
  if (!c) notFound();
  return <TlcLanding data={c} />;
}
