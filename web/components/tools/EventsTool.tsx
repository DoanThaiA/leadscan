import type { EventCard } from "@/lib/events";

const fmtDate = (iso: string) =>
  new Intl.DateTimeFormat("vi-VN", { weekday: "long", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));

/** Lịch sự kiện sắp diễn ra (render trên máy chủ). null = không tải được API. */
export default function EventsTool({ events }: { events: EventCard[] | null }) {
  if (events === null) return <p className="tl-verdict">Chưa tải được lịch sự kiện, bạn thử lại sau ít phút nhé.</p>;
  const upcoming = events.filter((e) => e.phase !== "past" && e.starts_at).sort((a, b) => a.starts_at!.localeCompare(b.starts_at!));
  if (!upcoming.length) return <p className="tl-empty">Chưa có sự kiện sắp diễn ra. Xem lại sau hoặc theo dõi trang <a href="/su-kien">Sự kiện</a>.</p>;
  return (
    <ol className="tl-events">
      {upcoming.map((e) => (
        <li key={e.slug}>
          <time dateTime={e.starts_at!}>{fmtDate(e.starts_at!)}</time>
          <div>
            <a href={`/su-kien/${e.slug}`}><b>{e.title}</b></a>
            {e.subtitle ? <span>{e.subtitle}</span> : null}
            <small>{[e.venue, e.host].filter(Boolean).join(" · ")}</small>
          </div>
          <a className="btn btn-outline btn-sm" href={`/su-kien/${e.slug}`}>{e.phase === "live" ? "Đang diễn ra" : e.is_open === false ? "Xem chi tiết" : "Đăng ký"}</a>
        </li>
      ))}
    </ol>
  );
}
