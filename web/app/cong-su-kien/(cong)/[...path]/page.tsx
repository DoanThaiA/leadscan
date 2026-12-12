import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { epcMetadata, EpcRoute } from "@/components/epc/EpcRoute";
import { currentSite } from "@/lib/site-server";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ path: string[] }> };

const pathOf = async (p: Props["params"]) => "/" + (await p).path.join("/");

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return (await currentSite()).key === "epc" ? epcMetadata(await pathOf(params)) : {};
}

/** Mọi trang nội dung của website EPC, lấy từ CMS (/admin/noi-dung). Cổng khác, trang ẩn hoặc không có → 404. */
export default async function EpcCmsPage({ params }: Props) {
  if ((await currentSite()).key !== "epc") notFound();
  return <EpcRoute path={await pathOf(params)} />;
}
