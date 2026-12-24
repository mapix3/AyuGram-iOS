import bisect
import copy
import inspect
import math
import threading
import time
import _ayu
import _ayu_graphics as art
from _ayu_java import JavaObject, ArrayList, implements, is_phantom, notify, provide, real, register, run_callable

DENSITY = art.DENSITY
FRAME = 16
NATIVE = {"alpha": 1.0, "scaleX": 1.0, "scaleY": 1.0, "rotation": 1.0, "rotationX": 1.0, "rotationY": 1.0, "translationX": 1.0 / DENSITY, "translationY": 1.0 / DENSITY}
SHIFTED = {"x": ("translationX", "getLeft"), "y": ("translationY", "getTop")}
_numbers = [0]


def now():
    return time.monotonic() * 1000.0


def _flat(values):
    values = list(values)
    if len(values) == 1 and isinstance(values[0], (list, tuple)):
        return list(values[0])
    return values


def _factor(args, default):
    return float(args[0]) if args and isinstance(args[0], (int, float)) else default


def _overrides(listener, name):
    if not implements(listener, name):
        return False
    found = next((item.__dict__[name] for item in type(listener).__mro__ if name in item.__dict__), None)
    return getattr(getattr(found, "__func__", found), "__module__", None) != __name__


class Pulse:
    def __init__(self):
        self.entries = []
        self.lock = threading.Lock()
        self.planned = False

    def add(self, task):
        with self.lock:
            self.entries.append(task)
        self._plan(FRAME)

    def discard(self, matches):
        with self.lock:
            self.entries = [task for task in self.entries if not matches(task)]

    def _plan(self, delay):
        with self.lock:
            if self.planned or not self.entries:
                return
            self.planned = True
        _ayu.later(self._run, delay)

    def _run(self):
        moment = now()
        with self.lock:
            self.planned = False
            entries, self.entries = self.entries, []
        left = [task for task in entries if _ayu.guard(task, moment)]
        with self.lock:
            self.entries = left + self.entries
        self._plan(max(1.0, FRAME - (now() - moment)))


def pulse():
    state = _ayu.current().state
    found = state.get("pulse")
    if found is None:
        found = state["pulse"] = Pulse()
    return found


class TimeInterpolator(JavaObject):
    _path = "android.animation.TimeInterpolator"

    def getInterpolation(self, value):
        return value


class Interpolator(TimeInterpolator):
    _path = "android.view.animation.Interpolator"


class BaseInterpolator(Interpolator):
    _path = "android.view.animation.BaseInterpolator"

    def __init__(self, *args):
        pass


class LinearInterpolator(BaseInterpolator):
    _path = "android.view.animation.LinearInterpolator"


class AccelerateDecelerateInterpolator(BaseInterpolator):
    _path = "android.view.animation.AccelerateDecelerateInterpolator"

    def getInterpolation(self, value):
        return math.cos((value + 1.0) * math.pi) / 2.0 + 0.5


class AccelerateInterpolator(BaseInterpolator):
    _path = "android.view.animation.AccelerateInterpolator"

    def __init__(self, *args):
        self._factor = _factor(args, 1.0)

    def getInterpolation(self, value):
        return max(0.0, value) ** (2.0 * self._factor)


class DecelerateInterpolator(BaseInterpolator):
    _path = "android.view.animation.DecelerateInterpolator"

    def __init__(self, *args):
        self._factor = _factor(args, 1.0)

    def getInterpolation(self, value):
        return 1.0 - max(0.0, 1.0 - value) ** (2.0 * self._factor)


def _anticipated(value, tension):
    return value * value * ((tension + 1.0) * value - tension)


def _overshot(value, tension):
    return value * value * ((tension + 1.0) * value + tension)


class AnticipateInterpolator(BaseInterpolator):
    _path = "android.view.animation.AnticipateInterpolator"

    def __init__(self, *args):
        self._tension = _factor(args, 2.0)

    def getInterpolation(self, value):
        return _anticipated(value, self._tension)


class OvershootInterpolator(BaseInterpolator):
    _path = "android.view.animation.OvershootInterpolator"

    def __init__(self, *args):
        self._tension = _factor(args, 2.0)

    def getInterpolation(self, value):
        return _overshot(value - 1.0, self._tension) + 1.0


class AnticipateOvershootInterpolator(BaseInterpolator):
    _path = "android.view.animation.AnticipateOvershootInterpolator"

    def __init__(self, *args):
        self._tension = _factor(args, 2.0) * _factor(args[1:], 1.5)

    def getInterpolation(self, value):
        if value < 0.5:
            return 0.5 * _anticipated(value * 2.0, self._tension)
        return 0.5 * (_overshot(value * 2.0 - 2.0, self._tension) + 2.0)


class BounceInterpolator(BaseInterpolator):
    _path = "android.view.animation.BounceInterpolator"

    def getInterpolation(self, value):
        value *= 1.1226
        if value < 0.3535:
            return value * value * 8.0
        if value < 0.7408:
            return (value - 0.54719) ** 2 * 8.0 + 0.7
        if value < 0.9644:
            return (value - 0.8526) ** 2 * 8.0 + 0.9
        return (value - 1.0435) ** 2 * 8.0 + 0.95


class CycleInterpolator(BaseInterpolator):
    _path = "android.view.animation.CycleInterpolator"

    def __init__(self, *args):
        self._cycles = _factor(args, 1.0)

    def getInterpolation(self, value):
        return math.sin(2.0 * self._cycles * math.pi * value)


def bezier(x1, y1, x2, y2, value):
    if value <= 0.0:
        return 0.0
    if value >= 1.0:
        return 1.0
    low, high, step = 0.0, 1.0, value
    for _ in range(48):
        rest = 1.0 - step
        gap = 3.0 * rest * rest * step * x1 + 3.0 * rest * step * step * x2 + step ** 3 - value
        if abs(gap) < 1e-7:
            break
        if gap < 0.0:
            low = step
        else:
            high = step
        slope = 3.0 * rest * rest * x1 + 6.0 * rest * step * (x2 - x1) + 3.0 * step * step * (1.0 - x2)
        guess = step - gap / slope if slope > 1e-6 else low
        step = guess if low < guess < high else (low + high) / 2.0
    rest = 1.0 - step
    return 3.0 * rest * rest * step * y1 + 3.0 * rest * step * step * y2 + step ** 3


class PathInterpolator(BaseInterpolator):
    _path = "android.view.animation.PathInterpolator"

    def __init__(self, *args):
        self._curve = self._table = None
        if args and isinstance(args[0], art.Path):
            measure = art.PathMeasure(args[0], False)
            length, table, spot = measure.getLength(), {}, [0.0, 0.0]
            for index in range(241):
                measure.getPosTan(length * index / 240.0, spot, None)
                table[spot[0]] = spot[1]
            self._table = sorted(table.items())
            return
        values = [float(item) for item in args if isinstance(item, (int, float))]
        if len(values) == 2:
            x, y = values
            values = [x * 2.0 / 3.0, y * 2.0 / 3.0, x * 2.0 / 3.0 + 1.0 / 3.0, y * 2.0 / 3.0 + 1.0 / 3.0]
        self._curve = values if len(values) == 4 else [0.0, 0.0, 1.0, 1.0]

    def getInterpolation(self, value):
        if self._table is None:
            return bezier(*self._curve, value)
        if value <= 0.0:
            return 0.0
        if value >= 1.0:
            return 1.0
        index = bisect.bisect_left(self._table, (value, -math.inf))
        if index == 0 or index == len(self._table):
            return self._table[min(index, len(self._table) - 1)][1]
        (x1, y1), (x2, y2) = self._table[index - 1], self._table[index]
        return y1 + (y2 - y1) * (value - x1) / (x2 - x1)


class PathInterpolatorCompat(JavaObject):
    _path = "androidx.core.view.animation.PathInterpolatorCompat"

    @staticmethod
    def create(*args):
        return PathInterpolator(*args)


class CubicBezierInterpolator(BaseInterpolator):
    _path = "org.telegram.ui.Components.CubicBezierInterpolator"

    def __init__(self, *args):
        if len(args) == 2 and hasattr(args[0], "x"):
            args = (args[0].x, args[0].y, args[1].x, args[1].y)
        self._curve = [float(item) for item in args]
        self.start = art.PointF(*self._curve[:2])
        self.end = art.PointF(*self._curve[2:])

    def getInterpolation(self, value):
        return bezier(*self._curve, value)


CubicBezierInterpolator.DEFAULT = CubicBezierInterpolator(0.25, 0.1, 0.25, 1.0)
CubicBezierInterpolator.EASE_OUT = CubicBezierInterpolator(0.0, 0.0, 0.58, 1.0)
CubicBezierInterpolator.EASE_OUT_QUINT = CubicBezierInterpolator(0.23, 1.0, 0.32, 1.0)
CubicBezierInterpolator.EASE_IN = CubicBezierInterpolator(0.42, 0.0, 1.0, 1.0)
CubicBezierInterpolator.EASE_BOTH = CubicBezierInterpolator(0.42, 0.0, 0.58, 1.0)
CubicBezierInterpolator.EASE_IN_OUT_QUAD = CubicBezierInterpolator(0.455, 0.03, 0.515, 0.955)
CubicBezierInterpolator.EASE_OUT_BACK = CubicBezierInterpolator(0.34, 1.56, 0.64, 1.0)


def _curved(path, *curve):
    def build(self, *args):
        PathInterpolator.__init__(self, *curve)
    return provide(path, PathInterpolator, __init__=build)


FastOutSlowInInterpolator = _curved("androidx.interpolator.view.animation.FastOutSlowInInterpolator", 0.4, 0.0, 0.2, 1.0)
FastOutLinearInInterpolator = _curved("androidx.interpolator.view.animation.FastOutLinearInInterpolator", 0.4, 0.0, 1.0, 1.0)
LinearOutSlowInInterpolator = _curved("androidx.interpolator.view.animation.LinearOutSlowInInterpolator", 0.0, 0.0, 0.2, 1.0)
SMOOTH = AccelerateDecelerateInterpolator()
LINEAR = LinearInterpolator()


def eased(interpolator, value):
    if interpolator is None or type(interpolator) in (LinearInterpolator, Interpolator, TimeInterpolator, BaseInterpolator):
        return value
    if isinstance(interpolator, TimeInterpolator):
        found = interpolator.getInterpolation(value)
    else:
        found = notify(interpolator, "getInterpolation", value)
    return float(found) if isinstance(found, (int, float)) else value


class TypeEvaluator(JavaObject):
    _path = "android.animation.TypeEvaluator"

    def evaluate(self, fraction, start, end):
        return start + (end - start) * fraction


class FloatEvaluator(TypeEvaluator):
    _path = "android.animation.FloatEvaluator"


class IntEvaluator(TypeEvaluator):
    _path = "android.animation.IntEvaluator"

    def evaluate(self, fraction, start, end):
        return int(start + fraction * (end - start))


class ArgbEvaluator(TypeEvaluator):
    _path = "android.animation.ArgbEvaluator"
    _shared = None

    @staticmethod
    def getInstance():
        ArgbEvaluator._shared = ArgbEvaluator._shared or ArgbEvaluator()
        return ArgbEvaluator._shared

    def evaluate(self, fraction, start, end):
        first, last = ([int(value) >> shift & 255 for shift in (24, 16, 8, 0)] for value in (start, end))
        out = [first[0] + fraction * (last[0] - first[0])]
        for before, after in zip(first[1:], last[1:]):
            before, after = (before / 255.0) ** 2.2, (after / 255.0) ** 2.2
            out.append(max(0.0, before + fraction * (after - before)) ** (1.0 / 2.2) * 255.0)
        alpha, red, green, blue = (max(0, min(255, int(math.floor(item + 0.5)))) for item in out)
        return art.signed(alpha << 24 | red << 16 | green << 8 | blue)


class PointFEvaluator(TypeEvaluator):
    _path = "android.animation.PointFEvaluator"

    def __init__(self, *args):
        pass

    def evaluate(self, fraction, start, end):
        return art.PointF(start.x + (end.x - start.x) * fraction, start.y + (end.y - start.y) * fraction)


class RectEvaluator(TypeEvaluator):
    _path = "android.animation.RectEvaluator"

    def __init__(self, *args):
        pass

    def evaluate(self, fraction, start, end):
        return art.Rect(*(int(getattr(start, side) + (getattr(end, side) - getattr(start, side)) * fraction) for side in ("left", "top", "right", "bottom")))


class FloatArrayEvaluator(TypeEvaluator):
    _path = "android.animation.FloatArrayEvaluator"

    def __init__(self, *args):
        pass

    def evaluate(self, fraction, start, end):
        return ArrayList([first + (last - first) * fraction for first, last in zip(start, end)])


class IntArrayEvaluator(FloatArrayEvaluator):
    _path = "android.animation.IntArrayEvaluator"

    def evaluate(self, fraction, start, end):
        return ArrayList([int(first + (last - first) * fraction) for first, last in zip(start, end)])


def _title(name):
    return name[:1].upper() + name[1:]


class Property(JavaObject):
    _path = "android.util.Property"

    def __init__(self, *args):
        self._name = str(args[-1]) if args else ""

    @staticmethod
    def of(host, kind, name):
        return Property(kind, name)

    def getName(self):
        return self._name

    def isReadOnly(self):
        return False

    def get(self, target):
        getter = getattr(target, "get" + _title(self._name), None)
        return getter() if callable(getter) and not is_phantom(getter) else 0.0

    def set(self, target, value):
        setter = getattr(target, "set" + _title(self._name), None)
        if callable(setter) and not is_phantom(setter):
            setter(value)


class ViewProperty(Property):
    _path = "android.view.View.Property"


class FloatProperty(Property):
    _path = "android.util.FloatProperty"

    def setValue(self, target, value):
        Property.set(self, target, value)

    def set(self, target, value):
        self.setValue(target, value)


class IntProperty(FloatProperty):
    _path = "android.util.IntProperty"


VIEW = {name: ViewProperty(name) for name in ("alpha", "scaleX", "scaleY", "rotation", "rotationX", "rotationY", "translationX", "translationY", "translationZ", "x", "y", "z")}


class Keyframe(JavaObject):
    _path = "android.animation.Keyframe"

    def __init__(self, fraction=0.0, value=None):
        self._fraction = float(fraction)
        self._value = value
        self._given = value is not None
        self._interpolator = None

    @staticmethod
    def ofFloat(fraction, value=None):
        return Keyframe(fraction, None if value is None else float(value))

    @staticmethod
    def ofInt(fraction, value=None):
        return Keyframe(fraction, None if value is None else int(value))

    @staticmethod
    def ofObject(fraction, value=None):
        return Keyframe(fraction, value)

    def hasValue(self):
        return self._value is not None

    def getValue(self):
        return self._value

    def setValue(self, value):
        self._value = value
        self._given = value is not None

    def getFraction(self):
        return self._fraction

    def setFraction(self, value):
        self._fraction = float(value)

    def getInterpolator(self):
        return self._interpolator

    def setInterpolator(self, value):
        self._interpolator = real(value)

    def clone(self):
        return copy.copy(self)


def _keyframes(values):
    if len(values) == 1:
        return [Keyframe(0.0), Keyframe(1.0, values[0])]
    return [Keyframe(index / (len(values) - 1), value) for index, value in enumerate(values)]


class PropertyValuesHolder(JavaObject):
    _path = "android.animation.PropertyValuesHolder"

    def __init__(self, name="", frames=(), kind=None, evaluator=None):
        self._name = name
        self._frames = list(frames)
        self._kind = kind
        self._evaluator = evaluator

    @staticmethod
    def ofFloat(name, *values):
        return PropertyValuesHolder(name, _keyframes([float(value) for value in _flat(values)]), "float")

    @staticmethod
    def ofInt(name, *values):
        return PropertyValuesHolder(name, _keyframes([int(value) for value in _flat(values)]), "int")

    @staticmethod
    def ofObject(name, evaluator, *values):
        if isinstance(values[0] if values else None, art.Path):
            return PropertyValuesHolder(name, _traced(values[0], None), None, PointFEvaluator())
        return PropertyValuesHolder(name, _keyframes(list(values)), None, real(evaluator))

    @staticmethod
    def ofKeyframe(name, *frames):
        frames = _flat(frames)
        kind = next((type(frame._value).__name__ for frame in frames if isinstance(frame._value, (int, float))), None)
        return PropertyValuesHolder(name, frames, kind)

    def getPropertyName(self):
        return self._title()

    def setPropertyName(self, name):
        self._name = name

    setProperty = setPropertyName

    def setFloatValues(self, *values):
        self._frames, self._kind = _keyframes([float(value) for value in _flat(values)]), "float"

    def setIntValues(self, *values):
        self._frames, self._kind = _keyframes([int(value) for value in _flat(values)]), "int"

    def setObjectValues(self, *values):
        self._frames, self._kind = _keyframes(_flat(values)), None

    def setKeyframes(self, *frames):
        self._frames = _flat(frames)

    def setEvaluator(self, value):
        self._evaluator = real(value)

    def clone(self):
        out = copy.copy(self)
        out._frames = [frame.clone() for frame in self._frames]
        return out

    def _title(self):
        return self._name.getName() if isinstance(self._name, Property) else str(self._name or "")

    def _property(self):
        if self._name is None or isinstance(self._name, str) or not implements(self._name, "set"):
            return Property(self._title())
        return self._name

    def _ready(self, target):
        missing = [frame for frame in self._frames if not frame._given]
        if missing:
            value = self._property().get(target) if target is not None else 0
            for frame in missing:
                frame._value = value if isinstance(value, (int, float)) or self._kind is None else 0

    def _mix(self, fraction, start, end):
        if self._evaluator is not None:
            if isinstance(self._evaluator, TypeEvaluator):
                return self._evaluator.evaluate(fraction, start, end)
            return notify(self._evaluator, "evaluate", fraction, start, end)
        if isinstance(start, (int, float)) and isinstance(end, (int, float)):
            value = start + (end - start) * fraction
            return int(start) + int(fraction * (end - start)) if self._kind == "int" else float(value)
        return end if fraction >= 1.0 else start

    def _value(self, fraction):
        frames = self._frames
        if not frames:
            return 0
        if len(frames) == 1:
            return frames[0]._value
        if len(frames) == 2 or fraction <= 0.0 or fraction >= 1.0:
            first, last = (frames[0], frames[1]) if len(frames) == 2 or fraction <= 0.0 else (frames[-2], frames[-1])
            fraction = eased(last._interpolator, fraction)
        else:
            index = next((position for position, frame in enumerate(frames) if position and fraction < frame._fraction), len(frames) - 1)
            first, last = frames[index - 1], frames[index]
        room = last._fraction - first._fraction
        share = (fraction - first._fraction) / room if room else 1.0
        if len(frames) > 2 and 0.0 < fraction < 1.0:
            share = eased(last._interpolator, share)
        return self._mix(share, first._value, last._value)


def _traced(path, axis):
    measure = art.PathMeasure(path, False)
    length, spot, out = measure.getLength(), [0.0, 0.0], []
    for index in range(61):
        measure.getPosTan(length * index / 60.0, spot, None)
        out.append(Keyframe(index / 60.0, art.PointF(*spot) if axis is None else spot[axis]))
    return out


class AnimatorListener(JavaObject):
    _path = "android.animation.Animator.AnimatorListener"


class AnimatorPauseListener(JavaObject):
    _path = "android.animation.Animator.AnimatorPauseListener"


class AnimatorListenerAdapter(JavaObject):
    _path = "android.animation.AnimatorListenerAdapter"

    def onAnimationStart(self, *args):
        pass

    onAnimationEnd = onAnimationStart
    onAnimationCancel = onAnimationStart
    onAnimationRepeat = onAnimationStart
    onAnimationPause = onAnimationStart
    onAnimationResume = onAnimationStart


class Animator(JavaObject):
    _path = "android.animation.Animator"
    AnimatorListener = AnimatorListener
    AnimatorPauseListener = AnimatorPauseListener
    DURATION_INFINITE = -1

    def __init__(self):
        self._listeners = []
        self._pausers = []
        self._watchers = []
        self._delay = 0
        self._active = False
        self._running = False
        self._halted = None
        self._turn = 0

    def addListener(self, listener):
        self._listeners.append(listener)

    def removeListener(self, listener):
        self._listeners = [item for item in self._listeners if item is not listener and item != listener]

    def removeAllListeners(self):
        self._listeners = []
        self._pausers = []

    def getListeners(self):
        return ArrayList(self._listeners) if self._listeners else None

    def addPauseListener(self, listener):
        self._pausers.append(listener)

    def removePauseListener(self, listener):
        self._pausers = [item for item in self._pausers if item is not listener and item != listener]

    def setStartDelay(self, value):
        self._delay = max(0, int(value))

    def getStartDelay(self):
        return self._delay

    def isRunning(self):
        return self._running

    def isStarted(self):
        return self._active

    def isPaused(self):
        return self._halted is not None

    def setTarget(self, target):
        pass

    setupStartValues = setupEndValues = lambda self: None

    def _tell(self, name, listeners=None):
        for listener in list(self._listeners if listeners is None else listeners):
            if implements(listener, name):
                notify(listener, name, self)

    def _done(self):
        self._active = self._running = False
        self._halted = None
        self._turn += 1
        self._tell("onAnimationEnd")
        for watcher in list(self._watchers):
            watcher(self)

    def clone(self):
        out = copy.copy(self)
        out._listeners, out._pausers, out._watchers = list(self._listeners), list(self._pausers), []
        out._active = out._running = False
        out._halted = None
        return out


class AnimatorUpdateListener(JavaObject):
    _path = "android.animation.ValueAnimator.AnimatorUpdateListener"


class ValueAnimator(Animator):
    _path = "android.animation.ValueAnimator"
    AnimatorUpdateListener = AnimatorUpdateListener
    INFINITE = -1
    RESTART = 1
    REVERSE = 2

    def __init__(self, *holders):
        super().__init__()
        self._holders = list(holders)
        self._target = None
        self._duration = 300.0
        self._interpolator = SMOOTH
        self._count = 0
        self._mode = 1
        self._updates = []
        self._fraction = 0.0
        self._cycle = 0
        self._base = 0.0
        self._offset = None
        self._reversing = False
        self._prepared = False
        self._tracks = {}
        self._manual = False

    @staticmethod
    def ofFloat(*values):
        return ValueAnimator(PropertyValuesHolder.ofFloat("", *values))

    @staticmethod
    def ofInt(*values):
        return ValueAnimator(PropertyValuesHolder.ofInt("", *values))

    @staticmethod
    def ofArgb(*values):
        return ValueAnimator(PropertyValuesHolder("", _keyframes([int(value) for value in _flat(values)]), "int", ArgbEvaluator.getInstance()))

    @staticmethod
    def ofObject(evaluator, *values):
        return ValueAnimator(PropertyValuesHolder.ofObject("", evaluator, *values))

    @staticmethod
    def ofPropertyValuesHolder(*holders):
        return ValueAnimator(*_flat(holders))

    @staticmethod
    def areAnimatorsEnabled():
        return True

    @staticmethod
    def getDurationScale():
        return 1.0

    @staticmethod
    def getFrameDelay():
        return FRAME

    @staticmethod
    def setFrameDelay(value):
        pass

    def _first(self):
        if not self._holders:
            self._holders.append(PropertyValuesHolder())
        self._prepared = False
        return self._holders[0]

    def setFloatValues(self, *values):
        self._first().setFloatValues(*values)

    def setIntValues(self, *values):
        self._first().setIntValues(*values)

    def setObjectValues(self, *values):
        self._first().setObjectValues(*values)

    def setValues(self, *holders):
        self._holders = _flat(holders)
        self._prepared = False

    def getValues(self):
        return ArrayList(self._holders)

    def setEvaluator(self, value):
        if self._holders:
            self._holders[0].setEvaluator(value)

    def setDuration(self, value):
        self._duration = max(0.0, float(value))
        return self

    def getDuration(self):
        return int(self._duration)

    def getTotalDuration(self):
        return -1 if self._count < 0 else int(self._delay + self._duration * (self._count + 1))

    def setInterpolator(self, value):
        self._interpolator = real(value) or LINEAR

    def getInterpolator(self):
        return self._interpolator

    def setRepeatCount(self, value):
        self._count = int(value)

    def getRepeatCount(self):
        return self._count

    def setRepeatMode(self, value):
        self._mode = int(value)

    def getRepeatMode(self):
        return self._mode

    def addUpdateListener(self, listener):
        self._updates.append(listener)
        if self._tracks:
            self._manual = True
            self._loosen()
            self._tick()

    def removeUpdateListener(self, listener):
        self._updates = [item for item in self._updates if item is not listener and item != listener]

    def removeAllUpdateListeners(self):
        self._updates = []

    def getAnimatedFraction(self):
        self._sync()
        return self._fraction

    def getAnimatedValue(self, name=None):
        self._sync()
        holder = next((item for item in self._holders if name is None or item._title() == str(name)), None)
        return holder._value(self._fraction) if holder is not None else None

    def getCurrentPlayTime(self):
        if self._halted is not None:
            return int(self._halted)
        return int(now() - self._base) if self._running else int(self._offset or 0)

    def setCurrentPlayTime(self, value):
        value = float(value)
        if self._halted is not None:
            self._halted = value
        elif self._running:
            self._base = now() - value
            if self._tracks:
                self._manual = True
                self._loosen()
                self._tick()
        else:
            self._offset = value
        self._prepare()
        self._animate(self._locate(value)[2])

    def setCurrentFraction(self, value):
        self.setCurrentPlayTime(max(0.0, float(value)) * self._duration)

    def _backwards(self, cycle):
        if cycle > 0 and self._mode == 2:
            return cycle % 2 == (0 if self._reversing else 1)
        return self._reversing

    def _locate(self, elapsed):
        total = self._count + 1 if self._count >= 0 else math.inf
        if self._duration <= 0:
            cycle = max(0, self._count)
            return True, cycle, 0.0 if self._backwards(cycle) else 1.0
        spot = max(0.0, elapsed) / self._duration
        over = spot >= total
        cycle = total - 1 if over else int(spot)
        share = 1.0 if over else spot - cycle
        return over, cycle, 1.0 - share if self._backwards(cycle) else share

    def _sync(self):
        if self._running and self._tracks and self._halted is None:
            self._fraction = eased(self._interpolator, self._locate(now() - self._base)[2])

    def _prepare(self):
        if not self._prepared:
            self._prepared = True
            for holder in self._holders:
                holder._ready(self._target)

    def _assign(self):
        pass

    def _animate(self, share):
        self._fraction = eased(self._interpolator, share)
        for listener in list(self._updates):
            notify(listener, "onAnimationUpdate", self)
        self._assign()

    def _delegated(self):
        return None

    def start(self):
        self._begin(False)

    def _begin(self, reversing):
        fresh = not self._active
        self._loosen()
        self._turn += 1
        self._active, self._running, self._halted, self._manual = True, False, None, False
        self._reversing, self._cycle, self._fraction = reversing, 0, 0.0
        if self._delay and self._offset is None:
            self._await(self._delay, fresh)
        else:
            self._launch(self._turn, fresh)

    def _await(self, delay, fresh):
        self._due = now() + delay, fresh
        _ayu.later(self._launch, delay, self._turn, fresh)

    def _launch(self, turn, fresh):
        if turn != self._turn:
            return
        self._running = True
        self._prepare()
        if fresh:
            self._tell("onAnimationStart")
        if turn != self._turn:
            return
        passed, self._offset = self._offset or 0.0, None
        self._base = now() - passed
        plans = self._delegated() if not passed and not self._updates and self._duration >= FRAME else None
        if plans:
            self._delegate(plans)
        else:
            self._tick()

    def _delegate(self, plans):
        plain = type(self._interpolator) is LinearInterpolator
        for holder, name, shift in plans:
            steps = 1 if plain and len(holder._frames) == 2 and holder._evaluator is None and holder._frames[1]._interpolator is None else min(120, max(2, int(self._duration / FRAME)))
            values = [float(holder._value(eased(self._interpolator, index / steps))) - shift for index in range(steps + 1)]
            if self._reversing:
                values.reverse()
            self._tracks[name] = holder, shift
            if self._count >= 0:
                self._target._props[name] = round((values[0] if self._mode == 2 and self._count % 2 else values[-1]) * NATIVE[name], 4)
            follow(self._target, name, self, values, self._duration, self._count + 1 if self._count >= 0 else -1, self._mode == 2)
        if self._count >= 0:
            _ayu.later(self._complete, self._duration * (self._count + 1), self._turn)
        if self._count and any(_overrides(listener, "onAnimationRepeat") for listener in self._listeners):
            _ayu.later(self._again, self._duration, self._turn, 1)

    def _again(self, turn, cycle):
        if turn != self._turn or not self._tracks or 0 <= self._count < cycle:
            return
        self._cycle = cycle
        _ayu.later(self._again, max(1.0, self._base + self._duration * (cycle + 1) - now()), turn, cycle + 1)
        self._tell("onAnimationRepeat")

    def _complete(self, turn):
        if turn != self._turn or not self._tracks:
            return
        self._fraction = eased(self._interpolator, self._locate(math.inf)[2])
        self._assign()
        self._loosen()
        self._done()

    def _loosen(self):
        tracks, self._tracks = self._tracks, {}
        for name in tracks:
            unfollow(self._target, name, self)

    def _current(self, name):
        self._sync()
        holder, shift = self._tracks[name]
        return float(holder._value(self._fraction)) - shift

    def _tick(self):
        turn = self._turn
        if self._step(now()) and turn == self._turn:
            pulse().add(lambda moment: turn == self._turn and self._halted is None and self._step(moment) and turn == self._turn)

    def _step(self, moment):
        turn = self._turn
        over, cycle, share = self._locate(moment - self._base)
        if cycle != self._cycle:
            self._cycle = cycle
            self._tell("onAnimationRepeat")
            if turn != self._turn:
                return False
        self._animate(share)
        if turn != self._turn:
            return False
        if over:
            self._done()
        return not over

    def _settle(self):
        self._sync()
        if self._tracks:
            self._assign()
            self._loosen()

    def cancel(self):
        if not self._active:
            return
        self._settle()
        if not self._running:
            self._tell("onAnimationStart")
        self._tell("onAnimationCancel")
        self._done()

    def end(self):
        if not self._running:
            self._turn += 1
            self._active = self._running = True
            self._prepare()
            self._tell("onAnimationStart")
        self._loosen()
        self._animate(0.0 if self._backwards(max(0, self._count)) else 1.0)
        self._done()

    def pause(self):
        if self._active and self._halted is None:
            self._settle()
            self._halted = now() - self._base if self._running else 0.0
            if not self._running:
                self._turn += 1
                self._due = max(0.0, self._due[0] - now()), self._due[1]
            self._tell("onAnimationPause", self._pausers)

    def resume(self):
        if self._halted is not None:
            passed, self._halted = self._halted, None
            if self._running:
                self._base = now() - passed
                self._turn += 1
                self._tick()
            else:
                self._await(*self._due)
            self._tell("onAnimationResume", self._pausers)

    def reverse(self):
        if self._running:
            left = self._duration - (now() - self._base) % self._duration if self._duration > 0 else 0.0
            self._sync()
            self._loosen()
            self._base = now() - left
            self._reversing = not self._reversing
            self._turn += 1
            self._tick()
        elif self._active:
            self._reversing = not self._reversing
            self.end()
        else:
            self._begin(True)

    def clone(self):
        out = super().clone()
        out._holders = [holder.clone() for holder in self._holders]
        out._updates = list(self._updates)
        out._tracks = {}
        return out


class ObjectAnimator(ValueAnimator):
    _path = "android.animation.ObjectAnimator"

    def __init__(self, target=None, *holders):
        if isinstance(target, PropertyValuesHolder):
            target, holders = None, (target,) + holders
        super().__init__(*holders)
        self._target = real(target)

    @staticmethod
    def _made(target, name, values, build):
        if values and isinstance(values[-1], art.Path):
            if len(values) == 1:
                return ObjectAnimator(target, PropertyValuesHolder(name, _traced(values[0], None), None, PointFEvaluator()))
            return ObjectAnimator(target, PropertyValuesHolder(name, _traced(values[-1], 0), "float"), PropertyValuesHolder(values[0], _traced(values[-1], 1), "float"))
        return ObjectAnimator(target, build(name, *values))

    @staticmethod
    def ofFloat(target, name, *values):
        return ObjectAnimator._made(target, name, values, PropertyValuesHolder.ofFloat)

    @staticmethod
    def ofInt(target, name, *values):
        return ObjectAnimator._made(target, name, values, PropertyValuesHolder.ofInt)

    @staticmethod
    def ofArgb(target, name, *values):
        out = ObjectAnimator._made(target, name, values, PropertyValuesHolder.ofInt)
        out.setEvaluator(ArgbEvaluator.getInstance())
        return out

    @staticmethod
    def ofObject(target, name, evaluator, *values):
        return ObjectAnimator(target, PropertyValuesHolder.ofObject(name, evaluator, *(values[-1:] if values and isinstance(values[-1], art.Path) else values)))

    @staticmethod
    def ofPropertyValuesHolder(target, *holders):
        return ObjectAnimator(target, *_flat(holders))

    def setTarget(self, target):
        target = real(target)
        if target is not self._target:
            if self._active:
                self.cancel()
            self._target = target
            self._prepared = False

    def getTarget(self):
        return self._target

    def setPropertyName(self, name):
        self._first()._name = name

    setProperty = setPropertyName

    def getPropertyName(self):
        return ",".join(holder._title() for holder in self._holders)

    def setAutoCancel(self, value):
        pass

    def _assign(self):
        if self._target is not None:
            for holder in self._holders:
                _ayu.guard(holder._property().set, self._target, holder._value(self._fraction))

    def _delegated(self):
        plans = []
        for holder in self._holders:
            plan = _planned(self._target, holder._name)
            if plan is None:
                return None
            plans.append((holder,) + plan)
        return plans


def _planned(view, name):
    if isinstance(name, Property) and type(name) not in (Property, ViewProperty):
        return None
    name = name.getName() if isinstance(name, Property) else str(name or "")
    import _ayu_ui as ui
    if not isinstance(view, ui.View) or ui._custom(view, "set" + _title(name)):
        return None
    if name in SHIFTED:
        name, side = SHIFTED[name]
        return None if ui._custom(view, "set" + _title(name)) else (name, float(getattr(view, side)()))
    return (name, 0.0) if name in NATIVE else None


def follow(view, name, owner, values, duration, count=1, back=False, wait=0.0, hold=False):
    view._state()
    _numbers[0] += 1
    entry = {"id": _numbers[0], "v": [round(value * NATIVE[name], 4) for value in values], "ms": round(float(duration), 1)}
    if count != 1:
        entry["count"] = count
    if back:
        entry["back"] = True
    if wait > 0:
        entry["wait"] = round(float(wait), 1)
    if hold:
        entry["hold"] = True
    tracks = dict(view._tracks)
    tracks[name] = owner, entry
    _show(view, tracks)


def unfollow(view, name, owner):
    found = view._tracks.get(name)
    if found is not None and found[0] is owner:
        _show(view, {key: value for key, value in view._tracks.items() if key != name})


def _show(view, tracks):
    view._tracks = tracks
    view._props["tracks"] = {name: entry for name, (owner, entry) in tracks.items()} or None
    view._changed()


class AnimatorSet(Animator):
    _path = "android.animation.AnimatorSet"

    def __init__(self):
        super().__init__()
        self._nodes = []
        self._duration = -1
        self._interpolator = None
        self._ended = set()
        self._begun = set()
        self._backward = False

    def _node(self, animator):
        for node in self._nodes:
            if node.animator is animator:
                return node
        node = _Node(animator)
        self._nodes.append(node)
        return node

    def play(self, animator):
        return Builder(self, self._node(animator)) if animator is not None else None

    def playTogether(self, *items):
        nodes = [self._node(item) for item in _flat(items) if isinstance(item, Animator)]
        for node in nodes[1:]:
            _join(nodes[0], node)

    def playSequentially(self, *items):
        nodes = [self._node(item) for item in _flat(items) if isinstance(item, Animator)]
        for before, after in zip(nodes, nodes[1:]):
            after.after.add(before)

    def getChildAnimations(self):
        return ArrayList(node.animator for node in self._nodes if not node.gap)

    def setTarget(self, target):
        for node in self._nodes:
            node.animator.setTarget(target)

    def setDuration(self, value):
        self._duration = int(value)
        return self

    def getDuration(self):
        return self._duration

    def setInterpolator(self, value):
        self._interpolator = real(value)

    def getInterpolator(self):
        return self._interpolator

    def getTotalDuration(self):
        ends = {}

        def finish(node, seen):
            if node in ends:
                return ends[node]
            if node in seen:
                return 0
            group = node.group()
            start = max([finish(item, seen | group) for member in group for item in member.after if item not in group] or [0])
            length = node.animator.getTotalDuration()
            ends[node] = -1 if start < 0 or length < 0 else start + length
            return ends[node]
        found = [finish(node, frozenset()) for node in self._nodes]
        return -1 if -1 in found else self._delay + max(found or [0])

    def _configure(self):
        for node in self._nodes:
            if node.gap:
                continue
            if self._duration >= 0:
                node.animator.setDuration(self._duration)
            if self._interpolator is not None:
                node.animator.setInterpolator(self._interpolator)

    def start(self):
        self._begin(False)

    def _begin(self, backward):
        if self._active:
            self._quiet()
        self._turn += 1
        self._active, self._backward = True, backward
        self._ended, self._begun = set(), set()
        self._configure()
        if self._delay:
            _ayu.later(self._launch, self._delay, self._turn)
        else:
            self._launch(self._turn)

    def _quiet(self):
        begun, self._begun = self._begun, set()
        for node in begun - self._ended:
            node.animator._watchers = [item for item in node.animator._watchers if getattr(item, "__self__", None) is not self]
            node.animator.cancel()

    def _launch(self, turn):
        if turn != self._turn:
            return
        self._running = True
        self._tell("onAnimationStart")
        if turn == self._turn:
            self._advance()

    def _needs(self, node):
        group = node.group()
        if self._backward:
            return {item for item in self._nodes if any(member in item.after for member in group)} - group
        return {item for member in group for item in member.after} - group

    def _advance(self):
        turn = self._turn
        for node in list(self._nodes):
            if turn != self._turn:
                return
            if node not in self._begun and self._needs(node) <= self._ended:
                self._begun.add(node)
                node.animator._watchers.append(self._child)
                if self._backward:
                    node.animator.reverse()
                else:
                    node.animator.start()
        if turn == self._turn and len(self._ended) >= len(self._nodes):
            self._done()

    def _child(self, animator):
        animator._watchers = [item for item in animator._watchers if getattr(item, "__self__", None) is not self]
        if not self._active:
            return
        self._ended.add(self._node(animator))
        if self._halted is None:
            _ayu.guard(self._advance)

    def cancel(self):
        if not self._active:
            return
        waiting = not self._running
        self._running = False
        self._turn += 1
        self._quiet()
        if waiting:
            self._tell("onAnimationStart")
        self._tell("onAnimationCancel")
        self._done()

    def end(self):
        fresh = not self._running
        self._turn += 1
        self._active = self._running = True
        if fresh:
            self._ended, self._begun = set(), set()
            self._configure()
            self._tell("onAnimationStart")
        left = [node for node in self._nodes if node not in self._ended]
        while left:
            ready = [node for node in left if self._needs(node) <= self._ended] or left[:]
            for node in ready:
                node.animator._watchers = [item for item in node.animator._watchers if getattr(item, "__self__", None) is not self]
                node.animator.end()
                self._ended.add(node)
            left = [node for node in left if node not in self._ended]
        self._done()

    def pause(self):
        if self._active and self._halted is None:
            self._halted = 0.0
            for node in self._begun - self._ended:
                node.animator.pause()
            self._tell("onAnimationPause", self._pausers)

    def resume(self):
        if self._halted is not None:
            self._halted = None
            for node in self._begun - self._ended:
                node.animator.resume()
            self._tell("onAnimationResume", self._pausers)
            if self._running:
                self._advance()

    def reverse(self):
        self._begin(True)

    def clone(self):
        out = super().clone()
        twins = {node: _Node(node.animator.clone(), node.gap) for node in self._nodes}
        for node, twin in twins.items():
            twin.after = {twins[item] for item in node.after}
            twin.joined = {twins[item] for item in node.joined}
        out._nodes = list(twins.values())
        out._ended, out._begun = set(), set()
        return out


class _Node:
    def __init__(self, animator, gap=False):
        self.animator = animator
        self.gap = gap
        self.after = set()
        self.joined = set()

    def group(self):
        found, left = {self}, [self]
        while left:
            for item in left.pop().joined:
                if item not in found:
                    found.add(item)
                    left.append(item)
        return frozenset(found)


def _join(first, second):
    if first is not second:
        first.joined.add(second)
        second.joined.add(first)


class Builder(JavaObject):
    _path = "android.animation.AnimatorSet.Builder"

    def __init__(self, owner, node):
        self._owner = owner
        self._node = node

    def with_(self, animator):
        _join(self._node, self._owner._node(animator))
        return self

    def before(self, animator):
        self._owner._node(animator).after.add(self._node)
        return self

    def after(self, animator):
        if isinstance(animator, (int, float)):
            gap = ValueAnimator.ofFloat(0.0, 1.0)
            gap.setDuration(animator)
            node = self._owner._node(gap)
            node.gap = True
        else:
            node = self._owner._node(animator)
        self._node.after.add(node)
        return self


setattr(Builder, "with", Builder.with_)
AnimatorSet.Builder = Builder


class AnimatorInflater(JavaObject):
    _path = "android.animation.AnimatorInflater"

    @staticmethod
    def loadAnimator(context, value):
        return ValueAnimator.ofFloat(0.0, 1.0)


class StateListAnimator(JavaObject):
    _path = "android.animation.StateListAnimator"

    def addState(self, *args):
        pass

    jumpToCurrentState = addState


def _to(name):
    def move(self, value):
        self._animate(name, float(value), False)
        return self
    return move


def _by(name):
    def move(self, value):
        self._animate(name, float(value), True)
        return self
    return move


class ViewPropertyAnimator(JavaObject):
    _path = "android.view.ViewPropertyAnimator"

    def __init__(self, view):
        self._view = view
        self._duration = 300
        self._delay = 0
        self._interpolator = SMOOTH
        self._listener = None
        self._update = None
        self._pending = {}
        self._batches = []
        self._before = []
        self._after = []
        self._turn = 0

    def _animate(self, name, value, relative):
        start = float(VIEW[name].get(self._view) or 0.0)
        for batch in list(self._batches):
            batch._drop(name)
        self._pending[name] = start, start + value if relative else value
        self._turn += 1
        _ayu.later(self._start, 0, self._turn)

    def _start(self, turn):
        if turn == self._turn:
            self.start()

    def start(self):
        self._turn += 1
        pending, self._pending = self._pending, {}
        if not pending:
            return
        batch = _Batch(self, pending)
        self._batches.append(batch)
        batch.start()

    def cancel(self):
        self._turn += 1
        self._pending = {}
        self._before, self._after = [], []
        for batch in list(self._batches):
            batch.cancel()

    def setDuration(self, value):
        self._duration = max(0, int(value))
        return self

    def getDuration(self):
        return self._duration

    def setStartDelay(self, value):
        self._delay = max(0, int(value))
        return self

    def getStartDelay(self):
        return self._delay

    def setInterpolator(self, value):
        self._interpolator = real(value) or LINEAR
        return self

    def getInterpolator(self):
        return self._interpolator

    def setListener(self, listener):
        self._listener = real(listener)
        return self

    def setUpdateListener(self, listener):
        self._update = real(listener)
        return self

    def withStartAction(self, task):
        self._before.append(task)
        return self

    def withEndAction(self, task):
        self._after.append(task)
        return self

    def withLayer(self):
        return self


for _name in VIEW:
    setattr(ViewPropertyAnimator, _name, _to(_name))
    setattr(ViewPropertyAnimator, _name + "By", _by(_name))


class _Batch(ObjectAnimator):
    def __init__(self, owner, pending):
        super().__init__(owner._view, *(PropertyValuesHolder.ofFloat(VIEW[name], *values) for name, values in pending.items()))
        self._owner = owner
        self._duration = float(owner._duration)
        self._delay = owner._delay
        self._interpolator = owner._interpolator
        self._before, owner._before = owner._before, []
        self._after, owner._after = owner._after, []
        self._broken = False
        if owner._update is not None:
            self._updates.append(owner._update)

    def _drop(self, name):
        left = [holder for holder in self._holders if holder._title() != name]
        if len(left) == len(self._holders):
            return
        self._sync()
        if name in self._tracks:
            value = self._current(name)
            self._tracks.pop(name)
            unfollow(self._target, name, self)
            self._target._props[name] = round(value * NATIVE[name], 4)
        self._holders = left
        if not left:
            self.cancel()

    def _tell(self, name, listeners=None):
        if name == "onAnimationStart":
            for task in self._before:
                _ayu.guard(run_callable, task)
        if name == "onAnimationCancel":
            self._broken = True
        listener = self._owner._listener
        if listener is not None and implements(listener, name):
            notify(listener, name, self)
        if name == "onAnimationEnd":
            if self in self._owner._batches:
                self._owner._batches.remove(self)
            if not self._broken:
                for task in self._after:
                    _ayu.guard(run_callable, task)


class Transformation(JavaObject):
    _path = "android.view.animation.Transformation"
    TYPE_IDENTITY = 0
    TYPE_ALPHA = 1
    TYPE_MATRIX = 2
    TYPE_BOTH = 3

    def __init__(self):
        self._matrix = art.Matrix()
        self._alpha = 1.0
        self._type = 3

    def clear(self):
        self._matrix.reset()
        self._alpha = 1.0

    def getMatrix(self):
        return self._matrix

    def getAlpha(self):
        return self._alpha

    def setAlpha(self, value):
        self._alpha = float(value)

    def getTransformationType(self):
        return self._type

    def setTransformationType(self, value):
        self._type = int(value)

    def set(self, value):
        self._matrix.set(value._matrix)
        self._alpha = value._alpha

    def compose(self, value):
        self._alpha *= value._alpha
        self._matrix.preConcat(value._matrix)

    def postCompose(self, value):
        self._alpha *= value._alpha
        self._matrix.postConcat(value._matrix)


class AnimationListener(JavaObject):
    _path = "android.view.animation.Animation.AnimationListener"


class Animation(JavaObject):
    _path = "android.view.animation.Animation"
    AnimationListener = AnimationListener
    INFINITE = -1
    RESTART = 1
    REVERSE = 2
    START_ON_FIRST_FRAME = -1
    ABSOLUTE = 0
    RELATIVE_TO_SELF = 1
    RELATIVE_TO_PARENT = 2
    ZORDER_NORMAL = 0
    ZORDER_TOP = 1
    ZORDER_BOTTOM = -1
    _duration = 0.0
    _offset = 0
    _count = 0
    _mode = 1
    _before = True
    _after = False
    _interpolator = SMOOTH
    _listener = None
    _stage = None
    _began = None
    _finished = False
    _cut = False
    _size = (0, 0, 0, 0)

    def __init__(self, *args):
        pass

    def setDuration(self, value):
        self._duration = max(0.0, float(value))

    def getDuration(self):
        return int(self._duration)

    def setStartOffset(self, value):
        self._offset = int(value)

    def getStartOffset(self):
        return self._offset

    def setRepeatCount(self, value):
        self._count = int(value)

    def getRepeatCount(self):
        return self._count

    def setRepeatMode(self, value):
        self._mode = int(value)

    def getRepeatMode(self):
        return self._mode

    def setFillAfter(self, value):
        self._after = bool(value)

    def getFillAfter(self):
        return self._after

    def setFillBefore(self, value):
        self._before = bool(value)

    def getFillBefore(self):
        return self._before

    def setFillEnabled(self, value):
        pass

    def isFillEnabled(self):
        return False

    def setInterpolator(self, *args):
        self._interpolator = real(args[-1] if len(args) == 1 else AnimationUtils.loadInterpolator(*args)) or LINEAR

    def getInterpolator(self):
        return self._interpolator

    def setAnimationListener(self, listener):
        self._listener = real(listener)

    def setZAdjustment(self, value):
        pass

    setDetachWallpaper = setBackgroundColor = setHasRoundedCorners = setZAdjustment

    def restrictDuration(self, value):
        self._duration = min(self._duration, float(value))

    def scaleCurrentDuration(self, value):
        self._duration *= float(value)

    def setStartTime(self, value):
        self._began = None if int(value) < 0 else float(value)
        self._finished = self._cut = False

    def getStartTime(self):
        return -1 if self._began is None else int(self._began)

    def start(self):
        self.setStartTime(-1)

    def startNow(self):
        self.setStartTime(int(now()))

    def reset(self):
        self._began = None
        self._finished = self._cut = False

    def hasStarted(self):
        return self._began is not None

    def hasEnded(self):
        return self._finished

    def cancel(self):
        self._cut = True
        if self._stage is not None:
            self._stage.stop(True)

    def initialize(self, width, height, parent_width, parent_height):
        self._size = int(width), int(height), int(parent_width), int(parent_height)
        self._finished = self._cut = False

    def isInitialized(self):
        return self._size != (0, 0, 0, 0)

    def willChangeTransformationMatrix(self):
        return True

    willChangeBounds = willChangeTransformationMatrix

    def resolveSize(self, kind, value, size, parent):
        return float(value) * (size if kind == 1 else parent if kind == 2 else 1.0)

    def computeDurationHint(self):
        return int((self._offset + self._duration) * (max(0, self._count) + 1))

    def applyTransformation(self, share, out):
        pass

    def _span(self):
        return math.inf if self._count < 0 else (self._offset + self._duration) * (self._count + 1)

    def _spot(self, elapsed):
        period = self._offset + self._duration
        total = self._count + 1 if self._count >= 0 else math.inf
        over = period <= 0 or elapsed >= period * total
        cycle = max(0, self._count) if over else int(max(0.0, elapsed) / period)
        local = elapsed - period * cycle - self._offset
        share = 1.0 if over else local / self._duration if self._duration > 0 else 0.0
        return over, cycle, share

    def _at(self, elapsed, out, fill=None, interpolator=None):
        over, cycle, share = self._spot(elapsed)
        before, after = fill if fill is not None else (self._before, self._after)
        if share < 0.0 and not before or over and elapsed > self._span() and not after:
            return over
        share = max(0.0, min(1.0, share))
        if self._mode == 2 and cycle % 2:
            share = 1.0 - share
        self.applyTransformation(eased(interpolator or self._interpolator, share), out)
        return over

    def getTransformation(self, moment, out, *args):
        if self._began is None:
            self._began = float(moment)
        out.clear()
        self._finished = self._at(float(moment) - self._began, out)
        return not self._finished

    def clone(self):
        out = copy.copy(self)
        out._stage = None
        return out

    def _ours(self):
        return type(self).__module__ == __name__

    def _tell(self, name):
        if self._listener is not None and implements(self._listener, name):
            notify(self._listener, name, self)


class AlphaAnimation(Animation):
    _path = "android.view.animation.AlphaAnimation"

    def __init__(self, start=1.0, end=1.0):
        self._from, self._to = (float(value) if isinstance(value, (int, float)) else 1.0 for value in (start, end))

    def applyTransformation(self, share, out):
        out.setAlpha(self._from + (self._to - self._from) * share)


def _pivots(args):
    if len(args) >= 4:
        return (int(args[0]), float(args[1])), (int(args[2]), float(args[3]))
    if len(args) == 2:
        return (0, float(args[0])), (0, float(args[1]))
    return (0, 0.0), (0, 0.0)


class TranslateAnimation(Animation):
    _path = "android.view.animation.TranslateAnimation"

    def __init__(self, *args):
        if len(args) == 8:
            self._ends = [(int(args[index]), float(args[index + 1])) for index in (0, 2, 4, 6)]
        else:
            self._ends = [(0, float(value)) for value in args] if len(args) == 4 else [(0, 0.0)] * 4

    def applyTransformation(self, share, out):
        width, height, outer, tall = self._size
        x1, x2 = (self.resolveSize(*self._ends[index], width, outer) for index in (0, 1))
        y1, y2 = (self.resolveSize(*self._ends[index], height, tall) for index in (2, 3))
        out.getMatrix().setTranslate(x1 + (x2 - x1) * share, y1 + (y2 - y1) * share)


class ScaleAnimation(Animation):
    _path = "android.view.animation.ScaleAnimation"

    def __init__(self, *args):
        self._ends = [float(value) for value in args[:4]] if len(args) >= 4 else [1.0] * 4
        self._pivot = _pivots(args[4:])

    def applyTransformation(self, share, out):
        x1, x2, y1, y2 = self._ends
        width, height, outer, tall = self._size
        out.getMatrix().setScale(x1 + (x2 - x1) * share, y1 + (y2 - y1) * share, self.resolveSize(*self._pivot[0], width, outer), self.resolveSize(*self._pivot[1], height, tall))


class RotateAnimation(Animation):
    _path = "android.view.animation.RotateAnimation"

    def __init__(self, *args):
        self._ends = [float(value) for value in args[:2]] if len(args) >= 2 else [0.0] * 2
        self._pivot = _pivots(args[2:])

    def applyTransformation(self, share, out):
        width, height, outer, tall = self._size
        out.getMatrix().setRotate(self._ends[0] + (self._ends[1] - self._ends[0]) * share, self.resolveSize(*self._pivot[0], width, outer), self.resolveSize(*self._pivot[1], height, tall))


class AnimationSet(Animation):
    _path = "android.view.animation.AnimationSet"
    _filled = None

    def __init__(self, *args):
        self._shares = bool(args[0]) if args and isinstance(args[0], bool) else True
        self._items = []
        self._length = None

    def addAnimation(self, animation):
        self._items.append(animation)

    def getAnimations(self):
        return ArrayList(self._items)

    def setDuration(self, value):
        self._length = max(0.0, float(value))

    def getDuration(self):
        return int(self._length if self._length is not None else max([item._duration for item in self._items] or [0]))

    def setRepeatMode(self, value):
        self._mode = int(value)
        for item in self._items:
            item.setRepeatMode(value)

    def initialize(self, *size):
        super().initialize(*size)
        for item in self._items:
            item.initialize(*size)
            if self._length is not None:
                item.setDuration(self._length)

    def _span(self):
        return self._offset + max([item._span() for item in self._items] or [0.0])

    def _at(self, elapsed, out, fill=None, interpolator=None):
        over = elapsed >= self._span()
        inner = interpolator or (self._interpolator if self._shares else None)
        for item in reversed(self._items):
            part = Transformation()
            before, after = fill if fill is not None else (self._before and item._before, self._after or item._after)
            item._at(elapsed - self._offset, part, (before, after or over and self._after), inner)
            out.compose(part)
        return over

    def _spot(self, elapsed):
        over = elapsed >= self._span()
        return over, 0, 1.0 if over else 0.0

    def _ours(self):
        return type(self) is AnimationSet and all(item._ours() for item in self._items)

    def clone(self):
        out = super().clone()
        out._items = [item.clone() for item in self._items]
        return out


class Stage:
    def __init__(self, view, animation):
        self.view = view
        self.animation = animation
        self.began = None
        self.closed = False
        self.cycle = 0
        self.names = ()
        self.values = {}
        self.tries = 0
        animation._stage = self

    def begin(self, moment=None):
        if self.closed:
            return False
        view = self.view
        if view._frame is None and self.tries < 40 and not isinstance(self.animation, AlphaAnimation):
            self.tries += 1
            if moment is None:
                pulse().add(self.begin)
            return True
        parent = view.getParent()
        room = (parent.getWidth(), parent.getHeight()) if parent is not None else (view.getWidth(), view.getHeight())
        self.animation.initialize(view.getWidth(), view.getHeight(), *room)
        self.began = now()
        self.animation._began = self.began
        if self.animation._offset > 0:
            _ayu.later(self._started, self.animation._offset)
        else:
            self._started()
        if self.closed:
            return False
        if self.animation._ours() and self._sampled():
            return False
        if self._frame(self.began):
            pulse().add(self._frame)
        return False

    def _started(self):
        if not self.closed:
            self.animation._tell("onAnimationStart")

    def _look(self, elapsed):
        out = Transformation()
        over = self.animation._at(elapsed, out)
        return over, out

    def _poses(self, outs):
        view = self.view
        props = view._props
        own = {name: float(default if props.get(name) is None else props[name]) / NATIVE[name] for name, default in (("translationX", 0.0), ("translationY", 0.0), ("scaleX", 1.0), ("scaleY", 1.0), ("rotation", 0.0), ("alpha", 1.0))}
        x, y = view.getPivotX(), view.getPivotY()
        base = art.Matrix()
        base.setTranslate(own["translationX"], own["translationY"])
        base.preRotate(own["rotation"], x, y)
        base.preScale(own["scaleX"], own["scaleY"], x, y)
        table = {name: [] for name in own}
        angle = own["rotation"]
        for out in outs:
            matrix = art.Matrix(out._matrix)
            matrix.preConcat(base)
            values = [0.0] * 9
            matrix.getValues(values)
            wide = math.hypot(values[0], values[3])
            turn = math.degrees(math.atan2(values[3], values[0])) if wide > 1e-9 else angle
            angle = turn + 360.0 * round((angle - turn) / 360.0)
            spot = [x, y]
            matrix.mapPoints(spot)
            table["translationX"].append(spot[0] - x)
            table["translationY"].append(spot[1] - y)
            table["scaleX"].append(wide)
            table["scaleY"].append((values[0] * values[4] - values[1] * values[3]) / wide if wide > 1e-9 else math.hypot(values[1], values[4]))
            table["rotation"].append(angle)
            table["alpha"].append(own["alpha"] * out._alpha)
        return {name: values for name, values in table.items() if any(abs(value - own[name]) > 1e-4 for value in values)}

    def _sampled(self):
        animation = self.animation
        single = not isinstance(animation, AnimationSet)
        if single:
            if animation._duration < FRAME or animation._count and animation._offset:
                return False
            length, count, back, wait = animation._duration, animation._count + 1 if animation._count >= 0 else -1, animation._mode == 2, animation._offset
        else:
            length, count, back, wait = animation._span(), 1, False, 0
            if not FRAME <= length <= 12000:
                return False
        steps = min(240, max(2, int(length / FRAME)))
        outs = []
        for index in range(steps + 1):
            out = Transformation()
            if single:
                animation.applyTransformation(eased(animation._interpolator, index / steps), out)
            else:
                animation._at(length * index / steps, out)
            outs.append(out)
        table = self._poses(outs)
        if wait and not animation._before:
            _ayu.later(self._show, wait, table, length, count, back, 0)
        else:
            self._show(table, length, count, back, wait)
        if count > 0:
            _ayu.later(self._over, wait + length * count)
        if count != 1 and animation._listener is not None and _overrides(animation._listener, "onAnimationRepeat"):
            _ayu.later(self._repeated, wait + length, 1)
        return True

    def _show(self, table, length, count, back, wait):
        if self.closed:
            return
        self.names = tuple(table)
        for name, values in table.items():
            self.values[name] = values, length, count, back, wait
            follow(self.view, name, self, values, length, count, back, wait, self.animation._after)

    def _repeated(self, cycle):
        if self.closed or 0 <= self.animation._count < cycle:
            return
        self.cycle = cycle
        _ayu.later(self._repeated, self.animation._duration, cycle + 1)
        self.animation._tell("onAnimationRepeat")

    def _current(self, name):
        values, length, count, back, wait = self.values[name]
        spot = max(0.0, now() - self.began - wait) / length if length > 0 else math.inf
        if count >= 0 and spot >= count:
            return values[0] if back and count % 2 == 0 else values[-1]
        cycle = int(spot)
        share = (1.0 - (spot - cycle) if back and cycle % 2 else spot - cycle) * (len(values) - 1)
        index = min(len(values) - 1, int(share))
        after = min(len(values) - 1, index + 1)
        return values[index] + (values[after] - values[index]) * (share - index)

    def _frame(self, moment):
        if self.closed:
            return False
        elapsed = moment - self.began
        over, cycle, share = self.animation._spot(elapsed)
        if cycle != self.cycle:
            self.cycle = cycle
            self.animation._tell("onAnimationRepeat")
        out = self._look(min(elapsed, self.animation._span()))[1]
        if self.closed:
            return False
        table = self._poses([out])
        for name in set(self.names) - set(table):
            unfollow(self.view, name, self)
        self.names = tuple(table)
        for name, values in table.items():
            self.values[name] = values, 0, 1, False, 0
            follow(self.view, name, self, values, 0, hold=True)
        if over:
            self._over()
        return not over

    def _over(self):
        if self.closed:
            return
        self.animation._finished = True
        if not self.animation._after:
            self.stop(False)
        else:
            self.closed = True
        self.animation._tell("onAnimationEnd")

    def stop(self, tells):
        running, self.closed = not self.closed, True
        for name in self.names:
            unfollow(self.view, name, self)
        self.names = ()
        if self.view._stage is self:
            self.view._stage = None
        if tells and running:
            self.animation._finished = True
            self.animation._tell("onAnimationEnd")


def play(view, animation):
    animation = real(animation)
    halt(view)
    if not isinstance(animation, Animation):
        return
    animation.reset()
    view._stage = Stage(view, animation)
    view._stage.begin()


def halt(view):
    if view._stage is not None:
        view._stage.stop(True)


class LayoutAnimationController(JavaObject):
    _path = "android.view.animation.LayoutAnimationController"
    ORDER_NORMAL = 0
    ORDER_REVERSE = 1
    ORDER_RANDOM = 2

    def __init__(self, animation=None, delay=0.5):
        self._animation = animation
        self._gap = float(delay) if isinstance(delay, (int, float)) else 0.5
        self._order = 0

    def setAnimation(self, animation, *args):
        self._animation = args[0] if args else animation

    def getAnimation(self):
        return self._animation

    def setDelay(self, value):
        self._gap = float(value)

    def setOrder(self, value):
        self._order = int(value)

    def run(self, views):
        animation = real(self._animation)
        if isinstance(animation, Animation):
            for index, view in enumerate(reversed(views) if self._order == 1 else views):
                item = animation.clone()
                item.setStartOffset(animation._offset + int(index * self._gap * animation._duration))
                play(view, item)


class AnimationUtils(JavaObject):
    _path = "android.view.animation.AnimationUtils"

    @staticmethod
    def currentAnimationTimeMillis():
        return int(now())

    @staticmethod
    def loadAnimation(context, value):
        name = str(getattr(value, "name", "") or "")
        parts = []
        if "slide" in name:
            enters = "_in" in name
            sides = {"left": (-1.0, 0.0), "right": (1.0, 0.0), "top": (0.0, -1.0), "up": (0.0, -1.0), "bottom": (0.0, 1.0), "down": (0.0, 1.0)}
            x, y = next((side for key, side in sides.items() if key in name), (0.0, 1.0))
            parts.append(TranslateAnimation(2, x if enters else 0.0, 2, 0.0 if enters else x, 2, y if enters else 0.0, 2, 0.0 if enters else y))
        if "fade" in name or "slide" in name or not name:
            parts.append(AlphaAnimation(1.0, 0.0) if "_out" in name else AlphaAnimation(0.0, 1.0))
        out = AnimationSet(True)
        for part in parts or [AlphaAnimation(1.0, 1.0)]:
            part.setDuration(300)
            out.addAnimation(part)
        return out if len(parts) > 1 else out._items[0]

    @staticmethod
    def loadLayoutAnimation(context, value):
        return LayoutAnimationController(AnimationUtils.loadAnimation(context, value))

    @staticmethod
    def makeInAnimation(context, from_left):
        return AnimationUtils.loadAnimation(context, _Named("slide_in_left" if from_left else "slide_in_right"))

    @staticmethod
    def makeOutAnimation(context, to_right):
        return AnimationUtils.loadAnimation(context, _Named("slide_out_right" if to_right else "slide_out_left"))

    @staticmethod
    def loadInterpolator(context, value):
        name = str(getattr(value, "name", "") or "")
        table = (("anticipate_overshoot", AnticipateOvershootInterpolator), ("anticipate", AnticipateInterpolator), ("overshoot", OvershootInterpolator), ("bounce", BounceInterpolator), ("cycle", CycleInterpolator), ("fast_out_slow_in", FastOutSlowInInterpolator), ("fast_out_linear_in", FastOutLinearInInterpolator), ("linear_out_slow_in", LinearOutSlowInInterpolator), ("accelerate_decelerate", AccelerateDecelerateInterpolator), ("accelerate", AccelerateInterpolator), ("decelerate", DecelerateInterpolator))
        return next((kind for key, kind in table if key in name), LinearInterpolator)()


class _Named:
    def __init__(self, name):
        self.name = name


class FloatPropertyCompat(JavaObject):
    _path = "androidx.dynamicanimation.animation.FloatPropertyCompat"

    def __init__(self, *args):
        self._name = str(args[0]) if args else ""
        self._spare = args[0] if args and isinstance(args[0], Property) else None

    @staticmethod
    def createFloatPropertyCompat(value):
        out = FloatPropertyCompat(value.getName())
        out._spare = value
        return out

    def getValue(self, target):
        return (self._spare or Property(self._name)).get(target)

    def setValue(self, target, value):
        (self._spare or Property(self._name)).set(target, value)


class SimpleFloatPropertyCompat(FloatPropertyCompat):
    _path = "org.telegram.ui.Components.SimpleFloatPropertyCompat"

    def __init__(self, name="", getter=None, setter=None):
        super().__init__(name)
        self._getter = getter
        self._setter = setter
        self._scale = 1.0

    def setMultiplier(self, value):
        self._scale = float(value)
        return self

    def getMultiplier(self):
        return self._scale

    def getValue(self, target):
        return float(notify(self._getter, "get", target) or 0.0) * self._scale

    def setValue(self, target, value):
        notify(self._setter, "set", target, value / self._scale)


class FloatValueHolder(JavaObject):
    _path = "androidx.dynamicanimation.animation.FloatValueHolder"

    def __init__(self, value=0.0):
        self._value = float(value)

    def getValue(self):
        return self._value

    def setValue(self, value):
        self._value = float(value)


class _HeldProperty(FloatPropertyCompat):
    def getValue(self, target):
        return target.getValue()

    def setValue(self, target, value):
        target.setValue(value)


def _standard(kind):
    if type(kind) is FloatPropertyCompat:
        return kind._spare is None or _standard(kind._spare)
    return isinstance(kind, str) or type(kind) in (Property, ViewProperty)


class DynamicAnimation(JavaObject):
    _path = "androidx.dynamicanimation.animation.DynamicAnimation"
    MIN_VISIBLE_CHANGE_PIXELS = 1.0
    MIN_VISIBLE_CHANGE_ROTATION_DEGREES = 0.1
    MIN_VISIBLE_CHANGE_ALPHA = 1.0 / 256.0
    MIN_VISIBLE_CHANGE_SCALE = 1.0 / 500.0

    def __init__(self, target=None, kind=None, *args):
        if isinstance(target, FloatValueHolder):
            args = (kind,) + args if kind is not None else args
            kind = _HeldProperty("held")
        self._target = target
        self._kind = kind
        self._extra = args
        name = self._title()
        self._change = 1.0 / 256.0 if name == "alpha" else 1.0 / 500.0 if name in ("scaleX", "scaleY") else 0.1 if name.startswith("rotation") else 1.0
        self._value = None
        self._speed = 0.0
        self._low, self._high = -math.inf, math.inf
        self._updates = []
        self._ends = []
        self._active = False
        self._turn = 0
        self._begun = 0.0
        self._origin = 0.0, 0.0
        self._length = 0.0
        self._name = None
        self._shift = 0.0

    def _title(self):
        kind = self._kind
        return kind if isinstance(kind, str) else str(getattr(kind, "_name", "") or "")

    def _property(self):
        return self._kind if implements(self._kind, "getValue") else FloatPropertyCompat(self._title())

    def setStartValue(self, value):
        self._value = float(value)
        return self

    def setStartVelocity(self, value):
        self._speed = float(value)
        return self

    def setMinimumVisibleChange(self, value):
        self._change = float(value)
        return self

    def getMinimumVisibleChange(self):
        return self._change

    def setMinValue(self, value):
        self._low = float(value)
        return self

    def setMaxValue(self, value):
        self._high = float(value)
        return self

    def addUpdateListener(self, listener):
        self._updates.append(listener)
        return self

    def removeUpdateListener(self, listener):
        self._updates = [item for item in self._updates if item is not listener and item != listener]

    def addEndListener(self, listener):
        self._ends.append(listener)
        return self

    def removeEndListener(self, listener):
        self._ends = [item for item in self._ends if item is not listener and item != listener]

    def isRunning(self):
        return self._active

    def _state(self, seconds):
        return 0.0, 0.0

    def _over(self, value, speed):
        return True

    def _rest(self):
        return None

    def start(self):
        if self._active:
            return
        value = self._value if self._value is not None else float(self._property().getValue(self._target) or 0.0)
        self._value = None
        self._run(max(self._low, min(self._high, value)), self._speed)

    def _run(self, value, speed):
        self._turn += 1
        self._active = True
        self._origin, self._begun = (value, speed), now()
        plan = _planned(self._target, self._title()) if not self._updates and _standard(self._kind) else None
        if plan is None:
            self._name = None
            turn = self._turn
            pulse().add(lambda moment: turn == self._turn and self._frame(moment) and turn == self._turn)
            return
        self._name, self._shift = plan
        values, step = [value], 0
        while step < 600:
            step += 1
            place, pace = self._state(step * FRAME / 1000.0)
            values.append(max(self._low, min(self._high, place)))
            if self._over(place, pace) or not self._low <= place <= self._high:
                break
        rest = self._rest()
        if rest is not None:
            values[-1] = rest
        self._length = step * FRAME
        self._target._props[self._name] = round((values[-1] - self._shift) * NATIVE[self._name], 4)
        follow(self._target, self._name, self, [item - self._shift for item in values], self._length)
        _ayu.later(self._complete, self._length, self._turn, values[-1])

    def _current(self, name):
        return self._state((now() - self._begun) / 1000.0)[0] - self._shift

    def _complete(self, turn, value):
        if turn == self._turn:
            self._property().setValue(self._target, value)
            self._finish(False, value, 0.0)

    def _frame(self, moment):
        value, speed = self._state(max(0.0, moment - self._begun) / 1000.0)
        over = self._over(value, speed) or not self._low <= value <= self._high
        value = max(self._low, min(self._high, value))
        if over:
            rest = self._rest()
            value, speed = value if rest is None else rest, 0.0
        self._property().setValue(self._target, value)
        for listener in list(self._updates):
            notify(listener, "onAnimationUpdate", self, value, speed)
        if over:
            self._finish(False, value, speed)
        return not over

    def _finish(self, cancelled, value, speed):
        self._active = False
        self._turn += 1
        if self._name is not None:
            unfollow(self._target, self._name, self)
            self._name = None
        for listener in list(self._ends):
            notify(listener, "onAnimationEnd", self, cancelled, value, speed)

    def cancel(self):
        if self._active:
            value, speed = self._state((now() - self._begun) / 1000.0)
            if self._name is not None:
                self._property().setValue(self._target, value)
            self._finish(True, value, speed)


for _name in VIEW:
    setattr(DynamicAnimation, {"scaleX": "SCALE_X", "scaleY": "SCALE_Y", "rotationX": "ROTATION_X", "rotationY": "ROTATION_Y", "translationX": "TRANSLATION_X", "translationY": "TRANSLATION_Y", "translationZ": "TRANSLATION_Z"}.get(_name, _name.upper()), FloatPropertyCompat(_name))
DynamicAnimation.SCROLL_X = FloatPropertyCompat("scrollX")
DynamicAnimation.SCROLL_Y = FloatPropertyCompat("scrollY")
DynamicAnimation.ViewProperty = FloatPropertyCompat


class SpringForce(JavaObject):
    _path = "androidx.dynamicanimation.animation.SpringForce"
    STIFFNESS_HIGH = 10000.0
    STIFFNESS_MEDIUM = 1500.0
    STIFFNESS_LOW = 200.0
    STIFFNESS_VERY_LOW = 50.0
    DAMPING_RATIO_HIGH_BOUNCY = 0.2
    DAMPING_RATIO_MEDIUM_BOUNCY = 0.5
    DAMPING_RATIO_LOW_BOUNCY = 0.75
    DAMPING_RATIO_NO_BOUNCY = 1.0

    def __init__(self, final=0.0):
        self._final = float(final)
        self._stiffness = 1500.0
        self._damping = 0.5

    def setStiffness(self, value):
        self._stiffness = max(1e-3, float(value))
        return self

    def getStiffness(self):
        return self._stiffness

    def setDampingRatio(self, value):
        self._damping = max(0.0, float(value))
        return self

    def getDampingRatio(self):
        return self._damping

    def setFinalPosition(self, value):
        self._final = float(value)
        return self

    def getFinalPosition(self):
        return self._final

    def solve(self, value, speed, seconds):
        gap, wave, ratio = value - self._final, math.sqrt(self._stiffness), self._damping
        if ratio > 1.0:
            root = wave * math.sqrt(ratio * ratio - 1.0)
            fast, slow = -ratio * wave - root, -ratio * wave + root
            second = (fast * gap - speed) / (fast - slow)
            first = gap - second
            one, two = first * math.exp(fast * seconds), second * math.exp(slow * seconds)
            return self._final + one + two, one * fast + two * slow
        if ratio == 1.0:
            second = speed + wave * gap
            fade = math.exp(-wave * seconds)
            return self._final + (gap + second * seconds) * fade, (second - wave * (gap + second * seconds)) * fade
        turn = wave * math.sqrt(1.0 - ratio * ratio)
        second = (ratio * wave * gap + speed) / turn
        fade = math.exp(-ratio * wave * seconds)
        place = fade * (gap * math.cos(turn * seconds) + second * math.sin(turn * seconds))
        return self._final + place, -ratio * wave * place + fade * turn * (second * math.cos(turn * seconds) - gap * math.sin(turn * seconds))


class SpringAnimation(DynamicAnimation):
    _path = "androidx.dynamicanimation.animation.SpringAnimation"

    def __init__(self, target=None, kind=None, *args):
        super().__init__(target, kind, *args)
        final = next((item for item in self._extra if isinstance(item, (int, float))), None)
        self._spring = SpringForce(final) if final is not None else None

    def setSpring(self, value):
        self._spring = value
        return self

    def getSpring(self):
        return self._spring

    def canSkipToEnd(self):
        return self._spring is not None and self._spring._damping > 0

    def skipToEnd(self):
        if self._active:
            value = self._spring._final
            self._property().setValue(self._target, value)
            self._finish(False, value, 0.0)

    def start(self):
        self._spring = self._spring or SpringForce(0.0)
        super().start()

    def animateToFinalPosition(self, value):
        self._spring = self._spring or SpringForce(value)
        if self._active:
            place, speed = self._state((now() - self._begun) / 1000.0)
            self._spring.setFinalPosition(value)
            self._run(place, speed)
        else:
            self._spring.setFinalPosition(value)
            self.start()

    def _state(self, seconds):
        return self._spring.solve(*self._origin, seconds)

    def _over(self, value, speed):
        near = self._change * 0.75
        return abs(value - self._spring._final) < near and abs(speed) < near * 62.5 or now() - self._begun > 60000

    def _rest(self):
        return max(self._low, min(self._high, self._spring._final))


class FlingAnimation(DynamicAnimation):
    _path = "androidx.dynamicanimation.animation.FlingAnimation"

    def __init__(self, target=None, kind=None, *args):
        super().__init__(target, kind, *args)
        self._friction = -4.2

    def setFriction(self, value):
        self._friction = -4.2 * max(1e-3, float(value))
        return self

    def getFriction(self):
        return self._friction / -4.2

    def _state(self, seconds):
        value, speed = self._origin
        fade = math.exp(self._friction * seconds)
        return value + speed / self._friction * (fade - 1.0), speed * fade

    def _over(self, value, speed):
        return abs(speed) < self._change * 62.5


class AnimatedFloat(JavaObject):
    _path = "org.telegram.ui.Components.AnimatedFloat"

    def __init__(self, *args):
        self._parent = None
        self._delay, self._duration, self._interpolator = 0.0, 200.0, CubicBezierInterpolator.DEFAULT
        self._value = self._target = 0.0
        self._known = False
        self._from = self._begun = 0.0
        self._moving = False
        numbers = []
        for item in args:
            if isinstance(item, (int, float)) and not isinstance(item, bool):
                numbers.append(item)
            elif isinstance(item, TimeInterpolator) or implements(item, "getInterpolation"):
                self._interpolator = item
            elif item is not None and not is_phantom(item):
                self._parent = item
        leads = bool(args) and isinstance(args[0], (int, float)) and not isinstance(args[0], bool)
        if leads and (isinstance(args[0], float) or len(numbers) == 3 or len(args) > 1 and args[1] is self._parent and self._parent is not None):
            self._value = self._target = float(numbers.pop(0))
            self._known = True
        if len(numbers) >= 2:
            self._delay, self._duration = float(numbers[0]), float(numbers[1])
        elif numbers:
            self._duration = float(numbers[0])

    def setParent(self, value):
        self._parent = value

    def _mixed(self, share):
        return self._from + (self._target - self._from) * share

    def get(self):
        return self._value

    def set(self, value, force=False):
        value = self._clean(value)
        if force or self._duration <= 0 or not self._known:
            self._value = self._target = value
            self._known, self._moving = True, False
            return self._value
        if value != self._target:
            self._from, self._target, self._begun, self._moving = self._value, value, now(), True
        if self._moving:
            share = max(0.0, min(1.0, (now() - self._begun - self._delay) / self._duration))
            self._value = self._mixed(eased(self._interpolator, share))
            if share >= 1.0:
                self._moving = False
                self._value = self._target
            elif implements(self._parent, "invalidate"):
                self._parent.invalidate()
            else:
                run_callable(self._parent)
        return self._value

    def force(self, value):
        return self.set(value, True)

    def _clean(self, value):
        return float(value)

    def getTransitionProgress(self):
        return max(0.0, min(1.0, (now() - self._begun - self._delay) / self._duration)) if self._moving and self._duration > 0 else 0.0

    def isInProgress(self):
        return self._moving

    def getTargetValue(self):
        return self._target

    def setTransitionDuration(self, value):
        self._duration = float(value)

    def getDuration(self):
        return int(self._duration)


class AnimatedColor(AnimatedFloat):
    _path = "org.telegram.ui.Components.AnimatedColor"

    def _clean(self, value):
        return int(value)

    def _mixed(self, share):
        return ArgbEvaluator.getInstance().evaluate(share, self._from, self._target)


class Scroller(JavaObject):
    _path = "android.widget.Scroller"

    def __init__(self, context=None, interpolator=None, *args):
        self._interpolator = real(interpolator) or DecelerateInterpolator(1.5)
        self._ends = 0, 0, 0, 0
        self._begun, self._duration = 0.0, 0.0
        self._spot = 0, 0
        self._over = True
        self._limit = None

    def startScroll(self, x, y, dx, dy, duration=250):
        self._ends = int(x), int(y), int(dx), int(dy)
        self._begun, self._duration, self._over, self._spot = now(), float(duration), False, (int(x), int(y))

    def fling(self, x, y, vx, vy, low_x, high_x, low_y, high_y, *args):
        speed = math.hypot(vx, vy)
        time_left = min(2500.0, 350.0 * math.log1p(speed / 400.0))
        reach = speed * time_left / 1000.0 / 3.0
        end_x = max(low_x, min(high_x, x + (vx / speed * reach if speed else 0)))
        end_y = max(low_y, min(high_y, y + (vy / speed * reach if speed else 0)))
        self.startScroll(x, y, end_x - x, end_y - y, time_left)

    def computeScrollOffset(self):
        if self._over:
            return False
        share = min(1.0, (now() - self._begun) / self._duration) if self._duration > 0 else 1.0
        done = eased(self._interpolator, share) if share < 1.0 else 1.0
        x, y, dx, dy = self._ends
        self._spot = round(x + dx * done), round(y + dy * done)
        self._over = share >= 1.0
        return True

    def isFinished(self):
        return self._over

    def forceFinished(self, value):
        self._over = bool(value)

    def abortAnimation(self):
        self._spot = self.getFinalX(), self.getFinalY()
        self._over = True

    def getCurrX(self):
        return self._spot[0]

    def getCurrY(self):
        return self._spot[1]

    def getStartX(self):
        return self._ends[0]

    def getStartY(self):
        return self._ends[1]

    def getFinalX(self):
        return self._ends[0] + self._ends[2]

    def getFinalY(self):
        return self._ends[1] + self._ends[3]

    def getDuration(self):
        return int(self._duration)

    def timePassed(self):
        return int(now() - self._begun)

    def getCurrVelocity(self):
        return 0.0 if self._over or self._duration <= 0 else math.hypot(*self._ends[2:]) / self._duration * 1000.0

    def setFriction(self, value):
        pass


class LayoutTransition(JavaObject):
    _path = "android.animation.LayoutTransition"
    CHANGE_APPEARING = 0
    CHANGE_DISAPPEARING = 1
    APPEARING = 2
    DISAPPEARING = 3
    CHANGING = 4

    def __init__(self):
        self._duration = 300

    def setDuration(self, *args):
        self._duration = int(args[-1])

    def getDuration(self, kind=0):
        return self._duration

    def enableTransitionType(self, *args):
        pass

    disableTransitionType = enableTransitionType
    setAnimator = enableTransitionType
    setStartDelay = enableTransitionType
    setInterpolator = enableTransitionType
    setStagger = enableTransitionType
    setAnimateParentHierarchy = enableTransitionType
    addTransitionListener = enableTransitionType
    removeTransitionListener = enableTransitionType


class Transition(JavaObject):
    _path = "android.transition.Transition"

    def __init__(self, *args):
        self._duration = 300
        self._listeners = []

    def setDuration(self, value):
        self._duration = int(value)
        return self

    def getDuration(self):
        return self._duration

    def addListener(self, listener):
        self._listeners.append(listener)
        return self

    def removeListener(self, listener):
        self._listeners = [item for item in self._listeners if item is not listener and item != listener]
        return self

    def setInterpolator(self, *args):
        return self

    setStartDelay = setInterpolator
    addTarget = setInterpolator
    removeTarget = setInterpolator
    excludeTarget = setInterpolator
    excludeChildren = setInterpolator
    setOrdering = setInterpolator
    setPathMotion = setInterpolator
    setPropagation = setInterpolator
    addTransition = setInterpolator

    def _play(self, view):
        for listener in list(self._listeners):
            if implements(listener, "onTransitionStart"):
                notify(listener, "onTransitionStart", self)

        def finish():
            for listener in list(self._listeners):
                if implements(listener, "onTransitionEnd"):
                    notify(listener, "onTransitionEnd", self)
        if self._listeners:
            _ayu.later(finish, self._duration)


class TransitionManager(JavaObject):
    _path = "android.transition.TransitionManager"

    @staticmethod
    def beginDelayedTransition(view, transition=None):
        transition = transition if isinstance(transition, Transition) else Transition()
        if hasattr(view, "_glided"):
            view._glided(transition._duration)
        transition._play(view)

    @staticmethod
    def endTransitions(view=None):
        pass


for _root in ("android.transition.", "androidx.transition."):
    register({_root + "Transition": Transition, _root + "TransitionManager": TransitionManager})
    for _name in ("AutoTransition", "TransitionSet", "ChangeBounds", "ChangeTransform", "ChangeClipBounds", "ChangeImageTransform", "ChangeScroll", "Fade", "Slide", "Explode", "Visibility"):
        provide(_root + _name, Transition, ORDERING_TOGETHER=0, ORDERING_SEQUENTIAL=1, IN=1, OUT=2, MODE_IN=1, MODE_OUT=2)
    provide(_root + "Transition.TransitionListener")

provide("org.telegram.ui.Components.AnimationProperties.FloatProperty", FloatProperty)
provide("org.telegram.ui.Components.AnimationProperties.IntProperty", IntProperty)
provide("org.telegram.ui.Components.AnimationProperties", FloatProperty=FloatProperty, IntProperty=IntProperty, overshootInterpolator=OvershootInterpolator(1.9))
DynamicAnimation.OnAnimationUpdateListener = provide("androidx.dynamicanimation.animation.DynamicAnimation.OnAnimationUpdateListener")
DynamicAnimation.OnAnimationEndListener = provide("androidx.dynamicanimation.animation.DynamicAnimation.OnAnimationEndListener")

for _class in [value for value in list(globals().values()) if inspect.isclass(value) and value.__module__ == __name__ and value.__dict__.get("_path")]:
    if _class is not ViewProperty:
        register({_class._path: _class})
register({"android.widget.OverScroller": Scroller, "androidx.core.widget.ScrollerCompat": Scroller, "org.telegram.ui.Components.Scroller": Scroller, "android.animation.Animator.AnimatorListener": AnimatorListener, "android.animation.TimeInterpolator": TimeInterpolator})
