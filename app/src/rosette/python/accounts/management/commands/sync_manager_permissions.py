from django.core.management.base import BaseCommand
from accounts.permissions import sync_manager_group


class Command(BaseCommand):
    help = ("Rebuilds the 'Managers' permission group (add/change/view on all "
            "Rosette Baking Accessories models, never delete). Runs automatically after every "
            "`migrate`, but can be run manually if permissions ever look stale.")

    def handle(self, *args, **options):
        sync_manager_group()
        from django.contrib.auth.models import Group
        count = Group.objects.get(name="Managers").permissions.count()
        self.stdout.write(self.style.SUCCESS(f"Managers group synced — {count} permissions granted."))
