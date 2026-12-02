"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import AuthCard from "@/components/auth/AuthCard";
import SignupForm from "@/components/auth/SignupForm";
import { type Role, SIGNUP_STEPS, safeNext } from "@/lib/account";



/** Đăng ký bước 1: tạo tài khoản. ?vai-tro=thanh-vien|doi-tac (chọn sẵn ở bước Hồ sơ), ?next= trang quay lại. */
function Signup() {
  const params = useSearchParams();
  const v = params.get("vai-tro");
  const role: Role | undefined = v === "thanh-vien" || v === "doi-tac" ? v : undefined;
  const sub =
    role === "doi-tac" ? "Đăng cơ hội B2B bạn biết, nhận thưởng khi cơ hội được xác minh"
      : role === "thanh-vien" ? "Doanh nghiệp tìm khách hàng đang có nhu cầu mua"
        : "Một tài khoản cho cổng thành viên và cổng đối tác";
  return (
    <AuthCard title="Tạo tài khoản LeadScan" sub={sub} steps={[SIGNUP_STEPS, 0]}>
      <SignupForm variant="card" role={role} next={safeNext(params.get("next")) || undefined} />
    </AuthCard>
  );
}

export default function SignupPage() {
  return (
    <Suspense>
      <Signup />
    </Suspense>
  );
}
