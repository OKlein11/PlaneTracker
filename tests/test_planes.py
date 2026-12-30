import importlib.util
import pathlib

# Loaded by path: putting matrix/ on sys.path would let matrix/code.py shadow
# the standard library's `code` module.
_path = pathlib.Path(__file__).parent.parent / "matrix" / "planes.py"
_spec = importlib.util.spec_from_file_location("matrix_planes", _path)
planes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(planes)


def plane(icao, **extra):
    return dict({"icao": icao}, **extra)


def ids(queue):
    return [p["icao"] for p in queue]


def test_every_plane_is_shown_once_before_any_repeat():
    queue = [plane("a"), plane("b"), plane("c")]
    assert [planes.next_plane(queue)["icao"] for _ in range(6)] == list("abcabc")


def test_refresh_does_not_restart_the_rotation():
    records = [plane(i) for i in "abcde"]
    queue = planes.merge([], records, 16)
    shown = []
    for _ in range(5):
        shown.append(planes.next_plane(queue)["icao"])
        queue = planes.merge(queue, records, 16)
    assert shown == list("abcde")


def test_new_planes_join_the_end():
    queue = planes.merge([plane("b"), plane("a")], [plane("n"), plane("a"), plane("b")], 16)
    assert ids(queue) == ["b", "a", "n"]


def test_departed_planes_are_removed():
    assert ids(planes.merge([plane("a"), plane("b")], [plane("b")], 16)) == ["b"]


def test_surviving_planes_get_fresh_data():
    queue = planes.merge([plane("a", latitude=1)], [plane("a", latitude=2)], 16)
    assert queue == [plane("a", latitude=2)]


def test_limit_keeps_planes_already_in_rotation():
    queue = planes.merge([plane("c")], [plane("a"), plane("b"), plane("c")], 2)
    assert ids(queue) == ["c", "a"]


def test_duplicate_records_are_queued_once():
    assert ids(planes.merge([], [plane("a"), plane("a")], 16)) == ["a"]


def test_empty_queue():
    assert planes.next_plane([]) is None
    assert planes.merge([plane("a")], [], 16) == []


def test_flight_text():
    assert planes.flight_text({"flight": "UAL123", "registration": "N1"}) == "UAL123"
    assert planes.flight_text({"flight": None, "registration": "N1"}) == "N1"
    assert planes.flight_text({"flight": "", "registration": "N1"}) == "N1"
    assert planes.flight_text({"flight": "", "registration": None}) == ""
    assert planes.flight_text({"flight": "ABCDEFGHIJ", "registration": None}) == "ABCDEFGH"
