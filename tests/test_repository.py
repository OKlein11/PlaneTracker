import datetime
import pathlib
import sqlite3

from flaskapp import repository

SCHEMA = pathlib.Path(repository.__file__).parent / "schema.sql"


def test_get_recent_includes_icao():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA.read_text())
    db.execute(
        """
        INSERT INTO flights (icao, flight, orig_icao, dest_icao, latitude, longitude, date_time)
        VALUES ('a12345', 'UAL123', 'KSFO', 'KJFK', 1.0, 2.0, ?)
        """,
        (str(datetime.datetime.now()),),
    )

    rows = repository.get_recent(db)

    assert [dict(row)["icao"] for row in rows] == ["a12345"]
