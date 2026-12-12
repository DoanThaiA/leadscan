import type { Metadata } from "next";

import { EventSections } from "@/components/events/EventSections";
import { epcMetadata, EpcRoute } from "@/components/epc/EpcRoute";
import { fetchEvents } from "@/lib/events-server";
import { currentSite } from "@/lib/site-server";

export const dynamic = "force-dynamic"; // luôn lấy danh sách mới nhất từ API

const STEPS = [
  ["Điền thông tin", "Họ tên, liên hệ và nhu cầu kết nối; đính kèm profile doanh nghiệp dạng PDF."],
  ["Chuyển khoản", "Quét mã QR hiện ra ngay sau khi đăng ký — số tiền và nội dung đã điền sẵn."],
  ["Tải ảnh biên lai", "Hệ thống đọc ảnh và so khớp mã đăng ký cùng số tiền để xác nhận."],
  ["Nhận xác nhận", "Ban tổ chức tổng hợp nhu cầu và ghép cặp kết nối trước ngày diễn ra."],
] as const;

export async function generateMetadata(): Promise<Metadata> {
  return (await currentSite()).key === "epc" ? epcMetadata("/") : {};
}

/** Trang chủ: c89 = sự kiện đang mở của cổng; epc = trang chủ website CLB, nội dung từ CMS. */
export default async function PortalHomePage() {
  if ((await currentSite()).key === "epc") return <EpcRoute path="/" />;
  return <EventHome />;
}

async function EventHome() {
  const [site, events] = await Promise.all([currentSite(), fetchEvents()]);
  const upcoming = (events ?? []).filter((e) => e.phase === "open");
  const live = (events ?? []).find((e) => e.phase === "live");
  const n = upcoming.length;
  const next = live ?? upcoming[0];
  const seats = upcoming.reduce((a, e) => a + (e.tickets?.remaining ?? 0), 0);

  return (
    <>
      <section className="pt-hero">
        <div className="container pt-hero-grid">
          <div>
            <span className="pill"><i className="cr-dot" aria-hidden="true" />{site.tagline}</span>
            <h1 className="h-display">Sự kiện của <b>{site.name}</b></h1>
            <p className="cr-lead">
              Gặp gỡ, chia sẻ kinh nghiệm thực chiến và kết nối giao thương giữa các doanh nghiệp. Xem chương trình, gửi nhu cầu hợp tác và giữ chỗ ngay trên trang.
            </p>
            <div className="cr-cta">
              <a href="#danh-sach" className="btn btn-primary">Xem sự kiện đang mở <svg className="icon"><use href="#i-arrow" /></svg></a>
              <a href="#cach-dang-ky" className="btn btn-outline">Cách đăng ký</a>
            </div>
          </div>
          <div className="pt-hero-card">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={site.logo} alt={site.name} className="pt-hero-logo" />
            <dl className="pt-hero-stats">
              <div><dt>Sự kiện đang mở</dt><dd>{n}</dd></div>
              <div><dt>Chỗ còn trống</dt><dd>{seats || "—"}</dd></div>
            </dl>
            {next ? (
              <a href={`/su-kien/${next.slug}`} className="pt-hero-next">
                <small>{next === live ? "Đang diễn ra" : "Sắp diễn ra"}</small>
                <b>{next.title}</b>
                <span>Xem chi tiết →</span>
              </a>
            ) : null}
          </div>
        </div>
      </section>

      <EventSections events={events} emptyNote={`Sự kiện mới của ${site.name} sẽ được đăng tại đây. Bạn quay lại sau nhé.`} />

      <section className="section" id="cach-dang-ky">
        <div className="container">
          <div className="cr-head">
            <div>
              <span className="pill-tag">Cách đăng ký</span>
              <h2 className="h-display h2">Bốn bước, <b>làm xong trong 3 phút</b></h2>
            </div>
          </div>
          <ol className="cr-steps">
            {STEPS.map(([t, d], i) => (
              <li key={t}>
                <span className="cr-step-n">BƯỚC {String(i + 1).padStart(2, "0")}</span>
                <h3>{t}</h3>
                <p>{d}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>
    </>
  );
}
