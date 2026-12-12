import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { epcMetadata, EpcRoute } from "@/components/epc/EpcRoute";
import { EpcAuthPage, EpcPortalPage } from "@/components/epc/EpcMemberPortal";
import { EpcDirectory, epcDirectoryMetadata, isDirectoryRoute } from "@/components/epc/EpcDirectory";
import { EpcMeetingAction } from "@/components/epc/EpcMeetings";
import { AUTH_PAGES, PORTAL_PAGES } from "@/lib/epc";
import { currentSite } from "@/lib/site-server";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ path: string[] }>; searchParams: Promise<Record<string, string | string[] | undefined>> };

const pathOf = async (p: Props["params"]) => "/" + (await p).path.join("/");
const meetingDetail = /^\/thanh-vien\/phien-hop\/\d+$/;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  if ((await currentSite()).key !== "epc") return {};
  const path = await pathOf(params);
  const privateTitle = AUTH_PAGES[path] || PORTAL_PAGES[path] ||
    (meetingDetail.test(path) ? "Chi tiết phiên EPC" : path === "/thanh-vien/diem-danh" ? "Điểm danh EPC"
      : path === "/gia-nhap/loi-moi" ? "Xác nhận lời mời EPC" : "");
  if (privateTitle) return { title: privateTitle, robots: { index: false, follow: false }, referrer: "no-referrer" };
  return isDirectoryRoute(path) ? epcDirectoryMetadata(path) : epcMetadata(path);
}

/** Mọi trang nội dung của website EPC, lấy từ CMS (/admin/noi-dung). Cổng khác, trang ẩn hoặc không có → 404. */
export default async function EpcCmsPage({ params, searchParams }: Props) {
  if ((await currentSite()).key !== "epc") notFound();
  const path = await pathOf(params);
  if (path === "/gia-nhap/loi-moi") return <EpcMeetingAction guest />;
  if (path === "/thanh-vien/diem-danh") return <EpcMeetingAction />;
  if (meetingDetail.test(path)) return <EpcPortalPage path={path} title="Chi tiết phiên EPC" />;
  if (AUTH_PAGES[path]) return <EpcAuthPage path={path} title={AUTH_PAGES[path]} />;
  if (PORTAL_PAGES[path]) return <EpcPortalPage path={path} title={PORTAL_PAGES[path]} />;
  if (isDirectoryRoute(path)) return <EpcDirectory path={path} search={await searchParams} />;
  return <EpcRoute path={path} />;
}
