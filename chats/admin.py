from django.contrib import admin

from .models import Chat, PhotoRequest


@admin.register(Chat)
class ChatAdmin(admin.ModelAdmin):
    list_display = ["title", "telegram_id", "store", "is_active"]
    list_filter = ["is_active", "store"]
    search_fields = ["title", "telegram_id"]


@admin.register(PhotoRequest)
class PhotoRequestAdmin(admin.ModelAdmin):
    """So'rovlar tarixi. Holatni faqat bot o'zgartiradi, shuning uchun bu yerda faqat ko'riladi."""

    list_display = ["id", "chat", "sender", "status", "decided_by", "created_at", "expires_at"]
    list_filter = ["status", "chat", "store"]
    search_fields = ["sender__full_name", "sender__telegram_id", "chat__title"]
    date_hierarchy = "created_at"
    list_select_related = ["chat", "sender", "decided_by"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
