"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import { Dialog, Field, Icon, Skeleton } from "@/components/admin/ui";
import { Text } from "@/components/epc/admin/fields";
import { api, errFields, errMsg } from "@/lib/admin/api";
import { type EpcChapter, type EpcSeat, SEAT_KIND, SEAT_STATUS } from "@/lib/epc";

type Chapter = EpcChapter & { is_public: boolean; sort_order: number };
type Seat = EpcSeat & { note: string; chapter_name: string; application_id?: number | null };
type VsicCatalog = { source: string; decision: string; codes: Record<string, string> };

const CHAPTER: Omit<Chapter, "id"> = { name: "", area: "", schedule: "", description: "", is_public: true, sort_order: 0 };
const BADGE = { open: "s-active", held: "s-contacted", taken: "s-suspended" } as const;

/** Chi hội và ghế phân ngành: trang /chi-hoi, /phan-nganh và form nộp đơn lấy dữ liệu từ đây. */
export default function EpcSeatsAdmin() {
  const { can } = useAdmin();
  const edit = can("epc_site.edit");
  const [d, setD] = useState<{ chapters: Chapter[]; seats: Seat[] } | null>(null);
  const [error, setError] = useState("");
  const [chapter, setChapter] = useState<(Omit<Chapter, "id"> & { id?: number }) | null>(null);
  const [seat, setSeat] = useState<(Omit<Seat, "id" | "chapter_name"> & { id?: number }) | null>(null);
  const [msg, setMsg] = useState("");
  const [only, setOnly] = useState("");
  const [vsic, setVsic] = useState<VsicCatalog | null>(null);

  const load = useCallback(() => {
    api.get<{ chapters: Chapter[]; seats: Seat[] }>("/epc/setup").then((r) => { setD(r); setError(""); }, (e) => setError(errMsg(e)));
  }, []);
  useEffect(() => { document.title = "Chi hội & ghế · Quản trị"; load(); }, [load]);
  useEffect(() => {
    api.get<VsicCatalog>("/epc/vsic").then(setVsic, (e) => setError(errMsg(e)));
  }, []);

  async function save(e: FormEvent, kind: "chapters" | "seats", body: { id?: number }) {
    e.preventDefault();
    setMsg("");
    try {
      await (body.id ? api.put(`/epc/${kind}/${body.id}`, body) : api.post(`/epc/${kind}`, body));
      setChapter(null);
      setSeat(null);
      load();
    } catch (x) {
      setMsg(Object.values(errFields(x)).join("\n") || errMsg(x));
    }
  }

  async function remove(kind: "chapters" | "seats", id: number, name: string) {
    if (!confirm(`Xoá ${name}? Không thể hoàn tác.`)) return;
    try {
      await api.del(`/epc/${kind}/${id}`);
      load();
    } catch (e) {
      setError(errMsg(e));
    }
  }

  if (!d) return error ? <div className="adm-alert">{error}</div> : <Skeleton h={300} />;
  const seats = d.seats.filter((s) => !only || s.chapter_id === Number(only));
  const formError = msg ? <div className="adm-alert full" role="alert" style={{ whiteSpace: "pre-line" }}>{msg}</div> : null;

  return (
    <>
      <div className="adm-head"><div><h1>Chi hội và ghế phân ngành</h1><p>Mỗi Chi hội chỉ có một ghế Nhà máy cho mỗi mã VSIC cấp 4 và phân khúc.</p></div></div>
      {error ? <div className="adm-alert" style={{ marginBottom: 16 }}>{error}</div> : null}

      <div className="adm-card" style={{ marginBottom: 16 }}>
        <div className="hd"><h2>Chi hội</h2>{edit ? <button className="adm-btn sm" onClick={() => { setMsg(""); setChapter({ ...CHAPTER }); }}><Icon name="plus" size={14} /> Thêm Chi hội</button> : null}</div>
        {d.chapters.length ? (
          <div className="adm-table-wrap"><table className="adm-table">
            <thead><tr><th>Tên</th><th>Lịch họp</th><th>Hiển thị</th><th /></tr></thead>
            <tbody>{d.chapters.map((c) => (
              <tr key={c.id}>
                <td><div className="name">{c.name}</div><div className="sub">{c.area}</div></td>
                <td>{c.schedule}</td>
                <td><span className={`adm-badge ${c.is_public ? "s-active" : "s-suspended"}`}>{c.is_public ? "Đang hiện" : "Đang ẩn"}</span></td>
                <td className="ec-act">{edit ? <><button className="adm-btn sm" onClick={() => { setMsg(""); setChapter(c); }}>Sửa</button><button className="adm-btn sm ghost danger" onClick={() => remove("chapters", c.id, c.name)}>Xoá</button></> : null}</td>
              </tr>
            ))}</tbody>
          </table></div>
        ) : <div className="adm-empty">Chưa có Chi hội. Thêm Chi hội trước, rồi thêm ghế.</div>}
      </div>

      <div className="adm-card">
        <div className="hd"><h2>Ghế phân ngành</h2>{edit && d.chapters.length ? (
          <button className="adm-btn sm" onClick={() => { setMsg(""); setSeat({ chapter_id: Number(only) || d.chapters[0].id, kind: "factory", vsic: "", name: "", segment: "", status: "open", note: "" }); }}><Icon name="plus" size={14} /> Thêm ghế</button>
        ) : null}</div>
        {d.chapters.length > 1 ? (
          <div className="adm-toolbar"><select className="adm-input" style={{ maxWidth: 280 }} aria-label="Lọc theo Chi hội" value={only} onChange={(e) => setOnly(e.target.value)}><option value="">Tất cả Chi hội</option>{d.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div>
        ) : null}
        {seats.length ? (
          <div className="adm-table-wrap"><table className="adm-table">
            <thead><tr><th>Ghế</th><th>Chi hội</th><th>Trạng thái</th><th>Ghi chú nội bộ</th><th /></tr></thead>
            <tbody>{seats.map((s) => (
              <tr key={s.id}>
                <td><div className="name">{s.name}</div><div className="sub">{[s.vsic && `VSIC ${s.vsic}`, s.segment, SEAT_KIND[s.kind]].filter(Boolean).join(" · ")}</div></td>
                <td>{s.chapter_name}</td>
                <td><span className={`adm-badge ${BADGE[s.status]}`}>{SEAT_STATUS[s.status]}</span></td>
                <td>{s.note}</td>
                <td className="ec-act">{edit ? <><button className="adm-btn sm" onClick={() => { setMsg(""); setSeat(s); }}>Sửa</button><button className="adm-btn sm ghost danger" onClick={() => remove("seats", s.id, s.name)}>Xoá</button></> : null}</td>
              </tr>
            ))}</tbody>
          </table></div>
        ) : <div className="adm-empty">Chưa có ghế nào.</div>}
      </div>

      <Dialog open={Boolean(chapter)} title={chapter?.id ? "Sửa Chi hội" : "Thêm Chi hội"} onClose={() => setChapter(null)} footer={<button className="adm-btn primary" form="f-chapter">Lưu</button>}>
        {chapter ? (
          <form id="f-chapter" className="adm-form" onSubmit={(e) => save(e, "chapters", chapter)}>
            {formError}
            <Text full label="Tên Chi hội" value={chapter.name} max={150} onChange={(name) => setChapter({ ...chapter, name })} />
            <Text full label="Địa bàn" value={chapter.area} max={200} onChange={(area) => setChapter({ ...chapter, area })} />
            <Text full label="Lịch họp" value={chapter.schedule} max={300} onChange={(schedule) => setChapter({ ...chapter, schedule })} />
            <Text full label="Giới thiệu" rows={4} value={chapter.description} max={4000} onChange={(description) => setChapter({ ...chapter, description })} />
            <Field label="Thứ tự hiển thị" htmlFor="c-order"><input id="c-order" className="adm-input" type="number" min={0} value={chapter.sort_order} onChange={(e) => setChapter({ ...chapter, sort_order: Number(e.target.value) })} /></Field>
            <label style={{ display: "flex", gap: 8, alignItems: "end", paddingBottom: 8 }}><input type="checkbox" checked={chapter.is_public} onChange={(e) => setChapter({ ...chapter, is_public: e.target.checked })} /> Hiện trên website</label>
          </form>
        ) : null}
      </Dialog>

      <Dialog open={Boolean(seat)} title={seat?.id ? "Sửa ghế" : "Thêm ghế"} onClose={() => setSeat(null)} footer={<button className="adm-btn primary" form="f-seat">Lưu</button>}>
        {seat ? (
          <form id="f-seat" className="adm-form" onSubmit={(e) => save(e, "seats", seat)}>
            {formError}
            {seat.application_id ? (
              <p className="ec-hint full">Ghế đang gắn với đơn. Thông tin phân ngành và trạng thái được giữ theo đơn gia nhập.</p>
            ) : (
              <>
                <Field label="Chi hội" htmlFor="s-ch"><select id="s-ch" className="adm-input" value={seat.chapter_id} onChange={(e) => setSeat({ ...seat, chapter_id: Number(e.target.value) })}>{d.chapters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
                <Field label="Loại ghế" htmlFor="s-kind"><select id="s-kind" className="adm-input" value={seat.kind} onChange={(e) => setSeat({ ...seat, kind: e.target.value as Seat["kind"] })}>{Object.entries(SEAT_KIND).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
                <Text label={seat.kind === "factory" ? "Mã VSIC cấp 4" : "Mã VSIC cấp 4 (có thể trống)"} value={seat.vsic} max={4}
                  list="epc-vsic-codes" onChange={(code) => setSeat({ ...seat, vsic: code,
                    name: seat.kind === "factory" ? vsic?.codes[code] ?? seat.name : seat.name })} />
                <Field label="Trạng thái" htmlFor="s-st"><select id="s-st" className="adm-input" value={seat.status} onChange={(e) => setSeat({ ...seat, status: e.target.value as Seat["status"] })}>{Object.entries(SEAT_STATUS).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
                <Text full label="Phân khúc" value={seat.segment} max={200} onChange={(segment) => setSeat({ ...seat, segment })} />
              </>
            )}
            {seat.application_id && seat.kind === "partner" ? null : (
            <Text full label={seat.kind === "factory" ? "Tên ngành" : "Nhóm giải pháp"} value={seat.name} max={200} onChange={(name) => setSeat({ ...seat, name })} />
            )}
            <Text full label="Ghi chú nội bộ" value={seat.note} max={500} onChange={(note) => setSeat({ ...seat, note })} />
          </form>
        ) : null}
      </Dialog>
      <datalist id="epc-vsic-codes">
        {Object.entries(vsic?.codes ?? {}).map(([code, title]) => <option key={code} value={code} label={title} />)}
      </datalist>
      {vsic ? <p className="ec-hint"><a href={vsic.source} target="_blank" rel="noopener">Tra cứu VSIC theo Quyết định {vsic.decision}</a></p> : null}
    </>
  );
}
