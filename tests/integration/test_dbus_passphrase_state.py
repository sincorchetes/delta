"""What the window is told about the passphrase follows the keyring, not only the last backup."""

import shutil

import pytest
from dbus_helpers import call_and_wait_finished

from delta.application.repository_setup import RepositorySetup
from delta.application.snapshot_service import SnapshotService
from delta.daemon.job_runner import JobRunner
from delta.daemon.passphrase_watch import PassphraseWatch
from delta.daemon.service import DeltaService
from delta.domain.repository import Repository
from delta.infrastructure.borg_runner import BorgRunner
from gi.repository import GLib

pytestmark = pytest.mark.skipif(shutil.which("borg") is None, reason="borg not installed")

MISSING = "The passphrase for this repository is not in the keyring."


class MemoryStore:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, secret):
        self.data[key] = secret

    def delete(self, key):
        self.data.pop(key, None)


@pytest.fixture
def world(bus, tmp_path):
    store = MemoryStore()
    runner = BorgRunner(env={"BORG_BASE_DIR": str(tmp_path / "bh")}, secrets=store)
    repo = Repository(str(tmp_path / "repo"))
    jobs = JobRunner(bus)
    watch = PassphraseWatch(store, lambda: repo, spawn=lambda work: work())  # looks on the spot, as a thread that is quick
    service = DeltaService(
        bus, SnapshotService(runner, repo), jobs, setup=RepositorySetup(runner, store), passphrases=watch
    )
    store.data[repo.location] = "pw"
    runner.init(repo)
    yield store, repo, jobs, service, watch
    service.unregister()


def last_error(service):
    return service._on_get_property(None, None, None, None, "LastError").unpack()


def test_a_passphrase_that_goes_from_the_keyring_is_told_though_the_last_backup_went_well(world):
    store, _repo, _jobs, service, watch = world
    assert last_error(service) == ""

    store.data.clear()
    watch.refresh()

    assert last_error(service) == MISSING


def test_a_passphrase_that_comes_back_ends_the_failure_for_lack_of_it(world):
    store, repo, jobs, service, watch = world
    jobs.last_error = MISSING  # as after a backup that found the keyring empty
    store.data[repo.location] = "pw"
    watch.refresh()

    assert last_error(service) == ""


def test_the_passphrase_typed_in_the_window_is_told_as_present_at_once(bus, world):
    store, repo, _jobs, service, watch = world
    store.data.clear()
    watch.refresh()
    assert last_error(service) == MISSING

    _, finished, _ = call_and_wait_finished(bus, "UseRepository", GLib.Variant("(ss)", (repo.location, "pw")))

    assert finished is not None and finished[1] is True, finished
    assert last_error(service) == ""


def test_a_passphrase_that_does_not_open_the_repository_leaves_it_missing(bus, world):
    store, repo, _jobs, service, watch = world
    store.data.clear()
    watch.refresh()

    _, finished, _ = call_and_wait_finished(bus, "UseRepository", GLib.Variant("(ss)", (repo.location, "wrong")))

    assert finished is not None and finished[1] is False, finished
    assert last_error(service) == MISSING
