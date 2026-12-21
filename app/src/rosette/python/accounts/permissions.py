"""
Managers have is_staff=True (see accounts.models.User.save) so they can log
into /admin/, but Django's admin still checks real model-level permissions
for every add/change/view action — is_staff alone doesn't grant any of
those. Without this, Managers could log in and immediately hit a 403 on
almost everything, unable to do the "add/remove stock and other management
duties" they're supposed to have full access to.

This module keeps a "Managers" Group populated with every add/change/view
permission across our own apps (never delete — that stays Admin-only via
RoleBasedDeleteMixin) and is re-synced automatically after every `migrate`,
so newly added models/apps are picked up without a manual step.
"""
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

MANAGER_GROUP_NAME = "Managers"

# Our own apps only — deliberately excludes django.contrib.admin/auth/
# sessions/contenttypes internals, which Managers have no business editing.
LOCAL_APPS = [
    "accounts", "inventory", "customers", "purchases",
    "sales", "invoicing", "notifications",
]


def sync_manager_group(**kwargs):
    """Idempotent — safe to call on every post_migrate."""
    group, _ = Group.objects.get_or_create(name=MANAGER_GROUP_NAME)

    permissions = Permission.objects.filter(
        content_type__app_label__in=LOCAL_APPS,
        codename__regex=r"^(add|change|view)_",
    )
    group.permissions.set(permissions)


def ensure_user_in_correct_group(user):
    """Called from the post_save signal — keeps group membership in sync
    with the user's role without needing a manual admin step."""
    group, _ = Group.objects.get_or_create(name=MANAGER_GROUP_NAME)
    if user.role == "manager":
        user.groups.add(group)
    else:
        user.groups.remove(group)
