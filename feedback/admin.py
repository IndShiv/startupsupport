from django.contrib import admin

from .models import Feedback


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "page_path", "author", "status")
    list_filter = ("status", "kind")
    search_fields = ("message", "page_path", "name")
    readonly_fields = ("created_at", "user", "page_path", "page_title")
