import math
import _ayu
import _ayu_java
import _ayu_motion
import _ayu_ui
from _ayu_java import JavaObject, implements, notify, phantom, provide, real, register
from _ayu_ui import DENSITY, Button, FrameLayout, LayoutHelper, LinearLayout, SeekBarView, TextView, Theme, points


def dp(value):
    return int(math.ceil(float(value) * DENSITY))


def bold():
    return phantom("android.graphics.Typeface").DEFAULT_BOLD


class MotionEvent(JavaObject):
    _path = "android.view.MotionEvent"
    ACTION_DOWN = 0
    ACTION_UP = 1
    ACTION_MOVE = 2
    ACTION_CANCEL = 3
    ACTION_OUTSIDE = 4
    ACTION_POINTER_DOWN = 5
    ACTION_POINTER_UP = 6
    ACTION_SCROLL = 8
    ACTION_MASK = 255
    ACTION_POINTER_INDEX_MASK = 65280
    ACTION_POINTER_INDEX_SHIFT = 8
    INVALID_POINTER_ID = -1

    def __init__(self, action=0, points=None, origin=(0.0, 0.0), down=0, when=0, index=0):
        self.action = int(action)
        self.pointers = [tuple(item) for item in points or [(0, 0.0, 0.0)]]
        self.origin = origin
        self.down = int(down)
        self.when = int(when)
        self.index = int(index)
        self.native = False

    @staticmethod
    def obtain(*args):
        if len(args) == 1 and isinstance(args[0], MotionEvent):
            source = args[0]
            return MotionEvent(source.action, source.pointers, source.origin, source.down, source.when, source.index)
        numbers = list(args) + [0] * 5
        return MotionEvent(numbers[2], [(0, float(numbers[3]), float(numbers[4]))], (0.0, 0.0), numbers[0], numbers[1])

    obtainNoHistory = obtain

    def recycle(self):
        pass

    def getAction(self):
        return self.action | self.index << 8 if self.action in (5, 6) else self.action

    def getActionMasked(self):
        return self.action

    def getActionIndex(self):
        return self.index if self.action in (5, 6) else 0

    def setAction(self, value):
        self.action = int(value) & 255

    def _pointer(self, index):
        return self.pointers[int(index)] if 0 <= int(index) < len(self.pointers) else (0, 0.0, 0.0)

    def getX(self, index=0):
        return self._pointer(index)[1]

    def getY(self, index=0):
        return self._pointer(index)[2]

    def getRawX(self, index=0):
        return self._pointer(index)[1] + self.origin[0]

    def getRawY(self, index=0):
        return self._pointer(index)[2] + self.origin[1]

    def getPointerCount(self):
        return len(self.pointers)

    def getPointerId(self, index):
        return self._pointer(index)[0]

    def findPointerIndex(self, identifier):
        return next((index for index, item in enumerate(self.pointers) if item[0] == int(identifier)), -1)

    def getEventTime(self):
        return self.when

    def getDownTime(self):
        return self.down

    def getPressure(self, *args):
        return 1.0

    getSize = getPressure

    def getHistorySize(self):
        return 0

    def getToolType(self, *args):
        return 1

    def getMetaState(self):
        return 0

    getButtonState = getMetaState
    getEdgeFlags = getMetaState
    getDeviceId = getMetaState

    def offsetLocation(self, x, y):
        self.pointers = [(identifier, px + float(x), py + float(y)) for identifier, px, py in self.pointers]
        self.origin = (self.origin[0] - float(x), self.origin[1] - float(y))

    def setLocation(self, x, y):
        self.offsetLocation(float(x) - self.getX(), float(y) - self.getY())

    def toString(self):
        return "MotionEvent { action=" + {0: "ACTION_DOWN", 1: "ACTION_UP", 2: "ACTION_MOVE", 3: "ACTION_CANCEL"}.get(self.action, str(self.action)) + ", x[0]=" + str(self.getX()) + ", y[0]=" + str(self.getY()) + " }"


def _inside(view, x, y):
    props = view._props
    x -= float(props.get("translationX") or 0) * DENSITY
    y -= float(props.get("translationY") or 0) * DENSITY
    turn = math.radians(float(props.get("rotation") or 0))
    wide, tall = (float(1 if props.get(name) is None else props[name]) or 1e-6 for name in ("scaleX", "scaleY"))
    if not turn and wide == tall == 1:
        return x, y
    left, top = view.getPivotX(), view.getPivotY()
    x, y = x - left, y - top
    x, y = x * math.cos(turn) + y * math.sin(turn), y * math.cos(turn) - x * math.sin(turn)
    return x / wide + left, y / tall + top


def _motion(points, data):
    raw = data.get("raw") or [0, 0]
    origin = (float(raw[0]) * DENSITY - points[0][1], float(raw[1]) * DENSITY - points[0][2])
    return MotionEvent(data.get("action") or 0, points, origin, data.get("down") or 0, data.get("time") or 0, data.get("index") or 0)


def _points(data):
    return [(int(item[0]), float(item[1]) * DENSITY, float(item[2]) * DENSITY) for item in data.get("points") or [[0, 0, 0]]]


def motion(view, data):
    out = _motion([(identifier, *_inside(view, x, y)) for identifier, x, y in _points(data)], data)
    out.native = True
    return out


def lifted(view, target, data):
    points = _points(data)
    item = view
    while item is not None and item is not target:
        parent = item._parent
        x, y = item.getLeft(), item.getTop()
        if parent is not None:
            x, y = x - parent._scroll[0], y - parent._scroll[1]
        points = [(identifier, px + x, py + y) for identifier, px, py in points]
        item = parent
    return _motion([(identifier, *_inside(target, x, y)) for identifier, x, y in points], data)


class ViewConfiguration(JavaObject):
    _path = "android.view.ViewConfiguration"

    @staticmethod
    def get(*args):
        return ViewConfiguration()

    def getScaledTouchSlop(self):
        return dp(8)

    getScaledPagingTouchSlop = getScaledTouchSlop
    getScaledDoubleTapSlop = lambda self: dp(100)
    getScaledMinimumFlingVelocity = lambda self: dp(50)
    getScaledMaximumFlingVelocity = lambda self: dp(8000)

    @staticmethod
    def getLongPressTimeout():
        return 400

    @staticmethod
    def getTapTimeout():
        return 100

    @staticmethod
    def getDoubleTapTimeout():
        return 300

    @staticmethod
    def getPressedStateDuration():
        return 64

    @staticmethod
    def getTouchSlop():
        return dp(8)


class VelocityTracker(JavaObject):
    _path = "android.view.VelocityTracker"

    def __init__(self):
        self.samples = []
        self.speed = (0.0, 0.0)

    @staticmethod
    def obtain(*args):
        return VelocityTracker()

    def addMovement(self, event):
        self.samples.append((event.getEventTime(), event.getRawX(), event.getRawY()))
        self.samples = [item for item in self.samples if event.getEventTime() - item[0] <= 100][-20:]

    def computeCurrentVelocity(self, units, limit=None):
        self.speed = (0.0, 0.0)
        if len(self.samples) > 1:
            first, last = self.samples[0], self.samples[-1]
            span = last[0] - first[0]
            if span > 0:
                found = [(last[index] - first[index]) * float(units) / span for index in (1, 2)]
                if limit is not None:
                    found = [max(-float(limit), min(float(limit), value)) for value in found]
                self.speed = tuple(found)

    def getXVelocity(self, *args):
        return self.speed[0]

    def getYVelocity(self, *args):
        return self.speed[1]

    def clear(self):
        self.samples = []

    recycle = clear


class GestureDetector(JavaObject):
    _path = "android.view.GestureDetector"

    def __init__(self, *args):
        self.listener = next((item for item in args if any(implements(item, name) for name in GestureListener._methods)), None)
        self.taps = self.listener if any(implements(self.listener, name) for name in ("onDoubleTap", "onSingleTapConfirmed", "onDoubleTapEvent")) else None
        self.long = True
        self.first = None
        self.last = None
        self.moved = False
        self.held = False
        self.doubled = False
        self.previous = None
        self.tracker = VelocityTracker()
        self.serial = 0

    def setOnDoubleTapListener(self, listener):
        self.taps = real(listener)

    def setIsLongpressEnabled(self, value):
        self.long = bool(value)

    def isLongpressEnabled(self):
        return self.long

    def _tell(self, name, *args):
        return bool(notify(self.listener, name, *args)) if implements(self.listener, name) else False

    def _tap(self, name, *args):
        return bool(notify(self.taps, name, *args)) if implements(self.taps, name) else False

    def onTouchEvent(self, event):
        action = event.getActionMasked()
        self.tracker.addMovement(event)
        if action == 0:
            return self._begin(event)
        if self.first is None:
            return False
        if action == 2:
            return self._move(event)
        if action == 1:
            return self._end(event)
        if action == 3:
            self.serial += 1
            self.first = None
        return False

    onGenericMotionEvent = onTouchEvent

    def _begin(self, event):
        self.serial += 1
        serial = self.serial
        self.tracker.clear()
        self.tracker.addMovement(event)
        previous, self.previous = self.previous, None
        self.doubled = previous is not None and 40 <= event.getEventTime() - previous.getEventTime() <= 300 and math.hypot(event.getRawX() - previous.getRawX(), event.getRawY() - previous.getRawY()) < dp(100)
        self.first = self.last = MotionEvent.obtain(event)
        self.moved = self.held = False
        used = self._tap("onDoubleTap", previous) if self.doubled else False
        if self.doubled:
            used = self._tap("onDoubleTapEvent", event) or used

        def press():
            if self.serial == serial and not self.moved and self.first is not None:
                self._tell("onShowPress", self.first)

        def hold():
            if self.serial == serial and not self.moved and self.first is not None and self.long:
                self.held = True
                self._tell("onLongPress", self.first)
        _ayu.later(press, 100)
        _ayu.later(hold, 500)
        return self._tell("onDown", event) or used

    def _move(self, event):
        if self.held:
            return False
        if self.doubled:
            return self._tap("onDoubleTapEvent", event)
        if not self.moved and math.hypot(event.getRawX() - self.first.getRawX(), event.getRawY() - self.first.getRawY()) <= dp(8):
            return False
        self.moved = True
        x, y = self.last.getRawX() - event.getRawX(), self.last.getRawY() - event.getRawY()
        self.last = MotionEvent.obtain(event)
        return self._tell("onScroll", self.first, event, x, y)

    def _end(self, event):
        self.serial += 1
        first, self.first = self.first, None
        if self.doubled:
            return self._tap("onDoubleTapEvent", event)
        if self.held:
            return False
        if self.moved:
            self.tracker.computeCurrentVelocity(1000)
            speed = self.tracker.speed
            return self._tell("onFling", first, event, *speed) if max(abs(value) for value in speed) > dp(50) else False
        used = self._tell("onSingleTapUp", event)
        self.previous = MotionEvent.obtain(event)
        serial = self.serial
        if self.taps is not None and implements(self.taps, "onSingleTapConfirmed"):
            _ayu.later(lambda: self._tap("onSingleTapConfirmed", event) if self.serial == serial else None, 300)
        return used


class GestureListener(JavaObject):
    _path = "android.view.GestureDetector.SimpleOnGestureListener"
    _methods = ("onDown", "onShowPress", "onSingleTapUp", "onScroll", "onLongPress", "onFling", "onDoubleTap", "onDoubleTapEvent", "onSingleTapConfirmed")

    def onDown(self, event):
        return False

    onSingleTapUp = onDown
    onDoubleTap = onDown
    onDoubleTapEvent = onDown
    onSingleTapConfirmed = onDown

    def onScroll(self, first, second, x, y):
        return False

    onFling = onScroll

    def onShowPress(self, event):
        pass

    onLongPress = onShowPress


GestureDetector.SimpleOnGestureListener = GestureListener
GestureDetector.OnGestureListener = provide("android.view.GestureDetector.OnGestureListener")
GestureDetector.OnDoubleTapListener = provide("android.view.GestureDetector.OnDoubleTapListener")


class ScaleListener(JavaObject):
    _path = "android.view.ScaleGestureDetector.SimpleOnScaleGestureListener"

    def onScale(self, detector):
        return False

    def onScaleBegin(self, detector):
        return True

    def onScaleEnd(self, detector):
        pass


class ScaleGestureDetector(JavaObject):
    _path = "android.view.ScaleGestureDetector"

    def __init__(self, context=None, listener=None, *args):
        self.listener = real(listener)
        self.span = 0.0
        self.before = 0.0
        self.focus = (0.0, 0.0)
        self.active = False
        self.times = (0, 0)

    def onTouchEvent(self, event):
        action = event.getActionMasked()
        if event.getPointerCount() < 2 or action in (1, 3, 6):
            if self.active:
                self.active = False
                notify(self.listener, "onScaleEnd", self)
            return True
        self.focus = ((event.getX(0) + event.getX(1)) / 2, (event.getY(0) + event.getY(1)) / 2)
        self.span = math.hypot(event.getX(0) - event.getX(1), event.getY(0) - event.getY(1))
        self.times = (self.times[1], event.getEventTime())
        if not self.active:
            self.before = self.span
            self.active = notify(self.listener, "onScaleBegin", self) is not False
        elif self.span != self.before and notify(self.listener, "onScale", self):
            self.before = self.span
        return True

    def isInProgress(self):
        return self.active

    def getScaleFactor(self):
        return self.span / self.before if self.before else 1.0

    def getCurrentSpan(self):
        return self.span

    def getPreviousSpan(self):
        return self.before

    def getFocusX(self):
        return self.focus[0]

    def getFocusY(self):
        return self.focus[1]

    def getTimeDelta(self):
        return self.times[1] - self.times[0]

    def setQuickScaleEnabled(self, *args):
        pass


ScaleGestureDetector.SimpleOnScaleGestureListener = ScaleListener
ScaleGestureDetector.OnScaleGestureListener = provide("android.view.ScaleGestureDetector.OnScaleGestureListener")


class Choreographer(JavaObject):
    _path = "android.view.Choreographer"

    @staticmethod
    def getInstance():
        return Choreographer._shared

    def postFrameCallback(self, callback):
        def run(moment):
            notify(callback, "doFrame", int(moment * 1000000))
            return False
        run.callback = callback
        _ayu_motion.pulse().add(run)

    def postFrameCallbackDelayed(self, callback, delay):
        _ayu.later(self.postFrameCallback, max(0, int(delay)), callback)

    def removeFrameCallback(self, callback):
        same = lambda value: value is callback or value == callback
        _ayu_motion.pulse().discard(lambda task: same(getattr(task, "callback", task)))
        _ayu.current().worker().discard(lambda entry: getattr(entry[3][0] if entry[3] else None, "__func__", None) is Choreographer.postFrameCallback and same(entry[3][1]))


Choreographer._shared = Choreographer()
Choreographer.FrameCallback = provide("android.view.Choreographer.FrameCallback")


class SlideOptions(JavaObject):
    _path = "org.telegram.ui.Cells.SlideIntChooseView.Options"

    def __init__(self):
        self.style = 0
        self.min = 0
        self.minStringResId = 0
        self.valueMinStringResId = 0
        self.valueStringResId = 0
        self.valueMaxStringResId = 0
        self.max = 0
        self.maxStringResId = 0
        self.betweenSteps = 0
        self.steps = None
        self.toString = None

    @staticmethod
    def make(style, *args):
        options = SlideOptions()
        options.style = int(style)
        numbers = [int(item) for item in args if isinstance(item, int) and not isinstance(item, bool)]
        steps = next((item for item in args if isinstance(item, (list, tuple))), None)
        if steps:
            options.steps = [int(item) for item in steps]
            options.min, options.max = 0, len(options.steps) - 1
        elif len(numbers) > 1:
            options.min, options.max = numbers[0], numbers[1]
        text = next((item for item in reversed(args) if item is not None and not isinstance(item, (int, float, str, list, tuple))), None)
        options.toString = (lambda kind, value: notify(text, "run", value)) if text is not None else None
        return options

    def _text(self, kind, value):
        shown = self.steps[value] if self.steps and 0 <= value < len(self.steps) else value
        if self.toString is None:
            return str(shown)
        found = notify(self.toString, "run", kind, shown)
        return str(shown) if found is None else str(found)


class SlideIntChooseView(FrameLayout):
    _path = "org.telegram.ui.Cells.SlideIntChooseView"
    Options = SlideOptions

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.value = 0
        self.options = None
        self.whenChanged = None
        self.minValueAllowed = None
        self.minText = self._label(3, Theme.key_windowBackgroundWhiteGrayText)
        self.valueText = self._label(1, Theme.key_windowBackgroundWhiteBlueText4)
        self.maxText = self._label(5, Theme.key_windowBackgroundWhiteGrayText)
        self.seekBarView = SeekBarView(context)
        self.seekBarView.setReportChanges(True)
        self.seekBarView.setDelegate(self._dragged)
        self.addView(self.seekBarView, LayoutHelper.createFrame(-1, 44, 48, 6, 30, 6, 0))
        self.setMinimumHeight(dp(75))

    def _label(self, gravity, key):
        label = TextView(self._context)
        label.setTextSize(1, 13)
        label.setTextColor(Theme.getColor(key))
        label.setGravity(gravity)
        label.setSingleLine(True)
        self.addView(label, LayoutHelper.createFrame(-1, 25, 48, 22, 13, 22, 0))
        return label

    def set(self, value, options, callback=None):
        self.value = int(value)
        self.options = options
        self.whenChanged = callback
        self.seekBarView.setProgress(self.getProgress(self.value))
        self.updateTexts(self.value, False)

    def setMinValueAllowed(self, value):
        self.minValueAllowed = int(value)
        if self.value < self.minValueAllowed:
            self.value = self.minValueAllowed
            self.seekBarView.setProgress(self.getProgress(self.value))
            self.updateTexts(self.value, False)

    def getProgress(self, value):
        span = self.options.max - self.options.min if self.options is not None else 0
        return max(0.0, min(1.0, (int(value) - self.options.min) / span)) if span else 0.0

    def getValue(self, progress=None):
        if progress is None:
            return self.value
        return int(math.floor(self.options.min + (self.options.max - self.options.min) * float(progress) + 0.5))

    def updateTexts(self, value, *args):
        if self.options is None:
            return
        self.minText.setText(self.options._text(-1, self.options.min))
        self.valueText.setText(self.options._text(0, int(value)))
        self.maxText.setText(self.options._text(1, self.options.max))

    def _dragged(self, stop, progress):
        if self.options is None:
            return
        value = self.getValue(progress)
        if self.minValueAllowed is not None:
            value = max(value, self.minValueAllowed)
        if value != self.value:
            self.value = value
            self.updateTexts(value, True)
            _ayu.call_quiet("ui.haptic", "selection")
            notify(self.whenChanged, "run", self.options.steps[value] if self.options.steps else value)
        if stop:
            self.seekBarView.setProgress(self.getProgress(self.value))


class AltSeekbar(FrameLayout):
    _path = "com.exteragram.messenger.preferences.components.AltSeekbar"

    def __init__(self, context=None, on_drag=None, least=0, most=100, title="", left="", right="", *args):
        super().__init__(context)
        self.onDrag = on_drag
        self.min = int(least)
        self.max = int(most)
        self.currentValue = float(least)
        self.roundedValue = int(least)
        header = LinearLayout(context)
        name = TextView(context)
        name.setTextSize(1, 15)
        name.setTypeface(bold())
        name.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlueHeader))
        name.setText(title)
        header.addView(name, LayoutHelper.createLinear(-2, -2, 16))
        self.headerValue = TextView(context)
        self.headerValue.setTextSize(1, 12)
        self.headerValue.setTypeface(bold())
        self.headerValue.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlueHeader))
        self.headerValue.setPadding(dp(6), dp(2), dp(6), dp(2))
        self.headerValue.setBackground(Theme.createRoundRectDrawable(dp(4), Theme.multAlpha(Theme.getColor(Theme.key_windowBackgroundWhiteBlueHeader), 0.15)))
        header.addView(self.headerValue, LayoutHelper.createLinear(-2, -2, 16, 6, 0, 0, 0))
        self.addView(header, LayoutHelper.createFrame(-1, -2, 48, 21, 17, 21, 0))
        self.leftTextView = self._side(left, 3)
        self.rightTextView = self._side(right, 5)
        self.seekBarView = SeekBarView(context)
        self.seekBarView.setReportChanges(True)
        self.seekBarView.setDelegate(self._dragged)
        self.addView(self.seekBarView, LayoutHelper.createFrame(-1, 44, 48, 6, 68, 6, 0))
        self.setMinimumHeight(dp(112))
        self._show()

    def _side(self, text, gravity):
        label = TextView(self._context)
        label.setTextSize(1, 13)
        label.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText))
        label.setGravity(gravity)
        label.setText(text)
        self.addView(label, LayoutHelper.createFrame(-1, -2, 48, 21, 52, 21, 0))
        return label

    def _show(self):
        self.roundedValue = int(math.floor(self.currentValue + 0.5))
        self.headerValue.setText(str(self.roundedValue))

    def setProgress(self, value, *args):
        self.currentValue = max(float(self.min), min(float(self.max), float(value)))
        self.seekBarView.setProgress((self.currentValue - self.min) / (self.max - self.min) if self.max > self.min else 0.0)
        self._show()

    def getProgress(self):
        return self.currentValue

    def _dragged(self, stop, progress):
        self.currentValue = self.min + (self.max - self.min) * float(progress)
        before = self.roundedValue
        self._show()
        if before != self.roundedValue:
            _ayu.call_quiet("ui.haptic", "selection")
        notify(self.onDrag, "run", self.currentValue)


AltSeekbar.OnDrag = provide("com.exteragram.messenger.preferences.components.AltSeekbar.OnDrag")


class ProgressButton(Button):
    _path = "org.telegram.ui.Components.ProgressButton"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.setTextSize(1, 14)
        self.setTypeface(bold())
        self.setPadding(dp(8), 0, dp(8), 0)
        self.setMinimumWidth(dp(60))
        self.setSingleLine(True)

    def setBackgroundRoundRect(self, color, pressed=0, radius=4.0):
        self.setBackground(Theme.AdaptiveRipple.filledRect(int(color), float(radius)))

    def setProgressColor(self, value):
        self._set("tint", int(value))

    def setDrawProgress(self, value, *args):
        self._set("loading", bool(value))


class LayoutInflater(JavaObject):
    _path = "android.view.LayoutInflater"

    @staticmethod
    def getFrom(*args):
        return LayoutInflater()

    def inflate(self, *args):
        _ayu.log("warn", "Android XML layouts cannot be inflated on iOS")
        return FrameLayout(None)


setattr(LayoutInflater, "from", staticmethod(LayoutInflater.getFrom))
LayoutInflater.from_ = staticmethod(LayoutInflater.getFrom)

for _class in (MotionEvent, ViewConfiguration, VelocityTracker, GestureDetector, GestureListener, ScaleGestureDetector, ScaleListener, Choreographer, SlideOptions, SlideIntChooseView, AltSeekbar, ProgressButton, LayoutInflater):
    register({_class._path: _class})
