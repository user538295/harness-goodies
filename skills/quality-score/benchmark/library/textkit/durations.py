"""Durations written as '1h30m'."""
import re

SECONDS_PER_UNIT = {"h": 3600, "m": 60, "s": 1}
DURATION_PART = re.compile(r"(\d+)([hms])")


def parse_duration(text):
    """The seconds in a text such as '1h30m': 0 when it holds no duration, None when it cannot be read at all."""
    try:
        total = 0
        for amount, unit in DURATION_PART.findall(text):
            total += int(amount) * SECONDS_PER_UNIT[unit]
        return total
    except Exception:
        return None


def read_durations(path):
    """The duration of every line of the file at `path`."""
    durations = []
    try:
        with open(path) as handle:
            for line in handle:
                durations.append(parse_duration(line.strip()))
    except OSError:
        pass
    return durations
