"use client";

import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";

import { goLogin, isUnauthorized } from "@/lib/api";
import { accountState } from "@/lib/account";
import { mapi } from "@/lib/member/api";

/** Hạng thành viên theo tổng nạp (backend services/tiers.py) */
export interface MemberTier {
  key: "standard" | "gold";
  label: string;
  topup_total: number;
  gold_threshold: number;
  to_gold: number;
  can_exclusive: boolean;
  exclusive_multiplier: number;
}

export interface MemberMe {
  id: number;
  email: string;
  full_name: string;
  company: {
    id: number;
    code: string;
    name: string;
    tax_code: string;
    address: string;
    status: string;
    points_balance: number;
    membership_expires_at: string | null;
    membership_active: boolean;
    tier: MemberTier;
    /** CRM Lite: hạng Vàng (+ danh sách chạy thử nếu đang chạy thử) */
    crm?: { access: boolean; reason: string };
  };
  /** cùng email (cùng 1 tài khoản) dùng được cổng nào */
  portals?: { member: boolean; partner: boolean };
  /** false: tài khoản tạo bằng Google, chưa đặt mật khẩu */
  has_password?: boolean;
}

interface Ctx {
  me: MemberMe;
  refresh: () => Promise<void>;
  setMe: (m: MemberMe) => void;
}

const MemberCtx = createContext<Ctx | null>(null);

export function useMember(): Ctx {
  const v = useContext(MemberCtx);
  if (!v) throw new Error("useMember phải nằm trong MemberProvider");
  return v;
}

export function MemberProvider({ children, fallback }: { children: ReactNode; fallback: ReactNode }) {
  const [me, setMe] = useState<MemberMe | null>(null);
  const refresh = useCallback(async () => {
    setMe(await mapi.get<MemberMe>("/auth/me"));
  }, []);
  useEffect(() => {
    // chưa đăng nhập (vd bấm "Dùng mã ngay" từ popup khuyến mãi) → sang trang đăng nhập, xong quay lại đúng trang này
    refresh().catch((e) => {
      if (!isUnauthorized(e)) return;
      // đăng nhập Google nhưng chưa hoàn tất hồ sơ doanh nghiệp → nhập nốt rồi quay lại đúng trang này
      accountState().then((s) => {
        if (s.status === "pending") location.replace(`/hoan-tat-dang-ky?next=${encodeURIComponent(location.pathname + location.search)}`);
        else goLogin("/thanh-vien/dang-nhap");
      });
    });
  }, [refresh]);
  if (!me) return <>{fallback}</>;
  return <MemberCtx.Provider value={{ me, refresh, setMe }}>{children}</MemberCtx.Provider>;
}
