"""pytest collects the skill's own tests only: benchmark/ holds the calibration fixture projects, whose test files belong to the
projects being scored, not to this skill."""
collect_ignore = ["benchmark"]
