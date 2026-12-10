from django.conf import settings
from django.db import models


class AuditEntry(models.Model):
    """Who did what: sign-ins and changes to the data."""

    at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='+')
    username = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=30, db_index=True)
    entity = models.CharField(max_length=100, blank=True, db_index=True)
    object_pk = models.CharField(max_length=100, blank=True)
    object_label = models.CharField(max_length=255, blank=True)
    changes = models.JSONField(null=True, blank=True)
    ip_address = models.CharField(max_length=45, blank=True)

    class Meta:
        ordering = ['-at', '-id']
        verbose_name = 'audit log entry'
        verbose_name_plural = 'audit log'

    def __str__(self):
        return '%s %s %s %s' % (self.at, self.username, self.action, self.object_label)
