"use client";

import { useState } from "react";

import { type EpcChapter, type EpcSeat, SEAT_KIND, SEAT_STATUS } from "@/lib/epc";

const fold = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase();

/** Tra cứu ghế theo Chi hội, mã VSIC, tên ngành (gõ không dấu cũng tìm được) */
export function SeatSearch({ chapters, seats }: { chapters: EpcChapter[]; seats: EpcSeat[] }) {
  const [q, setQ] = useState("");
  const [chapter, setChapter] = useState("");
  const [openOnly, setOpenOnly] = useState(false);

  const demo = seats.some((s) => s.demo);

  const words = fold(q).split(/\s+/).filter(Boolean);
  const list = seats.filter((s) => {
    if (chapter && s.chapter_id !== Number(chapter)) return false;
    if (openOnly && s.status !== "open") return false;
    const text = fold(`${s.vsic} ${s.name} ${s.segment}`);
    return words.every((w) => text.includes(w));
  });
  const nameOf = (id: number) => chapters.find((c) => c.id === id)?.name ?? "";

  return (
    <>
      <p className="ep-sub"><a href="https://dangkykinhdoanh.gov.vn/vn/pages/nganhnghe.aspx" target="_blank" rel="noopener">Tra cứu danh mục mã VSIC 2025</a></p>
      {demo ? <p className="ep-note">Các ghế dưới đây là dữ liệu demo. Khi nộp đơn, bạn có thể tự mô tả phân ngành.</p> : null}
      {seats.length ? <>
      <div className="ep-filter">
        <div className="fld">
          <label htmlFor="seat-q">Ngành hoặc mã VSIC</label>
          <input id="seat-q" type="text" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ví dụ: bao bì, 2220" />
        </div>
        <div className="fld">
          <label htmlFor="seat-ch">Chi hội</label>
          <select id="seat-ch" value={chapter} onChange={(e) => setChapter(e.target.value)}>
            <option value="">Tất cả</option>
            {chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </div>
        <label className="agree"><input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} />Chỉ ghế còn trống</label>
      </div>
      <p className="ep-sub" role="status">{list.length} ghế</p>
      {list.length ? (
        <ul className="ep-seats">
          {list.map((s) => (
            <li key={s.id}>
              <div>
                <b>{s.vsic ? <a href={`/phan-nganh/${s.vsic}`}>{s.name}</a> : s.name}</b>
                <span>{[s.vsic && `VSIC ${s.vsic}`, s.segment, SEAT_KIND[s.kind], nameOf(s.chapter_id)].filter(Boolean).join(" · ")}</span>
              </div>
              <span className={`ep-st ${s.status}`}>{SEAT_STATUS[s.status]}</span>
              {s.demo ? <small>Dữ liệu demo</small> : s.status === "open" ? <a className="btn btn-outline" href={`/gia-nhap/nop-don?ghe=${s.id}`}>Nộp đơn ghế này</a> : <i aria-hidden="true" />}
            </li>
          ))}
        </ul>
      ) : (
        <p className="ep-note">Không có ghế khớp. Thử từ khoá khác, hoặc nộp đơn và tự mô tả phân ngành.</p>
      )}
      </> : <p className="ep-note">Danh sách ghế đang được cập nhật. Bạn vẫn có thể nộp đơn và tự mô tả phân ngành.</p>}
    </>
  );
}
