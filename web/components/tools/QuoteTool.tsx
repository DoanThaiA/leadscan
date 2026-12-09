"use client";

import { useRef, useState } from "react";

import { ExportButton, NumField } from "@/components/tools/ui";
import { fmtVnd, vndInWords } from "@/lib/tools";

interface Item {
  id: number;
  name: string;
  unit: string;
  qty: number;
  price: number;
  vat: number;
}

const TERMS = [
  ["payment", "Thanh toán", "Chuyển khoản 30% khi đặt hàng, 70% trong 15 ngày sau khi giao hàng và nhận hoá đơn."],
  ["delivery", "Giao hàng", "Trong 10 ngày làm việc kể từ khi nhận tiền đặt hàng, giao tại kho bên mua."],
  ["warranty", "Bảo hành", "12 tháng kể từ ngày giao hàng."],
] as const;

const lineTotal = (it: Item) => it.qty * it.price;

/** Mẫu báo giá B2B: điền ngay trên trang, xem trước, tải Excel. Không lưu gì trên máy chủ. */
export default function QuoteTool() {
  const [seller, setSeller] = useState("CÔNG TY TNHH ABC\nMST: 0101234567 · Hotline: 0900 000 000");
  const [buyer, setBuyer] = useState("Kính gửi: CÔNG TY CỔ PHẦN XYZ\nNgười nhận: Anh/Chị …, Phòng Mua hàng");
  const [items, setItems] = useState<Item[]>([
    { id: 1, name: "Thùng carton 5 lớp 60×40×40", unit: "thùng", qty: 1_000, price: 18_500, vat: 8 },
    { id: 2, name: "In logo 2 màu", unit: "lô", qty: 1, price: 1_200_000, vat: 8 },
  ]);
  const [terms, setTerms] = useState<Record<string, string>>(Object.fromEntries(TERMS.map(([k, , v]) => [k, v])));
  const [validDays, setValidDays] = useState(15);
  const nextId = useRef(3);

  const set = (id: number, patch: Partial<Item>) => setItems((xs) => xs.map((x) => (x.id === id ? { ...x, ...patch } : x)));
  const sub = items.reduce((s, it) => s + lineTotal(it), 0);
  const tax = items.reduce((s, it) => s + Math.round((lineTotal(it) * it.vat) / 100), 0);
  const total = sub + tax;
  const today = new Date().toLocaleDateString("vi-VN");

  return (
    <div className="tl-tool">
      <div className="tl-parties">
        <label className="tl-field"><span>Bên báo giá</span><textarea rows={3} value={seller} onChange={(e) => setSeller(e.target.value)} maxLength={300} /></label>
        <label className="tl-field"><span>Gửi tới</span><textarea rows={3} value={buyer} onChange={(e) => setBuyer(e.target.value)} maxLength={300} /></label>
      </div>

      <div className="tl-table-wrap">
        <table className="tl-table">
          <thead><tr><th>Hàng hoá / dịch vụ</th><th>ĐVT</th><th>Số lượng</th><th>Đơn giá (đ)</th><th>VAT</th><th>Thành tiền (đ)</th><th aria-label="Xoá" /></tr></thead>
          <tbody>
            {items.map((it) => (
              <tr key={it.id}>
                <td><input value={it.name} onChange={(e) => set(it.id, { name: e.target.value })} maxLength={150} aria-label="Tên hàng" /></td>
                <td><input value={it.unit} onChange={(e) => set(it.id, { unit: e.target.value })} maxLength={20} aria-label="Đơn vị tính" className="sm" /></td>
                <td><NumField bare label="Số lượng" value={it.qty} onChange={(qty) => set(it.id, { qty })} step="decimal" /></td>
                <td><NumField bare label="Đơn giá" value={it.price} onChange={(price) => set(it.id, { price })} /></td>
                <td>
                  <select value={it.vat} onChange={(e) => set(it.id, { vat: Number(e.target.value) })} aria-label="Thuế suất">
                    {[0, 5, 8, 10].map((r) => <option key={r} value={r}>{r}%</option>)}
                  </select>
                </td>
                <td className="num">{fmtVnd(lineTotal(it))}</td>
                <td><button type="button" className="tl-x" onClick={() => setItems((xs) => xs.filter((x) => x.id !== it.id))} aria-label="Xoá dòng" disabled={items.length === 1}>×</button></td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr><td colSpan={5}>Cộng tiền hàng</td><td className="num">{fmtVnd(sub)}</td><td /></tr>
            <tr><td colSpan={5}>Thuế GTGT</td><td className="num">{fmtVnd(tax)}</td><td /></tr>
            <tr className="total"><td colSpan={5}>Tổng cộng</td><td className="num">{fmtVnd(total)}</td><td /></tr>
          </tfoot>
        </table>
      </div>
      <div className="tl-row">
        <button type="button" className="btn btn-outline btn-sm" disabled={items.length >= 30}
          onClick={() => setItems((xs) => [...xs, { id: nextId.current++, name: "", unit: "cái", qty: 1, price: 0, vat: 8 }])}>+ Thêm dòng</button>
        <span className="tl-words">Bằng chữ: <i>{vndInWords(total)}</i></span>
      </div>

      <div className="tl-terms">
        {TERMS.map(([k, label]) => (
          <label key={k} className="tl-field"><span>{label}</span><input value={terms[k]} onChange={(e) => setTerms((t) => ({ ...t, [k]: e.target.value }))} maxLength={300} /></label>
        ))}
        <NumField label="Báo giá có hiệu lực (ngày)" value={validDays} onChange={setValidDays} max={365} />
      </div>

      <ExportButton label="Tải báo giá (Excel)" doc={() => ({
        tool: "mau-bao-gia", title: "BẢNG BÁO GIÁ",
        sections: [{ title: "Thông tin", rows: [
          { label: "Bên báo giá", value: seller.replace(/\n/g, " · ") }, { label: "Gửi tới", value: buyer.replace(/\n/g, " · ") }, { label: "Ngày báo giá", value: today },
        ] }],
        tables: [{
          columns: ["STT", "Hàng hoá / dịch vụ", "ĐVT", "Số lượng", "Đơn giá (đ)", "VAT (%)", "Thành tiền (đ)"],
          rows: [
            ...items.map((it, i) => [i + 1, it.name, it.unit, it.qty, it.price, it.vat, lineTotal(it)]),
            ["", "Cộng tiền hàng", "", "", "", "", sub], ["", "Thuế GTGT", "", "", "", "", tax], ["", "Tổng cộng", "", "", "", "", total],
          ],
        }],
        notes: [`Bằng chữ: ${vndInWords(total)}`, ...TERMS.map(([k, label]) => `${label}: ${terms[k]}`), `Báo giá có hiệu lực ${validDays} ngày kể từ ${today}.`],
      })} />
    </div>
  );
}
