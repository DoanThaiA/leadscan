import ResourceCardItem from "@/components/resources/ResourceCardItem";
import { type Facet, FILTER_PARAMS, type FilterKey, type ResourceList, type TagFacet } from "@/lib/resources";

const PAGE_SIZE = 24;

type Params = Record<string, string | undefined>;

/** Tham số API từ URL trang (?ky-nang=ban-cho-fdi&trang=2) + bộ lọc cố định của trang (vd trang chủ đề). */
export function hubQuery(sp: Params, fixed: Partial<Record<FilterKey, string>> = {}): Record<string, string | undefined> {
  const out: Record<string, string | undefined> = { page: String(Math.max(1, Number(sp.trang) || 1)), page_size: String(PAGE_SIZE) };
  for (const [key, api] of Object.entries(FILTER_PARAMS)) out[api] = fixed[key as FilterKey] ?? sp[key];
  if (sp["sap-xep"] === "moi") out.sort = "new";
  return out;
}

export const hasFilters = (sp: Params) => Object.keys(FILTER_PARAMS).some((k) => sp[k]) || (Number(sp.trang) || 1) > 1;

/** Danh sách + bộ lọc của thư viện. Bộ lọc là link thường (không cần JavaScript), giữ trên URL để chia sẻ. */
export default function ResourceHub({ data, sp, base, fixed = {} }: { data: ResourceList | null; sp: Params; base: string; fixed?: Partial<Record<FilterKey, string>> }) {
  const listView = sp.xem === "danh-sach";
  const href = (over: Params) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries({ ...sp, trang: undefined, ...over })) if (v && !(k in fixed)) q.set(k, v);
    const s = q.toString();
    return `${base}${s ? `?${s}` : ""}`;
  };
  const toggle = (key: FilterKey, value: string) => href({ [key]: sp[key] === value ? undefined : value });
  const active = (Object.keys(FILTER_PARAMS) as FilterKey[]).filter((k) => k !== "q" && sp[k] && !(k in fixed));

  if (!data) return <p className="blog-empty">Không tải được thư viện. Vui lòng thử lại sau ít phút.</p>;
  const { facets } = data;
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));

  const chips = (key: FilterKey, label: string, items: (Facet | TagFacet)[]) =>
    items.length && !(key in fixed) ? (
      <div className="rs-filter">
        <strong>{label}</strong>
        <div>
          {items.map((x) => {
            const value = "value" in x ? x.value : x.slug;
            const name = "label" in x ? x.label : x.name;
            return <a key={value} href={toggle(key, value)} className={sp[key] === value ? "on" : undefined} rel="nofollow">{name}<span>{x.count}</span></a>;
          })}
        </div>
      </div>
    ) : null;

  return (
    <>
      <form className="rs-search" action={base} role="search">
        {Object.entries(sp).filter(([k, v]) => v && k !== "q" && k !== "trang" && !(k in fixed)).map(([k, v]) => <input key={k} type="hidden" name={k} value={v} />)}
        <input type="search" name="q" defaultValue={sp.q ?? ""} placeholder="Tìm theo chủ đề, ngành, diễn giả… (gõ không dấu cũng được)" aria-label="Tìm tài liệu" maxLength={100} />
        <button className="btn btn-primary" type="submit">Tìm</button>
      </form>

      <div className="rs-filters">
        {chips("dinh-dang", "Định dạng", facets.kinds)}
        {chips("ky-nang", "Kỹ năng", facets.skills)}
        {chips("nganh", "Ngành", facets.industries)}
        {chips("quy-mo", "Quy mô", facets.bands)}
        {chips("truy-cap", "Truy cập", facets.access)}
      </div>

      <div className="rs-bar">
        <span>
          <b>{data.total.toLocaleString("vi-VN")}</b> tài liệu{sp.q ? <> cho “{sp.q}”</> : null}
          {active.length || sp.q ? <> · <a href={href(Object.fromEntries([...active, "q"].map((k) => [k, undefined])))}>Xoá bộ lọc</a></> : null}
        </span>
        <span className="rs-toggle" role="group" aria-label="Cách xem">
          <a href={href({ "sap-xep": sp["sap-xep"] === "moi" ? undefined : "moi" })} rel="nofollow">
            {sp["sap-xep"] === "moi" ? (sp.q ? "Phù hợp nhất trước" : "Nổi bật trước") : "Mới nhất trước"}
          </a>
          <a href={href({ xem: undefined })} className={!listView ? "on" : undefined} aria-current={!listView} rel="nofollow">Thẻ</a>
          <a href={href({ xem: "danh-sach" })} className={listView ? "on" : undefined} aria-current={listView} rel="nofollow">Danh sách</a>
        </span>
      </div>

      {data.mode === "semantic" ? (
        <p className="rs-semantic">Không có tài liệu chứa đúng các từ “{sp.q}” — dưới đây là các tài liệu có nội dung gần nhất.</p>
      ) : null}
      {!data.items.length ? (
        <p className="blog-empty">{data.all_total ? "Không có tài liệu khớp bộ lọc. Thử bỏ bớt bộ lọc nhé." : "Thư viện đang được biên soạn — quay lại sau nhé."}</p>
      ) : (
        <div className={listView ? "rs-list" : "rs-grid"}>
          {data.items.map((r) => <ResourceCardItem key={r.slug} r={r} list={listView} />)}
        </div>
      )}

      {pages > 1 ? (
        <nav className="blog-pager" aria-label="Phân trang">
          {data.page > 1 ? <a className="btn btn-outline btn-sm" href={href({ trang: String(data.page - 1) })}>← Trang trước</a> : <span />}
          <span>Trang {data.page}/{pages}</span>
          {data.page < pages ? <a className="btn btn-outline btn-sm" href={href({ trang: String(data.page + 1) })}>Trang sau →</a> : <span />}
        </nav>
      ) : null}
    </>
  );
}
