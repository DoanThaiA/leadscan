import { TicketChip } from "@/components/events/TicketMeter";
import { daysLeft, fmtDay, parseLocal, priceRange, type EventCard } from "@/lib/events";

/** Nhãn góc phải thẻ: đang diễn ra / đã diễn ra / đã đóng đăng ký / số vé / hạn đăng ký */
function Badge({ e }: { e: EventCard }) {
  if (e.phase === "live") return <span className="cr-due ev-live"><i className="ev-live-dot" aria-hidden="true" />Đang diễn ra</span>;
  if (e.phase === "past") return <span className="cr-due ev-past">Đã diễn ra</span>;
  if (e.is_open === false) return <span className="cr-due">Đã đóng đăng ký</span>;
  if (e.tickets?.total != null) return <TicketChip t={e.tickets} />;
  const left = daysLeft(e.deadline);
  if (left === null || left < 0) return null;
  return <span className={left <= 3 ? "cr-due soon" : "cr-due"}>{left === 0 ? "Hạn đăng ký hôm nay" : `Còn ${left} ngày đăng ký`}</span>;
}

/** Thẻ sự kiện trên trang danh sách (leadscan.net/su-kien và trang chủ 2 cổng sự kiện) */
export function EventCardItem({ event: e }: { event: EventCard }) {
  const when = parseLocal(e.starts_at);
  const href = `/su-kien/${e.slug}`;
  const past = e.phase === "past";
  const registering = !e.phase || (e.phase === "open" && e.is_open !== false);
  const cls = ["cr-job", e.cover_image ? "has-cover" : "", past ? "ev-card-past" : ""].filter(Boolean).join(" ");

  return (
    <a className={cls} href={href}>
      {e.cover_image ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img className="cr-job-cover" src={e.cover_image} alt="" loading="lazy" />
      ) : null}
      <div className="cr-job-top">
        <span className="pill-tag">
          {e.event_type === "course" ? <>Khóa học{e.area ? ` · ${e.area}` : ""}</> : <>{e.host || "Sự kiện"}{e.partner ? ` × ${e.partner}` : ""}</>}
        </span>
        <Badge e={e} />
      </div>
      <h3>{e.title}</h3>
      {e.summary ? <p>{e.summary}</p> : null}
      <ul className="cr-meta">
        {when ? <li><svg className="icon"><use href="#i-calc" /></svg>{when.day}{when.time ? ` · ${when.time}` : ""}</li>
          : e.event_type === "course" && !past ? <li><svg className="icon"><use href="#i-calc" /></svg>Lịch khai giảng sẽ cập nhật sớm</li> : null}
        {e.venue ? <li><svg className="icon"><use href="#i-map" /></svg>{e.venue}</li> : null}
        {registering ? <li><svg className="icon"><use href="#i-ticket" /></svg>{priceRange(e.ticket_types)}</li> : null}
        {registering && e.deadline ? <li><svg className="icon"><use href="#i-clipboard" /></svg>Hạn đăng ký {fmtDay(e.deadline)}</li> : null}
      </ul>
      <span className="link-arrow">
        {registering ? <>Xem chi tiết &amp; đăng ký</> : past ? "Xem lại sự kiện" : "Xem chi tiết"}{" "}
        <svg className="icon" style={{ width: 16, height: 16 }}><use href="#i-arrow" /></svg>
      </span>
    </a>
  );
}
