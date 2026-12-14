from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ["__str__", "telegram_id", "store", "is_superadmin", "is_staff", "is_active"]
    list_filter = ["is_active", "is_superadmin", "is_staff", "store"]
    search_fields = ["full_name", "username", "telegram_id"]
    ordering = ["full_name", "username"]
    fieldsets = [
        (None, {"fields": ["full_name", "telegram_id", "store", "is_active", "is_superadmin"]}),
        ("Admin panelga kirish", {"fields": ["username", "email", "password", "is_staff"]}),
        ("Huquqlar", {"classes": ["collapse"], "fields": ["is_superuser", "groups", "user_permissions"]}),
        ("Sanalar", {"classes": ["collapse"], "fields": ["last_login", "date_joined"]}),
    ]
    add_fieldsets = [
        (None, {"classes": ["wide"], "fields": ["full_name", "telegram_id", "store", "is_superadmin"]}),
        (
            "Admin panelga kirish",
            {
                "classes": ["wide"],
                "description": "Faqat botda ishlaydigan xodim uchun parolni o'chirib qo'ying.",
                "fields": ["username", "usable_password", "password1", "password2", "is_staff"],
            },
        ),
    ]
