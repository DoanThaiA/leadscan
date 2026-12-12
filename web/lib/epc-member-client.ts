import { createApi } from "./api";

export const memberApi = createApi("/api/epc/member", "/dang-nhap");
export const dateLabel = (day: string) => day.split("-").reverse().join("/");
export const meetingTime = (iso: string) => new Intl.DateTimeFormat("vi-VN", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh",
}).format(new Date(iso));

export type EpcProfile = {
  id: number; email: string; full_name: string; company: string; industry: string;
  introduction: string; public_profile: boolean; representatives: { name: string; position: string }[];
  founding_at: string | null; chapters: { id: number; name: string }[];
};

export type Attendance = { account_id: number; attendee: string; role: string; checked_in_at: string | null; checked_out_at: string | null };
export type Meeting = {
  id: number; chapter_id: number; kind: "regular" | "factory" | "other"; title: string; status: "published" | "cancelled";
  venue: string; starts_at: string; ends_at: string; agenda: string; host_id: number | null; presentations: string;
  checkin_key: string | null; attendance: Attendance | null;
};
export type MeetingRequest = {
  id: number; chapter_id: number; kind: "host" | "seasonal" | "special"; starts_on: string; ends_on: string; description: string;
  status: "pending" | "approved" | "rejected"; decision: string;
};
export const requestStatus = { pending: "Chờ duyệt", approved: "Đã duyệt", rejected: "Từ chối" };
