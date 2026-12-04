from ...store import AuditStore
from .. import theme as ui

WATCH = ("void", "edit_amount", "lost_ticket", "failed", "reset_password", "delete")


class ActivityPage:
    """Read-only audit trail: who voided, corrected or deleted what, and failed logins."""

    def __init__(self, parent, app):
        self.db, self.app = AuditStore(), app
        ui.header(parent, "Activity log", "Every sensitive action is recorded with time and user · orange = worth a look")
        box = ui.card(parent, fill="both", expand=True, padx=28, pady=(8, 20))
        self.search = ui.search(box, "Filter by user, action or detail (e.g. void, login.failed, 2412)...")
        self.tree = ui.table(box, ["Time", "User", "Action", "Detail"], [160, 110, 190, 460])
        self.tree.column("Detail", anchor="w")
        self.search.bind("<KeyRelease>", self.refresh)
        self.refresh()

    def refresh(self, _=None):
        ui.fill(self.tree, self.db.select(self.search.get()),
                lambda r: "orange" if any(w in r[2] for w in WATCH) else None)
