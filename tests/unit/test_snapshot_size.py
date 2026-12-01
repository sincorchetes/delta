"""What the files of a backup add up to: borg's line, its answer, the runner's memory, the service and the call."""

import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from delta.application.snapshot_service import SnapshotService
from delta.daemon import query_calls
from delta.domain.errors import EngineError, SnapshotNotFound
from delta.domain.repository import Repository
from delta.domain.snapshot import Snapshot
from delta.infrastructure import borg_commands as commands
from delta.infrastructure.borg_parsing import parse_archive_size
from delta.infrastructure.borg_runner import BorgRunner

REPO = Repository("/media/disk/delta")


def test_the_size_is_asked_of_one_archive():
    assert commands.archive_info(REPO, "monday") == ["borg", "info", "--json", "/media/disk/delta::monday"]


def test_the_size_is_what_the_files_add_up_to_not_what_the_archive_adds_to_the_repository():
    answer = json.dumps({"archives": [{"stats": {"original_size": 1234, "deduplicated_size": 56}}]})

    assert parse_archive_size(answer) == 1234


@pytest.mark.parametrize(
    "answer",
    [
        "",
        "garbage",
        "[]",
        "{}",
        '{"archives": []}',
        '{"archives": [{}]}',
        '{"archives": [{"stats": {}}]}',
        '{"archives": null}',
    ],
)
def test_an_answer_without_a_size_is_an_error_of_the_engine_that_says_what_it_was(answer):
    with pytest.raises(EngineError) as raised:
        parse_archive_size(answer)

    assert str(raised.value) == f"unexpected borg info output: {raised.value.__cause__}"
    assert str(raised.value.__cause__) != ""


def test_the_runner_asks_borg_once_per_backup_because_a_backup_never_changes(monkeypatch):
    runner, asked = BorgRunner(env={}), []

    def run(argv, repo, **kwargs):
        asked.append((argv, repo))
        return json.dumps({"archives": [{"stats": {"original_size": 10 * len(asked)}}]})

    monkeypatch.setattr(runner, "_run", run)

    assert [runner.snapshot_size(REPO, "monday") for _ in range(3)] == [10, 10, 10]
    assert asked == [(commands.archive_info(REPO, "monday"), REPO)]
    assert runner.snapshot_size(REPO, "tuesday") == 20
    assert runner.snapshot_size(Repository("/elsewhere"), "monday") == 30  # the same name in another repository


def test_a_size_that_could_not_be_read_is_not_remembered(monkeypatch):
    runner, answers = BorgRunner(env={}), ["garbage", json.dumps({"archives": [{"stats": {"original_size": 5}}]})]
    monkeypatch.setattr(runner, "_run", lambda argv, repo, **kwargs: answers.pop(0))

    with pytest.raises(EngineError):
        runner.snapshot_size(REPO, "monday")

    assert runner.snapshot_size(REPO, "monday") == 5


class Engine:
    def __init__(self):
        self.asked = []

    def list_snapshots(self, repo):
        return [Snapshot("id-1", "monday", datetime(2026, 1, 1))] if repo == REPO else []  # it knows only its own

    def snapshot_size(self, repo, snapshot):
        self.asked.append((repo, snapshot))
        return 42


@pytest.mark.parametrize("reference", ["id-1", "monday"])
def test_a_backup_is_found_by_its_id_or_its_name(reference):
    engine = Engine()

    assert SnapshotService(engine, REPO).size_of(reference) == 42
    assert engine.asked == [(REPO, "monday")]


def test_a_backup_that_is_gone_is_said_so_not_measured():
    engine = Engine()

    with pytest.raises(SnapshotNotFound):
        SnapshotService(engine, REPO).size_of("pruned")

    assert engine.asked == []


def test_without_a_repository_the_size_is_zero_and_the_engine_is_never_asked():
    engine = Engine()

    assert SnapshotService(engine, None).size_of("id-1") == 0
    assert engine.asked == []


class Invocation:
    def __init__(self):
        self.values, self.errors = [], []

    def return_value(self, value):
        self.values.append(value)

    def return_dbus_error(self, name, message):
        self.errors.append((name, message))


@pytest.fixture
def at_once(monkeypatch):
    monkeypatch.setattr(
        query_calls, "threading", SimpleNamespace(Thread=lambda target, daemon: SimpleNamespace(start=target))
    )
    monkeypatch.setattr(
        query_calls, "GLib", SimpleNamespace(idle_add=lambda call, *args: call(*args), Variant=query_calls.GLib.Variant)
    )


def test_the_call_answers_with_one_number(at_once):
    invocation, asked = Invocation(), []
    snapshots = SimpleNamespace(size_of=lambda reference: asked.append(reference) or 99)

    query_calls.snapshot_size(snapshots, SimpleNamespace(unpack=lambda: ("id-1",)), invocation)

    assert asked == ["id-1"]
    assert [value.unpack() for value in invocation.values] == [(99,)]
    assert invocation.values[0].get_type_string() == "(t)"


def test_a_backup_that_is_gone_answers_with_an_error(at_once):
    invocation = Invocation()

    def gone(reference):
        raise SnapshotNotFound("That backup no longer exists")

    query_calls.snapshot_size(SimpleNamespace(size_of=gone), SimpleNamespace(unpack=lambda: ("old",)), invocation)

    assert invocation.errors == [(query_calls.ERROR_FAILED, "That backup no longer exists")]
