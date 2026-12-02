from django.conf import settings


def demo_mode(request):
    context = {"demo_mode": settings.DEMO_MODE, "feedback_enabled": settings.FEEDBACK_ENABLED}
    if settings.FEEDBACK_ENABLED:
        from feedback.models import Feedback

        context["feedback_kinds"] = Feedback.Kind.choices
    return context
