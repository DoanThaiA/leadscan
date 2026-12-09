/**
 * Đo phễu thư viện tài nguyên & công cụ (gửi về chính máy chủ LeadScan, không qua bên thứ ba): xem, phát video, bấm mở khoá, dùng công cụ.
 * anon_id = mã ngẫu nhiên lưu ở localStorage, nhờ đó biết "đăng ký sau khi xem" (cùng trình duyệt, trước & sau khi tạo tài khoản).
 * Nguồn truy cập: utm_source trên link (mới nhất trong phiên), không có thì tên miền trang trước lúc vào site. Lỗi mạng bỏ qua — không ảnh hưởng trang.
 */

export type TrackKind = "view" | "play" | "unlock_click" | "cta" | "tool_use";

const AID = "ls_aid";
const SRC = "ls_src";

function anonId(): string {
  let id = localStorage.getItem(AID);
  if (!id || !/^[A-Za-z0-9-]{8,40}$/.test(id)) {
    id = crypto.randomUUID();
    localStorage.setItem(AID, id);
  }
  return id;
}

function source(): string {
  const utm = new URLSearchParams(location.search).get("utm_source");
  let s = sessionStorage.getItem(SRC);
  if (utm || s === null) {  // utm trên link luôn thắng; không có thì giữ nguồn đầu phiên (trang trước từ site khác)
    const ref = document.referrer ? new URL(document.referrer).hostname : "";
    s = (utm || (ref && ref !== location.hostname ? ref : "")).slice(0, 80);
    sessionStorage.setItem(SRC, s);
  }
  return s;
}

export function track(kind: TrackKind, target: { slug?: string; tool?: string }): void {
  try {
    const body = JSON.stringify({ kind, ...target, anon_id: anonId(), source: source() });
    fetch("/api/resource-events", { method: "POST", credentials: "same-origin", keepalive: true, headers: { "Content-Type": "application/json" }, body })
      .catch(() => undefined);
  } catch {
    /* trình duyệt chặn localStorage / crypto → bỏ qua đo */
  }
}
