from fastapi import FastAPI

from app.api.routes.auth import router as auth_router
from app.api.routes.staff import router as staff_router
from app.api.routes.admin import router as admin_router
from app.api.routes.reports import router as reports_router
from app.api.routes.members import router as members_router
from app.api.routes.membership_plans import router as membership_plans_router
from app.api.routes.member_memberships import router as member_memberships_router
from app.api.routes.payments import router as payments_router
from app.api.routes.attendance import router as attendance_router
from app.api.routes.expenses import router as expenses_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.audit_logs import router as audit_logs_router
from app.api.routes.trainer_onboarding import router as trainer_onboarding_router


app = FastAPI(
    title="GymOS API",
    description="Multi-tenant Gym Management SaaS",
    version="1.0.0",
)

app.include_router(auth_router)
app.include_router(staff_router)
app.include_router(admin_router)
app.include_router(reports_router)
app.include_router(members_router)
app.include_router(membership_plans_router)
app.include_router(member_memberships_router)
app.include_router(payments_router)
app.include_router(attendance_router)
app.include_router(expenses_router)
app.include_router(notifications_router)
app.include_router(audit_logs_router)
app.include_router(trainer_onboarding_router)


@app.get("/")
def root():
    return {
        "message": "Welcome to GymOS API",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


