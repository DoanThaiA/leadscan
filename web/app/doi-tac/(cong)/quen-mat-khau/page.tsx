import { redirectKeepQuery } from "@/lib/redirect";

/** Trang cũ — /quen-mat-khau dùng chung mọi cổng. */
export default async function LegacyRedirect({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  return redirectKeepQuery("/quen-mat-khau", searchParams);
}
