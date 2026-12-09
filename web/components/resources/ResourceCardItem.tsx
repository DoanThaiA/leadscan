import { anchorLabel, coverOf, fmtPoints, type ResourceCard, type ResourceMatch, resourceLength } from "@/lib/resources";

/** Chỗ khớp khi tìm: đoạn trích (có mốc phút / slide) hoặc báo khớp trong phần mở khoá — không có chữ của phần khoá. */
function Match({ m }: { m: ResourceMatch }) {
  if (m.locked) return <div className="rs-match locked">🔒 Khớp trong {m.label.toLowerCase()} — phần dành cho người đã mở khoá</div>;
  const anchor = anchorLabel(m);
  return <div className="rs-match"><b>{m.label}{anchor ? ` · ${anchor}` : ""}</b> {m.text}</div>;
}

/** Thẻ tài liệu (như thẻ Founderpath): ảnh · định dạng + thời lượng · công ty + quy mô · thẻ kỹ năng · tiêu đề · mô tả · diễn giả. */
export default function ResourceCardItem({ r, list = false, headingLevel = 2 }: { r: ResourceCard; list?: boolean; headingLevel?: 2 | 3 }) {
  const H = headingLevel === 2 ? "h2" : "h3";
  const cover = coverOf(r);
  const length = resourceLength(r);
  const skills = r.tags.filter((t) => t.kind === "skill").slice(0, 3);
  const speaker = r.people[0];
  // khớp trong phụ đề / ý chính có mốc giây → mở trang và cho video chạy từ đúng chỗ
  const href = r.match && !r.match.locked && r.match.at != null && r.youtube_id ? `${r.url}?t=${r.match.at}` : r.url;
  return (
    <a className={list ? "rs-card list" : "rs-card"} href={href}>
      <div className="cv">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {cover ? <img src={cover} alt="" loading="lazy" decoding="async" /> : <span className="ph">{r.kind_label}</span>}
        <span className="fmt">{r.kind_label}{length ? ` · ${length}` : ""}</span>
        {r.access === "points" ? <span className="price">{fmtPoints(r.price_points)}</span> : null}
      </div>
      <div className="bd">
        {r.company.name ? (
          <div className="co">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            {r.company.logo ? <img src={r.company.logo} alt="" loading="lazy" /> : null}
            <span>{r.company.name}</span>
            {r.company.band_label ? <em>{r.company.band_label}</em> : null}
          </div>
        ) : null}
        {skills.length ? <div className="sk">{skills.map((t) => t.name).join(" · ")}</div> : null}
        <H>{r.title}</H>
        {r.subtitle ? <p>{r.subtitle}</p> : null}
        {r.match ? <Match m={r.match} /> : null}
        {speaker ? (
          <div className="who">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            {speaker.photo ? <img src={speaker.photo} alt="" loading="lazy" /> : <span className="av">{speaker.name.slice(0, 1)}</span>}
            <span><b>{speaker.name}</b>{speaker.title ? ` · ${speaker.title}` : ""}</span>
          </div>
        ) : null}
      </div>
    </a>
  );
}
