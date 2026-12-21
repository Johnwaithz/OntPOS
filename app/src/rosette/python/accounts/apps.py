from django.apps import AppConfig
from django.db.models.signals import post_migrate, post_save


class AccountsConfig(AppConfig):
    name = 'accounts'

    def ready(self):
        from .permissions import sync_manager_group, ensure_user_in_correct_group

        # Deliberately no `sender=` filter: Django dispatches post_migrate
        # once per installed app, in registry order, and each app's own
        # Permission rows are only created at ITS broadcast. Scoping this to
        # sender=self (accounts) meant it fired before later apps like
        # inventory/purchases/sales had created their permissions yet, so
        # the Managers group ended up with only accounts' permissions. Firing
        # on every app's broadcast means the final call (for the
        # last-loaded app) sees the complete, final permission set —
        # group.permissions.set() overwrites rather than appends, so the
        # earlier partial calls are harmless.
        post_migrate.connect(sync_manager_group, dispatch_uid="sync_manager_group")

        def _on_user_saved(sender, instance, created, **kwargs):
            # Avoid recursion: ensure_user_in_correct_group only touches M2M
            # (groups), never calls instance.save(), so this is safe.
            ensure_user_in_correct_group(instance)

        post_save.connect(_on_user_saved, sender="accounts.User", dispatch_uid="sync_user_manager_group")
