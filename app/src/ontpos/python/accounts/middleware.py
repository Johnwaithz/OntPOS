class CurrentBranchMiddleware:
    """
    Attaches the active branch to the request for multi-location support.
    Users tied to one branch always see that branch; owners/managers with
    can_access_all_branches may switch branches via session (?branch=<id>).
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.current_branch = None
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            branch_id = request.GET.get("branch") or request.session.get("branch_id")
            if branch_id and user.can_access_all_branches:
                from .models import Branch
                request.current_branch = Branch.objects.filter(id=branch_id).first()
                request.session["branch_id"] = branch_id
            else:
                request.current_branch = user.branch
        response = self.get_response(request)
        return response
