import { redirectKeepQuery } from "@/lib/redirect";

/** Trang cũ (link trong email đã gửi) — giữ ?token=, sang /dat-lai-mat-khau. */
export default async function LegacyRedirect({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return redirectKeepQuery("/dat-lai-mat-khau", searchParams);
}
