import { redirectKeepQuery } from "@/lib/redirect";

/** Trang cũ — hoàn tất hồ sơ doanh nghiệp nay ở /bat-dau. */
export default async function LegacyRedirect({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return redirectKeepQuery("/bat-dau", searchParams, { "vai-tro": "thanh-vien" });
}
