import { redirectKeepQuery } from "@/lib/redirect";

/** Trang cũ — đăng nhập dùng chung ở /dang-nhap, xong vào cổng đối tác. */
export default async function LegacyRedirect({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return redirectKeepQuery("/dang-nhap", searchParams, { next: "/doi-tac/tong-quan" });
}
