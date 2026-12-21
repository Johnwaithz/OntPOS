from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .models import User, Branch, Role


def pin_login(request):
    """Fast PIN-based login for shared touchscreen POS terminals."""
    if request.method == "POST":
        pin = request.POST.get("pin", "")
        user = User.objects.filter(pin_code=pin, is_active=True).first() if pin else None
        if user:
            login(request, user)
            return redirect("pos_terminal:terminal")
        messages.error(request, "Invalid PIN")
    return render(request, "accounts/pin_login.html")


@login_required
def switch_branch(request, branch_id):
    if not request.user.can_access_all_branches:
        messages.error(request, "You do not have permission to switch branches.")
        return redirect("pos_terminal:terminal")
    branch = get_object_or_404(Branch, id=branch_id)
    request.session["branch_id"] = branch.id
    messages.success(request, f"Switched to {branch.name}")
    return redirect("pos_terminal:terminal")


@login_required
@permission_required("accounts.view_user", raise_exception=True)
def user_list(request):
    users = User.objects.select_related("branch").all()
    return render(request, "accounts/user_list.html", {"users": users, "roles": Role.choices})
