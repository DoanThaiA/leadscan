"""Ai thấy gì trong thư viện — một chỗ quyết định, máy chủ cắt nội dung TRƯỚC khi trả API (không che bằng giao diện).

  Miễn phí   : ai cũng xem toàn bộ; tải tệp cần đăng nhập (tài khoản LeadScan bất kỳ).
  Trả điểm   : ai cũng xem thẻ, tóm tắt, ý chính và `preview_lessons` bài học đầu; phần còn lại (bài học, con số,
               khi nào không áp dụng, tải tệp) chỉ doanh nghiệp đã mở khoá bằng điểm (app/resources/unlock.py).
"""

from dataclasses import dataclass, field

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import accounts
from app.models import MemberUser
from app.models_auth import User
from app.models_resources import Resource, ResourceUnlock


@dataclass
class Viewer:
    user: User | None = None
    member: MemberUser | None = None  # hồ sơ thành viên còn dùng được
    unlocked: set[int] = field(default_factory=set)  # id tài liệu doanh nghiệp đã mở khoá (chưa hoàn điểm)

    def can_read(self, r: Resource) -> bool:
        return r.access == "free" or r.id in self.unlocked


def viewer(request: Request, db: Session, resource_ids: list[int] | None = None) -> Viewer:
    """Người đang xem (có thể chưa đăng nhập). resource_ids: chỉ tra trạng thái mở khoá của các tài liệu này."""
    u = accounts.session_user(request, db)
    m = u.member if u else None
    v = Viewer(user=u, member=m if accounts.member_usable(m) else None)
    if v.member and resource_ids:
        v.unlocked = set(db.scalars(select(ResourceUnlock.resource_id).where(
            ResourceUnlock.company_id == v.member.company_id, ResourceUnlock.resource_id.in_(resource_ids),
            ResourceUnlock.refunded_at.is_(None),
        )))
    return v


def cut_content(r: Resource, full: bool) -> dict:
    """Nội dung trang chi tiết theo quyền + tổng số mục (để giao diện ghi "còn 6 bài học")."""
    c = r.content or {}
    lessons, numbers, caveats = c.get("lessons") or [], c.get("numbers") or [], c.get("caveats") or []
    totals = {"lessons_total": len(lessons), "numbers_total": len(numbers), "caveats_total": len(caveats)}
    if full:
        return {"takeaways": c.get("takeaways") or [], "lessons": lessons, "numbers": numbers, "caveats": caveats, **totals}
    return {"takeaways": c.get("takeaways") or [], "lessons": lessons[: r.preview_lessons], "numbers": [], "caveats": [], **totals}
