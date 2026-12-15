"use client";

import { MAX_TICKET_TYPES, fmtPrice, type TicketType } from "@/lib/events";

import { Icon } from "./ui";

/** 1 dòng đang soạn: giá giữ dạng chữ để gõ thoải mái; key chỉ dùng cho React (hạng mới chưa có id) */
export interface TicketRow {
  key: string;
  id: string;
  name: string;
  price: string;
  note: string;
  hidden: boolean;
}

let seq = 0;
const nextKey = () => `row-${++seq}`;

export function ticketRows(types: TicketType[] | undefined): TicketRow[] {
  // Sự kiện mới: gợi sẵn 2 hạng hay dùng, sửa / xoá tuỳ ý
  const list = types ?? [
    { id: "", name: "Vé thành viên CLB", price: 0, note: "" },
    { id: "", name: "Vé khách ngoài CLB", price: 0, note: "" },
  ];
  return list.map((t) => ({ key: t.id || nextKey(), id: t.id, name: t.name, price: String(t.price), note: t.note ?? "", hidden: Boolean(t.hidden) }));
}

export const ticketBody = (rows: TicketRow[]): TicketType[] =>
  rows.map(({ id, name, price, note, hidden }) => ({ id, name: name.trim(), price: Number(price.replace(/\D/g, "") || 0), note: note.trim(), hidden }));

/** Soạn danh sách hạng vé: thêm / xoá / đổi thứ tự. Thứ tự ở đây là thứ tự khách thấy trên form đăng ký.
 *  errors dùng khoá của API: "ticket_types" (cả danh sách) và "ticket_types.<dòng>.<ô>". */
export function TicketTypesField({
  rows,
  errors,
  onChange,
  testUrl,
}: {
  rows: TicketRow[];
  errors: Record<string, string>;
  onChange: (rows: TicketRow[]) => void;
  /** Link trang sự kiện (đã lưu) → hạng vé ẩn hiện link thử đăng ký `?ve=<id>` */
  testUrl?: string;
}) {
  const patch = (i: number, p: Partial<TicketRow>) => onChange(rows.map((r, j) => (j === i ? { ...r, ...p } : r)));
  const move = (i: number, by: -1 | 1) => {
    const next = [...rows];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    onChange(next);
  };

  const cell = (i: number, k: "name" | "price" | "note", label: string, props: { placeholder: string; max: number; numeric?: boolean }) => {
    const id = `e-ticket-${rows[i].key}-${k}`;
    const error = errors[`ticket_types.${i}.${k}`];
    return (
      <div className={`adm-field tk-${k}`}>
        <label htmlFor={id}>{label}</label>
        <input
          id={id}
          className="adm-input"
          value={rows[i][k]}
          onChange={(ev) => patch(i, { [k]: props.numeric ? ev.target.value.replace(/\D/g, "").slice(0, 10) : ev.target.value })}
          inputMode={props.numeric ? "numeric" : undefined}
          maxLength={props.max}
          placeholder={props.placeholder}
          aria-invalid={!!error}
        />
        {error ? <span className="adm-err">{error}</span> : null}
        {k === "price" && !error ? <span className="tk-hint">{fmtPrice(Number(rows[i].price || 0))}</span> : null}
      </div>
    );
  };

  return (
    <div className="adm-field full">
      {errors.ticket_types ? <div className="adm-alert" role="alert">{errors.ticket_types}</div> : null}
      <ol className="tk-list">
        {rows.map((r, i) => (
          <li key={r.key} className="tk-row">
            <div className="tk-bar">
              <b>Hạng vé {i + 1}</b>
              <span>
                <button type="button" className="adm-btn ghost sm" onClick={() => move(i, -1)} disabled={i === 0} aria-label={`Đưa hạng vé ${i + 1} lên trên`}>↑</button>
                <button type="button" className="adm-btn ghost sm" onClick={() => move(i, 1)} disabled={i === rows.length - 1} aria-label={`Đưa hạng vé ${i + 1} xuống dưới`}>↓</button>
                <button type="button" className="adm-btn ghost sm danger" onClick={() => onChange(rows.filter((_, j) => j !== i))} disabled={rows.length === 1} aria-label={`Xoá hạng vé ${i + 1}`}>
                  <Icon name="trash" size={14} /> Xoá
                </button>
              </span>
            </div>
            <div className="tk-cells">
              {cell(i, "name", "Tên hạng vé *", { placeholder: "VD: Vé buổi chiều", max: 100 })}
              {cell(i, "price", "Giá (đ/người)", { placeholder: "0 = miễn phí", max: 10, numeric: true })}
              {cell(i, "note", "Mô tả ngắn (không bắt buộc)", { placeholder: "VD: Chỉ dự phiên chiều, 14:00 – 17:00", max: 200 })}
            </div>
            <label style={{ display: "flex", gap: 8, alignItems: "flex-start", fontSize: 13, marginTop: 8 }}>
              <input type="checkbox" checked={r.hidden} onChange={(ev) => patch(i, { hidden: ev.target.checked })} style={{ marginTop: 3 }} />
              <span>
                <b>Hạng vé ẩn</b> — khách không thấy; chỉ admin dùng để thử đăng ký.
                {r.hidden && r.id && testUrl ? (
                  <> Link thử: <a href={`${testUrl}?ve=${r.id}`} target="_blank" rel="noopener">{`${testUrl}?ve=${r.id}`}</a></>
                ) : r.hidden ? <span className="muted"> Lưu sự kiện để lấy link thử.</span> : null}
              </span>
            </label>
          </li>
        ))}
      </ol>
      <div>
        <button
          type="button"
          className="adm-btn sm"
          onClick={() => onChange([...rows, { key: nextKey(), id: "", name: "", price: "", note: "", hidden: false }])}
          disabled={rows.length >= MAX_TICKET_TYPES}
        >
          <Icon name="plus" size={14} /> Thêm hạng vé
        </button>
      </div>
    </div>
  );
}
