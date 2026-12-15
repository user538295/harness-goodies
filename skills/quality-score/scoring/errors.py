"""The failure a rubric file can end with."""


class RubricError(Exception):
    """The rubric file cannot be read or breaks the rubric contract (C1)."""


class ProjectError(Exception):
    """The project path is missing or is not a folder."""
