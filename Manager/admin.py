from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import CustomUser, Tag, Task   


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ["email", "username", "first_name", "last_name", "date_joined", "is_active"]
    list_filter = ["is_staff", "is_active", "date_joined"]
    search_fields = ["email", "username", "first_name", "last_name"]
   

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("username", "first_name", "last_name")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
        ("Username Change", {"fields": ("can_change_username", "username_changed_at")}),
    )
   
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("email", "password1", "password2"),
        }),
    )
   
    ordering = ["email"]


@admin.register(Tag)
class AdminTag(admin.ModelAdmin):
    list_display = ["user", "name"]


@admin.register(Task)
class AdminTask(admin.ModelAdmin):
    list_display = ["title", "user", "priority", "created_at", "due_date", "finished"]
    list_filter = ["priority", "finished"]
    search_fields = ["title", "description"]