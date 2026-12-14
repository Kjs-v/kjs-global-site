"""Staff accounts, split out of app.services.auth_service.

- approvals: the sign-up lists, approve, reject, change permissions
- staff: the User Creation Form (create / edit an account), "reporting to" checks
- profile: the person's own profile, profile-photo file rules
- _common: helpers shared with auth_service (the approvals bell link, switching a login off in Firebase)
- app.services.auth_service: sign-up, login, logout, password change, switching an account on / off,
  check_can_manage, ensure_admin (they stay there: tests patch _claims and set_status by that name)
"""

# Importing this registers the profile-photo file rules (profile): any import of app.services.auth.<x> runs this
# first (and auth_service imports _common, so importing auth_service does too, as before the split).
from app.services.auth import profile  # noqa: F401
