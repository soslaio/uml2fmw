from django.contrib import admin

from .models import AuditEntry


@admin.register(AuditEntry)
class AuditEntryAdmin(admin.ModelAdmin):
    """Read-only: the audit log can't be changed from the admin."""

    list_display = ('at', 'username', 'action', 'entity', 'object_label', 'ip_address')
    list_filter = ('action', 'entity')
    search_fields = ('username', 'object_label', 'object_pk')
    date_hierarchy = 'at'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
