import importlib.util
import pathlib

_path = pathlib.Path(__file__).parent.parent / "matrix" / "faultlog.py"
_spec = importlib.util.spec_from_file_location("matrix_faultlog", _path)
faultlog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(faultlog)


def blank_nvm():
    return bytearray(b"\xff" * 8192)


def test_unused_memory_reads_as_empty():
    assert faultlog.read(blank_nvm()) == ""


def test_newest_entry_comes_first():
    nvm = blank_nvm()
    faultlog.add(nvm, "one")
    faultlog.add(nvm, "two")
    assert faultlog.read(nvm) == "two\none\n"


def test_repeated_entry_is_not_rewritten():
    nvm = blank_nvm()
    faultlog.add(nvm, "same\nerror")
    faultlog.add(nvm, "same\nerror")
    assert faultlog.read(nvm) == "same?error\n"


def test_log_stays_within_its_space():
    nvm = blank_nvm()
    for i in range(20):
        faultlog.add(nvm, str(i) + "é" * 200)
    assert len(nvm) == 8192
    assert nvm[faultlog.SIZE:] == b"\xff" * (8192 - faultlog.SIZE)
    assert faultlog.read(nvm).startswith("19?")
