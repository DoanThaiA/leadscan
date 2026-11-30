import { type OrderItem, fmtPrice } from "@/lib/events";

/** Các loại vé trong 1 đơn: "2 × Vé CLB ........ 1.000.000đ" */
export function OrderLines({ items }: { items: OrderItem[] }) {
  return (
    <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 4 }}>
      {items.map((x) => (
        <li key={x.id} style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
          <span style={{ minWidth: 0, overflowWrap: "anywhere" }}><b>{x.qty} ×</b> {x.name}</span>
          <span style={{ whiteSpace: "nowrap" }}>{fmtPrice(x.price * x.qty)}</span>
        </li>
      ))}
    </ul>
  );
}
