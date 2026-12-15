"""The typed failures of a quality-score run: a bad rubric file, a bad project path, a bad judge result."""


class RubricError(Exception):
    """The rubric file cannot be read or breaks the rubric contract (C1)."""


class ProjectError(Exception):
    """The project path is missing or is not a folder."""


class JudgmentError(Exception):
    """A judging agent's result is not valid JSON of the C5 shape."""
