"""
Permission checks: who is a Customer, Staff or Admin.

Use these as FastAPI dependencies on any route:

    from app.api.permissions import require_admin, require_staff, require_customer, require_roles

    @router.post("/services")
    def create_service(user: Profile = Depends(require_admin)): ...

    @router.post("/queues/{service_id}/call-next")
    def call_next(service_id: UUID, user: Profile = Depends(require_staff)): ...

    @router.post("/tickets")
    def join_queue(user: Profile = Depends(require_customer)): ...

The dependency returns the logged-in user, so the route can use it.
  - No / bad / expired token  -> 401 (handled by get_current_user)
  - Logged in but wrong role  -> 403 {"detail": {"code": "FORBIDDEN", ...}}
"""

from fastapi import Depends

from app.api.deps import get_current_user
from app.core.errors import api_error
from app.models.profile import Profile, UserRole


def require_roles(*allowed_roles: UserRole):
    """Allow only users whose role is in allowed_roles, e.g. require_roles(UserRole.STAFF, UserRole.ADMIN)."""
    if not allowed_roles:
        raise ValueError("require_roles() needs at least one role")

    def checker(user: Profile = Depends(get_current_user)) -> Profile:
        if user.role not in allowed_roles:
            raise api_error(403, "FORBIDDEN", "You do not have permission to perform this action.")
        return user

    return checker


# Ready-made checks for the three QueueLess roles
require_customer = require_roles(UserRole.CUSTOMER)
require_staff = require_roles(UserRole.STAFF, UserRole.ADMIN)  # admins can also run queues
require_admin = require_roles(UserRole.ADMIN)
