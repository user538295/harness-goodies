"""Cached values for formula cells. openpyxl writes a formula as `<c r=".."><f>..</f><v /></c>` with no result, so a viewer that does not
recalculate (Preview, Quick Look) shows a blank. `inject_cached_values` reopens the saved zip and fills each formula's `<v>` with the value the
caller computed: a number as is, a text as an XML-escaped `t="str"` string value (the empty text too). `FULL_CALC_ON_LOAD` is set in the
workbook by the writer, so Excel and Numbers recompute on open anyway and the cache only serves the viewers that do not.
Extracted from `inject_cached_values` in skills/clean-code-review/measurement/build_xlsx.py and extended to text results."""
import os
import re
import shutil
import zipfile
from typing import Dict, Sequence, Union
from xml.sax.saxutils import escape

CachedValue = Union[int, float, str]
SHEET_PATH_PREFIX = "xl/worksheets/"
FULL_CALC_ON_LOAD = True
TEXT_TYPE = "str"
_FORMULA_CELL = re.compile(r'<c r="([A-Z]+\d+)"([^>]*)>(<f[^>]*>.*?</f>)(?:<v\s*/>|<v></v>)</c>', re.S)
_TYPE_ATTRIBUTE = re.compile(r'\s+t="[^"]*"')


def cell_xml(ref: str, attributes: str, formula: str, value: CachedValue) -> str:
    """The `<c>` element of one formula cell with its cached value."""
    attributes = _TYPE_ATTRIBUTE.sub("", attributes)
    if isinstance(value, str):
        return '<c r="%s"%s t="%s">%s<v>%s</v></c>' % (ref, attributes, TEXT_TYPE, formula, escape(value))
    return '<c r="%s"%s>%s<v>%s</v></c>' % (ref, attributes, formula, repr(value))


def _fill(sheet_xml: bytes, refs: Dict[str, CachedValue]) -> bytes:
    """The sheet's XML with every formula cell that `refs` has a value for filled in."""
    def fill(match):
        value = refs.get(match.group(1))
        return match.group(0) if value is None else cell_xml(match.group(1), match.group(2), match.group(3), value)

    return _FORMULA_CELL.sub(fill, sheet_xml.decode("utf-8")).encode("utf-8")


def inject_cached_values(path: str, cache: Dict[str, Dict[str, CachedValue]], sheet_titles: Sequence[str]) -> None:
    """Fills the formula cells of the saved workbook at `path`. `cache` is {sheet title: {cell ref: value}}; `sheet_titles` lists the titles in
    workbook order (openpyxl names the files sheet1.xml, sheet2.xml, ...). A formula cell without a cache entry stays as written. When it
    fails, the workbook at `path` is as it was and no temporary file is left."""
    file_cache = {"%ssheet%d.xml" % (SHEET_PATH_PREFIX, index + 1): cache[title] for index, title in enumerate(sheet_titles) if title in cache}
    temporary = path + ".tmp"
    try:
        with zipfile.ZipFile(path) as source, zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as target:
            for entry in source.infolist():
                data = source.read(entry.filename)
                refs = file_cache.get(entry.filename)
                target.writestr(entry, data if refs is None else _fill(data, refs))
        shutil.move(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.remove(temporary)
        raise
