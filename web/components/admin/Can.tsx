"use client";

import type { ReactNode } from "react";

import { useAdmin } from "./AdminContext";

/** Chỉ hiện nội dung khi người dùng có quyền (máy chủ vẫn tự kiểm) */
export function Can({ perm, children }: { perm: string; children: ReactNode }) {
  return useAdmin().can(perm) ? <>{children}</> : null;
}

/** Không có quyền sửa → khoá mọi ô nhập và nút bên trong, kèm dòng báo chỉ xem */
export function Editable({ perm, children }: { perm: string; children: ReactNode }) {
  const ok = useAdmin().can(perm);
  return (
    <>
      {ok ? null : <div className="adm-alert warn" style={{ marginBottom: 16 }}>Vai trò của bạn chỉ được xem, không sửa được nội dung này.</div>}
      <fieldset disabled={!ok} style={{ display: "contents" }}>{children}</fieldset>
    </>
  );
}

export function NoAccess() {
  return (
    <div className="adm-card adm-empty">
      Vai trò của bạn không có quyền xem trang này. Liên hệ quản trị viên nếu cần được cấp thêm quyền.
    </div>
  );
}
