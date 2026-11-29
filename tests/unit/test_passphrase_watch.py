"""The keyring is looked at in the background: asking whether the passphrase is there never waits for it."""

import threading
import time

import pytest

from delta.domain.errors import SecretStoreError, missing_passphrase
from delta.daemon.passphrase_watch import PassphraseWatch
from delta.domain.repository import Repository

REPO = Repository("/media/disk/delta")
MISSING = "The passphrase for this repository is not in the keyring."


class Store:
    def __init__(self, data=None):
        self.data, self.asked = data if data is not None else {REPO.location: "secret"}, []

    def get(self, key):
        self.asked.append(key)
        if isinstance(self.data, Exception):
            raise self.data
        return self.data.get(key)


class Later:
    """Holds the work back, as a thread that has not run yet."""

    def __init__(self):
        self.work = []

    def __call__(self, work):
        self.work.append(work)

    def run(self):
        work, self.work = self.work, []
        for item in work:
            item()


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def parts():
    return Store(), Later(), Clock()


def watch_of(parts, repository=lambda: REPO):
    store, later, clock = parts
    return PassphraseWatch(store, repository, max_age=10.0, clock=clock, spawn=later, patience=0)


def test_the_passphrase_counts_as_there_until_the_first_look_has_run(parts):
    parts[0].data = {}
    watch = watch_of(parts)

    assert watch.present() is True and parts[0].asked == []

    parts[1].run()

    assert watch.present() is False and parts[0].asked == [REPO.location]


def test_a_passphrase_in_the_keyring_is_present(parts):
    watch = watch_of(parts)
    watch.present()
    parts[1].run()

    assert watch.present() is True


def test_a_look_that_is_under_way_is_not_started_again(parts):
    watch = watch_of(parts)

    watch.present()
    watch.present()
    watch.refresh()

    assert len(parts[1].work) == 1


def test_what_is_known_is_kept_for_a_while_and_then_looked_at_again(parts):
    store, later, clock = parts
    store.data = {}
    watch = watch_of(parts)
    watch.present()
    later.run()

    clock.now = 9.9
    watch.present()
    assert later.work == []

    clock.now = 10.0
    store.data = {REPO.location: "secret"}
    assert watch.present() is False  # the old answer, at once
    later.run()
    assert watch.present() is True


def test_a_look_can_be_asked_for_before_it_is_stale(parts):
    watch = watch_of(parts)
    watch.present()
    parts[1].run()

    parts[0].data = {}
    watch.refresh()
    parts[1].run()

    assert watch.present() is False


def test_another_repository_is_not_missing_a_passphrase_until_it_has_been_looked_at(parts):
    parts[0].data = {}
    watch = watch_of(parts)
    watch.present()
    parts[1].run()
    assert watch.present() is False

    watch.repository_changed()

    assert watch.present() is True  # not the answer for the repository that was
    parts[1].run()
    assert watch.present() is False and parts[0].asked == [REPO.location, REPO.location]


def test_a_look_on_the_spot_leaves_no_stale_answer(parts):
    parts[0].data = {}
    watch = watch_of(parts)
    watch.present()
    parts[1].run()

    parts[0].data = {REPO.location: "kept just now"}
    watch.look()

    assert watch.present() is True and parts[1].work == []


def test_without_a_repository_there_is_no_passphrase_to_miss(parts):
    watch = watch_of(parts, repository=lambda: None)
    watch.refresh()
    parts[1].run()

    assert watch.present() is True and parts[0].asked == []


def test_a_keyring_that_does_not_answer_is_logged_and_counts_as_nothing_missing(parts, caplog):
    parts[0].data = SecretStoreError("Timed out waiting for the keyring. Is it locked?")
    watch = watch_of(parts)
    watch.refresh()

    with caplog.at_level("WARNING", logger="delta.daemon.passphrase_watch"):
        parts[1].run()

    assert watch.present() is True
    assert [record.getMessage() for record in caplog.records] == [
        "cannot look in the keyring: Timed out waiting for the keyring. Is it locked?"
    ]
    watch.refresh()  # it can look again afterwards
    assert len(parts[1].work) == 1


def test_a_missing_passphrase_is_what_the_window_is_told_whatever_failed_before(parts):
    parts[0].data = {}
    watch = watch_of(parts)
    watch.present()
    parts[1].run()

    assert watch.shown("") == missing_passphrase()
    assert watch.shown("disk full") == missing_passphrase()


def test_a_failure_for_lack_of_a_passphrase_ends_when_it_is_back(parts):
    watch = watch_of(parts)
    watch.present()
    parts[1].run()

    assert watch.shown(MISSING) == ""
    assert watch.shown(missing_passphrase()) == ""


def test_any_other_failure_is_told_as_it_was(parts):
    watch = watch_of(parts)
    watch.present()
    parts[1].run()

    assert watch.shown("disk full") == "disk full"
    assert watch.shown("") == ""


def test_a_stale_read_waits_for_the_new_answer_when_the_keyring_is_quick():
    watch = PassphraseWatch(Store({}), lambda: REPO)

    assert watch.present() is False  # the first read already tells, not the one after it


def test_a_stale_read_does_not_wait_longer_than_its_patience_for_a_slow_keyring():
    gate = threading.Event()

    class Slow(Store):
        def get(self, key):
            gate.wait(5)
            return super().get(key)

    watch = PassphraseWatch(Slow({}), lambda: REPO, patience=0.05)
    try:
        assert watch.present() is True  # not known yet: nothing is said to be missing
    finally:
        gate.set()

    assert watch._answered.wait(5) and watch.present() is False  # the look ended on its own thread


def test_by_default_the_look_runs_on_a_thread_of_its_own():
    store = Store()
    watch = PassphraseWatch(store, lambda: REPO)
    watch.refresh()

    deadline = time.monotonic() + 5
    while not store.asked and time.monotonic() < deadline:
        time.sleep(0.01)

    assert store.asked == [REPO.location]
