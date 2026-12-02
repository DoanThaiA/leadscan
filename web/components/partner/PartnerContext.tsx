"use client";

import { useRouter } from "next/navigation";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";

import { fetchMe, here, loginUrl, startUrl, verifyUrl } from "@/lib/account";
import { isUnauthorized } from "@/lib/api";
import { papi, type PartnerMe, type RewardConfig } from "@/lib/partner/api";
import { type Reward, rewardFrom } from "@/lib/partner/content";

interface Ctx {
  me: PartnerMe;
  reward: Reward;
  refresh: () => Promise<void>;
}

const PartnerCtx = createContext<Ctx | null>(null);

export function usePartner(): Ctx {
  const v = useContext(PartnerCtx);
  if (!v) throw new Error("usePartner phải nằm trong PartnerProvider");
  return v;
}

/** Tải đối tác đang đăng nhập + mức thưởng đang áp dụng. Chưa xác thực email → chuyển sang bước nhập OTP. */
export function PartnerProvider({ children, fallback }: { children: ReactNode; fallback: ReactNode }) {
  const router = useRouter();
  const [me, setMe] = useState<PartnerMe | null>(null);
  const [reward, setReward] = useState<Reward>(rewardFrom(null));
  const refresh = useCallback(async () => {
    setMe(await papi.get<PartnerMe>("/auth/me"));
  }, []);
  useEffect(() => {
    // Không vào được cổng → đưa tới đúng bước rồi quay lại đúng trang này:
    // chưa đăng nhập → /dang-nhap; chưa có hồ sơ đối tác → /bat-dau; hồ sơ bị khoá → /dang-nhap?loi=khoa
    refresh().catch((e) => {
      if (!isUnauthorized(e)) return;
      fetchMe(true).then((s) => {
        if (!s.user) location.replace(loginUrl(here()));
        else if (!s.partner) location.replace(startUrl("doi-tac", here()));
        else location.replace("/dang-nhap?loi=khoa");
      });
    });
    papi.get<RewardConfig>("/reward-config").then((c) => setReward(rewardFrom(c)), () => {});
  }, [refresh]);
  useEffect(() => {
    if (me && !me.email_verified) router.replace(verifyUrl(here())); // kích hoạt đối tác = xác thực email
  }, [me, router]);
  if (!me || !me.email_verified) return <>{fallback}</>;
  return <PartnerCtx.Provider value={{ me, reward, refresh }}>{children}</PartnerCtx.Provider>;
}
