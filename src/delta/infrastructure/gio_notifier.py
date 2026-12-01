"""Notifier adapter over Gio.Notification (GNOME Shell / Flatpak portal)."""

from collections.abc import Callable

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

from delta.domain.notification import Notification, NotificationKind
from delta.i18n import _

# One id: "in progress" is replaced in place by the final result.
NOTIFICATION_ID = "backup"
OPEN_ACTION = "open-ui"
ICON = "drive-harddisk-symbolic"
MAX_DETAIL = 300
NOTIFICATION_SERVICE = "org.freedesktop.Notifications"  # GNOME Shell owns it once the session is up


def render(notification: Notification) -> tuple[str, str, Gio.NotificationPriority]:
    """Title, body and priority for a notification."""
    detail = notification.detail.strip()
    if len(detail) > MAX_DETAIL:
        detail = detail[:MAX_DETAIL].rstrip() + "…"
    kind = notification.kind
    if kind is NotificationKind.BACKUP_STARTED:
        return _("Backup in progress"), _("Delta is backing up your files."), Gio.NotificationPriority.LOW
    if kind is NotificationKind.BACKUP_SUCCEEDED:
        return _("Backup complete"), _("Your files are safely backed up."), Gio.NotificationPriority.LOW
    if kind is NotificationKind.BACKUP_WARNINGS:
        body = detail or _("Some files could not be backed up.")
        return _("Backup complete with warnings"), body, Gio.NotificationPriority.NORMAL
    if kind is NotificationKind.BACKUP_INTERRUPTED:
        return (
            _("Backup interrupted"),
            _("Delta will resume it automatically."),
            Gio.NotificationPriority.NORMAL,
        )
    if kind is NotificationKind.BACKUP_POSTPONED:
        return (
            _("Backup postponed"),
            _("A backup is open as a folder. The new copy will start when you close it."),
            Gio.NotificationPriority.NORMAL,
        )
    if kind is NotificationKind.DESTINATION_UNAVAILABLE:
        body = detail or _("Connect the drive that holds your backups.")
        return _("Backup drive not connected"), body, Gio.NotificationPriority.NORMAL
    if kind is NotificationKind.DESTINATION_OTHER_DRIVE:
        body = detail or _("This is not the drive that holds your backups. Connect that one, or choose another place in the preferences.")
        return _("Your backups are not on this drive"), body, Gio.NotificationPriority.NORMAL
    if kind is NotificationKind.DESTINATION_OTHER_REPOSITORY:
        body = detail or _("Connect the drive that holds your backups. If this repository is the right one, choose it again in the preferences, with its passphrase.")
        return _("These are not your backups"), body, Gio.NotificationPriority.NORMAL
    if kind is NotificationKind.DESTINATION_IO_ERROR:
        body = detail or _("The drive reported an error while it was written to. Check its connection; if it keeps happening, the drive may be failing.")
        return _("Backup drive reports errors"), body, Gio.NotificationPriority.NORMAL
    if kind is NotificationKind.DESTINATION_FULL:
        body = detail or _("There is no room left there. Free some space, or choose another place in the preferences.")
        return _("Backup place is full"), body, Gio.NotificationPriority.NORMAL
    if kind is NotificationKind.DESTINATION_READ_ONLY:
        body = detail or _("It is mounted so that nothing can be written to it. Mount it again for writing, or choose another place in the preferences. If this came after an error, the drive may be failing.")
        return _("Backup place is read-only"), body, Gio.NotificationPriority.NORMAL
    if kind is NotificationKind.DESTINATION_DENIED:
        body = detail or _("You do not have permission to write there. Change its permissions, or choose another place in the preferences.")
        return _("Cannot write where backups are kept"), body, Gio.NotificationPriority.NORMAL
    if kind is NotificationKind.REPOSITORY_FAILED:
        body = detail or _("The backup destination could not be created.")
        return _("Could not set up backups"), body, Gio.NotificationPriority.HIGH
    body = detail or _("The backup could not be completed.")
    return _("Backup failed"), body, Gio.NotificationPriority.HIGH


class GioNotifier:
    def __init__(
        self,
        application: Gio.Application,
        open_ui: Callable[[], None] | None = None,
        wait_for: str | None = None,
    ) -> None:
        """With `open_ui`, clicking a notification opens the app (the shell calls this action).

        With `wait_for`, a notification sent before that bus name has an owner is kept, and the last one is
        delivered when it appears: at login the daemon speaks before the shell can show anything.
        """
        self._application = application
        self._opens_ui = open_ui is not None
        self._listening = wait_for is None
        self._held: tuple[str, str, Gio.NotificationPriority] | None = None
        if wait_for is not None:
            Gio.bus_watch_name(
                Gio.BusType.SESSION, wait_for, Gio.BusNameWatcherFlags.NONE, self._on_appeared, self._on_vanished
            )
        if open_ui is not None:
            action = Gio.SimpleAction.new(OPEN_ACTION, None)
            action.connect("activate", lambda action, parameter: open_ui())
            application.add_action(action)

    def notify(self, notification: Notification) -> None:
        """Safe from any thread: delivery happens on the main loop."""
        GLib.idle_add(self._send, *render(notification))

    def _on_appeared(self, connection, name, owner) -> None:
        self._listening = True
        held, self._held = self._held, None
        if held is not None:
            self._send(*held)

    def _on_vanished(self, connection, name) -> None:
        self._listening = False

    def _send(self, title: str, body: str, priority: Gio.NotificationPriority) -> bool:
        if not self._listening:
            self._held = (title, body, priority)  # one id: the newest replaces what was held
            return False
        message = Gio.Notification.new(title)
        message.set_body(body)
        message.set_priority(priority)
        message.set_icon(Gio.ThemedIcon.new(ICON))
        if self._opens_ui:
            message.set_default_action(f"app.{OPEN_ACTION}")
        self._application.send_notification(NOTIFICATION_ID, message)
        return False
