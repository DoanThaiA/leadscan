"""Tổng hợp dữ liệu kỳ EPC, theo lịch Việt Nam và công thức thí điểm."""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta
from math import ceil

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models_epc import EpcApplication
from app.models_epc_activities import EpcActivity, EpcActivityMember
from app.models_epc_connections import EpcOneToOne, EpcReferral
from app.models_epc_meetings import EpcAttendance, EpcMeeting, EpcMeetingGuest, EpcMeetingRequest
from app.models_epc_members import EpcAccount
from app.models_epc_procurement import EpcProgram, EpcProgramCommitment
from app.models_epc_results import EpcResult
from app.services.events import VN_TZ, now_vn


def period_dates(period: str) -> tuple[date, date]:
    year, half = int(period[:4]), int(period[-1])
    return (date(year, 1, 1), date(year, 7, 1)) if half == 1 else (date(year, 7, 1), date(year + 1, 1, 1))


def current_period() -> str:
    now = now_vn()
    return f"{now.year}-H{1 if now.month <= 6 else 2}"


def color(score: int) -> str:
    return "green" if score >= 70 else "yellow" if score >= 50 else "red" if score >= 30 else "gray"


def _utc(day: date) -> datetime:
    return datetime.combine(day, time(), VN_TZ).astimezone(UTC).replace(tzinfo=None)


def calculate(db: Session, chapter_id: int, period: str) -> dict[int, dict]:
    start, end = period_dates(period)
    lower, upper = _utc(start), _utc(end)
    joined = dict(db.execute(select(EpcAccount.id, EpcApplication.tier)
                .join(EpcApplication, EpcApplication.member_id == EpcAccount.member_id).where(
                    EpcApplication.chapter_id == chapter_id, EpcApplication.status == "approved",
                    EpcApplication.kind == "member", EpcApplication.decided_at < upper,
                ).order_by(EpcApplication.decided_at)).all())
    if not joined:
        return {}
    base_sessions = select(EpcMeeting).where(EpcMeeting.chapter_id == chapter_id, EpcMeeting.status == "published",
                EpcMeeting.kind.in_(("factory", "regular")), EpcMeeting.starts_at >= datetime.combine(start, time()),
                EpcMeeting.starts_at < datetime.combine(end, time()), EpcMeeting.ends_at <= now_vn())
    sessions = list(db.scalars(base_sessions))
    attendance = {(r.account_id, r.meeting_id): r for r in db.scalars(select(EpcAttendance).where(
        EpcAttendance.meeting_id.in_([m.id for m in sessions]), EpcAttendance.account_id.in_(joined)))}
    pause = defaultdict(list)
    for r in db.scalars(select(EpcMeetingRequest).where(EpcMeetingRequest.chapter_id == chapter_id,
        EpcMeetingRequest.status == "approved", EpcMeetingRequest.kind.in_(("seasonal", "special")),
        EpcMeetingRequest.starts_on < end, EpcMeetingRequest.ends_on >= start)):
        pause[r.account_id].append((r.starts_on, r.ends_on))
    since = dict(db.execute(select(EpcAccount.id, EpcApplication.decided_at)
                .join(EpcApplication, EpcApplication.member_id == EpcAccount.member_id).where(
                    EpcAccount.id.in_(joined), EpcApplication.chapter_id == chapter_id,
                    EpcApplication.status == "approved", EpcApplication.kind == "member",
                ).order_by(EpcApplication.decided_at.desc())).all())
    refs, hot, ones, guests, conversions, value_created, chains = (Counter() for _ in range(7))
    for aid, temperature in db.execute(select(EpcReferral.sender_id, EpcReferral.temperature).where(
        EpcReferral.chapter_id == chapter_id, EpcReferral.created_at >= lower, EpcReferral.created_at < upper)):
        refs[aid] += 1
        hot[aid] += int(temperature == "hot")
    for a, b in db.execute(select(EpcOneToOne.proposer_id, EpcOneToOne.partner_id).where(
        EpcOneToOne.chapter_id == chapter_id, EpcOneToOne.status == "completed",
        EpcOneToOne.starts_at >= lower, EpcOneToOne.starts_at < upper)):
        ones[a] += 1
        ones[b] += 1
    checked_guests = db.execute(select(EpcMeetingGuest.inviter_id, EpcMeetingGuest.email).join(EpcMeeting).where(
        EpcMeeting.chapter_id == chapter_id, EpcMeeting.status == "published",
        EpcMeetingGuest.checked_in_at >= lower, EpcMeetingGuest.checked_in_at < upper,
    ).distinct()).all()
    new_emails = set(db.scalars(select(EpcApplication.email).where(
        EpcApplication.chapter_id == chapter_id, EpcApplication.kind == "member", EpcApplication.status == "approved",
        EpcApplication.decided_at >= lower, EpcApplication.decided_at < upper,
    )))
    for aid, email in checked_guests:
        guests[aid] += 1
        conversions[aid] += int(email in new_emails)
    for aid, value in db.execute(select(EpcReferral.sender_id, EpcResult.value).join(EpcResult, EpcResult.referral_id == EpcReferral.id)
        .where(EpcResult.chapter_id == chapter_id, EpcResult.status == "approved", EpcResult.kind.in_(("revenue", "savings")),
               EpcResult.happened_on >= start, EpcResult.happened_on < end)):
        value_created[aid] += value
    ranked = sorted((aid for aid in joined if value_created[aid]), key=lambda n: (-value_created[n], n))
    top = set(ranked[:ceil(len(joined) * .2)])
    for m in sessions:
        if m.kind == "factory" and m.host_id in joined:
            chains[m.host_id] += 1
    training = Counter()
    for aid, kind in db.execute(select(EpcActivityMember.account_id, EpcActivity.kind).join(EpcActivity).where(
        EpcActivity.chapter_id == chapter_id, EpcActivity.published_at.is_not(None),
        EpcActivityMember.completed_at >= lower, EpcActivityMember.completed_at < upper,
    )):
        if kind in ("course", "orientation"):
            training[aid] += 1
        elif kind == "group":
            chains[aid] += 1
    for aid in db.scalars(select(EpcProgramCommitment.account_id).join(EpcProgram).where(
        EpcProgram.chapter_id == chapter_id, EpcProgram.kind == "bulk", EpcProgram.status == "closed",
        EpcProgramCommitment.withdrawn_at.is_(None), EpcProgram.closes_on >= start, EpcProgram.closes_on < end,
    )):
        chains[aid] += 1
    data = {}
    for aid, tier in joined.items():
        if since[aid] is None:
            continue
        start_member = since[aid].replace(tzinfo=UTC).astimezone(VN_TZ).replace(tzinfo=None)
        eligible = [m for m in sessions if m.starts_at >= start_member and not any(
            a <= m.starts_at.date() <= b for a, b in pause[aid])]
        attended, owners, factory_owner = 0.0, 0, False
        for m in eligible:
            r = attendance.get((aid, m.id))
            if not r or not r.checked_in_at:
                continue
            clock_in = r.checked_in_at.replace(tzinfo=UTC).astimezone(VN_TZ).replace(tzinfo=None)
            clock_out = r.checked_out_at.replace(tzinfo=UTC).astimezone(VN_TZ).replace(tzinfo=None) if r.checked_out_at else None
            partial = (r.role == "temporary" or clock_in > m.starts_at + timedelta(minutes=15)
                       or (clock_out and clock_out < m.ends_at - timedelta(minutes=15)))
            attended += .5 if partial else 1
            owners += int(r.role == "owner")
            factory_owner = factory_owner or (m.kind == "factory" and r.role == "owner")
        ratio = attended / len(eligible) if eligible else 0
        self_ratio = owners / len(eligible) if eligible else 0
        points = {
            "attendance": min(20 if tier != "factory" or self_ratio >= .5 else 19, round(ratio * 20)),
            "referrals": min(25 if hot[aid] * 10 >= refs[aid] * 3 else 24, round(refs[aid] * 25 / 12)),
            "one_to_one": min(15, round(ones[aid] * 15 / 12)),
            "guests": min(10 if conversions[aid] else 9, round(guests[aid] * 10 / 3)),
            "value": 15 if aid in top else 8 if value_created[aid] else 0,
            "contribution": min(10, round(chains[aid] * 10 / 3)),
            "training": min(5, round(training[aid] * 5 / 3)),
        }
        data[aid] = {"points": points, "attendance_percent": round(100 * ratio, 1), "owner_attendance_percent": round(100 * self_ratio, 1),
                     "owner_at_factory": factory_owner, "eligible_sessions": len(eligible),
                     "referrals": refs[aid], "one_to_one": ones[aid], "guests": guests[aid], "value_created": value_created[aid],
                     "contributions": chains[aid], "training": training[aid], "formula": "pilot-v2", "score": sum(points.values())}
    return data
