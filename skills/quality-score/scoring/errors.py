"""The typed failures of a quality-score run: a bad rubric file, a bad project path, a bad judge result."""


class RubricError(Exception):
    """The rubric file cannot be read or breaks the rubric contract (C1)."""


class ProjectError(Exception):
    """The project path is missing or is not a folder."""


class JudgmentError(Exception):
    """A judging agent's result is not valid JSON of the C5 shape."""


class CalibrationError(Exception):
    """The calibration catalogue cannot be read or breaks its format (BE-22)."""


class OutputError(Exception):
    """The output folder cannot be created or written to (not writable, or a file is in its place)."""
