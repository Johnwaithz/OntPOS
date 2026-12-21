"""
Shared Django-admin mixins enforcing Rosette Baking Accessories's role model:

  - Cashiers never reach the admin site at all (is_staff=False).
  - Managers get full add/change/view access to back-office models but
    can never delete anything — apply RoleBasedDeleteMixin to every
    ModelAdmin (and inline) that Managers can reach.
  - Admins (is_superuser=True) are unrestricted, as Django intends.
"""


class RoleBasedDeleteMixin:
    """Only Admins (role=admin / is_superuser) may delete records."""

    def has_delete_permission(self, request, obj=None):
        user = request.user
        if not user.is_authenticated:
            return False
        return bool(getattr(user, "can_delete_records", user.is_superuser))
