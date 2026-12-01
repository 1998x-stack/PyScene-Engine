"""Data migrations. Legacy scripts are references, never executed during migration."""
from .v1_to_v2 import migrate_v1

__all__ = ['migrate_v1']
