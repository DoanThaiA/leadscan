"""API backend LeadScan (landing/admin giao diện do Next.js trong web/ phục vụ).

Chạy dev:   uv run uvicorn app.main:app --reload
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.routes import admin, articles, admin_commerce, admin_enrich, admin_enrich_docs, admin_enrich_ops, admin_enrich_ops5, admin_enrich_people, admin_jobs, admin_partner_payouts, admin_partner_reports, admin_partner_submissions, admin_partners, admin_pricing, admin_promos, careers, mcv, member, member_crm, partner, partner_mcp, payments, public, public_opportunities, public_promos, registration_webhook
from app.routes import admin_inbound_emails, admin_opp_mail, gmail_webhook, zalo_webhook
from app.routes import admin_club, admin_event_photos, admin_events, event_photos, events
from app.routes import admin_mcp
from app.routes import epc, epc_activities, epc_connections, epc_governance, epc_meetings, epc_members, epc_pages, epc_programs, epc_results
from app.routes import assistant
from app.routes import training
from app.routes import tlc
from app.routes import site_pages
from app.routes import newsletter, resource_ai, resource_stats, resources, tools
from app.routes import auth as auth_routes

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="LeadScan B2B", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(public.router)
app.include_router(registration_webhook.router)
app.include_router(gmail_webhook.router)
app.include_router(zalo_webhook.router)
app.include_router(admin_inbound_emails.router)
app.include_router(admin_opp_mail.router)
app.include_router(public_opportunities.router)
app.include_router(public_promos.router)
app.include_router(admin.router)
app.include_router(admin_commerce.router)
app.include_router(admin_pricing.router)
app.include_router(admin_promos.router)
app.include_router(admin_enrich.router)
app.include_router(admin_enrich_ops.router)
app.include_router(admin_enrich_docs.router)
app.include_router(admin_enrich_people.router)
app.include_router(admin_enrich_ops5.router)
app.include_router(admin_jobs.router)
app.include_router(careers.router)
app.include_router(admin_events.router)
app.include_router(admin_event_photos.router)
app.include_router(admin_club.router)
app.include_router(event_photos.public)  # /api/events/{slug}/photos — trước events.router
app.include_router(events.router)
app.include_router(articles.public)
app.include_router(articles.admin)
app.include_router(articles.sections_admin)
app.include_router(training.public)
app.include_router(training.admin)
app.include_router(training.survey_admin)
app.include_router(tlc.public)
app.include_router(tlc.admin)
app.include_router(site_pages.public)  # trang nội dung sửa trên quản trị: /api/pages/mo-hinh
app.include_router(site_pages.admin)
app.include_router(resources.public)  # thư viện tài nguyên /tai-nguyen
app.include_router(resources.member)
app.include_router(resources.admin)
app.include_router(resources.tags_admin)
app.include_router(resources.people_admin)
app.include_router(resources.unlocks_admin)
app.include_router(resource_ai.admin)  # AI soạn playbook (M3)
app.include_router(resource_ai.queue)
app.include_router(tools.router)  # công cụ miễn phí /cong-cu
app.include_router(resource_stats.public)  # đo phễu thư viện / công cụ
app.include_router(resource_stats.admin)
app.include_router(newsletter.public)  # bản tin tuần
app.include_router(newsletter.admin)
app.include_router(epc.public)  # website CLB EPC: biểu phí, ghế phân ngành, đơn gia nhập
app.include_router(epc.admin)
app.include_router(epc_pages.public)  # CMS website EPC
app.include_router(epc_pages.admin)
app.include_router(epc_members.member)
app.include_router(epc_members.admin)
app.include_router(epc_members.public)
app.include_router(epc_meetings.member)
app.include_router(epc_meetings.admin)
app.include_router(epc_meetings.public)
app.include_router(epc_connections.member)
app.include_router(epc_connections.admin)
app.include_router(epc_connections.public)
app.include_router(epc_results.member)
app.include_router(epc_results.admin)
app.include_router(epc_results.public)
app.include_router(epc_programs.member)
app.include_router(epc_programs.admin)
app.include_router(epc_programs.public)
app.include_router(epc_activities.member)
app.include_router(epc_activities.admin)
app.include_router(epc_activities.public)
app.include_router(epc_governance.member)
app.include_router(epc_governance.admin)
app.include_router(member.router)
app.include_router(auth_routes.router)  # tài khoản dùng chung: /api/auth/* (đăng ký, đăng nhập, Google, OTP, mật khẩu), /api/onboarding/*
app.include_router(member_crm.router)
app.include_router(partner.router)
app.include_router(partner_mcp.portal)
app.include_router(partner_mcp.router)
app.include_router(admin_mcp.portal)  # MCP quản trị: khoá ở /api/admin/mcp, máy chủ ở /api/mcp-admin (tách khỏi MCP đối tác)
app.include_router(admin_mcp.router)
app.include_router(admin_partners.router)
app.include_router(admin_partners.settings_router)
app.include_router(admin_partner_submissions.router)
app.include_router(admin_partner_payouts.router)
app.include_router(admin_partner_payouts.batches)
app.include_router(admin_partner_reports.router)
app.include_router(payments.router)
app.include_router(mcv.router)
app.include_router(assistant.public)
app.include_router(assistant.member)
app.include_router(assistant.partner)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    """Lỗi dữ liệu → {"detail": ..., "fields": {tên_trường: thông báo}} để form hiển thị cạnh từng ô."""
    fields: dict[str, str] = {}
    for err in exc.errors():
        loc = [str(x) for x in err.get("loc", []) if x not in ("body", "query", "path")]
        msg = str(err.get("msg", "Không hợp lệ")).removeprefix("Value error, ")
        fields.setdefault(".".join(loc) or "_", msg)
    return JSONResponse({"detail": "Vui lòng kiểm tra lại thông tin.", "fields": fields}, status_code=422)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    if request.url.path.startswith(("/api/admin", "/api/member", "/api/partner")):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp
