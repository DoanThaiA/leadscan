import { RichText } from "@/components/careers/RichText";
import RegisterFlow from "@/components/events/RegisterFlow";
import { TicketChip, TicketMeter } from "@/components/events/TicketMeter";
import {
  COURSE_SECTIONS,
  courseStatus,
  daysLeft,
  fmtDay,
  fmtPrice,
  fmtRange,
  parseLocal,
  type EventCard,
  type EventPublic,
} from "@/lib/events";
import { isHtml } from "@/lib/richHtml";

/** Mục nội dung: HTML đã lọc ở backend (services/rich_html.py) hoặc định dạng nhẹ kiểu cũ */
function Rich({ text }: { text: string }) {
  return isHtml(text) ? <div className="rich ev-rich" dangerouslySetInnerHTML={{ __html: text }} /> : <RichText text={text} />;
}

const NO_DATE = "Lịch khai giảng sẽ cập nhật sớm";

/** Trang lớp của sự kiện loại "Khóa học": lịch học, giảng viên, học phí, sĩ số, nội dung học… thay cho các mục giao thương. */
export function CourseDetail({ e: full, others }: { e: EventPublic; others: EventCard[] }) {
  // Hạng vé ẩn (link thử ?ve= của admin) chỉ hiện trong form đăng ký, không hiện ở phần giới thiệu học phí
  const e = { ...full, ticket_types: full.ticket_types.filter((x) => !x.hidden) };
  const past = e.phase === "past";
  const st = courseStatus(e);
  const left = daysLeft(e.deadline);
  const when = parseLocal(e.starts_at);
  const schedule = e.starts_at ? fmtRange(e.starts_at, e.ends_at) : NO_DATE;
  const place = [e.venue, e.address].filter(Boolean).join(" – ");
  const contact = [e.contact_name, e.contact_phone].filter(Boolean).join(" – ");
  const t = e.tickets;
  const fee = e.ticket_types.map((x) => `${fmtPrice(x.price)} (${x.name})`).join(" · ");

  // Các mục theo thứ tự yêu cầu; mục trống thì ẩn (riêng lịch học, học phí luôn hiện)
  const sections: { key: string; title: string; body: React.ReactNode }[] = [
    {
      key: "lich",
      title: "Lịch học",
      body: (
        <dl className="ev-course-dl">
          <div><dt>Ngày giờ</dt><dd>{schedule}</dd></div>
          {e.duration ? <div><dt>Thời lượng</dt><dd>{e.duration}</dd></div> : null}
          {e.deadline && !past ? <div><dt>Hạn đăng ký</dt><dd>{fmtDay(e.deadline)}</dd></div> : null}
        </dl>
      ),
    },
    ...(place ? [{ key: "dia-diem", title: "Địa điểm", body: <p>{place}</p> }] : []),
    ...(e.instructor_name || e.instructor_bio
      ? [{
          key: "giang-vien",
          title: "Giảng viên",
          body: (
            <div className="ev-teacher">
              {e.instructor_photo ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={e.instructor_photo} alt={e.instructor_name || "Giảng viên"} loading="lazy" />
              ) : null}
              <div>
                {e.instructor_name ? <h3>{e.instructor_name}</h3> : null}
                {e.instructor_bio ? <Rich text={e.instructor_bio} /> : null}
              </div>
            </div>
          ),
        }]
      : []),
    {
      key: "hoc-phi",
      title: "Học phí",
      body: (
        <>
          <ul className="ev-course-fee">
            {e.ticket_types.map((x) => (
              <li key={x.id}><b>{fmtPrice(x.price)}</b> — {x.name}{x.note ? <small>{x.note}</small> : null}</li>
            ))}
          </ul>
          {e.fee_note ? <p className="cr-sub">{e.fee_note}</p> : null}
          {e.fee_includes ? <><h3 className="ev-course-h">Học phí bao gồm</h3><Rich text={e.fee_includes} /></> : null}
        </>
      ),
    },
    ...(t && t.total !== null
      ? [{
          key: "si-so",
          title: "Sĩ số",
          body: <p>Tổng <b>{t.total}</b> chỗ · {t.sold_out ? <b>Đã đủ chỗ</b> : <>còn <b>{t.remaining}</b> chỗ</>}</p>,
        }]
      : []),
    ...COURSE_SECTIONS.filter(([k]) => k !== "fee_includes" && e[k]).map(([k, label]) => ({ key: k, title: label, body: <Rich text={e[k]} /> })),
    ...(contact ? [{ key: "lien-he", title: "Liên hệ", body: <p>{e.contact_phone ? <>{e.contact_name ? `${e.contact_name} – ` : ""}<a href={`tel:${e.contact_phone}`}>{e.contact_phone}</a> (gọi / Zalo)</> : contact}</p> }] : []),
  ];

  const info: [string, string, string][] = (
    [
      ["i-calc", "Lịch học", schedule],
      ["i-clipboard", "Thời lượng", e.duration],
      ["i-map", "Địa điểm", place || (e.area ? `Khu vực ${e.area}` : "")],
      ["i-users", "Giảng viên", e.instructor_name],
      ["i-ticket", "Học phí", past ? "" : fee],
      ["i-clipboard", "Hạn đăng ký", e.deadline && !past ? `${fmtDay(e.deadline)}${left !== null && left >= 0 && e.is_open ? ` (còn ${left} ngày)` : ""}` : ""],
      ["i-phone", "Liên hệ", contact],
    ] as [string, string, string][]
  ).filter(([, , v]) => v);

  return (
    <>
      <section className="cr-dhero">
        <div className="container">
          <nav className="cr-crumb" aria-label="Breadcrumb">
            <a href="/">Trang chủ</a><span aria-hidden="true">/</span><a href="/su-kien">Sự kiện</a><span aria-hidden="true">/</span><span aria-current="page">{e.title}</span>
          </nav>
          <div className="cr-dhero-tags">
            <span className="pill"><i className="cr-dot" aria-hidden="true" />Khóa học{e.area ? ` · ${e.area}` : ""}</span>
            {when ? <span className="pill-tag">{when.day}</span> : null}
            <span className={st.cls}>{st.label}</span>
            {past ? null : <TicketChip t={t} />}
          </div>
          <h1 className="h-display">{e.title}</h1>
          {e.subtitle ? <p className="cr-sub">{e.subtitle}</p> : null}
          {e.area ? <p className="ev-course-area"><svg className="icon"><use href="#i-map" /></svg>Khu vực: <b>{e.area}</b></p> : null}
          {past ? null : (
            <p className="cr-salary">
              <svg className="icon"><use href="#i-ticket" /></svg>
              <span>Học phí: {e.ticket_types.map((x, i) => <span key={x.id}>{i ? " · " : ""}<b>{fmtPrice(x.price)}</b>{e.ticket_types.length > 1 ? ` (${x.name})` : ""}</span>)}
                {e.duration ? <> · {e.duration}</> : null}
              </span>
            </p>
          )}
          <div className="cr-cta">
            {e.is_open ? <a href="#dang-ky" className="btn btn-primary">Đăng ký học <svg className="icon"><use href="#i-arrow" /></svg></a> : null}
            <a href="#noi-dung" className="btn btn-outline">Xem nội dung khóa học</a>
          </div>
          {!e.is_open && !past ? (
            <div className="cr-closed" role="status"><svg className="icon"><use href="#i-info" /></svg>{t?.sold_out ? "Lớp đã đủ chỗ." : "Lớp này hiện chưa nhận đăng ký."} <a href="/su-kien">Xem các lớp khác →</a></div>
          ) : null}
        </div>
      </section>

      {e.cover_image ? (
        <div className="container cr-cover ev-cover">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={e.cover_image} alt={e.title} fetchPriority="high" />
        </div>
      ) : null}

      <section className="cr-body" id="noi-dung">
        <div className="container cr-detail">
          <article className="cr-article">
            {sections.map((s, i) => (
              <section key={s.key} className="cr-sec" id={s.key}>
                <div className="cr-num" aria-hidden="true">{String(i + 1).padStart(2, "0")}</div>
                <div className="cr-sec-bd">
                  <h2>{s.title}</h2>
                  {s.body}
                </div>
              </section>
            ))}
          </article>

          <aside className="cr-aside">
            {t && !past ? <TicketMeter t={t} open={e.is_open} course /> : null}
            <div className="cr-info">
              <h3>Thông tin lớp</h3>
              <dl>
                {info.map(([ic, label, value], i) => (
                  <div key={i}>
                    <dt><svg className="icon"><use href={`#${ic}`} /></svg>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
              {e.is_open ? <a href="#dang-ky" className="btn btn-primary">Đăng ký học</a> : null}
            </div>
          </aside>
        </div>
      </section>

      {e.is_open ? (
        <section className="section cr-apply" id="dang-ky">
          <div className="container reg-grid">
            <div className="reg-side">
              <span className="pill-tag">Đăng ký học</span>
              <h2 className="h-display" style={{ marginTop: 16 }}>Giữ chỗ <b>lớp {e.area || "học"}</b></h2>
              <p>Lớp nhỏ, số chỗ có hạn. Đăng ký và đóng học phí để giữ chỗ; ban tổ chức gửi lịch học và hướng dẫn chuẩn bị qua email.</p>
              <ol className="reg-next">
                <li><b>Điền thông tin</b>Họ tên, số Zalo, email và xác nhận điều kiện tham gia.</li>
                <li><b>Chuyển khoản học phí</b>Quét mã QR hiện ra — số tiền và nội dung đã điền sẵn.</li>
                <li><b>Nhận email xác nhận</b>Kèm lịch học, việc cần chuẩn bị và mã QR check-in.</li>
              </ol>
              <div className="reg-trust">
                <span><svg className="icon"><use href="#i-shield" /></svg>Thông tin chỉ dùng để tổ chức lớp học</span>
                <span><svg className="icon"><use href="#i-check" /></svg>Nhận email xác nhận ngay sau khi đăng ký</span>
              </div>
            </div>
            <div className="form-card">
              <RegisterFlow event={full} />
            </div>
          </div>
        </section>
      ) : null}

      {others.length ? (
        <section className="section cr-others">
          <div className="container">
            <div className="cr-head">
              <div>
                <span className="pill-tag">Lớp khác</span>
                <h2 className="h-display h2">Các lớp <b>đang mở</b></h2>
              </div>
              <a href="/su-kien" className="link-arrow">Xem tất cả <svg className="icon" style={{ width: 16, height: 16 }}><use href="#i-arrow" /></svg></a>
            </div>
            <div className="cr-grid">
              {others.map((o) => (
                <a key={o.slug} className="cr-job" href={`/su-kien/${o.slug}`}>
                  <div className="cr-job-top"><span className="pill-tag">{o.event_type === "course" ? `Khóa học${o.area ? ` · ${o.area}` : ""}` : o.host || "Sự kiện"}</span></div>
                  <h3>{o.title}</h3>
                  {o.summary ? <p>{o.summary}</p> : null}
                  <span className="link-arrow">Xem chi tiết <svg className="icon" style={{ width: 16, height: 16 }}><use href="#i-arrow" /></svg></span>
                </a>
              ))}
            </div>
          </div>
        </section>
      ) : null}
    </>
  );
}
