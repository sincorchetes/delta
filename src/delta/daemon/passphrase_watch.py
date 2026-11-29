"""Whether the keyring still holds the passphrase of the backups, known without blocking the main loop."""

import logging
import threading
import time
from collections.abc import Callable

from delta.application.ports import SecretStore
from delta.domain.errors import DeltaError, is_missing_passphrase_message, missing_passphrase
from delta.domain.repository import Repository

MAX_AGE_SECONDS = 10.0
PATIENCE_SECONDS = 0.25  # the most a read waits for the keyring: it answers in a few milliseconds when it is awake
log = logging.getLogger(__name__)


def _in_background(work: Callable[[], None]) -> None:
    threading.Thread(target=work, daemon=True).start()


class PassphraseWatch:
    """Asks the keyring again in the background when what it knows is stale or when told to, and gives the answer it has.

    When it is stale it waits a moment (`patience`) for the new answer, so that a window that opens after a while is not told what
    was true some reads ago; a keyring that is slow or locked holds up a thread and that moment, never the daemon.
    What cannot be told (the keyring does not answer) counts as present: only an answer of "none" says it is missing.
    """

    def __init__(
        self,
        store: SecretStore,
        repository: Callable[[], Repository | None],
        max_age: float = MAX_AGE_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        spawn: Callable[[Callable[[], None]], None] = _in_background,
        patience: float = PATIENCE_SECONDS,
    ) -> None:
        self._store = store
        self._repository = repository
        self._max_age = max_age
        self._clock = clock
        self._spawn = spawn
        self._patience = patience
        self._known = True
        self._checked: float | None = None
        self._refreshing = False
        self._answered = threading.Event()

    def present(self) -> bool:
        if self._checked is None or self._clock() - self._checked >= self._max_age:
            self.refresh()
            self._answered.wait(self._patience)
        return self._known

    def refresh(self) -> None:
        """Look again, off the main loop."""
        if not self._refreshing:
            self._refreshing = True
            self._answered.clear()
            self._spawn(self.look)

    def repository_changed(self) -> None:
        """What was known was about another repository: nothing is missing until the new one has been looked at."""
        self._known = True
        self.refresh()

    def look(self) -> None:
        """Look now, on the caller's thread: for a job that has just kept a passphrase and must not leave the answer stale."""
        try:
            repo = self._repository()
            self._known = repo is None or self._store.get(repo.location) is not None
        except DeltaError as err:
            log.warning("cannot look in the keyring: %s", err)
            self._known = True
        finally:
            self._checked = self._clock()
            self._refreshing = False
            self._answered.set()

    def shown(self, last_error: str) -> str:
        """What the window is told went wrong: no passphrase beats any other failure (nothing can be done without it), and
        a failure for lack of one ends when it is back."""
        if not self.present():
            return missing_passphrase()
        return "" if is_missing_passphrase_message(last_error) else last_error
