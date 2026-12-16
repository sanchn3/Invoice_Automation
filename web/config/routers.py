class LegacyRouter:
    """
    Prevent Django from running migrations on the legacy app label.
    The existing Supabase tables (pipeline_client_invoices, etc.) must
    never be touched by Django's migration framework.
    """

    def allow_migrate(self, db, app_label, **hints):
        if app_label == "legacy":
            return False
        return None
