from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import AuditLog, Reservation, Room, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("Peran RuangUNIB", {"fields": ("full_name", "role", "unit_label")}),
    )
    list_display = ("username", "full_name", "role", "unit_label", "is_staff")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "building", "capacity", "is_active")
    list_filter = ("building", "is_active")
    search_fields = ("code", "name")


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("title", "room", "requester", "start_time", "end_time", "status")
    list_filter = ("status", "room")
    search_fields = ("title", "requester__username")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("reservation", "actor", "previous_status", "new_status", "timestamp")
    readonly_fields = ("reservation", "actor", "previous_status", "new_status", "note", "timestamp")
