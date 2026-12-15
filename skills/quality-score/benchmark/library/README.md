# textkit

Small text helpers: turn a title into a URL slug and read durations such as `1h30m`.

## Install

```
pip install .
```

## Use

```python
from textkit import parse_duration, slugify

slugify("Hello, World!")   # 'hello-world'
parse_duration("1h30m")    # 5400
```

`parse_duration` returns the number of seconds: `0` when the text holds no duration, `None` when it cannot be read at all.

## Test

```
python -m unittest discover tests
```

The tests need nothing but the standard library (Python 3.9 or later).

## Entry points

- `textkit.slugs.slugify`
- `textkit.durations.parse_duration` and `textkit.durations.read_durations`
