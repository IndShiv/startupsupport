"""Test environment only: reset the fake demo data from the browser (no server shell needed)."""

import io

from django.conf import settings
from django.contrib import messages
from django.core.management import CommandError, call_command
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _

from .views_import import admin_required


@admin_required
def demo_reset(request):
    if not settings.DEMO_MODE:
        raise Http404
    error = None
    if request.method == "POST":
        if not request.POST.get("confirm"):
            error = _("Please tick the box to confirm.")
        else:
            try:
                call_command("seed_demo", reset=True, keep_passwords=True, stdout=io.StringIO())
            except CommandError as exc:
                error = str(exc)
            else:
                messages.success(request, _("The demo data has been reset: new fake students and startups are in place."))
                return redirect("staff:dashboard")
    return render(request, "staff/demo_reset.html", {"error": error})
