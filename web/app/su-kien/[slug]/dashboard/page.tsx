import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";

import EventDashboard from "@/components/events/EventDashboard";
import { fetchEventBoard } from "@/lib/events-server";

import "./dashboard.css";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ slug: string }> };

const getBoard = cache(fetchEventBoard);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const d = await getBoard((await params).slug);
  // có tên người tham dự → không cho công cụ tìm kiếm lưu trang
  return { title: d ? `Dashboard · ${d.event.title}` : "Không tìm thấy sự kiện", robots: { index: false, follow: false } };
}

/** Màn hình chiếu tại sự kiện, mở công khai. Nằm ngoài nhóm (trang) để không kèm đầu trang / chân trang của web. */
export default async function EventDashboardPage({ params }: Props) {
  const { slug } = await params;
  const d = await getBoard(slug);
  if (!d) notFound();
  return <EventDashboard initial={d} />;
}
