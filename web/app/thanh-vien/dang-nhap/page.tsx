import { redirectKeepQuery } from "@/lib/redirect";

/** Trang cũ — đăng nhập dùng chung mọi cổng ở /dang-nhap. */
export default async function LegacyRedirect({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return redirectKeepQuery("/dang-nhap", searchParams);
}
