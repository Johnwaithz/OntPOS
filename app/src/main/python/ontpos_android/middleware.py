from django.shortcuts import redirect

_setup_done = False
_ALLOWED_PREFIXES = ("/setup/", "/static/", "/media/")


class SetupRequiredMiddleware:
    """Until the first admin account exists, send every page to /setup/."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        global _setup_done
        if not _setup_done:
            from accounts.models import User
            if User.objects.exists():
                _setup_done = True
            elif not request.path.startswith(_ALLOWED_PREFIXES):
                return redirect("/setup/")
        return self.get_response(request)
