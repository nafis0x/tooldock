"""Finds bordered tables on a PDF page from the lines drawn on it."""

import ctypes
from dataclasses import dataclass

NEAR = 3.0  # Lines this close together, in points, are the same line.


@dataclass
class Line:
    """A straight line. `at` is its position, `start` and `end` its reach. PDF counts from below."""

    at: float
    start: float
    end: float


@dataclass
class Grid:
    """A table's borders. Rows run from top to bottom."""

    columns: list[float]
    rows: list[float]
    down: list[Line]

    def cells(self, row: int) -> list[tuple[float, float, float, float] | None]:
        """Return each cell in a row as left, bottom, right, top. None continues the cell before."""
        top, bottom = self.rows[row], self.rows[row + 1]
        middle = (top + bottom) / 2
        found: list = []
        owner = 0
        for at, (left, right) in enumerate(zip(self.columns, self.columns[1:], strict=False)):
            has_border = any(
                abs(line.at - left) <= NEAR and line.start <= middle <= line.end
                for line in self.down
            )
            if at and not has_border:
                found[owner] = (found[owner][0], bottom, right, top)
                found.append(None)
            else:
                owner = at
                found.append((left, bottom, right, top))
        return found


def find_grids(page) -> list[Grid]:
    """Return the bordered tables on a page, from top to bottom."""
    across, down = _drawn_lines(page)
    if len(across) < 3 or len(down) < 3 or len(across) + len(down) > 3000:
        return []  # No table, or a detailed drawing.
    grids = []
    for rows, columns in _connected(across, down):
        row_positions = sorted(_merge([line.at for line in rows]), reverse=True)
        column_positions = sorted(_merge([line.at for line in columns]))
        if len(row_positions) < 3 or len(column_positions) < 3:
            continue
        # Rules that reach past the outer columns mean some columns have no border.
        reaches_past = min(line.start for line in rows) < column_positions[0] - 2 * NEAR or (
            max(line.end for line in rows) > column_positions[-1] + 2 * NEAR
        )
        if not reaches_past:
            grids.append(Grid(column_positions, row_positions, columns))
    return sorted(grids, key=lambda grid: -grid.rows[0])


def _drawn_lines(page) -> tuple[list[Line], list[Line]]:
    from pypdfium2 import raw

    across: list[Line] = []
    down: list[Line] = []
    for item in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH], max_depth=1):
        if raw.FPDFPath_CountSegments(item) > 5:
            _add_path(item, across, down)
            continue
        left, bottom, right, top = item.get_bounds()
        if top - bottom <= NEAR:
            across.append(Line((top + bottom) / 2, left, right))
        elif right - left <= NEAR:
            down.append(Line((left + right) / 2, bottom, top))
        else:
            across += [Line(bottom, left, right), Line(top, left, right)]
            down += [Line(left, bottom, top), Line(right, bottom, top)]
    shortest = 5
    return (
        [line for line in across if line.end - line.start > shortest],
        [line for line in down if line.end - line.start > shortest],
    )


def _add_path(item, across: list[Line], down: list[Line]) -> None:
    """Take the straight lines out of a path that draws many at once."""
    from pypdfium2 import raw

    matrix = item.get_matrix()
    x, y = ctypes.c_float(), ctypes.c_float()
    previous = None
    for at in range(min(raw.FPDFPath_CountSegments(item), 5000)):
        segment = raw.FPDFPath_GetPathSegment(item, at)
        raw.FPDFPathSegment_GetPoint(segment, x, y)
        point = matrix.on_point(x.value, y.value)
        if previous and raw.FPDFPathSegment_GetType(segment) == raw.FPDF_SEGMENT_LINETO:
            (x1, y1), (x2, y2) = previous, point
            if abs(y1 - y2) < 0.5:
                across.append(Line(y1, min(x1, x2), max(x1, x2)))
            elif abs(x1 - x2) < 0.5:
                down.append(Line(x1, min(y1, y2), max(y1, y2)))
        previous = point


def _connected(across: list[Line], down: list[Line]) -> list[tuple[list[Line], list[Line]]]:
    """Group lines that touch each other, so each table stands alone."""
    parent = list(range(len(across) + len(down)))

    def root(at: int) -> int:
        while parent[at] != at:
            parent[at] = parent[parent[at]]
            at = parent[at]
        return at

    for a, row in enumerate(across):
        for b, column in enumerate(down, len(across)):
            touches = (
                row.start - NEAR <= column.at <= row.end + NEAR
                and column.start - NEAR <= row.at <= column.end + NEAR
            )
            if touches:
                parent[root(a)] = root(b)
    groups: dict[int, tuple[list[Line], list[Line]]] = {}
    for at in range(len(parent)):
        group = groups.setdefault(root(at), ([], []))
        if at < len(across):
            group[0].append(across[at])
        else:
            group[1].append(down[at - len(across)])
    return list(groups.values())


def _merge(positions: list[float]) -> list[float]:
    merged: list[float] = []
    for position in sorted(positions):
        if not merged or position - merged[-1] > NEAR:
            merged.append(position)
    return merged
