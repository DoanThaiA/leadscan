"""Lượt dùng AI miễn phí mỗi 24 giờ (Hỏi AI trên trang tài liệu, công cụ AI viết email): khách tính theo IP, đã đăng nhập theo tài khoản."""

from dataclasses import dataclass
from datetime import timedelta

from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.models import RateHit
from app.models_auth import User
from app.security import client_ip, sha256

DAY = timedelta(days=1)


@dataclass(frozen=True)
class Quota:
    key: str
    limit: int
    logged_in: bool

    def _used(self, db: Session) -> int:
        return db.scalar(select(func.count()).select_from(RateHit).where(RateHit.key == self.key, RateHit.created_at > utcnow() - DAY)) or 0

    def left(self, db: Session) -> int:
        return max(0, self.limit - self._used(db))

    def take(self, db: Session, message: str) -> tuple[int, int]:
        """Giữ 1 lượt → (số lượt còn lại, mã lượt để trả lại). Hết lượt → 429.
        Ghi lượt (commit) rồi mới đếm: 2 yêu cầu cùng lúc không cùng lọt qua khi chỉ còn 1 lượt (lúc tranh chấp có thể cùng bị từ chối — an toàn)."""
        hit = RateHit(key=self.key)
        db.add(hit)
        db.commit()
        used = self._used(db)
        if used > self.limit:
            self.give_back(db, hit.id)
            raise HTTPException(429, message)
        return self.limit - used, hit.id

    def give_back(self, db: Session, hit_id: int) -> None:
        """Trả lại đúng lượt đã giữ (AI lỗi / vượt hạn mức)."""
        db.execute(delete(RateHit).where(RateHit.id == hit_id, RateHit.key == self.key))
        db.commit()


def quota(request: Request, user: User | None, scope: str, per_user: int, per_ip: int) -> Quota:
    if user:
        return Quota(f"{scope}:u:{user.id}", per_user, True)
    return Quota(f"{scope}:ip:{sha256(client_ip(request, get_settings()))[:32]}", per_ip, False)
