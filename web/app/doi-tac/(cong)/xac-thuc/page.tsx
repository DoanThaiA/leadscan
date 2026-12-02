import { redirectKeepQuery } from "@/lib/redirect";

/** Trang cũ — kích hoạt đối tác = xác thực email ở /xac-thuc-email. */
export default async function LegacyRedirect({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return redirectKeepQuery("/xac-thuc-email", searchParams, { next: "/doi-tac/tong-quan" });
}
