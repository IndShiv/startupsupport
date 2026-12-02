"""Feedback about the app itself, left by testers on any page (not data about students)."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

MESSAGE_MAX_LENGTH = 2000


class Feedback(models.Model):
    class Kind(models.TextChoices):
        PROBLEM = "problem", _("Something doesn't work")
        CONFUSING = "confusing", _("Unclear or confusing")
        IDEA = "idea", _("Idea or something missing")
        PRAISE = "praise", _("Works well")

    class Status(models.TextChoices):
        NEW = "new", _("New")
        HANDLED = "handled", _("Handled")

    kind = models.CharField(_("type"), max_length=10, choices=Kind.choices)
    message = models.TextField(_("feedback"), max_length=MESSAGE_MAX_LENGTH)
    page_path = models.CharField(_("page"), max_length=300)
    page_title = models.CharField(_("page title"), max_length=200, blank=True)
    name = models.CharField(_("name"), max_length=100, blank=True, help_text=_("Given by testers who are not logged in."))
    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("staff login"), null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.NEW, db_index=True)
    created_at = models.DateTimeField(_("sent at"), auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("feedback item")
        verbose_name_plural = _("feedback")

    def __str__(self):
        return f"{self.get_kind_display()} – {self.page_path}"

    @property
    def author(self):
        if self.user:
            return self.user.get_full_name() or self.user.username
        return self.name or _("Anonymous")
