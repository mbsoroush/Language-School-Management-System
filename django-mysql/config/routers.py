class LegacyRouter:
    """Never create or migrate tables in the read-only legacy database."""

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if db == "legacy":
            return False
        return None
