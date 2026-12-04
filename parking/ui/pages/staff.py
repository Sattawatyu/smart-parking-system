import secrets
import sqlite3

from ...store import StaffStore
from .. import theme as ui


class StaffPage:
    def __init__(self, parent, app):
        self.db, self.app = StaffStore(), app
        self.selected_id = None
        self.build(parent)
        self.refresh()

    def build(self, parent):
        ui.header(parent, "Staff", "Accounts, roles and password resets · deactivate people who leave to keep their history")
        form, right = ui.split(parent)
        ui.section(form, "Account")
        self.e_user = ui.entry(form, "Username (for login)", "e.g. somchai")
        self.e_name = ui.entry(form, "Display name", "e.g. Somchai K.")
        self.c_role = ui.combo(form, "Role", ["Cashier", "Manager"])
        self.c_active = ui.combo(form, "Active", ["Yes", "No"])
        ui.buttons(form, [("Add", lambda: self.do("add"), ui.GREEN), ("Save", lambda: self.do("edit"), ui.BLUE),
                          ("Delete", lambda: self.do("delete"), ui.RED)])
        ui.button(form, "Reset password", self.reset_password, ui.ORANGE)
        ui.button(form, "Clear form", self.clear, ui.GRAY)
        self.msg = ui.status(form)

        self.search = ui.search(right, "Search name or username...")
        self.tree = ui.table(right, ["ID", "Username", "Name", "Role", "Active", "Status"], [50, 130, 180, 100, 70, 90])
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.search.bind("<KeyRelease>", self.refresh)

    def refresh(self, _=None):
        ui.fill(self.tree, self.db.select(self.search.get()),
                lambda r: "gray" if r[4] == "No" else "green" if r[5] == "Online" else None)

    def on_select(self, _):
        row = ui.selected_row(self.tree)
        if row:
            self.selected_id = row[0]
            ui.set_text(self.e_user, row[1])
            ui.set_text(self.e_name, row[2])
            self.c_role.set(row[3])
            self.c_active.set(row[4])

    def clear(self):
        self.selected_id = None
        self.e_user.delete(0, "end")
        self.e_name.delete(0, "end")
        self.tree.selection_remove(self.tree.selection())

    def values(self):
        user, name = self.e_user.get().strip().lower(), " ".join(self.e_name.get().split())
        if not user or not name:
            raise ValueError("Enter both a username and a display name")
        if " " in user:
            raise ValueError("Usernames cannot contain spaces")
        return user, name

    def do(self, action):
        sid = self.app.staff_id
        try:
            if action == "add":
                user, name = self.values()
                temp = secrets.token_urlsafe(6)
                self.db.insert(user, name, self.c_role.get(), temp, sid)
                ui.message(self.msg, f"Added {user}. Temporary password: {temp}  (they must change it at first login)")
            elif not self.selected_id:
                raise ValueError("Select a person in the table first")
            elif str(self.selected_id) == str(sid):
                raise ValueError("You cannot edit or delete the account you are signed in with")
            elif action == "edit":
                self.db.update(self.selected_id, *self.values(), self.c_role.get(),
                               1 if self.c_active.get() == "Yes" else 0, sid)
                ui.message(self.msg, "Changes saved")
            elif ui.confirm(f"Delete {self.e_user.get()}? (Accounts with history can only be deactivated.)"):
                self.db.delete(self.selected_id, sid)
                ui.message(self.msg, "Account deleted")
                self.clear()
            self.refresh()
        except ValueError as err:
            ui.message(self.msg, str(err), ok=False)
        except sqlite3.IntegrityError as err:
            ui.message(self.msg, ui.nice_sqlite_error(err), ok=False)

    def reset_password(self):
        if not self.selected_id:
            return ui.message(self.msg, "Select a person in the table first", ok=False)
        if not ui.confirm(f"Reset the password of {self.e_user.get()}?"):
            return
        temp = secrets.token_urlsafe(6)
        self.db.set_password(int(self.selected_id), temp, must_change=True, staff_id=self.app.staff_id)
        ui.message(self.msg, f"Temporary password: {temp}  (must be changed at next login)")
