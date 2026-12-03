import { EventCardItem } from "@/components/events/EventCardItem";
import type { EventCard, EventPhase } from "@/lib/events";

const GROUPS: { phase: EventPhase; id: string; tag: string; title: [string, string]; note: string }[] = [
  { phase: "open", id: "danh-sach", tag: "Sắp diễn ra", title: ["Sự kiện ", "đang mở đăng ký"], note: "Chọn sự kiện để xem chương trình chi tiết, nhu cầu kết nối của các bên và đăng ký tham dự." },
  { phase: "live", id: "dang-dien-ra", tag: "Hôm nay", title: ["Sự kiện ", "đang diễn ra"], note: "Sự kiện đang diễn ra — xem chương trình và cập nhật trực tiếp từ ban tổ chức." },
  { phase: "past", id: "da-dien-ra", tag: "Đã tổ chức", title: ["Sự kiện ", "đã diễn ra"], note: "Xem lại nội dung, chương trình và các bên tham gia của những sự kiện đã tổ chức." },
];

/** Danh sách sự kiện chia 3 nhóm: đang mở đăng ký / đang diễn ra / đã diễn ra.
 *  Nhóm "đang mở đăng ký" luôn hiện (kể cả khi trống); 2 nhóm sau chỉ hiện khi có sự kiện. */
export function EventSections({ events, emptyNote }: { events: EventCard[] | null; emptyNote: string }) {
  return (
    <>
      {GROUPS.map((g, i) => {
        const items = (events ?? []).filter((e) => (e.phase ?? "open") === g.phase);
        if (g.phase !== "open" && !items.length) return null;
        return (
          <section key={g.phase} className={i === 0 ? "section cr-jobs" : "section cr-jobs ev-group"} id={g.id}>
            <div className="container">
              <div className="cr-head">
                <div>
                  <span className={g.phase === "live" ? "pill-tag ev-tag-live" : "pill-tag"}>{g.tag}</span>
                  <h2 className="h-display h2">{g.title[0]}<b>{g.title[1]}</b></h2>
                </div>
                <p>{g.note}</p>
              </div>
              {g.phase === "open" && events === null ? (
                <div className="cr-empty">
                  <svg className="icon"><use href="#i-info" /></svg>
                  <h3>Chưa tải được danh sách sự kiện</h3>
                  <p>Hệ thống đang bận. Vui lòng tải lại trang sau ít phút.</p>
                </div>
              ) : !items.length ? (
                <div className="cr-empty">
                  <svg className="icon"><use href="#i-ticket" /></svg>
                  <h3>Chưa có sự kiện nào đang mở</h3>
                  <p>{emptyNote}</p>
                </div>
              ) : (
                <div className="cr-grid">
                  {items.map((e) => <EventCardItem key={e.slug} event={e} />)}
                </div>
              )}
            </div>
          </section>
        );
      })}
    </>
  );
}
