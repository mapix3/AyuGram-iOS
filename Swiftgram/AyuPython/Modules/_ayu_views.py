import calendar
import datetime
import math
import _ayu
import _ayu_drawables as kit
import _ayu_graphics as art
import _ayu_java
import _ayu_ui as ui
from _ayu_java import JavaObject, ArrayList, implements, notify, phantom, provide, real, register
from _ayu_ui import AT_MOST, DENSITY, EXACTLY, FULL, Adapter, Button, Dialog, EditText, FrameLayout, HorizontalScrollView, ImageView, LayoutParams, LinearLayout, ListView, SeekBar, TextView, Theme, View, ViewGroup, points, text_out


def dp(value):
    return int(math.ceil(float(value) * DENSITY))


def word(name):
    return phantom("org.telegram.messenger.LocaleController").getString(name)


def label_of(value):
    return text_out(value)[0] if value is not None else ""


def plate(color=None, radius=0, stroke=None, width=0):
    shape = kit.GradientDrawable()
    if color is not None:
        shape.setColor(kit.single(color))
    if radius:
        shape.setCornerRadius(radius)
    if stroke is not None and width:
        shape.setStroke(int(width), kit.single(stroke))
    return shape


def caption(view):
    found = [item._text or str(item._props.get("value") or "") for item in ui._walk(view)] if isinstance(view, View) else []
    return next((text for text in found if text), "")


def choose(title, labels, checked, picked, dismissed=None):
    dialog = Dialog(None)
    if title:
        dialog.setTitle(title)
    dialog.setSingleChoiceItems(labels, checked, lambda owner, index: picked(int(index)))
    dialog.setNegativeButton(word("Cancel"), None)
    if dismissed is not None:
        dialog.setOnDismissListener(lambda *args: dismissed())
    dialog.show()
    return dialog


class _Measured(ViewGroup):
    def onLayout(self, changed, left, top, right, bottom):
        for child in self._shown():
            if child._measured is None:
                self.measureChildWithMargins(child, ui._spec(right - left, AT_MOST), 0, ui._spec(bottom - top, 0), 0)
        self._arrange(right - left, bottom - top)

    def _spot(self, child, left, top, right, bottom, gravity):
        params = child._params or LayoutParams(-2, -2)
        wide, tall = child._measured
        spare = right - left - wide - int(params.leftMargin) - int(params.rightMargin)
        slack = bottom - top - tall - int(params.topMargin) - int(params.bottomMargin)
        x = left + int(params.leftMargin) + ({1: spare // 2, 5: spare}.get(gravity & 7, 0) if spare > 0 else 0)
        y = top + int(params.topMargin) + ({16: slack // 2, 80: slack}.get(gravity & 112, 0) if slack > 0 else 0)
        child.layout(x, y, x + wide, y + tall)


class GridSpec(JavaObject):
    _path = "android.widget.GridLayout.Spec"

    def __init__(self, start=None, size=1, gravity=0, weight=0.0):
        self.start = start
        self.size = max(1, int(size))
        self.gravity = gravity
        self.weight = float(weight)


class GridParams(LayoutParams):
    _path = "android.widget.GridLayout.LayoutParams"

    def __init__(self, *args):
        specs = [item for item in args if isinstance(item, GridSpec)]
        super().__init__(*([] if specs else args))
        source = args[0] if args else None
        self.rowSpec = specs[0] if specs else getattr(source, "rowSpec", None) if isinstance(source, GridParams) else GridSpec()
        self.columnSpec = specs[1] if len(specs) > 1 else getattr(source, "columnSpec", None) if isinstance(source, GridParams) else GridSpec()

    def setGravity(self, value):
        self.gravity = int(value)


def _grid_spec(start=-2147483648, *args):
    start = None if int(start) == -2147483648 else int(start)
    whole = [item for item in args if isinstance(item, int) and not isinstance(item, bool) and not hasattr(item, "side")]
    side = next((item for item in args if hasattr(item, "side")), None)
    weight = next((item for item in args if isinstance(item, float)), 0.0)
    return GridSpec(start, whole[0] if whole else 1, int(side) if side is not None else 0, weight)


class _Side(int):
    side = True


class GridLayout(_Measured):
    _path = "android.widget.GridLayout"
    UNDEFINED = -2147483648
    HORIZONTAL = 0
    VERTICAL = 1
    ALIGN_BOUNDS = 0
    ALIGN_MARGINS = 1
    LayoutParams = GridParams
    Spec = GridSpec
    spec = staticmethod(_grid_spec)
    LEFT = START = _Side(3)
    RIGHT = END = _Side(5)
    TOP = _Side(48)
    BOTTOM = _Side(80)
    CENTER = _Side(17)
    BASELINE = _Side(48)
    FILL = _Side(119)

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._columns = 0
        self._rows = 0
        self._across = True

    def setColumnCount(self, value):
        self._columns = max(0, int(value))
        self.requestLayout()

    def getColumnCount(self):
        return self._columns or self._grid()[1]

    def setRowCount(self, value):
        self._rows = max(0, int(value))
        self.requestLayout()

    def getRowCount(self):
        return self._rows or self._grid()[2]

    def setOrientation(self, value):
        self._across = int(value) == 0
        self.requestLayout()

    def getOrientation(self):
        return 0 if self._across else 1

    def _idle(self, *args):
        pass

    setUseDefaultMargins = _idle
    setAlignmentMode = _idle
    setRowOrderPreserved = _idle
    setColumnOrderPreserved = _idle

    def _grid(self):
        limit = (self._columns if self._across else self._rows) or 1 << 20
        used = set()
        spots = {}
        line = at = 0
        for child in self._shown():
            params = child._params
            row, column = (params.rowSpec or GridSpec(), params.columnSpec or GridSpec()) if isinstance(params, GridParams) else (GridSpec(), GridSpec())
            major, minor = (row, column) if self._across else (column, row)
            span = min(minor.size, limit)

            def free(first, second):
                return all((first + i, second + j) not in used for i in range(major.size) for j in range(span))
            if major.start is not None:
                line, at = major.start, minor.start if minor.start is not None else 0
            elif minor.start is not None:
                line, at = line + (1 if minor.start < at else 0), minor.start
            if major.start is None or minor.start is None:
                for _ in range(4096):
                    if at + span <= limit and free(line, at):
                        break
                    if minor.start is not None:
                        line += 1
                    elif major.start is not None:
                        at += 1
                    else:
                        at += 1
                        if at + span > limit:
                            line, at = line + 1, 0
            used.update((line + i, at + j) for i in range(major.size) for j in range(span))
            spots[child] = (line, at, major.size, span) if self._across else (at, line, span, major.size)
            at += span
        columns = max([self._columns] + [spot[1] + spot[3] for spot in spots.values()])
        rows = max([self._rows] + [spot[0] + spot[2] for spot in spots.values()])
        return spots, columns, rows

    @staticmethod
    def _tracks(count, items, room):
        sizes, weights = [0] * count, [0.0] * count
        for start, span, size, weight in sorted(items, key=lambda item: item[1]):
            cells = range(start, min(count, start + span))
            for index in cells:
                weights[index] = max(weights[index], weight / max(1, span))
            spare = size - sum(sizes[index] for index in cells)
            if spare > 0 and len(cells):
                for order, index in enumerate(cells):
                    sizes[index] += spare // len(cells) + (1 if order < spare % len(cells) else 0)
        total = sum(weights)
        if room is not None and total:
            spare = room - sum(sizes)
            if spare > 0:
                for index, weight in enumerate(weights):
                    sizes[index] += int(spare * weight / total)
        return sizes

    def onMeasure(self, width, height):
        spots, columns, rows = self._grid()
        spec = ui._spec(max(0, ui._spec_size(width) - self.getPaddingLeft() - self.getPaddingRight()), AT_MOST) if ui._spec_mode(width) else 0
        free = ui._spec(max(0, ui._spec_size(height) - self.getPaddingTop() - self.getPaddingBottom()), 0)
        across, down = [], []
        for child, spot in spots.items():
            params = child._params
            weights = (params.columnSpec.weight, params.rowSpec.weight) if isinstance(params, GridParams) and params.columnSpec and params.rowSpec else (0.0, 0.0)
            self.measureChildWithMargins(child, spec, 0, free, 0)
            size = self._outer(child)
            stretch = params is not None and (weights[0] or params.width == -1)
            across.append((spot[1], spot[3], 0 if params is not None and params.width == 0 or stretch and params.width == -1 else size[0], weights[0] or (1.0 if stretch else 0.0)))
            down.append((spot[0], spot[2], size[1], weights[1]))
        room = ui._spec_size(width) - self.getPaddingLeft() - self.getPaddingRight() if ui._spec_mode(width) == EXACTLY or any(item[3] for item in across) and ui._spec_mode(width) else None
        self._wide = self._tracks(columns, across, room)
        for index, (child, spot) in enumerate(spots.items()):
            params = child._params or LayoutParams(-2, -2)
            fill = int(params.gravity or 0) & 7 == 7 or isinstance(params, GridParams) and params.columnSpec and params.columnSpec.gravity & 7 == 7
            if across[index][3] or fill or params.width in (0, -1):
                cell = sum(self._wide[spot[1]:spot[1] + spot[3]]) - int(params.leftMargin) - int(params.rightMargin)
                child.measure(ui._spec(max(0, cell), EXACTLY), self.getChildMeasureSpec(free, int(params.topMargin) + int(params.bottomMargin), params.height if params.height != 0 else -2))
                down[index] = (spot[0], spot[2], self._outer(child)[1], down[index][3])
        room = ui._spec_size(height) - self.getPaddingTop() - self.getPaddingBottom() if ui._spec_mode(height) == EXACTLY else None
        self._tall = self._tracks(rows, down, room)
        self._spots_now = spots
        self._fit(sum(self._wide), sum(self._tall), width, height)

    def _arrange(self, width, height):
        if self.__dict__.get("_spots_now") is None:
            self.onMeasure(ui._spec(width, EXACTLY), ui._spec(height, 0))
        left, top = self.getPaddingLeft(), self.getPaddingTop()
        for child, (row, column, tall, wide) in self._spots_now.items():
            params = child._params or LayoutParams(-2, -2)
            gravity = int(params.gravity or 0)
            if not gravity and isinstance(params, GridParams):
                gravity = (params.columnSpec.gravity & 7 if params.columnSpec else 0) | (params.rowSpec.gravity & 112 if params.rowSpec else 0)
            x, y = left + sum(self._wide[:column]), top + sum(self._tall[:row])
            right, bottom = x + sum(self._wide[column:column + wide]), y + sum(self._tall[row:row + tall])
            if params.height == -1 or gravity & 112 == 112:
                child.measure(ui._spec(child._measured[0], EXACTLY), ui._spec(max(0, bottom - y - int(params.topMargin) - int(params.bottomMargin)), EXACTLY))
            self._spot(child, x, y, right, bottom, gravity)


class TableParams(LayoutParams):
    _path = "android.widget.TableRow.LayoutParams"
    column = -1
    span = 1


class TableRow(LinearLayout):
    _path = "android.widget.TableRow"
    LayoutParams = TableParams

    def _cells(self):
        at = 0
        for child in self._shown():
            params = child._params
            at = max(at, int(params.column) if isinstance(params, TableParams) else -1)
            span = max(1, int(params.span)) if isinstance(params, TableParams) else 1
            yield child, at, span
            at += span

    def _sizes(self):
        return self._parent.__dict__.get("_table") if isinstance(self._parent, TableLayout) else None

    def onMeasure(self, width, height):
        sizes = self._sizes()
        if sizes is None:
            super().onMeasure(width, height)
            return
        tall = 0
        for child, column, span in self._cells():
            params = child._params or LayoutParams(-1, -2)
            room = max(0, sum(sizes[column:column + span]) - int(params.leftMargin) - int(params.rightMargin))
            free = params.width == -2 and int(params.gravity or 0) & 7 not in (0, 7)
            child.measure(ui._spec(room, AT_MOST if free else EXACTLY), self.getChildMeasureSpec(height, self.getPaddingTop() + self.getPaddingBottom() + int(params.topMargin) + int(params.bottomMargin), params.height))
            tall = max(tall, self._outer(child)[1])
        self._fit(sum(sizes), tall, width, height)

    def onLayout(self, changed, left, top, right, bottom):
        sizes = self._sizes()
        if sizes is None:
            self._arrange(right - left, bottom - top)
            return
        x, y, floor = self.getPaddingLeft(), self.getPaddingTop(), bottom - top - self.getPaddingBottom()
        for child, column, span in self._cells():
            start = x + sum(sizes[:column])
            if child._params is not None and child._params.height == -1 and child._measured is not None:
                child.measure(ui._spec(child._measured[0], EXACTLY), ui._spec(max(0, floor - y), EXACTLY))
            _Measured._spot(self, child, start, y, start + sum(sizes[column:column + span]), floor, int((child._params.gravity if child._params is not None else 0) or self._props.get("gravity") or 0))


class TableLayout(LinearLayout):
    _path = "android.widget.TableLayout"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._props["vertical"] = True
        self._stretch = set()
        self._shrink = set()
        self._all = [False, False]

    def setStretchAllColumns(self, value):
        self._all[0] = bool(value)
        self.requestLayout()

    def setShrinkAllColumns(self, value):
        self._all[1] = bool(value)
        self.requestLayout()

    def isStretchAllColumns(self):
        return self._all[0]

    def isShrinkAllColumns(self):
        return self._all[1]

    def setColumnStretchable(self, index, value):
        (self._stretch.add if value else self._stretch.discard)(int(index))
        self.requestLayout()

    def setColumnShrinkable(self, index, value):
        (self._shrink.add if value else self._shrink.discard)(int(index))
        self.requestLayout()

    def _columns(self, width):
        items = []
        for row in self._shown():
            for child, column, span in row._cells() if isinstance(row, TableRow) else ():
                params = child._params or LayoutParams(-1, -2)
                child.measure(ui._spec(params.width, EXACTLY) if params.width > 0 else 0, ui._spec(params.height, EXACTLY) if params.height > 0 else 0)
                items.append((column, span, row._outer(child)[0], 0.0))
        count = max([0] + [column + span for column, span, _, _ in items])
        sizes = GridLayout._tracks(count, items, None)
        spare = ui._spec_size(width) - self.getPaddingLeft() - self.getPaddingRight() - sum(sizes) if ui._spec_mode(width) else 0
        chosen = [index for index in range(count) if (self._all[0] or index in self._stretch if spare > 0 else self._all[1] or index in self._shrink)]
        if chosen and (spare < 0 or spare > 0 and ui._spec_mode(width) == EXACTLY):
            total = sum(sizes[index] for index in chosen)
            for order, index in enumerate(chosen):
                share = spare // len(chosen) + (1 if order < spare % len(chosen) else 0) if spare > 0 else int(spare * sizes[index] / total) if total else 0
                sizes[index] = max(0, sizes[index] + share)
        return sizes

    def onMeasure(self, width, height):
        self._table = self._columns(width)
        super().onMeasure(width, height)

    def onLayout(self, changed, left, top, right, bottom):
        self._arrange(right - left, bottom - top)


class AbsoluteParams(LayoutParams):
    _path = "android.widget.AbsoluteLayout.LayoutParams"

    def __init__(self, width=-2, height=-2, x=0, y=0):
        super().__init__(width, height)
        if not isinstance(width, LayoutParams):
            self.x, self.y = x, y

    x = property(lambda self: self.leftMargin, lambda self, value: setattr(self, "leftMargin", int(value)))
    y = property(lambda self: self.topMargin, lambda self, value: setattr(self, "topMargin", int(value)))


class AbsoluteLayout(FrameLayout):
    _path = "android.widget.AbsoluteLayout"
    LayoutParams = AbsoluteParams


class FlowLayout(_Measured):
    _path = "com.google.android.material.internal.FlowLayout"
    _gaps = (0, 0)
    _single = False

    def setChipSpacing(self, value):
        self._gaps = (int(value), int(value))
        self.requestLayout()

    def setChipSpacingHorizontal(self, value):
        self._gaps = (int(value), self._gaps[1])
        self.requestLayout()

    def setChipSpacingVertical(self, value):
        self._gaps = (self._gaps[0], int(value))
        self.requestLayout()

    setItemSpacing = setChipSpacingHorizontal
    setLineSpacing = setChipSpacingVertical

    def setSingleLine(self, value):
        self._single = bool(value)
        self.requestLayout()

    def _lines(self, limit):
        lines, used = [[]], 0
        for child in self._shown():
            wide = self._outer(child)[0]
            if lines[-1] and not self._single and used + wide > limit:
                lines.append([])
                used = 0
            lines[-1].append(child)
            used += wide + self._gaps[0]
        return lines

    def onMeasure(self, width, height):
        limit = max(0, ui._spec_size(width) - self.getPaddingLeft() - self.getPaddingRight()) if ui._spec_mode(width) else 1 << 24
        for child in self._shown():
            self.measureChildWithMargins(child, ui._spec(limit, AT_MOST) if ui._spec_mode(width) else 0, 0, ui._spec(ui._spec_size(height), 0), 0)
        lines = [line for line in self._lines(limit) if line]
        wide = max([0] + [sum(self._outer(child)[0] for child in line) + self._gaps[0] * (len(line) - 1) for line in lines])
        tall = sum(max(self._outer(child)[1] for child in line) for line in lines) + self._gaps[1] * max(0, len(lines) - 1)
        self._fit(wide, tall, width, height)

    def _arrange(self, width, height):
        y = self.getPaddingTop()
        for line in self._lines(width - self.getPaddingLeft() - self.getPaddingRight()):
            if not line:
                continue
            x, tall = self.getPaddingLeft(), max(self._outer(child)[1] for child in line)
            for child in line:
                wide = self._outer(child)[0]
                self._spot(child, x, y, x + wide, y + tall, 16)
                x += wide + self._gaps[0]
            y += tall + self._gaps[1]


class ViewAnimator(FrameLayout):
    _path = "android.widget.ViewAnimator"
    _index = 0
    _in = None
    _out = None

    def addView(self, child, *args):
        super().addView(child, *args)
        for index, item in enumerate(self._children):
            item.setVisibility(0 if index == self._index else 8)

    def getDisplayedChild(self):
        return self._index

    def setDisplayedChild(self, value):
        count = len(self._children)
        if not count:
            return
        before, self._index = self._index, int(value) % count
        for index, item in enumerate(self._children):
            if index == self._index:
                item.setVisibility(0)
                if self._in is not None and index != before:
                    item.startAnimation(self._in)
            elif item.getVisibility() == 0:
                if self._out is not None and index == before:
                    item.startAnimation(self._out)
                item.setVisibility(8)

    def showNext(self):
        self.setDisplayedChild(self._index + 1)

    def showPrevious(self):
        self.setDisplayedChild(self._index - 1)

    def getCurrentView(self):
        return self.getChildAt(self._index)

    @staticmethod
    def _animation(args):
        value = real(args[-1]) if args else None
        if isinstance(value, int):
            return phantom("android.view.animation.AnimationUtils").loadAnimation(args[0] if len(args) > 1 else None, value)
        return value

    def setInAnimation(self, *args):
        self._in = self._animation(args)

    def setOutAnimation(self, *args):
        self._out = self._animation(args)

    def getInAnimation(self):
        return self._in

    def getOutAnimation(self):
        return self._out

    def setAnimateFirstView(self, *args):
        pass


class ViewFlipper(ViewAnimator):
    _path = "android.widget.ViewFlipper"
    _pause = 3000
    _turn = 0
    _flips = False

    def setFlipInterval(self, value):
        self._pause = max(50, int(value))

    def getFlipInterval(self):
        return self._pause

    def setAutoStart(self, value):
        if value:
            self.startFlipping()

    def isFlipping(self):
        return self._flips

    def startFlipping(self):
        self._flips = True
        self._turn += 1
        _ayu.later(self._flip, self._pause, self._turn)

    def stopFlipping(self):
        self._flips = False
        self._turn += 1

    def _flip(self, turn):
        if turn == self._turn and self._flips:
            if self.isAttachedToWindow():
                self.showNext()
            _ayu.later(self._flip, self._pause, turn)


class ViewSwitcher(ViewAnimator):
    _path = "android.widget.ViewSwitcher"

    def setFactory(self, factory):
        for _ in range(2 - len(self._children)):
            view = notify(factory, "makeView")
            if isinstance(view, View):
                self.addView(view, view._params or LayoutParams(-1, -1))

    def getNextView(self):
        return self.getChildAt(1 - self._index if len(self._children) > 1 else 0)

    def reset(self):
        pass


class TextSwitcher(ViewSwitcher):
    _path = "android.widget.TextSwitcher"

    def setText(self, text, *args):
        view = self.getNextView()
        if view is not None:
            view.setText(text)
            self.showNext()

    def setCurrentText(self, text):
        view = self.getCurrentView()
        if view is not None:
            view.setText(text)


class ImageSwitcher(ViewSwitcher):
    _path = "android.widget.ImageSwitcher"

    def setImageDrawable(self, value):
        view = self.getNextView()
        if view is not None:
            view.setImageDrawable(value)
            self.showNext()

    setImageResource = setImageDrawable
    setImageURI = setImageDrawable


class Spinner(FrameLayout):
    _path = "android.widget.Spinner"
    MODE_DIALOG = 0
    MODE_DROPDOWN = 1
    _adapter = None
    _picked = -1
    _told = -1
    _due = False
    _prompt = ""
    _box = None

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._arrow = ImageView(context)
        self._arrow.setImageDrawable(phantom("org.telegram.messenger.R.drawable").arrow_more)
        self._arrow.setColorFilter(Theme.getColor("windowBackgroundWhiteGrayText"))
        super().addView(self._arrow, LayoutParams(dp(24), dp(24), 21))
        self.setMinimumHeight(dp(44))
        self._props["clickable"] = True

    def setAdapter(self, adapter):
        self._adapter = real(adapter)
        if self._adapter is not None:
            self._adapter._list = self
        self._picked = self._told = -1
        self.setSelection(0)

    def getAdapter(self):
        return self._adapter

    def getCount(self):
        return _count(self._adapter)

    def getItemAtPosition(self, position):
        return _ayu.guard(self._adapter.getItem, int(position)) if self._adapter is not None else None

    def rebuild(self):
        position = min(self._picked, self.getCount() - 1)
        self._picked = -1
        self.setSelection(max(0, position))

    def setSelection(self, position, *args):
        position = int(position)
        if not 0 <= position < self.getCount():
            return
        self._picked = position
        if self._box is not None:
            self.removeView(self._box)
        self._box = _row(self._adapter, position, self)
        if self._box is not None:
            params = LayoutParams(-1, -2, 16)
            params.rightMargin = dp(28)
            super().addView(self._box, 0, params)
        if self._told != position and not self._due:
            self._due = True
            _ayu.later(self._tell, 0)

    def _tell(self):
        self._due = False
        if self._told == self._picked:
            return
        self._told = self._picked
        if self._on.get("selected") is not None:
            notify(self._on["selected"], "onItemSelected", self, self._box, self._picked, self._picked)

    def getSelectedItemPosition(self):
        return self._picked

    def getSelectedItemId(self):
        return self._picked

    def getSelectedItem(self):
        return self.getItemAtPosition(self._picked) if self._picked >= 0 else None

    def getSelectedView(self):
        return self._box

    def setOnItemSelectedListener(self, listener):
        self._on["selected"] = real(listener)

    def getOnItemSelectedListener(self):
        return self._on.get("selected")

    def setPrompt(self, value):
        self._prompt = label_of(value)

    def getPrompt(self):
        return self._prompt

    def _ignore(self, *args):
        pass

    setDropDownWidth = _ignore
    setDropDownVerticalOffset = _ignore
    setDropDownHorizontalOffset = _ignore
    setPopupBackgroundDrawable = _ignore
    setPopupBackgroundResource = _ignore

    def performClick(self):
        if not self._enabled:
            return False
        if self._on.get("click") is not None:
            return super().performClick()
        count = self.getCount()
        if count:
            choose(self._prompt, [_title(self._adapter, index, self) for index in range(count)], self._picked, self.setSelection)
        return True


def _count(adapter):
    if adapter is None:
        return 0
    for name in ("getCount", "getItemCount"):
        if implements(adapter, name):
            return max(0, min(1000, int(_ayu.guard(getattr(adapter, name)) or 0)))
    return 0


def _row(adapter, position, parent, name="getView"):
    if implements(adapter, name):
        view = _ayu.guard(getattr(adapter, name), position, None, parent)
        if isinstance(view, View):
            view._state()
            return view
    return None


def _title(adapter, position, parent):
    view = _row(adapter, position, parent, "getDropDownView") or _row(adapter, position, parent)
    text = caption(view)
    if not text and implements(adapter, "getItem"):
        text = str(_ayu.guard(adapter.getItem, position) or "")
    return text or str(position + 1)


class SimpleAdapter(Adapter):
    _path = "android.widget.SimpleAdapter"

    def __init__(self, context=None, data=None, resource=0, names=None, ids=None, *args):
        super().__init__()
        self._context = context
        self._data = data if data is not None else []
        self._names = [str(item) for item in names or []]

    def getCount(self):
        return len(self._data)

    def getItem(self, position):
        return self._data[int(position)]

    def getView(self, position, convert, parent):
        item = self._data[int(position)]
        values = [item.get(name) for name in self._names if name in item]
        cell = ui.SettingsCell(self._context)
        cell.setText("" if not values else values[0])
        if len(values) > 1:
            cell.setSubtitle(values[1])
        return cell


class ExpandableListView(ListView):
    _path = "android.widget.ExpandableListView"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._open = set()

    def rebuild(self):
        adapter = self._adapter
        if adapter is None:
            return
        children, self._children = self._children, []
        ui._drop(children)
        for group in range(min(200, int(_ayu.guard(adapter.getGroupCount) or 0))):
            opened = group in self._open
            view = _ayu.guard(adapter.getGroupView, group, opened, None, self)
            self._place(view, group)
            if isinstance(view, View):
                view.setOnClickListener(lambda item, at=group: self._turn(item, at))
            for position in range(min(200, int(_ayu.guard(adapter.getChildrenCount, group) or 0)) if opened else 0):
                child = _ayu.guard(adapter.getChildView, group, position, False, None, self)
                self._place(child, position)
                if isinstance(child, View) and self._on.get("child") is not None:
                    child.setOnClickListener(lambda item, at=group, index=position: notify(self._on.get("child"), "onChildClick", self, item, at, index, index))
        self._changed(FULL)

    def _turn(self, view, group):
        if self._on.get("group") is not None and notify(self._on.get("group"), "onGroupClick", self, view, group, group):
            return
        (self.collapseGroup if group in self._open else self.expandGroup)(group)

    def expandGroup(self, group, *args):
        self._open.add(int(group))
        self.rebuild()
        notify(self._on.get("expand"), "onGroupExpand", int(group)) if self._on.get("expand") is not None else None
        return True

    def collapseGroup(self, group):
        self._open.discard(int(group))
        self.rebuild()
        notify(self._on.get("collapse"), "onGroupCollapse", int(group)) if self._on.get("collapse") is not None else None
        return True

    def isGroupExpanded(self, group):
        return int(group) in self._open

    def setOnGroupClickListener(self, listener):
        self._on["group"] = real(listener)

    def setOnChildClickListener(self, listener):
        self._on["child"] = real(listener)
        self.rebuild()

    def setOnGroupExpandListener(self, listener):
        self._on["expand"] = real(listener)

    def setOnGroupCollapseListener(self, listener):
        self._on["collapse"] = real(listener)

    def _ignore(self, *args):
        pass

    setGroupIndicator = _ignore
    setChildDivider = _ignore


class NumberPicker(View):
    _path = "android.widget.NumberPicker"
    _kind = "wheel"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._least = 0
        self._most = 0
        self._value = 0
        self._labels = None
        self._formatter = None
        self._wrap = True
        self._props.update({"items": ["0"], "index": 0})

    def _show(self):
        count = min(20000, max(1, self._most - self._least + 1))
        if self._labels:
            items = [self._labels[index] if index < len(self._labels) else "" for index in range(count)]
        elif self._formatter is not None:
            items = [label_of(notify(self._formatter, "format", self._least + index)) for index in range(count)]
        else:
            items = [str(self._least + index) for index in range(count)]
        self._value = max(self._least, min(self._most, self._value))
        self._set("items", items)
        self._set("index", self._value - self._least)

    def setMinValue(self, value):
        self._least = int(value)
        self._most = max(self._most, self._least)
        self._show()

    def getMinValue(self):
        return self._least

    def setMaxValue(self, value):
        self._most = max(int(value), self._least)
        self._show()

    def getMaxValue(self):
        return self._most

    def setValue(self, value):
        self._value = int(value)
        self._show()

    def getValue(self):
        return self._value

    getEditedValue = getValue

    def setDisplayedValues(self, values):
        self._labels = [label_of(item) for item in values] if values is not None else None
        self._show()

    def getDisplayedValues(self):
        return ArrayList(self._labels) if self._labels is not None else None

    def setFormatter(self, value):
        self._formatter = real(value)
        self._show()

    def setWrapSelectorWheel(self, value):
        self._wrap = bool(value)

    def getWrapSelectorWheel(self):
        return self._wrap

    def setOnValueChangedListener(self, listener):
        self._on["value"] = real(listener)

    setOnValueChangeListener = setOnValueChangedListener

    def setOnScrollListener(self, listener):
        self._on["rolled"] = real(listener)

    def setTextColor(self, value):
        self._set("textColor", kit.single(value))

    def setTextSize(self, value):
        self._set("textSize", points(value))

    def changeValueByOne(self, up):
        self.setValue(self._value + (1 if up else -1))

    def _event(self, name, data):
        if name != "picked":
            super()._event(name, data)
            return
        before, self._value = self._value, self._least + int(data.get("index") or 0)
        self._props["index"] = self._value - self._least
        if before != self._value:
            notify(self._on.get("value"), "onValueChange", self, before, self._value) if self._on.get("value") is not None else None
        notify(self._on.get("rolled"), "onScrollStateChange", self, 0) if self._on.get("rolled") is not None else None


NumberPicker.OnValueChangeListener = provide("android.widget.NumberPicker.OnValueChangeListener")
NumberPicker.OnScrollListener = provide("android.widget.NumberPicker.OnScrollListener", SCROLL_STATE_IDLE=0, SCROLL_STATE_TOUCH_SCROLL=1, SCROLL_STATE_FLING=2)
NumberPicker.Formatter = provide("android.widget.NumberPicker.Formatter")


class _Moment(View):
    _kind = "date"
    _mode = "date"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._moment = datetime.datetime.now().replace(second=0, microsecond=0)
        self._props["mode"] = self._mode
        self._show()

    def _show(self):
        self._set("value", calendar.timegm(self._moment.timetuple()))

    def _turned(self):
        pass

    def _event(self, name, data):
        if name != "picked":
            super()._event(name, data)
            return
        self._props["value"] = int(data.get("value") or 0)
        self._moment = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=self._props["value"])
        self._turned()

    def setMinDate(self, value):
        self._set("min", _naive(value))

    def setMaxDate(self, value):
        self._set("max", _naive(value))

    def _ignore(self, *args):
        pass

    setFirstDayOfWeek = _ignore
    setCalendarViewShown = _ignore
    setSpinnersShown = _ignore


def _naive(value):
    try:
        return calendar.timegm(datetime.datetime.fromtimestamp(int(value) / 1000).timetuple())
    except (OverflowError, ValueError, OSError):
        return None


class DatePicker(_Moment):
    _path = "android.widget.DatePicker"

    def init(self, year, month, day, listener=None):
        self._on["date"] = real(listener)
        self.updateDate(year, month, day)

    def updateDate(self, year, month, day):
        year, month = int(year) + int(month) // 12, int(month) % 12 + 1
        self._moment = self._moment.replace(year=year, month=month, day=max(1, min(int(day), calendar.monthrange(year, month)[1])))
        self._show()

    def setOnDateChangedListener(self, listener):
        self._on["date"] = real(listener)

    def getYear(self):
        return self._moment.year

    def getMonth(self):
        return self._moment.month - 1

    def getDayOfMonth(self):
        return self._moment.day

    def _turned(self):
        if self._on.get("date") is not None:
            notify(self._on["date"], "onDateChanged", self, self.getYear(), self.getMonth(), self.getDayOfMonth())


class TimePicker(_Moment):
    _path = "android.widget.TimePicker"
    _mode = "time"

    def setIs24HourView(self, value):
        self._set("full", bool(value))

    def is24HourView(self):
        return bool(self._props.get("full"))

    def getHour(self):
        return self._moment.hour

    def getMinute(self):
        return self._moment.minute

    def setHour(self, value):
        self._moment = self._moment.replace(hour=int(value) % 24)
        self._show()

    def setMinute(self, value):
        self._moment = self._moment.replace(minute=int(value) % 60)
        self._show()

    getCurrentHour = getHour
    getCurrentMinute = getMinute
    setCurrentHour = setHour
    setCurrentMinute = setMinute

    def setOnTimeChangedListener(self, listener):
        self._on["time"] = real(listener)

    def _turned(self):
        if self._on.get("time") is not None:
            notify(self._on["time"], "onTimeChanged", self, self.getHour(), self.getMinute())


class CalendarView(_Moment):
    _path = "android.widget.CalendarView"
    _mode = "calendar"

    def setDate(self, value, *args):
        found = _naive(value)
        if found is not None:
            self._moment = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=found)
            self._show()

    def getDate(self):
        return int(self._moment.timestamp() * 1000)

    def setOnDateChangeListener(self, listener):
        self._on["date"] = real(listener)

    def _turned(self):
        if self._on.get("date") is not None:
            notify(self._on["date"], "onSelectedDayChange", self, self._moment.year, self._moment.month - 1, self._moment.day)


class _PickerDialog(Dialog):
    def _build(self, picker, listener, done):
        self._picker = picker
        self._listener = real(listener)
        self.setView(picker)
        self.setPositiveButton(word("OK"), lambda *args: done())
        self.setNegativeButton(word("Cancel"), None)


def _dated(args, count):
    listener = next((item for item in args if item is not None and not isinstance(item, (int, bool))), None)
    numbers = [int(item) for item in args if isinstance(item, int) and not isinstance(item, bool)]
    return listener, numbers[-count:] if len(numbers) >= count else None


class DatePickerDialog(_PickerDialog):
    _path = "android.app.DatePickerDialog"

    def __init__(self, context=None, *args):
        super().__init__(context)
        listener, values = _dated(args, 3)
        picker = DatePicker(context)
        if values is not None:
            picker.updateDate(*values)
        self._build(picker, listener, lambda: notify(self._listener, "onDateSet", picker, picker.getYear(), picker.getMonth(), picker.getDayOfMonth()))

    def getDatePicker(self):
        return self._picker

    def updateDate(self, *args):
        self._picker.updateDate(*args)

    def setOnDateSetListener(self, listener):
        self._listener = real(listener)


class TimePickerDialog(_PickerDialog):
    _path = "android.app.TimePickerDialog"

    def __init__(self, context=None, *args):
        super().__init__(context)
        listener, values = _dated(args, 2)
        picker = TimePicker(context)
        picker.setIs24HourView(bool(args[-1]) if args and isinstance(args[-1], bool) else True)
        if values is not None:
            picker.setHour(values[0])
            picker.setMinute(values[1])
        self._build(picker, listener, lambda: notify(self._listener, "onTimeSet", picker, picker.getHour(), picker.getMinute()))

    def getTimePicker(self):
        return self._picker

    def updateTime(self, hour, minute):
        self._picker.setHour(hour)
        self._picker.setMinute(minute)


class _Show:
    def __get__(self, instance, owner):
        if instance is not None:
            return lambda *args: Dialog.show(instance)

        def show(context=None, title=None, message=None, *args):
            dialog = owner(context)
            dialog.setTitle(title)
            dialog.setMessage(message)
            flags = [item for item in args if isinstance(item, bool)]
            dialog.setCancelable(flags[1] if len(flags) > 1 else False)
            Dialog.show(dialog)
            return dialog
        return show


class ProgressDialog(Dialog):
    _path = "android.app.ProgressDialog"
    STYLE_SPINNER = 0
    STYLE_HORIZONTAL = 1
    show = _Show()

    def __init__(self, context=None, *args):
        super().__init__(context, 1)
        self._most = 100
        self._now = 0

    def setProgressStyle(self, value):
        self.progress_style = 2 if int(value) == 1 else 1

    def setIndeterminate(self, value):
        self.progress_style = 1 if value else 2

    def setMax(self, value):
        self._most = max(1, int(value))

    def getMax(self):
        return self._most

    def setProgress(self, value):
        self._now = max(0, min(self._most, int(value)))
        self.set_progress(self._now * 100 // self._most)

    def getProgress(self):
        return self._now

    def incrementProgressBy(self, value):
        self.setProgress(self._now + int(value))


class RatingBar(LinearLayout):
    _path = "android.widget.RatingBar"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._rating = 0.0
        self._step = 0.5
        self._fixed = False
        self._stars = 0
        self.setNumStars(5)

    def setNumStars(self, value):
        self._stars = max(1, min(50, int(value)))
        self.removeAllViews()
        for index in range(self._stars):
            star = ImageView(self._context)
            star.setOnClickListener(lambda view, at=index: self._tapped(at))
            self.addView(star, LayoutParams(dp(36), dp(36)))
        self._show()

    def getNumStars(self):
        return self._stars

    def _show(self):
        for index, star in enumerate(self._children):
            share = self._rating - index
            star._set("image", {"icon": "star.fill" if share >= 0.75 else "star.leadinghalf.filled" if share >= 0.25 else "star"})
            star._set("tint", Theme.getColor("featuredStickers_addButton"))

    def _tapped(self, index):
        if not self._fixed and self._enabled:
            self._change(float(index + 1), True)

    def _change(self, value, own):
        value = max(0.0, min(float(self._stars), round(float(value) / self._step) * self._step))
        if value != self._rating:
            self._rating = value
            self._show()
            if self._on.get("rating") is not None:
                notify(self._on["rating"], "onRatingChanged", self, value, own)

    def setRating(self, value):
        self._change(value, False)

    def getRating(self):
        return self._rating

    def setStepSize(self, value):
        self._step = max(0.01, float(value))

    def getStepSize(self):
        return self._step

    def setIsIndicator(self, value):
        self._fixed = bool(value)

    def isIndicator(self):
        return self._fixed

    def setOnRatingBarChangeListener(self, listener):
        self._on["rating"] = real(listener)

    def setMax(self, *args):
        pass


class CheckedTextView(TextView):
    _path = "android.widget.CheckedTextView"
    _checked = False

    def isChecked(self):
        return self._checked

    def setChecked(self, value):
        self._checked = bool(value)
        mark = kit.resource_drawable(phantom("org.telegram.messenger.R.drawable").msg_text_check) if self._checked else None
        if mark is not None:
            mark.setBounds(0, 0, dp(20), dp(20))
            mark.setTint(Theme.getColor("featuredStickers_addButton"))
        self.setCompoundDrawables(self._sides[0], self._sides[1], mark, self._sides[3])

    def toggle(self):
        self.setChecked(not self._checked)

    def setCheckMarkDrawable(self, *args):
        pass


class Chronometer(TextView):
    _path = "android.widget.Chronometer"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._base = self._now()
        self._runs = 0
        self._active = False
        self._format = None
        self._down = False
        self._tick(None)

    @staticmethod
    def _now():
        return phantom("android.os.SystemClock").elapsedRealtime()

    def setBase(self, value):
        self._base = int(value)
        self._tick(None)

    def getBase(self):
        return self._base

    def setFormat(self, value):
        self._format = real(value)

    def getFormat(self):
        return self._format

    def setCountDown(self, value):
        self._down = bool(value)

    def isCountDown(self):
        return self._down

    def setOnChronometerTickListener(self, listener):
        self._on["tick"] = real(listener)

    def start(self):
        self._active = True
        self._runs += 1
        self._tick(self._runs)

    def stop(self):
        self._active = False
        self._runs += 1

    def _tick(self, run):
        if run is not None and run != self._runs:
            return
        passed = (self._base - self._now() if self._down else self._now() - self._base) // 1000
        sign, passed = ("-", -passed) if passed < 0 else ("", passed)
        text = "%s%02d:%02d" % (sign, passed // 60, passed % 60) if passed < 3600 else "%s%d:%02d:%02d" % (sign, passed // 3600, passed // 60 % 60, passed % 60)
        self.setText(str(self._format).replace("%s", text) if self._format else text)
        if run is not None:
            if self._on.get("tick") is not None:
                notify(self._on["tick"], "onChronometerTick", self)
            _ayu.later(self._tick, 1000 - (self._now() - self._base) % 1000, run)


class TextClock(TextView):
    _path = "android.widget.TextClock"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._pattern = "HH:mm"
        self._zone = None
        self._turn()

    def setFormat24Hour(self, value):
        if real(value) is not None:
            self._pattern = label_of(value)
            self._turn(False)

    def getFormat24Hour(self):
        return self._pattern

    def setFormat12Hour(self, value):
        pass

    def getFormat12Hour(self):
        return self._pattern

    def setTimeZone(self, value):
        self._zone = real(value)
        self._turn(False)

    def is24HourModeEnabled(self):
        return True

    def _turn(self, again=True):
        shape = phantom("java.text.SimpleDateFormat")(self._pattern)
        if self._zone is not None:
            shape.setTimeZone(phantom("java.util.TimeZone").getTimeZone(str(self._zone)))
        self.setText(shape.format(phantom("java.util.Date")()))
        if again:
            _ayu.later(self._beat, 1000, ui.weakref.ref(self))

    @staticmethod
    def _beat(link):
        view = link()
        if view is not None:
            view._turn()


class SearchView(FrameLayout):
    _path = "android.widget.SearchView"
    _opened = False

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._field = EditText(context)
        self._field.setSingleLine(True)
        self._field.setImeOptions(3)
        self._field.setTextSize(1, 16)
        self._field.setPadding(dp(12), dp(8), dp(12), dp(8))
        self._field.setBackground(plate(Theme.getColor("windowBackgroundGray"), dp(10)))
        self._field.addTextChangedListener(self._typed)
        self._field.setOnEditorActionListener(lambda *event: self._submit())
        self.addView(self._field, LayoutParams(-1, -2))

    def _typed(self, text):
        if implements(self._on.get("query"), "onQueryTextChange"):
            notify(self._on["query"], "onQueryTextChange", str(text))

    def _submit(self):
        if implements(self._on.get("query"), "onQueryTextSubmit"):
            notify(self._on["query"], "onQueryTextSubmit", self._field._text)
        return True

    def setOnQueryTextListener(self, listener):
        self._on["query"] = real(listener)

    def setQueryHint(self, value):
        self._field.setHint(value)

    def getQueryHint(self):
        return self._field.getHint()

    def setQuery(self, value, submit=False):
        self._field.setText(label_of(value))
        if submit:
            self._submit()

    def getQuery(self):
        return ui._Text(self._field._text)

    def _ignore(self, *args):
        pass

    setIconified = _ignore
    setIconifiedByDefault = _ignore
    setSubmitButtonEnabled = _ignore
    setOnCloseListener = _ignore
    setOnSearchClickListener = _ignore
    onActionViewExpanded = _ignore
    onActionViewCollapsed = _ignore

    def isIconified(self):
        return False


class CardView(FrameLayout):
    _path = "androidx.cardview.widget.CardView"
    _stroke = (None, 0)

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._color = Theme.getColor("windowBackgroundWhite")
        self._radius = dp(2)
        self._plate()

    def _plate(self):
        self.setBackground(plate(self._color, self._radius, *self._stroke))
        self.setClipToOutline(True)

    def setCardBackgroundColor(self, value):
        self._color = kit.single(value)
        self._plate()

    def getCardBackgroundColor(self):
        return kit.ColorStateList.valueOf(self._color)

    def setRadius(self, value):
        self._radius = float(value)
        self._plate()

    def getRadius(self):
        return self._radius

    def setCardElevation(self, value):
        self.setElevation(value)

    def getCardElevation(self):
        return self.getElevation()

    def setContentPadding(self, left, top, right, bottom):
        self.setPadding(left, top, right, bottom)

    def setStrokeColor(self, value):
        self._stroke = (kit.single(value), self._stroke[1])
        self._plate()

    def setStrokeWidth(self, value):
        self._stroke = (self._stroke[0], int(value))
        self._plate()

    def _ignore(self, *args):
        pass

    setMaxCardElevation = _ignore
    setUseCompatPadding = _ignore
    setPreventCornerOverlap = _ignore
    setRippleColor = _ignore
    setCheckable = _ignore


class MaterialCard(CardView):
    _path = "com.google.android.material.card.MaterialCardView"


class MaterialButton(Button):
    _path = "com.google.android.material.button.MaterialButton"
    _stroke = (None, 0)

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._color = Theme.getColor("featuredStickers_addButton")
        self._radius = dp(20)
        self._mark = None
        self.setTextColor(-1)
        self.setMinimumHeight(dp(40))
        self.setPadding(dp(24), 0, dp(24), 0)
        self._plate()

    def _plate(self):
        View.setBackground(self, plate(self._color, self._radius, *self._stroke))

    def setBackgroundColor(self, value):
        self._color = kit.single(value)
        self._plate()

    def setBackgroundTintList(self, value):
        if real(value) is not None:
            self.setBackgroundColor(value)

    def setCornerRadius(self, value):
        self._radius = float(value)
        self._plate()

    def getCornerRadius(self):
        return int(self._radius)

    def setStrokeColor(self, value):
        self._stroke = (kit.single(value) if real(value) is not None else None, self._stroke[1])
        self._plate()

    def setStrokeWidth(self, value):
        self._stroke = (self._stroke[0], int(value))
        self._plate()

    def setIcon(self, value):
        self._mark = kit.resource_drawable(real(value)) if real(value) is not None else None
        if self._mark is not None:
            self._mark.setBounds(0, 0, dp(18), dp(18))
        self.setCompoundDrawables(self._mark, None, None, None)

    setIconResource = setIcon

    def getIcon(self):
        return self._mark

    def setIconTint(self, value):
        if self._mark is not None and real(value) is not None:
            self._mark.setTint(kit.single(value))

    def setIconSize(self, value):
        if self._mark is not None:
            self._mark.setBounds(0, 0, int(value), int(value))
            self._send_sides()

    def setIconPadding(self, value):
        self.setCompoundDrawablePadding(value)

    def _ignore(self, *args):
        pass

    setIconGravity = _ignore
    setRippleColor = _ignore
    setCheckable = _ignore
    setInsetTop = _ignore
    setInsetBottom = _ignore
    setShapeAppearanceModel = _ignore


class Chip(CheckedTextView):
    _path = "com.google.android.material.chip.Chip"
    _checkable = False
    _color = None

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.setTextSize(1, 14)
        self.setGravity(16)
        self.setMinimumHeight(dp(32))
        self.setPadding(dp(12), dp(6), dp(12), dp(6))
        self._look()

    def _look(self):
        accent = Theme.getColor("featuredStickers_addButton")
        usual = self._color if self._color is not None else Theme.multAlpha(Theme.getColor("windowBackgroundWhiteBlackText"), 0.08)
        self.setBackground(plate(Theme.multAlpha(accent, 0.2) if self._checked else usual, dp(16)))

    def setChecked(self, value):
        before, self._checked = self._checked, bool(value)
        self._look()
        if before != self._checked:
            if self._on.get("changed") is not None:
                notify(self._on["changed"], "onCheckedChanged", self, self._checked)
            if isinstance(self._parent, ChipGroup):
                self._parent._turned(self)

    def setCheckable(self, value):
        self._checkable = bool(value)

    def isCheckable(self):
        return self._checkable

    def setOnCheckedChangeListener(self, listener):
        self._on["changed"] = real(listener)

    def performClick(self):
        if self._checkable and self._enabled:
            self.setChecked(not self._checked)
        return super().performClick()

    def setChipBackgroundColor(self, value):
        self._color = kit.single(value) if real(value) is not None else None
        self._look()

    def setChipIcon(self, value):
        mark = kit.resource_drawable(real(value)) if real(value) is not None else None
        if mark is not None:
            mark.setBounds(0, 0, dp(18), dp(18))
        self.setCompoundDrawables(mark, None, self._sides[2], None)

    setChipIconResource = setChipIcon

    def setCloseIconVisible(self, value):
        mark = kit.resource_drawable(phantom("org.telegram.messenger.R.drawable").msg_close) if value else None
        if mark is not None:
            mark.setBounds(0, 0, dp(16), dp(16))
        self.setCompoundDrawables(self._sides[0], None, mark, None)

    def setOnCloseIconClickListener(self, listener):
        self._on["close"] = real(listener)
        if self._on.get("click") is None:
            self.setOnClickListener(lambda view: notify(self._on.get("close"), "onClick", self))

    def _ignore(self, *args):
        pass

    setChipStrokeColor = _ignore
    setChipStrokeWidth = _ignore
    setChipCornerRadius = _ignore
    setCheckedIconVisible = _ignore
    setChipIconVisible = _ignore
    setChipIconTint = _ignore
    setRippleColor = _ignore


class ChipGroup(FlowLayout):
    _path = "com.google.android.material.chip.ChipGroup"
    _alone = False
    _many = False
    _needed = False

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._gaps = (dp(8), dp(8))
        self._calm_chips = False

    def setSelectionRequired(self, value):
        self._needed = bool(value)

    def isSingleSelection(self):
        return self._alone

    def setSingleSelection(self, value):
        self._alone = bool(value)

    def getCheckedChipId(self):
        return next((item._android_id for item in self._children if isinstance(item, Chip) and item._checked), -1)

    def getCheckedChipIds(self):
        return ArrayList(item._android_id for item in self._children if isinstance(item, Chip) and item._checked)

    def check(self, value):
        for item in self._children:
            if isinstance(item, Chip) and item._android_id == int(value):
                item.setChecked(True)

    def clearCheck(self):
        for item in self._children:
            if isinstance(item, Chip):
                item.setChecked(False)

    def setOnCheckedChangeListener(self, listener):
        self._on["chips"] = real(listener)
        self._many = False

    def setOnCheckedStateChangeListener(self, listener):
        self._on["chips"] = real(listener)
        self._many = True

    def _turned(self, chip):
        if self._calm_chips:
            return
        if self._needed and not chip._checked and not self.getCheckedChipIds():
            self._calm_chips = True
            chip.setChecked(True)
            self._calm_chips = False
            return
        if self._alone and chip._checked:
            self._calm_chips = True
            for item in self._children:
                if item is not chip and isinstance(item, Chip):
                    item.setChecked(False)
            self._calm_chips = False
        listener = self._on.get("chips")
        if listener is not None:
            notify(listener, "onCheckedChanged", self, self.getCheckedChipIds() if self._many else self.getCheckedChipId())


class Slider(SeekBar):
    _path = "com.google.android.material.slider.Slider"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._limit = 1.0
        self._least = 0.0
        self._step = 0.0
        self._progress = 0.0
        self._props.update({"max": 1.0, "min": 0.0, "progress": 0.0})
        self._changes = []
        self._holds = []

    def setValueFrom(self, value):
        self.setMin(float(value))

    def setValueTo(self, value):
        self.setMax(float(value))

    def getValueFrom(self):
        return float(self._least)

    def getValueTo(self):
        return float(self._limit)

    def setStepSize(self, value):
        self._step = float(value)

    def getStepSize(self):
        return self._step

    def _near(self, value):
        value = max(float(self._least), min(float(self._limit), float(value)))
        return round((value - self._least) / self._step) * self._step + self._least if self._step else value

    def setValue(self, value):
        self._progress = self._near(value)
        self._set("progress", self._progress)
        for listener in list(self._changes):
            notify(listener, "onValueChange", self, self._progress, False)

    def getValue(self):
        return float(self._progress)

    def addOnChangeListener(self, listener):
        self._changes.append(listener)

    def removeOnChangeListener(self, listener):
        if listener in self._changes:
            self._changes.remove(listener)

    def clearOnChangeListeners(self):
        self._changes = []

    def addOnSliderTouchListener(self, listener):
        self._holds.append(listener)

    def _event(self, name, data):
        if name == "seek":
            value = self._near(data.get("value") or 0)
            if value != self._progress:
                self._progress = self._props["progress"] = value
                for listener in list(self._changes):
                    notify(listener, "onValueChange", self, value, True)
        elif name in ("seekStart", "seekEnd"):
            for listener in list(self._holds):
                notify(listener, "onStartTrackingTouch" if name == "seekStart" else "onStopTrackingTouch", self)
            if name == "seekEnd" and self._step:
                self._props["progress"] = None
                self._set("progress", self._progress)
        else:
            super()._event(name, data)

    def _ignore(self, *args):
        pass

    setLabelFormatter = _ignore
    setLabelBehavior = _ignore
    setTickVisible = _ignore
    setThumbRadius = _ignore
    setTrackHeight = _ignore
    setHaloRadius = _ignore

    def setTrackActiveTintList(self, value):
        self._set("tint", kit.single(value))

    setTrackTintList = setTrackActiveTintList


class TextInputEditText(EditText):
    _path = "com.google.android.material.textfield.TextInputEditText"


class TextInputLayout(LinearLayout):
    _path = "com.google.android.material.textfield.TextInputLayout"
    END_ICON_NONE = 0
    END_ICON_PASSWORD_TOGGLE = 1
    END_ICON_CLEAR_TEXT = 2
    BOX_BACKGROUND_OUTLINE = 2
    BOX_BACKGROUND_FILLED = 1
    BOX_BACKGROUND_NONE = 0
    _field = None

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._props["vertical"] = True
        self._title = self._note("windowBackgroundWhiteBlueHeader")
        self._below = self._note("windowBackgroundWhiteGrayText")
        self._wrong = self._note("text_RedRegular")
        for view in (self._title, self._below, self._wrong):
            super().addView(view, LayoutParams(-1, -2))

    def _note(self, key):
        view = TextView(self._context)
        view.setTextSize(1, 12)
        view.setTextColor(Theme.getColor(key))
        view.setVisibility(8)
        return view

    def addView(self, child, *args):
        if isinstance(child, EditText):
            self._field = child
            if not child._params:
                child._params = LayoutParams(-1, -2)
        super().addView(child, 1, child._params if child._params is not None else LayoutParams(-1, -2))

    def getEditText(self):
        return self._field

    @staticmethod
    def _say(view, text):
        view.setText(label_of(text))
        view.setVisibility(0 if label_of(text) else 8)

    def setHint(self, value):
        self._say(self._title, value)

    def getHint(self):
        return ui._Text(self._title._text)

    def setHelperText(self, value):
        self._say(self._below, value)

    setPlaceholderText = lambda self, value: self._field.setHint(value) if self._field is not None else None

    def setError(self, value):
        self._say(self._wrong, value)

    def getError(self):
        return self._wrong._text or None

    def _ignore(self, *args):
        pass

    setErrorEnabled = _ignore
    setHelperTextEnabled = _ignore
    setHintEnabled = _ignore
    setBoxBackgroundMode = _ignore
    setBoxCornerRadii = _ignore
    setBoxStrokeColor = _ignore
    setEndIconMode = _ignore
    setCounterEnabled = _ignore
    setHintTextColor = _ignore

    def setCounterMaxLength(self, value):
        if self._field is not None:
            self._field._set("maxLength", int(value))


class SwipeRefreshLayout(FrameLayout):
    _path = "androidx.swiperefreshlayout.widget.SwipeRefreshLayout"
    DEFAULT = 1
    LARGE = 0
    _busy = False

    def _target(self):
        return next((item for item in ui._walk(self) if item._kind in ("scroll", "list")), None)

    def addView(self, child, *args):
        super().addView(child, *args)
        self._link()

    def _link(self):
        target = self._target()
        if target is not None:
            target._on["refresh"] = self._pulled
            target._set("refreshes", self._on.get("pull") is not None or None)
            target._set("refreshing", self._busy)

    def _pulled(self):
        self._busy = True
        target = self._target()
        if target is not None:
            target._props["refreshing"] = True
        notify(self._on.get("pull"), "onRefresh")

    def setOnRefreshListener(self, listener):
        self._on["pull"] = real(listener)
        self._link()

    def setRefreshing(self, value):
        self._busy = bool(value)
        self._link()

    def isRefreshing(self):
        return self._busy

    def _ignore(self, *args):
        pass

    setColorSchemeColors = _ignore
    setColorSchemeResources = _ignore
    setProgressBackgroundColorSchemeColor = _ignore
    setProgressViewOffset = _ignore
    setProgressViewEndTarget = _ignore
    setDistanceToTriggerSync = _ignore
    setSize = _ignore


SwipeRefreshLayout.OnRefreshListener = provide("androidx.swiperefreshlayout.widget.SwipeRefreshLayout.OnRefreshListener")


class _Pages(ListView):
    _kind = "pager"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._props["vertical"] = False
        self._props["reportsScroll"] = True
        self._page = 0
        self._rolls = 0

    def _length(self):
        size = self.getHeight() if self._props.get("vertical") else self.getWidth()
        return size or int(self._screen()[1 if self._props.get("vertical") else 0] * DENSITY)

    def _go(self, value, smooth=True):
        value = max(0, min(int(value), len(self._children) - 1)) if self._children else 0
        self._seek(value, smooth)
        self._turn(value)

    def _turn(self, value):
        if value != self._page:
            self._page = value
            self._paged(value)

    def _paged(self, value):
        pass

    def _rolled(self, position, share, offset):
        pass

    def _state_changed(self, state):
        pass

    def _event(self, name, data):
        if name != "scroll":
            super()._event(name, data)
            return
        size = max(1, self._length())
        place = max(0.0, float(data.get("y") or 0) * DENSITY / size)
        self._scroll = (0, int(place * size)) if self._props.get("vertical") else (int(place * size), 0)
        position, share = int(place), place - int(place)
        state = 0 if data.get("done") else 1
        if state != self._rolls and state:
            self._state_changed(1)
        self._rolled(position, share, int(share * size))
        if data.get("done"):
            self._turn(max(0, min(len(self._children) - 1, int(place + 0.5))))
        if state != self._rolls and not state:
            self._state_changed(0)
        self._rolls = state


class PagerAdapter(Adapter):
    _path = "androidx.viewpager.widget.PagerAdapter"
    POSITION_NONE = -2
    POSITION_UNCHANGED = -1

    def getCount(self):
        return 0

    def isViewFromObject(self, view, value):
        return view is value

    def destroyItem(self, container, position, value):
        if isinstance(value, View):
            container.removeView(value)

    def getPageTitle(self, position):
        return None

    def getItemPosition(self, value):
        return -1

    def getPageWidth(self, position):
        return 1.0

    def _idle(self, *args):
        pass

    startUpdate = _idle
    finishUpdate = _idle
    setPrimaryItem = _idle


class ViewPager(_Pages):
    _path = "androidx.viewpager.widget.ViewPager"
    SCROLL_STATE_IDLE = 0
    SCROLL_STATE_DRAGGING = 1
    SCROLL_STATE_SETTLING = 2

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._listeners = []

    def rebuild(self):
        adapter = self._adapter
        self.removeAllViews()
        if adapter is None:
            return
        count = min(100, int(_ayu.guard(adapter.getCount) or 0))
        pages = []
        for position in range(count):
            before = list(self._children)
            found = _ayu.guard(adapter.instantiateItem, self, position)
            fresh = [item for item in self._children if item not in before]
            pages.append(next((item for item in fresh if item is found or _ayu.guard(adapter.isViewFromObject, item, found)), fresh[0] if fresh else None))
        self._children = [item for item in pages if item is not None] + [item for item in self._children if item not in pages]
        self._changed(FULL)
        self._page = min(self._page, max(0, count - 1))
        for tabs in self._on.get("tabs", ()):
            tabs()

    def getCurrentItem(self):
        return self._page

    def setCurrentItem(self, value, smooth=True):
        self._go(value, smooth)

    def addOnPageChangeListener(self, listener):
        self._listeners.append(listener)

    def removeOnPageChangeListener(self, listener):
        if listener in self._listeners:
            self._listeners.remove(listener)

    def clearOnPageChangeListeners(self):
        self._listeners = []

    setOnPageChangeListener = addOnPageChangeListener

    def _tell(self, name, *args):
        for listener in list(self._listeners):
            if implements(listener, name):
                notify(listener, name, *args)

    def _paged(self, value):
        self._tell("onPageSelected", value)

    def _rolled(self, position, share, offset):
        self._tell("onPageScrolled", position, share, offset)

    def _state_changed(self, state):
        self._tell("onPageScrollStateChanged", state)

    def _ignore(self, *args):
        pass

    setOffscreenPageLimit = _ignore
    setPageMargin = _ignore
    setPageTransformer = _ignore
    setPageMarginDrawable = _ignore


class SimplePageListener(JavaObject):
    _path = "androidx.viewpager.widget.ViewPager.SimpleOnPageChangeListener"

    def onPageScrolled(self, position, share, offset):
        pass

    def onPageSelected(self, position):
        pass

    def onPageScrollStateChanged(self, state):
        pass


ViewPager.SimpleOnPageChangeListener = SimplePageListener
ViewPager.OnPageChangeListener = provide("androidx.viewpager.widget.ViewPager.OnPageChangeListener")


class PageCallback(SimplePageListener):
    _path = "androidx.viewpager2.widget.ViewPager2.OnPageChangeCallback"


class ViewPager2(ViewPager):
    _path = "androidx.viewpager2.widget.ViewPager2"
    ORIENTATION_HORIZONTAL = 0
    ORIENTATION_VERTICAL = 1
    OnPageChangeCallback = PageCallback

    def rebuild(self):
        ListView.rebuild(self)
        self._page = min(self._page, max(0, len(self._children) - 1))
        for tabs in self._on.get("tabs", ()):
            tabs()

    def setOrientation(self, value):
        self._set("vertical", int(value) == 1)

    def getOrientation(self):
        return 1 if self._props.get("vertical") else 0

    def setUserInputEnabled(self, value):
        self._set("locked", None if value else True)

    def isUserInputEnabled(self):
        return not self._props.get("locked")

    registerOnPageChangeCallback = ViewPager.addOnPageChangeListener
    unregisterOnPageChangeCallback = ViewPager.removeOnPageChangeListener


class TabStrip(HorizontalScrollView):
    _path = "org.telegram.ui.Components.ScrollSlidingTextTabStrip"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._row = LinearLayout(context)
        super().addView(self._row, LayoutParams(-2, -1))
        self._set("fill", True)
        self._set("bars", False)
        self._entries = []
        self._current = None
        self._colors = [Theme.getColor("featuredStickers_addButton"), Theme.getColor("windowBackgroundWhiteGrayText")]
        self._delegate = None
        self.setMinimumHeight(dp(44))

    def _add(self, key, text, icon=None):
        view = TextView(self._context)
        view.setGravity(17)
        view.setTextSize(1, 14)
        view.setTypeface(phantom("android.graphics.Typeface").DEFAULT_BOLD)
        view.setPadding(dp(14), dp(10), dp(14), dp(10))
        view.setText(text)
        if icon is not None:
            view.setCompoundDrawablesWithIntrinsicBounds(icon, None, None, None)
            view.setCompoundDrawablePadding(dp(6))
        view.setOnClickListener(lambda item: self._tapped(key))
        self._row.addView(view, LayoutParams(-2, -1, 1.0))
        self._entries.append((key, view))
        if self._current is None:
            self._current = key
        self._look()
        return view

    def _look(self):
        for key, view in self._entries:
            chosen = key == self._current
            view.setTextColor(self._colors[0 if chosen else 1])
            view.setBackground(_Line(self._colors[0]) if chosen else None)

    def _index(self, key):
        return next((index for index, entry in enumerate(self._entries) if entry[0] == key), -1)

    def _select(self, key):
        if self._index(key) < 0:
            return
        self._current = key
        self._look()
        view = self._entries[self._index(key)][1]
        if view._frame is not None:
            self._jump(to=points(max(0, view._frame[0] - (self.getWidth() - view.getWidth()) // 2)))

    def _tapped(self, key):
        before = self._index(self._current)
        if key == self._current:
            if implements(self._delegate, "onSamePageSelected"):
                notify(self._delegate, "onSamePageSelected")
            return
        self._select(key)
        self._chosen(key, self._index(key) > before)

    def _chosen(self, key, forward):
        notify(self._delegate, "onPageSelected", key, forward)
        if implements(self._delegate, "onPageScrolled"):
            notify(self._delegate, "onPageScrolled", 1.0)

    def setDelegate(self, value):
        self._delegate = real(value)

    def addTextTab(self, key, text, *args):
        self._add(int(key), text)

    def addIconTab(self, key, icon, *args):
        self._add(int(key), "", icon)

    def removeTabs(self):
        self._entries = []
        self._current = None
        self._row.removeAllViews()

    def finishAddingTabs(self):
        self._look()

    def getCurrentTabId(self):
        return self._current if self._current is not None else -1

    def setInitialTabId(self, key):
        self._select(int(key))

    def selectTabWithId(self, key, progress=1.0, *args):
        if float(progress) >= 0.5:
            self._select(int(key))

    def scrollTo(self, *args):
        return self._select(int(args[0])) if len(args) == 1 else super().scrollTo(*args)

    def getTabsCount(self):
        return len(self._entries)

    def hasTab(self, key):
        return self._index(int(key)) >= 0

    def getFirstTabId(self):
        return self._entries[0][0] if self._entries else 0

    def getTabsContainer(self):
        return self._row

    def resetTab(self):
        self._current = None

    def isAnimatingIndicator(self):
        return False

    def setColors(self, line, active, usual, *args):
        self._colors = [Theme.getColor(active), Theme.getColor(usual)]
        self._look()

    def getNextPageId(self, forward):
        index = self._index(self._current) + (1 if forward else -1)
        return self._entries[index][0] if 0 <= index < len(self._entries) else -1

    def _ignore(self, *args):
        pass

    setUseSameWidth = _ignore
    updateColors = _ignore
    drawBackground = _ignore
    recordIndicatorParams = _ignore


class _Line(kit.Drawable):
    _path = "org.telegram.ui.Components.TabLine"

    def __init__(self, color):
        super().__init__()
        self._color = color

    def draw(self, canvas):
        paint = art.Paint(1)
        paint.setColor(self._color)
        box = self.bounds
        canvas.drawRoundRect(art.RectF(box.left + dp(10), box.bottom - dp(3), box.right - dp(10), box.bottom + dp(3)), dp(3), dp(3), paint)


class Tab(JavaObject):
    _path = "com.google.android.material.tabs.TabLayout.Tab"

    def __init__(self, owner=None):
        self._owner = owner
        self._text = ""
        self._icon = None
        self._tag = None
        self._view = None

    def setText(self, value):
        self._text = value
        if self._view is not None:
            self._view.setText(value)
        return self

    def getText(self):
        return ui._Text(label_of(self._text))

    def setIcon(self, value):
        self._icon = value
        if self._view is not None:
            self._view.setCompoundDrawablesWithIntrinsicBounds(value, None, None, None)
        return self

    def setTag(self, value):
        self._tag = value
        return self

    def getTag(self):
        return self._tag

    def getPosition(self):
        return self._owner._list.index(self) if self._owner is not None and self in self._owner._list else -1

    def isSelected(self):
        return self._owner is not None and self._owner.getSelectedTabPosition() == self.getPosition()

    def select(self):
        if self._owner is not None:
            self._owner.selectTab(self)


class TabLayout(TabStrip):
    _path = "com.google.android.material.tabs.TabLayout"
    MODE_FIXED = 1
    MODE_SCROLLABLE = 0
    MODE_AUTO = 2
    GRAVITY_FILL = 0
    GRAVITY_CENTER = 1
    Tab = Tab

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._list = []
        self._ears = []
        self._pager = None

    def newTab(self):
        return Tab(self)

    def addTab(self, tab, *args):
        tab._owner = self
        self._list.append(tab)
        tab._view = self._add(tab, tab._text, tab._icon)
        if len(self._list) == 1 or any(item is True for item in args):
            self.selectTab(tab)

    def removeAllTabs(self):
        self._list = []
        self.removeTabs()

    def getTabAt(self, index):
        return self._list[int(index)] if 0 <= int(index) < len(self._list) else None

    def getTabCount(self):
        return len(self._list)

    def getSelectedTabPosition(self):
        return self._index(self._current)

    def addOnTabSelectedListener(self, listener):
        self._ears.append(listener)

    setOnTabSelectedListener = addOnTabSelectedListener

    def removeOnTabSelectedListener(self, listener):
        if listener in self._ears:
            self._ears.remove(listener)

    def _tell(self, name, tab):
        for listener in list(self._ears):
            if implements(listener, name):
                notify(listener, name, tab)

    def selectTab(self, tab, *args):
        before = self._current if isinstance(self._current, Tab) else None
        self._select(tab)
        if before is not None and before is not tab:
            self._tell("onTabUnselected", before)
        self._tell("onTabSelected", tab)
        if self._pager is not None and self._pager._page != tab.getPosition():
            self._pager._go(tab.getPosition())

    def _tapped(self, key):
        if key == self._current:
            self._tell("onTabReselected", key)
        else:
            self.selectTab(key)

    def _follow(self, position):
        tab = self.getTabAt(position)
        if tab is not None and tab is not self._current:
            self.selectTab(tab)

    def setupWithViewPager(self, pager, *args):
        pager = real(pager)
        self._pager = pager
        if pager is None:
            return

        def fill():
            self.removeAllTabs()
            for position in range(len(pager._children)):
                self.addTab(self.newTab().setText(_ayu.guard(pager._adapter.getPageTitle, position)))
        pager._on.setdefault("tabs", []).append(fill)
        pager.addOnPageChangeListener(_Follower(self))
        fill()

    def _ignore(self, *args):
        pass

    setTabMode = _ignore
    setTabGravity = _ignore
    setTabRippleColor = _ignore
    setSelectedTabIndicatorHeight = _ignore
    setInlineLabel = _ignore

    def setTabTextColors(self, *args):
        if len(args) == 2:
            self._colors = [kit.single(args[1]), kit.single(args[0])]
            self._look()

    def setSelectedTabIndicatorColor(self, value):
        self._colors[0] = kit.single(value)
        self._look()


class _Follower(SimplePageListener):
    def __init__(self, tabs):
        self._tabs = tabs

    def onPageSelected(self, position):
        self._tabs._follow(position)


class TabMediator(JavaObject):
    _path = "com.google.android.material.tabs.TabLayoutMediator"

    def __init__(self, tabs=None, pager=None, *args):
        self._tabs = tabs
        self._pager = pager
        self._fill = next((item for item in reversed(args) if not isinstance(item, bool)), None)

    def attach(self):
        tabs, pager = self._tabs, self._pager

        def fill():
            tabs.removeAllTabs()
            for position in range(len(pager._children)):
                tab = tabs.newTab()
                notify(self._fill, "onConfigureTab", tab, position)
                tabs.addTab(tab)
        tabs._pager = pager
        pager._on.setdefault("tabs", []).append(fill)
        pager.addOnPageChangeListener(_Follower(tabs))
        fill()

    def detach(self):
        pass

    def isAttached(self):
        return self._tabs is not None and self._tabs._pager is not None


class PopupWindow(JavaObject):
    _path = "android.widget.PopupWindow"
    INPUT_METHOD_NEEDED = 1
    INPUT_METHOD_NOT_NEEDED = 2

    def __init__(self, *args):
        views = [item for item in args if isinstance(item, View)]
        sizes = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        self._content = views[0] if views else None
        self._size = sizes[:2] if len(sizes) > 1 else [-2, -2]
        self._dialog = None
        self._closed = None
        self._back = None
        self._outside = True

    def setContentView(self, view):
        self._content = view

    def getContentView(self):
        return self._content

    def setOnDismissListener(self, listener):
        self._closed = real(listener)

    def isShowing(self):
        return self._dialog is not None and self._dialog.is_showing()

    def _show(self):
        if self.isShowing() or not isinstance(self._content, View):
            return
        dialog = self._dialog = Dialog(None)
        dialog.setView(self._content)
        dialog.setCanceledOnTouchOutside(True)

        def closed(*args):
            self._dialog = None
            if self._closed is not None:
                notify(self._closed, "onDismiss")
        dialog.setOnDismissListener(closed)
        dialog.show()

    def showAsDropDown(self, *args):
        self._show()

    showAtLocation = showAsDropDown
    show = showAsDropDown

    def dismiss(self, *args):
        if self._dialog is not None:
            self._dialog.dismiss()

    def getWidth(self):
        return self._size[0]

    def getHeight(self):
        return self._size[1]

    def setWidth(self, value):
        self._size[0] = int(value)

    def setHeight(self, value):
        self._size[1] = int(value)

    def setBackgroundDrawable(self, value):
        self._back = real(value)

    def getBackground(self):
        return self._back

    def _ignore(self, *args):
        pass

    update = _ignore
    setFocusable = _ignore
    setTouchable = _ignore
    setOutsideTouchable = _ignore
    setClippingEnabled = _ignore
    setAnimationStyle = _ignore
    setInputMethodMode = _ignore
    setSoftInputMode = _ignore
    setElevation = _ignore
    setOverlapAnchor = _ignore
    setTouchInterceptor = _ignore
    setEnterTransition = _ignore
    setExitTransition = _ignore
    setAnimationEnabled = _ignore
    setPauseNotifications = _ignore
    setLayoutInScreen = _ignore
    setDismissAnimationDuration = _ignore
    startAnimation = _ignore
    initBackground = _ignore


class ListPopupWindow(PopupWindow):
    _path = "android.widget.ListPopupWindow"

    def __init__(self, *args):
        super().__init__()
        self._adapter = None
        self._picked = None
        self._modal = False

    def setAdapter(self, value):
        self._adapter = real(value)

    def setAnchorView(self, *args):
        pass

    setModal = setAnchorView
    setDropDownGravity = setAnchorView
    setVerticalOffset = setAnchorView
    setHorizontalOffset = setAnchorView
    setContentWidth = setAnchorView
    setPromptPosition = setAnchorView

    def setOnItemClickListener(self, listener):
        self._picked = real(listener)

    def _show(self):
        count = _count(self._adapter)

        def picked(index):
            notify(self._picked, "onItemClick", None, None, index, index)

        def closed():
            self._dialog = None
            if self._closed is not None:
                notify(self._closed, "onDismiss")
        if count:
            self._dialog = choose("", [_title(self._adapter, index, None) for index in range(count)], -1, picked, closed)


class MenuItem(JavaObject):
    _path = "android.view.MenuItem"
    SHOW_AS_ACTION_NEVER = 0
    SHOW_AS_ACTION_IF_ROOM = 1
    SHOW_AS_ACTION_ALWAYS = 2

    def __init__(self, identifier=0, title="", group=0, order=0):
        self._key = int(identifier)
        self._title = title
        self._group = int(group)
        self._order = int(order)
        self._icon = None
        self._listener = None
        self._enabled = True
        self._shown = True
        self._checked = False
        self._checkable = False
        self._sub = None
        self._intent = None

    def getItemId(self):
        return self._key

    def getGroupId(self):
        return self._group

    def getOrder(self):
        return self._order

    def setTitle(self, value):
        self._title = value
        return self

    def getTitle(self):
        return ui._Text(label_of(self._title))

    def setIcon(self, value):
        self._icon = real(value)
        return self

    def getIcon(self):
        return self._icon

    def setEnabled(self, value):
        self._enabled = bool(value)
        return self

    def isEnabled(self):
        return self._enabled

    def setVisible(self, value):
        self._shown = bool(value)
        return self

    def isVisible(self):
        return self._shown

    def setCheckable(self, value):
        self._checkable = bool(value)
        return self

    def isCheckable(self):
        return self._checkable

    def setChecked(self, value):
        self._checked = bool(value)
        return self

    def isChecked(self):
        return self._checked

    def setOnMenuItemClickListener(self, listener):
        self._listener = real(listener)
        return self

    def setIntent(self, value):
        self._intent = value
        return self

    def getIntent(self):
        return self._intent

    def hasSubMenu(self):
        return self._sub is not None

    def getSubMenu(self):
        return self._sub

    def setShowAsAction(self, *args):
        pass

    def setShowAsActionFlags(self, *args):
        return self


class Menu(JavaObject):
    _path = "android.view.Menu"
    NONE = 0
    FIRST = 1

    def __init__(self):
        self._items = []

    def add(self, *args):
        title = next((item for item in args if isinstance(item, str) or implements(item, "describe") or hasattr(item, "kind")), "")
        numbers = [item for item in args if isinstance(item, int) and item is not title]
        if isinstance(title, int):
            title = word(title)
        group, key, order = (numbers + [0, 0, 0])[:3] if len(numbers) >= 3 else (0, 0, 0)
        item = MenuItem(key, title, group, order)
        self._items.append(item)
        self._items.sort(key=lambda entry: entry._order)
        return item

    def addSubMenu(self, *args):
        item = self.add(*args)
        item._sub = Menu()
        item._sub._item = item
        return item._sub

    def getItem(self, index=None):
        return self.__dict__.get("_item") if index is None else self._items[int(index)]

    def findItem(self, key):
        for item in self._items:
            if item._key == int(key):
                return item
            found = item._sub.findItem(key) if item._sub is not None else None
            if found is not None:
                return found
        return None

    def removeItem(self, key):
        self._items = [item for item in self._items if item._key != int(key)]

    def removeGroup(self, group):
        self._items = [item for item in self._items if item._group != int(group)]

    def clear(self):
        self._items = []

    def size(self):
        return len(self._items)

    def hasVisibleItems(self):
        return any(item._shown for item in self._items)

    def setGroupVisible(self, group, value):
        for item in self._items:
            if item._group == int(group):
                item._shown = bool(value)

    def setGroupCheckable(self, group, value, *args):
        for item in self._items:
            if item._group == int(group):
                item._checkable = bool(value)


class PopupMenu(JavaObject):
    _path = "android.widget.PopupMenu"

    def __init__(self, context=None, anchor=None, *args):
        self._menu = Menu()
        self._listener = None
        self._closed = None

    def getMenu(self):
        return self._menu

    def setOnMenuItemClickListener(self, listener):
        self._listener = real(listener)

    def setOnDismissListener(self, listener):
        self._closed = real(listener)

    def _open(self, menu):
        items = [item for item in menu._items if item._shown and item._enabled]
        if not items:
            return

        def picked(item):
            if item._sub is not None:
                self._open(item._sub)
                return
            if item._listener is not None and notify(item._listener, "onMenuItemClick", item):
                return
            if self._listener is not None:
                notify(self._listener, "onMenuItemClick", item)
        options = ui.ItemOptions()
        for item in items:
            options.add(item._icon if isinstance(item._icon, int) else 0, ("\u2713 " if item._checkable and item._checked else "") + label_of(item._title), lambda entry=item: picked(entry))
        options.show()

    def show(self):
        self._open(self._menu)

    def dismiss(self):
        if self._closed is not None:
            notify(self._closed, "onDismiss", self)

    def getMenuInflater(self):
        return _ayu_java.phantom("android.view.MenuInflater")()

    def _ignore(self, *args):
        pass

    inflate = _ignore
    setGravity = _ignore
    setForceShowIcon = _ignore


class ColorWell(View):
    _path = "org.telegram.ui.Components.ColorWell"
    _kind = "color"

    def __init__(self, context=None, color=-1, changed=None):
        super().__init__(context)
        self._on["color"] = changed
        self._props["value"] = art.signed(int(color))

    def setColor(self, value):
        self._set("value", kit.single(value))

    def getColor(self):
        return int(self._props["value"])

    def _event(self, name, data):
        if name != "picked":
            super()._event(name, data)
            return
        self._props["value"] = art.signed(int(data.get("value") or 0))
        notify(self._on.get("color"), "run", self._props["value"])


class ViewStub(View):
    _path = "android.view.ViewStub"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._visible = 8

    def inflate(self):
        _ayu.log("warn", "Android XML layouts cannot be inflated on iOS")
        return self


class ViewOutline(JavaObject):
    _path = "android.view.ViewOutlineProvider"

    def getOutline(self, view, outline):
        pass


class _BackOutline(ViewOutline):
    def getOutline(self, view, outline):
        shape = view.getBackground()
        if shape is not None:
            shape.setBounds(0, 0, view.getWidth(), view.getHeight())
            shape.getOutline(outline)
        else:
            outline.setRect(0, 0, view.getWidth(), view.getHeight())


class _BoxOutline(ViewOutline):
    def getOutline(self, view, outline):
        outline.setRect(0, 0, view.getWidth(), view.getHeight())


class _RoomOutline(ViewOutline):
    def getOutline(self, view, outline):
        outline.setRect(view.getPaddingLeft(), view.getPaddingTop(), view.getWidth() - view.getPaddingRight(), view.getHeight() - view.getPaddingBottom())


ViewOutline.BACKGROUND = _BackOutline()
ViewOutline.BOUNDS = _BoxOutline()
ViewOutline.PADDED_BOUNDS = _RoomOutline()

for _class in (GridLayout, GridParams, GridSpec, TableLayout, TableRow, TableParams, AbsoluteLayout, AbsoluteParams, ViewAnimator, ViewFlipper, ViewSwitcher, TextSwitcher, ImageSwitcher, Spinner, SimpleAdapter, ExpandableListView, NumberPicker, DatePicker, TimePicker, CalendarView, DatePickerDialog, TimePickerDialog, ProgressDialog, RatingBar, CheckedTextView, Chronometer, TextClock, SearchView, CardView, MaterialCard, MaterialButton, Chip, ChipGroup, Slider, TextInputLayout, TextInputEditText, SwipeRefreshLayout, PagerAdapter, ViewPager, SimplePageListener, ViewPager2, PageCallback, TabStrip, Tab, TabLayout, TabMediator, PopupWindow, ListPopupWindow, MenuItem, Menu, PopupMenu, ViewStub, ViewOutline):
    register({_class._path: _class})
register({
    "android.widget.CardView": CardView,
    "android.widget.MultiAutoCompleteTextView": EditText,
    "android.widget.AbsSpinner": Spinner,
    "androidx.appcompat.widget.AppCompatSpinner": Spinner,
    "androidx.appcompat.widget.SearchView": SearchView,
    "androidx.appcompat.widget.PopupMenu": PopupMenu,
    "androidx.appcompat.widget.ListPopupWindow": ListPopupWindow,
    "androidx.gridlayout.widget.GridLayout": GridLayout,
    "android.view.SubMenu": Menu,
    "android.view.ContextMenu": Menu,
    "com.google.android.material.internal.FlowLayout": FlowLayout
})
GridLayout.LayoutParams = GridParams
TableRow.LayoutParams = TableParams
