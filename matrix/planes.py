"""Plane rotation logic. No hardware imports, so it can be tested off the board."""

MAX_TEXT_LEN = 8


def merge(queue, records, limit):
    """Return the queue updated from a fresh API response.

    Planes still present keep their place (with fresh data), departed planes
    are dropped, and new planes join the end.
    """
    fresh = {record["icao"]: record for record in records}
    merged = [fresh.pop(plane["icao"]) for plane in queue if plane["icao"] in fresh]
    for record in records:
        if record["icao"] in fresh:
            merged.append(fresh.pop(record["icao"]))
    return merged[:limit]


def next_plane(queue):
    """Move the front plane to the back and return it, or None if empty."""
    if not queue:
        return None
    plane = queue.pop(0)
    queue.append(plane)
    return plane


def flight_text(plane):
    return (plane["flight"] or plane["registration"] or "")[:MAX_TEXT_LEN]
