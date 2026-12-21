"""First-run setup page: create the business, its first branch and the admin account."""
from html import escape

from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import transaction
from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect
from django.views.decorators.http import require_http_methods

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name} setup</title>
<style>
 body{{margin:0;font-family:system-ui,Roboto,sans-serif;background:{primary};color:#1E1B29}}
 .wrap{{max-width:460px;margin:0 auto;padding:24px 18px}}
 h1{{color:{accent};margin:8px 0 2px;font-size:28px}}
 p.sub{{color:#fff;opacity:.85;margin:0 0 18px}}
 form{{background:#fff;border-radius:14px;padding:18px}}
 label{{display:block;font-weight:600;margin:12px 0 4px;font-size:14px}}
 input[type=text],input[type=password],input[type=email]{{width:100%;box-sizing:border-box;padding:12px;border:1px solid #cfc9e4;border-radius:8px;font-size:16px}}
 .err{{background:#ffe3e3;color:#a30000;padding:10px;border-radius:8px;margin-bottom:8px;font-size:14px}}
 .chk{{display:flex;gap:10px;align-items:flex-start;margin-top:16px;font-size:14px}}
 .chk small{{display:block;color:#7a2d00}}
 button{{width:100%;margin-top:18px;padding:14px;border:0;border-radius:10px;background:{accent};color:#000;font-size:17px;font-weight:700}}
 .hint{{font-size:12px;color:#6B6580;margin-top:4px}}
</style></head><body><div class="wrap">
<h1>{name}</h1><p class="sub">Welcome! Set up your shop to get started.</p>
<form method="post" autocomplete="off">
<input type="hidden" name="csrfmiddlewaretoken" value="{csrf}">
{errors}
<label for="b">Business / shop name</label>
<input id="b" type="text" name="business" value="{business}" required>
<label for="u">Admin username</label>
<input id="u" type="text" name="username" value="{username}" required autocapitalize="none">
<label for="p1">Admin password</label>
<input id="p1" type="password" name="password1" required>
<div class="hint">At least 8 characters; not too common or all digits.</div>
<label for="p2">Repeat password</label>
<input id="p2" type="password" name="password2" required>
<label class="chk"><input type="checkbox" name="demo" value="1" {demo_checked}>
<span>Load sample products and sales (for trying things out)
<small>Adds demo users with a publicly known password (demo12345). Do not use on a real shop.</small></span></label>
<button type="submit">Create shop &amp; sign in</button>
</form></div></body></html>"""


def _render(request, errors=(), business="", username="admin", demo=False):
    b = settings.ANDROID_BRAND
    err_html = "".join(f'<div class="err">{escape(e)}</div>' for e in errors)
    return HttpResponse(PAGE.format(
        name=escape(b["name"]), primary=b["primary"], accent=b["accent"],
        csrf=get_token(request), errors=err_html, business=escape(business),
        username=escape(username), demo_checked="checked" if demo else ""))


@require_http_methods(["GET", "POST"])
def setup(request):
    from accounts.models import Branch, User

    if User.objects.exists():
        return redirect("/")
    if request.method == "GET":
        return _render(request)

    business = request.POST.get("business", "").strip()
    username = request.POST.get("username", "").strip()
    p1, p2 = request.POST.get("password1", ""), request.POST.get("password2", "")
    demo = request.POST.get("demo") == "1"

    errors = []
    if not business:
        errors.append("Please enter your shop name.")
    if not username:
        errors.append("Please choose an admin username.")
    if p1 != p2:
        errors.append("The two passwords do not match.")
    elif p1:
        try:
            validate_password(p1)
        except ValidationError as exc:
            errors.extend(exc.messages)
    else:
        errors.append("Please choose a password.")
    if errors:
        return _render(request, errors, business, username or "admin", demo)

    with transaction.atomic():
        branch = Branch.objects.create(name=business, code="MAIN")
        user = User.objects.create_superuser(
            username, None, p1, branch=branch, can_access_all_branches=True)
    if demo:
        call_command("seed_demo_data", "--days", "14", "--sales-per-day", "4", verbosity=0)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("/")
