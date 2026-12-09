"""Báo cáo nhu cầu B2B dựng từ chính dữ liệu cơ hội đã đăng trên LeadScan (không có số liệu nào gõ tay).

build(db) → dict đúng cấu trúc ResourceIn (loại "report", miễn phí) để lệnh `python -m app.cli import-resources --demand-report`
tạo / cập nhật tài liệu. Slug theo tháng chạy: chạy lại trong tháng thì cập nhật số liệu, sang tháng mới thì ra số báo cáo mới.
"""

from collections import Counter
from datetime import timedelta
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Opportunity

VN = timedelta(hours=7)
TOP = 5
SAMPLES = 4


def _share(n: int, total: int) -> str:
    return f"{round(100 * n / total)}%" if total else "0%"


def _vnd(n: float) -> str:
    return f"{int(n):,}".replace(",", ".") + " đ"


def _top(counter: Counter, n: int = TOP) -> list[tuple[str, int]]:
    return [(k, v) for k, v in counter.most_common() if k][:n]


def build(db: Session, days: int = 90) -> tuple[dict, int]:
    """→ (tài liệu dạng ResourceIn, số cơ hội dùng để tính). Cơ hội: đã đăng (published_at) trong `days` ngày gần nhất, trừ bản nháp."""
    now = utcnow()
    rows = list(db.scalars(select(Opportunity).where(
        Opportunity.published_at.is_not(None), Opportunity.published_at >= now - timedelta(days=days), Opportunity.status != "draft",
    ).order_by(Opportunity.published_at.desc())))
    total = len(rows)
    today = (now + VN).date()
    since = (now + VN - timedelta(days=days)).date()
    period = f"{since:%d/%m/%Y} – {today:%d/%m/%Y}"

    industries = Counter(o.industry.strip() for o in rows)
    provinces = Counter(o.province.strip() for o in rows)
    regions = Counter(o.region.strip() for o in rows)
    top_ind, top_prov, top_reg = _top(industries), _top(provinces), _top(regions, 3)
    prices = [o.price for o in rows if o.price]

    takeaways = [{"text": f"{total} cơ hội kinh doanh đã xác minh được đăng trên LeadScan trong {days} ngày ({period})."}]
    if top_ind:
        k, v = top_ind[0]
        takeaways.append({"text": f"Ngành có nhiều nhu cầu nhất: {k} với {v} cơ hội ({_share(v, total)})."})
    if len(top_ind) > 1:
        takeaways.append({"text": "Các ngành tiếp theo: " + ", ".join(f"{k} ({v})" for k, v in top_ind[1:]) + "."})
    busy = [(k, v) for k, v in top_prov[:3] if v >= 2]  # tỉnh chỉ 1 cơ hội chưa nói lên điều gì
    if busy:
        takeaways.append({"text": "Nơi phát sinh nhu cầu nhiều nhất: " + ", ".join(f"{k} ({v})" for k, v in busy) + "."})
    if top_reg:
        takeaways.append({"text": "Theo vùng: " + ", ".join(f"{k} {_share(v, total)}" for k, v in top_reg) + "."})

    numbers = [{"value": f"{total} cơ hội", "label": f"đăng trên LeadScan trong {days} ngày ({period})"}]
    numbers += [{"value": f"{v} cơ hội", "label": f"ngành {k} ({_share(v, total)} tổng số)"} for k, v in top_ind[:3]]
    numbers += [{"value": _share(v, total), "label": f"cơ hội thuộc phạm vi: {k}"} for k, v in top_reg]
    if prices:
        numbers.append({"value": _vnd(median(prices)), "label": "giá phiếu cơ hội ở mức giữa (trung vị)"})

    lessons = []
    for k, v in top_ind[:3]:
        samples = [o for o in rows if o.industry.strip() == k and o.status == "published"][:SAMPLES]  # chỉ nêu cơ hội đang hiện công khai
        where = Counter(o.province.strip() for o in rows if o.industry.strip() == k)
        lessons.append({
            "title": f"Ngành {k}: {v} cơ hội",
            "body": f"Ngành {k} chiếm {_share(v, total)} số cơ hội trong kỳ"
                    + (f", nhiều nhất ở {', '.join(p for p, _ in _top(where, 3))}" if _top(where, 3) else "")
                    + (". Một số nhu cầu tiêu biểu đang mở:" if samples else "."),
            "steps": [o.title[:200] + (f" — {o.province}" if o.province and o.province not in o.title else "") for o in samples],
            "apply": f"Nếu bạn cung cấp cho ngành {k}: xem các cơ hội đang mở tại /co-hoi, đọc kỹ phiếu trước khi mua và liên hệ người mua "
                     "trong 24 giờ (xem cẩm nang \"Playbook 7 ngày: từ phiếu cơ hội đến đơn hàng đầu tiên\").",
        })

    summary = (
        f"Báo cáo tổng hợp {total} cơ hội kinh doanh B2B đã xác minh được đăng trên LeadScan trong {days} ngày, từ {period}: "
        "ngành nào đang cần mua nhiều, nhu cầu tập trung ở đâu, giá phiếu cơ hội ở mức nào.\n\n"
        "Toàn bộ số liệu được máy tính trực tiếp từ dữ liệu cơ hội trên sàn tại thời điểm lập báo cáo, không có số liệu ước đoán. "
        "Báo cáo cập nhật hàng tháng."
    )
    doc = {
        "title": f"Báo cáo nhu cầu B2B trên LeadScan tháng {today:%m/%Y}",
        "slug": f"bao-cao-nhu-cau-b2b-{today:%Y-%m}",
        "kind": "report",
        "seo_title": f"Nhu cầu mua hàng B2B tại Việt Nam tháng {today:%m/%Y}: ngành, khu vực, giá phiếu",
        "subtitle": f"{total} cơ hội đã xác minh trong {days} ngày: ngành đang cần mua nhiều nhất, nơi phát sinh nhu cầu và giá phiếu cơ hội.",
        "summary": summary,
        "company_name": "LeadScan",
        "access": "free",
        "content": {
            "takeaways": takeaways,
            "lessons": lessons,
            "numbers": numbers[:20],
            "caveats": [
                "Chỉ tính cơ hội đăng trên LeadScan, không đại diện cho toàn bộ thị trường",
                f"Số liệu chốt ngày {today:%d/%m/%Y}; cơ hội đăng sau ngày này không có trong báo cáo",
                "Một cơ hội có thể thuộc nhiều nhu cầu nhỏ; báo cáo xếp theo ngành chính ghi trên phiếu",
            ],
        },
    }
    return doc, total
