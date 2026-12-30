from enum import Enum

from fastapi import Depends, HTTPException, status

from app.core.dependencies import get_current_user, get_platform_current_user


class GymRole(str, Enum):
    OWNER = "owner"
    MANAGER = "manager"
    RECEPTIONIST = "receptionist"
    TRAINER = "trainer"


class Permission(str, Enum):
    # Staff management
    STAFF_READ = "staff:read"
    STAFF_CREATE = "staff:create"
    STAFF_UPDATE = "staff:update"

    # Members & attendance
    MEMBERS_READ = "members:read"
    MEMBERS_WRITE = "members:write"
    MEMBERS_DEACTIVATE = "members:deactivate"
    ATTENDANCE_READ = "attendance:read"
    ATTENDANCE_MANAGE = "attendance:manage"

    # Plans & memberships
    PLANS_READ = "plans:read"
    PLANS_MANAGE = "plans:manage"
    MEMBERSHIPS_READ = "memberships:read"
    MEMBERSHIPS_CREATE = "memberships:create"
    MEMBERSHIPS_MANAGE = "memberships:manage"

    # Payments & financial reports
    PAYMENTS_READ = "payments:read"
    PAYMENTS_CREATE = "payments:create"
    PAYMENTS_UPDATE_OPERATIONAL = "payments:update_operational"
    PAYMENTS_UPDATE_FINANCIAL = "payments:update_financial"
    PAYMENTS_REFUND = "payments:refund"
    FINANCIAL_REPORTS_UNRESTRICTED = "reports:financial_unrestricted"

    # Expenses
    EXPENSES_READ = "expenses:read"
    EXPENSES_CREATE = "expenses:create"
    EXPENSES_UPDATE = "expenses:update"
    EXPENSES_APPROVE = "expenses:approve"
    EXPENSES_DELETE = "expenses:delete"

    # Notifications & audit logs
    NOTIFICATIONS_CREATE = "notifications:create"
    AUDIT_LOGS_READ = "audit_logs:read"


ROLE_PERMISSIONS: dict[str, set[Permission]] = {
    GymRole.OWNER.value: set(Permission),
    GymRole.MANAGER.value: {
        Permission.MEMBERS_READ,
        Permission.MEMBERS_WRITE,
        Permission.MEMBERS_DEACTIVATE,
        Permission.ATTENDANCE_MANAGE,
        Permission.PLANS_READ,
        Permission.PLANS_MANAGE,
        Permission.MEMBERSHIPS_READ,
        Permission.MEMBERSHIPS_CREATE,
        Permission.MEMBERSHIPS_MANAGE,
        Permission.PAYMENTS_READ,
        Permission.PAYMENTS_CREATE,
        Permission.PAYMENTS_UPDATE_OPERATIONAL,
        Permission.EXPENSES_READ,
        Permission.EXPENSES_CREATE,
        Permission.EXPENSES_UPDATE,
        Permission.NOTIFICATIONS_CREATE,
    },
    GymRole.RECEPTIONIST.value: {
        Permission.MEMBERS_READ,
        Permission.MEMBERS_WRITE,
        Permission.ATTENDANCE_MANAGE,
        Permission.PLANS_READ,
        Permission.MEMBERSHIPS_READ,
        Permission.MEMBERSHIPS_CREATE,
        Permission.PAYMENTS_READ,
        Permission.PAYMENTS_CREATE,
    },
    GymRole.TRAINER.value: {
        Permission.MEMBERS_READ,
        Permission.MEMBERSHIPS_READ,
        Permission.ATTENDANCE_READ,
    },
}


def has_permission(role: str, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


def require_roles(*allowed_roles: str):
    def role_checker(
        current_user: dict = Depends(get_current_user),
    ):
        if current_user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to access this resource",
            )

        return current_user

    return role_checker


def require_permissions(*required_permissions: Permission):
    def permission_checker(
        current_user: dict = Depends(get_current_user),
    ):
        role = current_user.get("role", "")
        granted = ROLE_PERMISSIONS.get(role, set())
        if not all(perm in granted for perm in required_permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to perform this action",
            )

        return current_user

    return permission_checker



def require_any_permissions(*required_permissions: Permission):
    def permission_checker(
        current_user: dict = Depends(get_current_user),
    ):
        role = current_user.get("role", "")
        granted = ROLE_PERMISSIONS.get(role, set())
        if not any(perm in granted for perm in required_permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to access this resource",
            )
        return current_user

    return permission_checker

def require_super_admin(
    current_user: dict = Depends(get_platform_current_user),
):
    if (
        current_user.get("auth_scope") != "platform"
        or current_user.get("gym_id") is not None
        or current_user.get("is_super_admin") is not True
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin privileges required",
        )

    return current_user
