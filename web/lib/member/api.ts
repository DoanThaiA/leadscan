import { createApi } from "@/lib/api";

export { ApiError, errFields, errMsg, qs } from "@/lib/api";

/** API cổng thành viên (/api/member/*); hết phiên → /dang-nhap, chưa có hồ sơ thành viên → /bat-dau */
export const mapi = createApi("/api/member", "/dang-nhap");
