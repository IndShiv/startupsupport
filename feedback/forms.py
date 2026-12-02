from django import forms
from django.utils.translation import gettext_lazy as _

from .models import MESSAGE_MAX_LENGTH, Feedback


def page_path(value):
    """Only a local path is kept: query strings can hold search terms such as student names."""
    path = (value or "").split("?", 1)[0].split("#", 1)[0][:300]
    return path if path.startswith("/") and not path.startswith("//") else ""


class FeedbackForm(forms.Form):
    kind = forms.ChoiceField(label=_("What kind of feedback?"), choices=Feedback.Kind.choices, widget=forms.RadioSelect,
                             initial=Feedback.Kind.PROBLEM)
    message = forms.CharField(label=_("Your feedback"), max_length=MESSAGE_MAX_LENGTH, widget=forms.Textarea(attrs={"rows": 5}),
                              help_text=_("What did you do, what did you expect, and what happened? Please no real student details."))
    name = forms.CharField(label=_("Your name (optional)"), max_length=100, required=False)
    page = forms.CharField(max_length=300, required=False, widget=forms.HiddenInput)
    title = forms.CharField(max_length=200, required=False, widget=forms.HiddenInput)
    # Honeypot: hidden from people, filled in by bots.
    website = forms.CharField(required=False, label=_("Leave this field empty"))

    def clean_message(self):
        return self.cleaned_data["message"].strip()

    def clean_page(self):
        return page_path(self.cleaned_data["page"])
