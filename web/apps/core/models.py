from django.db import models


class InvoiceAuditLog(models.Model):
    """
    Append-only audit trail for invoice-related actions.
    Table lands in the 'staff' schema via search_path=staff,public.
    """

    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.CharField(max_length=150)
    action = models.CharField(max_length=255)
    entity_type = models.CharField(max_length=100)
    entity_id = models.CharField(max_length=255)
    detail = models.JSONField(default=dict)

    class Meta:
        db_table = "invoice_audit_log"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} | {self.actor} | {self.action} | {self.entity_id}"
