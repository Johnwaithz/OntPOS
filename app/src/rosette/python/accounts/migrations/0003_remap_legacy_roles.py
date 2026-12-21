from django.db import migrations


def remap_legacy_roles(apps, schema_editor):
    """
    Earlier versions of ONTPoS had 5 roles (owner, manager, cashier,
    stock_controller, accountant). This install now uses exactly 3
    (admin, manager, cashier) as requested. Remap anyone created under
    the old scheme so no account is left with an invalid/unknown role:
      owner            -> admin    (had full admin rights before)
      stock_controller -> manager  (closest match: manages stock)
      accountant       -> manager  (closest match: manages records/reports)
    manager/cashier are unchanged. Also re-saves each user so is_staff/
    is_superuser get derived correctly by User.save().
    """
    User = apps.get_model("accounts", "User")
    remap = {"owner": "admin", "stock_controller": "manager", "accountant": "manager"}
    for old_role, new_role in remap.items():
        User.objects.filter(role=old_role).update(role=new_role)

    # Re-derive is_staff/is_superuser for every user now that roles are
    # normalized (historical model's save() may not carry the custom
    # logic, so do it explicitly here for the migration's own data).
    for user in User.objects.all():
        if user.role == "admin":
            User.objects.filter(pk=user.pk).update(is_staff=True, is_superuser=True)
        elif user.role == "manager":
            User.objects.filter(pk=user.pk).update(is_staff=True, is_superuser=False)
        else:
            User.objects.filter(pk=user.pk).update(is_staff=False, is_superuser=False)


def noop_reverse(apps, schema_editor):
    pass  # legacy roles aren't worth restoring on reverse


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_alter_user_managers_alter_user_role"),
    ]

    operations = [
        migrations.RunPython(remap_legacy_roles, noop_reverse),
    ]
