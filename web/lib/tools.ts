/** Công cụ miễn phí /cong-cu — danh mục, định dạng số, đọc số tiền bằng chữ, tải kết quả Excel (cần đăng nhập). */

export interface ToolFaq {
  q: string;
  a: string;
}

export interface ToolInfo {
  slug: string;
  name: string;
  /** 1 câu: công cụ làm gì (thẻ + meta description) */
  short: string;
  group: keyof typeof TOOL_GROUPS;
  icon: string;
  /** Bước kế tiếp sau khi dùng công cụ */
  cta: { title: string; text: string; label: string; href: string };
  faq: ToolFaq[];
  glossary?: { term: string; def: string }[];
}

export const TOOL_GROUPS = {
  money: "Chi phí & lợi nhuận bán hàng",
  sell: "Bán hàng & chào hàng",
  tax: "Thuế & hoá đơn",
  find: "Tra cứu & sự kiện",
} as const;

const OPP_CTA = { title: "Có khách đang cần mua", text: "Xem cơ hội kinh doanh đã xác minh — biết trước doanh nghiệp nào đang cần gì.", label: "Xem cơ hội kinh doanh", href: "/co-hoi" };

export const TOOLS: ToolInfo[] = [
  {
    slug: "chi-phi-tim-khach", name: "Tính chi phí tìm một khách B2B (CAC)", group: "money", icon: "🎯",
    short: "So sánh chi phí có 1 khách hàng mới theo 4 cách: tự làm sales, mua data, đi hội chợ, mua cơ hội trên LeadScan.",
    cta: OPP_CTA,
    faq: [
      { q: "CAC là gì?", a: "Customer Acquisition Cost — tổng chi phí bỏ ra để có 1 khách hàng mới (lương, data, quảng cáo, hội chợ…) chia cho số khách chốt được." },
      { q: "Tỉ lệ chốt bao nhiêu là hợp lý?", a: "Data mua sẵn thường 0,5–2%; khách gặp ở hội chợ 3–8%; nhu cầu đã xác minh (biết rõ người mua đang cần) thường cao hơn nhiều. Hãy nhập số thật của doanh nghiệp bạn." },
      { q: "Nên tính lương sales thế nào?", a: "Tính đủ lương, thưởng, bảo hiểm, điện thoại, đi lại của 1 người trong 1 tháng, chia cho số khách người đó chốt được trong tháng." },
    ],
    glossary: [{ term: "CAC", def: "Chi phí để có 1 khách hàng mới." }, { term: "Tỉ lệ chốt", def: "Số khách mua / số đầu mối đã tiếp cận." }],
  },
  {
    slug: "gia-tri-vong-doi-khach", name: "Tính giá trị vòng đời khách (LTV) & thời gian hoàn vốn", group: "money", icon: "📈",
    short: "Một khách B2B mang lại bao nhiêu lợi nhuận trong suốt thời gian mua, và bao lâu thì hoàn lại chi phí tìm khách.",
    cta: { title: "Tìm khách có giá trị lớn", text: "Cơ hội trên LeadScan ghi rõ quy mô đơn hàng ước tính — chọn khách đáng theo đuổi.", label: "Xem cơ hội kinh doanh", href: "/co-hoi" },
    faq: [
      { q: "LTV/CAC bao nhiêu là tốt?", a: "Thông lệ: từ 3 lần trở lên là kênh tìm khách hiệu quả; dưới 1 là đang lỗ trên mỗi khách." },
      { q: "Vì sao dùng lợi nhuận gộp mà không dùng doanh thu?", a: "Vì chi phí tìm khách phải được trả bằng phần lãi, không phải toàn bộ tiền khách trả." },
    ],
    glossary: [{ term: "LTV", def: "Lifetime Value — lợi nhuận gộp 1 khách mang lại trong cả thời gian mua hàng." }, { term: "Hoàn vốn", def: "Số tháng để lợi nhuận từ khách bù đủ chi phí tìm khách." }],
  },
  {
    slug: "roi-phieu-co-hoi", name: "Tính ROI khi mua phiếu cơ hội", group: "money", icon: "💡",
    short: "Mua 1 phiếu cơ hội trên LeadScan có đáng không: lợi nhuận kỳ vọng, ROI và tỉ lệ chốt hoà vốn, theo giá phiếu đang bán.",
    cta: OPP_CTA,
    faq: [
      { q: "Giá phiếu lấy ở đâu?", a: "Công cụ điền sẵn giá phiếu trung vị của các cơ hội đang bán trên LeadScan; bạn sửa theo phiếu cụ thể đang xem." },
      { q: "Tỉ lệ chốt hoà vốn nghĩa là gì?", a: "Tỉ lệ chốt thấp nhất để tiền lãi từ đơn hàng bù đủ tiền mua phiếu. Tỉ lệ thực tế của bạn cao hơn mức này là có lãi." },
    ],
  },
  {
    slug: "mau-bao-gia", name: "Mẫu báo giá B2B", group: "sell", icon: "🧾",
    short: "Điền hàng hoá, đơn giá, thuế GTGT, điều khoản thanh toán & giao hàng — xem ngay và tải về Excel để gửi khách.",
    cta: { title: "Có báo giá rồi, cần người mua?", text: "Thành viên LeadScan nhận cơ hội đúng ngành — gửi báo giá ngay khi khách đang cần.", label: "Xem cơ hội kinh doanh", href: "/co-hoi" },
    faq: [
      { q: "Báo giá B2B cần những gì?", a: "Thông tin hai bên, danh mục hàng hoá (quy cách, đơn vị, số lượng, đơn giá), thuế GTGT, tổng tiền, điều khoản thanh toán, giao hàng, hiệu lực báo giá." },
      { q: "Có lưu báo giá trên LeadScan không?", a: "Không. Mọi thứ nằm trong trình duyệt của bạn; chỉ khi bấm Tải về, máy chủ tạo tệp Excel rồi trả ngay, không lưu lại." },
    ],
  },
  {
    slug: "viet-email-chao-hang", name: "AI viết email / tin Zalo chào hàng", group: "sell", icon: "✉️",
    short: "Nhập sản phẩm và khách muốn chào — AI viết tin chào hàng lần đầu, kèm tin nhắc lại và mẹo để được trả lời.",
    cta: { title: "Biết khách đang cần mua gì", text: "Tin chào hàng hiệu quả nhất khi gửi đúng lúc khách có nhu cầu. Xem cơ hội đã xác minh trên LeadScan.", label: "Đăng ký thành viên", href: "/#dang-ky" },
    faq: [
      { q: "Có giới hạn số lần dùng không?", a: "Khách chưa đăng nhập được 3 lượt / ngày, đã đăng nhập 10 lượt / ngày." },
      { q: "LeadScan có lưu nội dung tôi nhập không?", a: "Không lưu nội dung. Nội dung được gửi tới nhà cung cấp AI để viết tin rồi trả về cho bạn." },
    ],
  },
  {
    slug: "thue-gtgt", name: "Tính thuế GTGT và tổng tiền hoá đơn", group: "tax", icon: "🧮",
    short: "Tính tiền thuế GTGT 0% / 5% / 8% / 10% từ giá chưa thuế hoặc tách thuế từ giá đã có thuế, kèm số tiền bằng chữ.",
    cta: { title: "Hoá đơn điện tử cho đơn hàng B2B", text: "Đọc Cẩm nang LeadScan: quy định hoá đơn, thuế và hợp đồng khi bán cho doanh nghiệp.", label: "Đọc Cẩm nang", href: "/cam-nang" },
    faq: [
      { q: "Thuế suất 8% áp dụng khi nào?", a: "Mức 8% là mức giảm 2% thuế GTGT theo chính sách từng thời kỳ cho một số nhóm hàng hoá, dịch vụ. Hãy kiểm tra văn bản đang hiệu lực và mặt hàng của bạn trước khi xuất hoá đơn." },
      { q: "Tách thuế từ giá đã có thuế thế nào?", a: "Giá chưa thuế = Giá đã có thuế ÷ (1 + thuế suất). Tiền thuế = Giá đã có thuế − Giá chưa thuế." },
    ],
    glossary: [{ term: "GTGT", def: "Thuế giá trị gia tăng (VAT)." }],
  },
  {
    slug: "tra-cuu-mst", name: "Tra cứu doanh nghiệp theo mã số thuế", group: "find", icon: "🔎",
    short: "Nhập mã số thuế — xem tên, địa chỉ, tình trạng hoạt động của doanh nghiệp trước khi chào hàng hay ký hợp đồng.",
    cta: OPP_CTA,
    faq: [
      { q: "Dữ liệu lấy từ đâu?", a: "Từ dịch vụ tra cứu công khai của VietQR (tổng hợp từ cơ quan thuế). Trình duyệt của bạn gọi trực tiếp, LeadScan không lưu mã số thuế bạn tra." },
      { q: "Mã số thuế chi nhánh nhập thế nào?", a: "10 số của công ty mẹ, thêm dấu gạch và 3 số chi nhánh, ví dụ 0101234567-001." },
    ],
  },
  {
    slug: "lich-su-kien", name: "Lịch sự kiện, hội thảo kết nối B2B", group: "find", icon: "📅",
    short: "Các sự kiện kết nối giao thương, hội thảo ngành sắp diễn ra — đăng ký tham dự ngay.",
    cta: { title: "Gặp người mua tận nơi", text: "Sự kiện LeadScan kết nối bên bán với doanh nghiệp đang có nhu cầu mua.", label: "Xem tất cả sự kiện", href: "/su-kien" },
    faq: [{ q: "Sự kiện có mất phí không?", a: "Tuỳ sự kiện — xem chi tiết vé ở trang từng sự kiện." }],
  },
];

export const toolBySlug = (slug: string) => TOOLS.find((t) => t.slug === slug);

// ------------------------------------------------------------------ số

/** "1.234.567" / "1234567" / "1,5" → số (chấp nhận dấu chấm ngăn nghìn, dấu phẩy thập phân kiểu Việt Nam) */
export function parseNum(raw: string): number {
  const s = raw.replace(/\s/g, "").replace(/\./g, "").replace(",", ".");
  const n = Number(s);
  return Number.isFinite(n) ? n : 0;
}

export const fmtNum = (n: number, digits = 0) =>
  Number.isFinite(n) ? n.toLocaleString("vi-VN", { maximumFractionDigits: digits, minimumFractionDigits: 0 }) : "—";
export const fmtVnd = (n: number) => `${fmtNum(Math.round(n))} đ`;
export const fmtPct = (n: number, digits = 1) => `${fmtNum(n, digits)}%`;

const DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"];
const UNITS = ["", " nghìn", " triệu", " tỷ", " nghìn tỷ", " triệu tỷ"];

function readTriple(n: number, full: boolean): string {
  const [h, t, u] = [Math.floor(n / 100), Math.floor((n % 100) / 10), n % 10];
  const out: string[] = [];
  if (full || h) out.push(`${DIGITS[h]} trăm`);
  if (t > 1) out.push(`${DIGITS[t]} mươi`);
  else if (t === 1) out.push("mười");
  else if ((full || h) && u) out.push("linh");
  if (u) out.push(t > 1 && u === 1 ? "mốt" : t >= 1 && u === 5 ? "lăm" : t > 1 && u === 4 ? "tư" : DIGITS[u]);
  return out.join(" ");
}

/** 1.250.000 → "Một triệu hai trăm năm mươi nghìn đồng" (số tiền bằng chữ trên hoá đơn / báo giá) */
export function vndInWords(amount: number): string {
  let n = Math.round(Math.abs(amount));
  if (!n) return "Không đồng";
  const groups: number[] = [];
  while (n > 0) {
    groups.push(n % 1000);
    n = Math.floor(n / 1000);
  }
  const parts: string[] = [];
  for (let i = groups.length - 1; i >= 0; i--) {
    if (!groups[i]) continue;
    parts.push(readTriple(groups[i], i < groups.length - 1) + UNITS[i]);
  }
  const text = parts.join(" ").replace(/\s+/g, " ").trim();
  return `${text.charAt(0).toUpperCase()}${text.slice(1)} đồng`;
}

// ------------------------------------------------------------------ tải kết quả

export type Cell = string | number;

export interface ExportDoc {
  tool: string;
  title: string;
  sections?: { title: string; rows: { label: string; value: Cell }[] }[];
  tables?: { title?: string; columns: string[]; rows: Cell[][] }[];
  notes?: string[];
}

/** Gửi kết quả lên máy chủ tạo Excel rồi tải về. Chưa đăng nhập → "login" (giao diện mời đăng nhập). */
export async function downloadExcel(doc: ExportDoc): Promise<"ok" | "login"> {
  const res = await fetch("/api/tools/export", {
    method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(doc),
  });
  if (res.status === 401) return "login";
  if (!res.ok) {
    const j = await res.json().catch(() => ({}));
    throw new Error(typeof j.detail === "string" ? j.detail : "Chưa tạo được tệp, bạn thử lại nhé.");
  }
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: `leadscan-${doc.tool}.xlsx` });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1_000);
  return "ok";
}
