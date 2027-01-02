import collections
import threading
import time
import weakref
import _ayu
import _ayu_java
import _ayu_graphics as art
import _ayu_drawables as kit
import _ayu_motion as motion
from _ayu_java import JavaObject, ArrayList, notify, run_callable, is_phantom, provide, register, phantom, real, implements

DENSITY = art.DENSITY
_ids = [0]
_views = {}
_spans = {}
_dirty = threading.Lock()
_surfaces = {}
_ENGINE = frozenset(("_ayu_ui", "_ayu_widgets", "_ayu_java", "_ayu_extera", "_ayu_tg", "_ayu_android", "_ayu_graphics", "_ayu_drawables", "ui.alert"))
_owned = weakref.WeakKeyDictionary()
EXACTLY = 1073741824
AT_MOST = -2147483648
LAYOUT = 1
FULL = 2


def _custom(view, name):
    cls = type(view)
    known = _owned.get(cls)
    if known is None:
        known = _owned.setdefault(cls, {})
    if name not in known:
        found = next((item.__dict__[name] for item in cls.__mro__ if name in item.__dict__), None)
        found = getattr(found, "__func__", found)
        known[name] = found is not None and getattr(found, "__module__", None) not in _ENGINE
    return known[name]


def _touchable(view):
    if _custom(view, "dispatchTouchEvent") or _custom(view, "onInterceptTouchEvent"):
        return 2
    return True if view._on.get("touch") is not None or _custom(view, "onTouchEvent") else None


def _spec(size, mode):
    value = max(0, int(size)) & 0x3fffffff | int(mode) & 0xc0000000
    return value - 4294967296 if value > 2147483647 else value


def _spec_size(value):
    return int(value) & 0x3fffffff


def _spec_mode(value):
    value = int(value) & 0xc0000000
    return value - 4294967296 if value > 2147483647 else value


def _resolved(size, spec):
    mode = _spec_mode(spec)
    if mode == EXACTLY:
        return _spec_size(spec)
    return min(int(size), _spec_size(spec)) if mode == AT_MOST else int(size)


def _next():
    _ids[0] += 1
    return _ids[0]


def supported():
    return bool(_ayu.host().get("views"))


def points(value):
    value = real(value, 0) or 0
    return value if value in (-1, -2) else round(float(value) / DENSITY, 3)


def span_id(span):
    for key, value in _spans.items():
        if value is span:
            return key
    key = _next()
    _spans[key] = span
    return key


def text_out(value):
    if value is None or is_phantom(value):
        return "", None
    spans = value.describe() if implements(value, "describe") else None
    return str(value), spans or None


def drawable_out(value):
    if value is None or is_phantom(value) or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return {"color": int(value)}
    return kit.described(value)


class _Image(dict):
    held = ()


def _image(out, *held):
    out = _Image(out)
    out.held = held
    return out


def _bitmap_out(value):
    if value.dead or value._image is None:
        return None
    return _image({"bitmap": value._ref(), "stamp": value._stamp, "w": round(value.getWidth() / DENSITY, 3), "h": round(value.getHeight() / DENSITY, 3)}, value)


def _simple_out(value):
    if value.reference is not None:
        return {"media": value.reference}
    known = not kit.overridden(value, "draw")
    shade = value._paint_filter()
    if known and isinstance(value, kit.ResourceDrawable):
        out = {"icon": value.name}
        if value.tint is not None:
            out["tint"] = value._shade(value.tint) if shade is None else art.signed((value.tint & 0xffffff) | (value.tint >> 24 & 255) * value._alpha // 255 << 24)
        elif value._alpha < 255:
            out["fade"] = round(value._alpha / 255, 3)
        return out
    if known and type(value) is kit.BitmapDrawable and value.bitmap is not None and not value.tiles and value._alpha >= 255 and value.paint.shader is None:
        out = _bitmap_out(value.bitmap)
        if out is None or shade is None:
            return out
        if isinstance(shade, art.PorterDuffColorFilter) and art.mode_name(shade.mode) in ("SRC_IN", "SRC_ATOP"):
            out["tint"] = shade.color
            return out
        return None
    if value.getIntrinsicWidth() > 0 and value.getIntrinsicHeight() > 0:
        return None
    look = kit.described(value)
    return {"drawable": look} if look is not None else None


def image_out(value):
    if value is None or is_phantom(value):
        return None
    if isinstance(value, art.Bitmap):
        return _bitmap_out(value)
    if isinstance(value, kit.Drawable):
        out = _simple_out(value)
        if out is None:
            scene, held = kit.sketch(value)
            out = _image({"sketch": scene["commands"], "stamp": _next(), "w": round(scene["w"] / DENSITY, 3), "h": round(scene["h"] / DENSITY, 3)}, *held)
        return out
    import _ayu_android
    if isinstance(value, _ayu_android.Uri):
        value = str(value)
    if isinstance(value, dict):
        return value
    name = getattr(value, "name", None)
    if isinstance(name, str):
        return {"icon": name}
    text = str(value)
    if text.startswith(("http://", "https://")):
        return {"url": text}
    if text.startswith(("/", "file://")):
        import _ayu_fs
        return {"file": _ayu_fs.real(text)}
    return {"icon": text} if text and not isinstance(value, int) else None


class LayoutParams(JavaObject):
    _path = "android.view.ViewGroup.LayoutParams"
    MATCH_PARENT = -1
    FILL_PARENT = -1
    WRAP_CONTENT = -2

    def __init__(self, width=-2, height=-2, *args):
        if isinstance(width, LayoutParams):
            self.__dict__.update(width.__dict__)
            return
        self.width = real(width, -2)
        self.height = real(height, -2)
        self.weight = float(args[0]) if args and isinstance(args[0], float) else 0.0
        self.gravity = int(args[-1]) if args and isinstance(args[-1], int) else 0
        self.leftMargin = 0
        self.topMargin = 0
        self.rightMargin = 0
        self.bottomMargin = 0
        self.rules = {}

    def setMargins(self, left, top, right, bottom):
        self.leftMargin, self.topMargin, self.rightMargin, self.bottomMargin = left, top, right, bottom

    def setMarginStart(self, value):
        self.leftMargin = value

    def setMarginEnd(self, value):
        self.rightMargin = value

    def getMarginStart(self):
        return self.leftMargin

    def getMarginEnd(self):
        return self.rightMargin

    def addRule(self, rule, anchor=-1):
        self.rules[str(int(rule))] = int(real(anchor, -1))

    def describe(self):
        out = {"w": points(self.width), "h": points(self.height)}
        margins = [points(value) for value in (self.leftMargin, self.topMargin, self.rightMargin, self.bottomMargin)]
        if any(margins):
            out["margins"] = margins
        if self.weight:
            out["weight"] = float(self.weight)
        if self.gravity:
            out["gravity"] = int(self.gravity)
        if self.rules:
            out["rules"] = self.rules
        return out


class View(JavaObject):
    _path = "android.view.View"
    _kind = "view"
    VISIBLE = 0
    INVISIBLE = 4
    GONE = 8
    NO_ID = -1
    OVER_SCROLL_NEVER = 2
    OVER_SCROLL_ALWAYS = 0
    TEXT_ALIGNMENT_CENTER = 4
    TEXT_ALIGNMENT_VIEW_START = 5
    IMPORTANT_FOR_ACCESSIBILITY_NO = 2
    LAYER_TYPE_NONE = 0
    LAYER_TYPE_SOFTWARE = 1
    LAYER_TYPE_HARDWARE = 2
    SYSTEM_UI_FLAG_FULLSCREEN = 4
    FOCUS_DOWN = 130
    FOCUS_UP = 33
    LAYOUT_DIRECTION_LTR = 0
    LAYOUT_DIRECTION_RTL = 1
    TRANSLATION_X = motion.VIEW["translationX"]
    TRANSLATION_Y = motion.VIEW["translationY"]
    TRANSLATION_Z = motion.VIEW["translationZ"]
    X = motion.VIEW["x"]
    Y = motion.VIEW["y"]
    Z = motion.VIEW["z"]
    ALPHA = motion.VIEW["alpha"]
    SCALE_X = motion.VIEW["scaleX"]
    SCALE_Y = motion.VIEW["scaleY"]
    ROTATION = motion.VIEW["rotation"]
    ROTATION_X = motion.VIEW["rotationX"]
    ROTATION_Y = motion.VIEW["rotationY"]
    DRAWING_CACHE_QUALITY_AUTO = 0
    DRAWING_CACHE_QUALITY_LOW = 524288
    DRAWING_CACHE_QUALITY_HIGH = 1048576
    _fills = False
    _exotic = False
    _sketched = False
    _background = None
    _foreground = None
    _shape = None
    _held = ()
    _own = True
    _calm = False
    _taken = False
    _pressed = False
    _clicked = False
    _streamed = -10.0
    _target = None
    _tracks = {}
    _stage = None
    _glide = 0

    def __init__(self, context=None, *args):
        self._context = context
        self._id = _next()
        self._children = []
        self._parent = None
        self._props = {}
        self._params = None
        self._on = {}
        self._surface = None
        self._animation = None
        self._tag = None
        self._tags = {}
        self._visible = 0
        self._enabled = True
        self._text = ""
        self._android_id = -1
        self._attached = False
        self._frame = None
        self._measured = None
        self._specs = None
        self._scroll = (0, 0)
        self._painting = None
        self.description = ""

    def _state(self):
        if "_props" not in self.__dict__:
            View.__init__(self)
        return self.__dict__

    def _set(self, name, value):
        if self._props.get(name, _MISSING) == value and value is not None:
            return
        if value is None:
            if name not in self._props:
                return
            self._props[name] = None
        else:
            self._props[name] = value
        self._changed()

    def _changed(self, structure=False):
        root = self
        while root._parent is not None:
            root = root._parent
        if root._surface is None:
            return
        waiting = _ayu.current().state
        with _dirty:
            pending = waiting.setdefault("dirty", {})
            fresh = not pending
            before = pending.get(self._id)
            pending[self._id] = (self, max(int(structure), before[1] if before is not None else 0))
        if fresh:
            _ayu.later(flush, 0)

    @property
    def children(self):
        return self._children

    @property
    def text(self):
        return self._text

    @property
    def enabled(self):
        return self._enabled

    @property
    def visible(self):
        return self._visible == 0

    @property
    def click(self):
        return self._on.get("click")

    @property
    def hint(self):
        return str(self._props.get("hint") or "")

    @property
    def detail(self):
        return str(self._props.get("value") or "")

    def getContext(self):
        return self._context if self._context is not None and not is_phantom(self._context) else phantom("org.telegram.messenger.ApplicationLoader").applicationContext

    def getResources(self):
        return phantom("android.content.res.Resources")()

    def getId(self):
        return self._android_id

    def setId(self, value):
        self._android_id = int(value)
        self._set("androidId", int(value))

    @staticmethod
    def generateViewId():
        return _next()

    def getTag(self, key=None):
        return self._tag if key is None else self._tags.get(int(key))

    def setTag(self, *args):
        if len(args) == 2:
            self._tags[int(args[0])] = args[1]
        else:
            self._tag = args[0]

    def getParent(self):
        return self._parent

    def getRootView(self):
        root = self
        while root._parent is not None:
            root = root._parent
        return root

    def findViewById(self, value):
        for item in _walk(self):
            if item._android_id == int(value):
                return item
        return None

    def findViewWithTag(self, value):
        for item in _walk(self):
            if item._tag == value:
                return item
        return None

    def isAttachedToWindow(self):
        item = self
        while item is not None:
            if item._attached:
                return True
            item = item._parent
        return False

    def getLayoutParams(self):
        return self._params

    def setLayoutParams(self, params):
        self._params = params if isinstance(params, LayoutParams) else None
        self._changed(LAYOUT)

    def requestLayout(self):
        item = self
        while item is not None:
            item._specs = None
            if item._attached and (item is not self or item._exotic) and _measures(item):
                _ayu.later(_remeasure, 0, item)
            item = item._parent
        self._changed(LAYOUT)

    forceLayout = requestLayout

    def isLayoutRequested(self):
        return self._specs is None and self._frame is None

    def _idle(self, *args):
        pass

    refreshDrawableState = _idle
    jumpDrawablesToCurrentState = _idle
    setWillNotDraw = _idle
    setLayerType = _idle
    setSaveEnabled = _idle
    setImportantForAccessibility = _idle
    setAccessibilityDelegate = _idle
    setHapticFeedbackEnabled = _idle
    setSoundEffectsEnabled = _idle
    setRenderEffect = _idle
    setClipBounds = _idle
    setLayerPaint = _idle
    setSystemUiVisibility = _idle
    setFitsSystemWindows = _idle
    setNestedScrollingEnabled = _idle
    setLayoutDirection = _idle
    setDrawingCacheEnabled = _idle
    setDrawingCacheQuality = _idle
    setDrawingCacheBackgroundColor = _idle
    destroyDrawingCache = _idle
    buildDrawingCache = _idle
    setCameraDistance = _idle
    setStateListAnimator = _idle
    onAttachedToWindow = _idle
    onDetachedFromWindow = _idle
    onSizeChanged = _idle
    onLayout = _idle
    onScrollChanged = _idle
    onFinishInflate = _idle
    onDraw = _idle

    def dispatchDraw(self, canvas):
        split = getattr(canvas, "_split", None)
        if callable(split) and not is_phantom(split):
            split(self)

    def draw(self, canvas):
        own = getattr(canvas, "_view", None) is self
        if self._background is not None and self._frame is not None and (self._sketched or not own):
            self._background.setBounds(0, 0, self.getWidth(), self.getHeight())
            self._background.draw(canvas)
        self.onDraw(canvas)
        self.dispatchDraw(canvas)
        self.onDrawForeground(canvas)

    def onDrawForeground(self, canvas):
        if self._foreground is not None and self._frame is not None:
            self._foreground.setBounds(0, 0, self.getWidth(), self.getHeight())
            self._foreground.draw(canvas)

    def getDrawingCache(self, *args):
        width, height = self.getWidth(), self.getHeight()
        if width <= 0 or height <= 0:
            return None
        bitmap = art.Bitmap.createBitmap(width, height, art.Bitmap.Config.ARGB_8888)
        canvas = art.Canvas(bitmap)
        self.draw(canvas)
        canvas.flush()
        return bitmap

    def invalidate(self, *args):
        if self._attached and _draws(self):
            _repaint(self)

    def _refreshed(self):
        if _draws(self):
            self.invalidate()
        elif self._props.get("drawing") is not None:
            self._held = ()
            self._set("drawing", None)
            self._set("bare", None)

    def invalidateDrawable(self, value):
        if value is self._background:
            self._backdrop()
        else:
            self.invalidate()

    def scheduleDrawable(self, value, task, when):
        value.scheduleSelf(task, when)

    def unscheduleDrawable(self, value, task=None):
        if task is not None:
            value.unscheduleSelf(task)

    def verifyDrawable(self, value):
        return value is self._background or value is self._foreground

    postInvalidate = invalidate
    postInvalidateOnAnimation = invalidate

    def invalidateOutline(self):
        _outlined(self)

    def setOutlineProvider(self, value):
        self._shape = real(value)
        _outlined(self)

    def getOutlineProvider(self):
        return self._shape

    def postInvalidateDelayed(self, delay, *args):
        _ayu.later(self.invalidate, int(delay))

    def measure(self, width, height):
        self._measured = None
        self.onMeasure(int(width), int(height))
        if self._measured is None:
            raise RuntimeError(type(self).__name__ + "#onMeasure() did not set the measured dimension by calling setMeasuredDimension()")

    def onMeasure(self, width, height):
        self.setMeasuredDimension(View.getDefaultSize(self.getSuggestedMinimumWidth(), width), View.getDefaultSize(self.getSuggestedMinimumHeight(), height))

    def setMeasuredDimension(self, width, height):
        self._measured = (int(width) & 0xffffff, int(height) & 0xffffff)

    @staticmethod
    def getDefaultSize(size, spec):
        return int(size) if _spec_mode(spec) == 0 else _spec_size(spec)

    @staticmethod
    def resolveSize(size, spec):
        return _resolved(size, spec)

    @staticmethod
    def resolveSizeAndState(size, spec, state=0):
        return _resolved(size, spec)

    @staticmethod
    def combineMeasuredStates(first, second):
        return int(first) | int(second)

    def getMeasuredState(self):
        return 0

    def getSuggestedMinimumWidth(self):
        return int(float(self._props.get("minWidth") or 0) * DENSITY)

    def getSuggestedMinimumHeight(self):
        return int(float(self._props.get("minHeight") or 0) * DENSITY)

    getMinimumWidth = getSuggestedMinimumWidth
    getMinimumHeight = getSuggestedMinimumHeight

    def layout(self, left, top, right, bottom):
        self._state()
        before = self._frame
        self._frame = (int(left), int(top), int(right), int(bottom))
        if self.isAttachedToWindow():
            self._set("place", [points(self._frame[0]), points(self._frame[1]), points(self._frame[2] - self._frame[0]), points(self._frame[3] - self._frame[1])])
        _settled(self, before)

    def offsetTopAndBottom(self, value):
        left, top, right, bottom = self._frame or (0, 0, self.getWidth(), self.getHeight())
        self.layout(left, top + int(value), right, bottom + int(value))

    def offsetLeftAndRight(self, value):
        left, top, right, bottom = self._frame or (0, 0, self.getWidth(), self.getHeight())
        self.layout(left + int(value), top, right + int(value), bottom)

    def addOnLayoutChangeListener(self, listener):
        self._on.setdefault("layout", []).append(listener)

    def removeOnLayoutChangeListener(self, listener):
        if listener in self._on.get("layout", ()):
            self._on["layout"].remove(listener)

    def addOnAttachStateChangeListener(self, listener):
        self._state()
        self._on.setdefault("attach", []).append(listener)

    def removeOnAttachStateChangeListener(self, listener):
        if listener in self._on.get("attach", ()):
            self._on["attach"].remove(listener)

    def setVisibility(self, value):
        if self._parent is not None and self._parent._glide and int(value) != self._visible:
            self._parent._glided(self._parent._glide)
        self._visible = int(value)
        self._set("visible", int(value))

    def getVisibility(self):
        return self._visible

    def isShown(self):
        return self._visible == 0

    def setEnabled(self, value, *args):
        self._enabled = bool(value)
        self._set("enabled", bool(value))

    def isEnabled(self):
        return self._enabled

    def _value(self, name, default):
        if name in self._tracks:
            return float(self._tracks[name][0]._current(name))
        value = self._props.get(name)
        return default if value is None else float(value) / motion.NATIVE[name]

    def setAlpha(self, value):
        self._set("alpha", float(value))

    def getAlpha(self):
        return self._value("alpha", 1.0)

    def setScaleX(self, value):
        self._set("scaleX", float(value))

    def setScaleY(self, value):
        self._set("scaleY", float(value))

    def getScaleX(self):
        return self._value("scaleX", 1.0)

    def getScaleY(self):
        return self._value("scaleY", 1.0)

    def setRotation(self, value):
        self._set("rotation", float(value))

    def getRotation(self):
        return self._value("rotation", 0.0)

    def setRotationX(self, value):
        self._set("rotationX", float(value))

    def setRotationY(self, value):
        self._set("rotationY", float(value))

    def getRotationX(self):
        return self._value("rotationX", 0.0)

    def getRotationY(self):
        return self._value("rotationY", 0.0)

    def setTranslationX(self, value):
        self._set("translationX", points(value))

    def setTranslationY(self, value):
        self._set("translationY", points(value))

    def getTranslationX(self):
        return self._value("translationX", 0.0)

    def getTranslationY(self):
        return self._value("translationY", 0.0)

    def setPivotX(self, value):
        self._set("pivotX", points(value))

    def setPivotY(self, value):
        self._set("pivotY", points(value))

    def getPivotX(self):
        return float(self._props["pivotX"]) * DENSITY if self._props.get("pivotX") is not None else self.getWidth() / 2

    def getPivotY(self):
        return float(self._props["pivotY"]) * DENSITY if self._props.get("pivotY") is not None else self.getHeight() / 2

    def setX(self, value):
        self.setTranslationX(float(value) - self.getLeft())

    def setY(self, value):
        self.setTranslationY(float(value) - self.getTop())

    def getX(self):
        return self.getLeft() + self.getTranslationX()

    def getY(self):
        return self.getTop() + self.getTranslationY()

    def setElevation(self, value):
        self._set("elevation", points(value))

    def getElevation(self):
        return float(self._props.get("elevation") or 0.0) * DENSITY

    setTranslationZ = setElevation
    setZ = setElevation
    getTranslationZ = getElevation
    getZ = getElevation

    def animate(self):
        self._state()
        if self._animation is None:
            self._animation = motion.ViewPropertyAnimator(self)
        return self._animation

    def startAnimation(self, animation):
        self._state()
        motion.play(self, animation)

    setAnimation = startAnimation

    def clearAnimation(self):
        motion.halt(self)

    def getAnimation(self):
        return self._stage.animation if self._stage is not None else None

    def _glided(self, duration):
        self._state()
        self._props["glide"] = int(duration)
        self._changed()

    def setPadding(self, left, top, right, bottom):
        self._set("padding", [points(value) for value in (left, top, right, bottom)])

    setPaddingRelative = setPadding

    def _side(self, index):
        return int((self._props.get("padding") or [0, 0, 0, 0])[index] * DENSITY)

    def getPaddingLeft(self):
        return self._side(0)

    def getPaddingTop(self):
        return self._side(1)

    def getPaddingRight(self):
        return self._side(2)

    def getPaddingBottom(self):
        return self._side(3)

    getPaddingStart = getPaddingLeft
    getPaddingEnd = getPaddingRight

    def setMinimumWidth(self, value):
        self._set("minWidth", points(value))

    def setMinimumHeight(self, value):
        self._set("minHeight", points(value))

    setMinWidth = setMinimumWidth
    setMinHeight = setMinimumHeight

    def setBackground(self, value):
        self._state()
        value = real(value)
        if isinstance(value, int) and not isinstance(value, bool):
            value = kit.ColorDrawable(value)
        before, self._background = self._background, value if isinstance(value, kit.Drawable) else None
        if before is not None and before is not self._background and before.getCallback() is self:
            before.setCallback(None)
        if self._background is not None:
            self._background.setCallback(self)
            room = art.Rect()
            if self._background.getPadding(room):
                self.setPadding(room.left, room.top, room.right, room.bottom)
        self._backdrop()

    def _backdrop(self):
        look = drawable_out(self._background)
        self._sketched = self._background is not None and look is None
        self._set("background", look)
        self._refreshed()

    setBackgroundDrawable = setBackground

    def setBackgroundColor(self, value):
        self.setBackground(kit.single(value))

    def setBackgroundResource(self, value):
        pass

    def setBackgroundTintList(self, value):
        if self._background is not None:
            self._background.setTintList(value)

    def getBackground(self):
        return self._background

    def setForeground(self, value):
        self._state()
        value = real(value)
        look = drawable_out(value)
        if not isinstance(value, kit.Drawable) or look is not None and not (look.get("color", 0) >> 24 & 255 or look.get("colors") or look.get("stroke")):
            value = None
        before, self._foreground = self._foreground, value
        if before is not None and before is not value:
            before.setCallback(None)
        if value is not None:
            value.setCallback(self)
        self._refreshed()

    def getForeground(self):
        return self._foreground

    def setClipToOutline(self, value):
        self._set("clip", bool(value))

    def setClickable(self, value):
        self._set("clickable", bool(value))

    def isClickable(self):
        return "click" in self._on

    setLongClickable = setClickable

    def setFocusable(self, value):
        pass

    setFocusableInTouchMode = setFocusable

    def setContentDescription(self, text):
        self.description = str(text or "")[:120]
        self._set("description", self.description)

    def getContentDescription(self):
        return self.description

    def setOnClickListener(self, listener):
        listener = real(listener)
        if listener is None:
            self._on.pop("click", None)
        else:
            self._on["click"] = listener
        self._set("clickable", listener is not None)

    def setOnLongClickListener(self, listener):
        listener = real(listener)
        if listener is None:
            self._on.pop("longClick", None)
        else:
            self._on["longClick"] = listener
        self._set("longClickable", listener is not None)

    def setOnTouchListener(self, listener):
        self._on["touch"] = real(listener)
        self._set("touchable", _touchable(self))

    def onTouchEvent(self, event):
        if "click" not in self._on and "longClick" not in self._on and not self._props.get("clickable"):
            return False
        action = event.getActionMasked()
        if action == 0:
            self._pressed, self._clicked = True, False
        elif action == 1 and self._pressed:
            self._pressed = False
            if event.native:
                self._clicked = True
            else:
                self.performClick()
        elif action == 3:
            self._pressed = False
        return True

    def dispatchTouchEvent(self, event):
        listener = self._on.get("touch")
        if listener is not None and self._enabled and notify(listener, "onTouch", self, event):
            return True
        return bool(_ayu.guard(self.onTouchEvent, event))

    def onInterceptTouchEvent(self, event):
        return False

    def setOnFocusChangeListener(self, listener):
        self._on["focus"] = real(listener)

    def setOnKeyListener(self, listener):
        self._on["key"] = real(listener)

    def setOnScrollChangeListener(self, listener):
        self._on["scroll"] = real(listener)
        self._set("reportsScroll", True)

    def hasOnClickListeners(self):
        return "click" in self._on

    def performClick(self):
        listener = self._on.get("click")
        if self._enabled and listener is not None:
            notify(listener, "onClick", self)
            return True
        return False

    callOnClick = performClick

    def performLongClick(self):
        listener = self._on.get("longClick")
        if listener is not None:
            return bool(notify(listener, "onLongClick", self))
        return False

    def performHapticFeedback(self, *args):
        _ayu.call_quiet("ui.haptic", "light")
        return True

    def requestFocus(self, *args):
        return focus(self, True)

    def clearFocus(self):
        focus(self, False)

    def hasFocus(self):
        return bool(self._props.get("focused"))

    isFocused = hasFocus

    def post(self, task):
        _ayu.later(run_callable, 0, task)
        return True

    def postDelayed(self, task, delay=0):
        _ayu.later(run_callable, int(delay), task)
        return True

    def removeCallbacks(self, task=None, *args):
        from _ayu_threads import same
        _ayu.current().worker().discard(lambda entry: entry[3][:1] == (run_callable,) and same(entry[3][1], task))
        return True

    def postOnAnimation(self, task):
        return self.post(task)

    def postOnAnimationDelayed(self, task, delay=0):
        return self.postDelayed(task, delay)

    def _screen(self):
        return _ayu.host().get("screen") or [390, 844]

    def getWidth(self):
        if self._frame is not None:
            return self._frame[2] - self._frame[0]
        return int(self._screen()[0] * DENSITY) if self._params is None or self._params.width < 0 else int(self._params.width)

    def getHeight(self):
        if self._frame is not None:
            return self._frame[3] - self._frame[1]
        return int(48 * DENSITY) if self._params is None or self._params.height < 0 else int(self._params.height)

    def getMeasuredWidth(self):
        return self._measured[0] if self._measured is not None else self.getWidth()

    def getMeasuredHeight(self):
        return self._measured[1] if self._measured is not None else self.getHeight()

    def getLeft(self):
        return self._frame[0] if self._frame is not None else 0

    def getTop(self):
        return self._frame[1] if self._frame is not None else 0

    def getRight(self):
        return self._frame[2] if self._frame is not None else self.getWidth()

    def getBottom(self):
        return self._frame[3] if self._frame is not None else self.getHeight()

    def getScrollX(self):
        return self._scroll[0]

    def getScrollY(self):
        return self._scroll[1]

    def isLaidOut(self):
        return self._frame is not None

    def _location(self):
        x = y = 0
        item = self
        while True:
            x += item.getLeft() + int(item.getTranslationX())
            y += item.getTop() + int(item.getTranslationY())
            if item._parent is None:
                break
            item = item._parent
            x -= item._scroll[0]
            y -= item._scroll[1]
        owner = _surfaces.get(item._surface)
        origin = getattr(owner, "_origin", None) if owner is not None else None
        return x + (origin[0] if origin else 0), y + (origin[1] if origin else 0)

    def getLocationOnScreen(self, target):
        target[0], target[1] = self._location()

    getLocationInWindow = getLocationOnScreen

    def getGlobalVisibleRect(self, target, *args):
        x, y = self._location()
        target.set(x, y, x + self.getWidth(), y + self.getHeight())
        return self._attached

    getLocalVisibleRect = lambda self, target: target.set(0, 0, self.getWidth(), self.getHeight()) or self._attached

    def getHitRect(self, target):
        target.set(self.getLeft(), self.getTop(), self.getRight(), self.getBottom())

    def getDrawingRect(self, target):
        target.set(self._scroll[0], self._scroll[1], self._scroll[0] + self.getWidth(), self._scroll[1] + self.getHeight())

    def getViewTreeObserver(self):
        return _TreeObserver(self)

    def getWindowToken(self):
        return self if self.isAttachedToWindow() else None

    getApplicationWindowToken = getWindowToken

    def canScrollVertically(self, *args):
        return False

    def _listed(self):
        return True

    def bringToFront(self):
        if self._parent is not None:
            self._parent._children.remove(self)
            self._parent._children.append(self)
            self._parent._changed(FULL)

    def _describe(self, seen=None):
        self._state()
        seen = seen if seen is not None else set()
        seen.add(self._id)
        _views[self._id] = self
        if self.__dict__.get("_styling"):
            self._restyled()
        if _measures(self):
            _remeasure(self, False)
        if self._exotic:
            self._props["bare"] = True
        if "touchable" not in self._props and _touchable(self):
            self._props["touchable"] = _touchable(self)
        out = {"id": self._id, "kind": self._kind}
        props = {key: value for key, value in self._props.items() if value is not None}
        if props:
            out["props"] = props
        if self._params is not None:
            out["layout"] = self._params.describe()
        children = [child._describe(seen) for child in self._children if child._id not in seen and child._listed()]
        if children:
            out["children"] = children
        return out


_MISSING = object()


class _TreeObserver(JavaObject):
    _path = "android.view.ViewTreeObserver"

    def __init__(self, view):
        self.view = view

    def _add(self, method, listener):
        entries = self.view._on.setdefault("observe", [])
        entries.append((method, listener))
        if self.view._frame is not None or not supported():
            _ayu.later(self._fire, 50, method, listener)

    def _fire(self, method, listener):
        if any(item[0] == method and item[1] is listener for item in self.view._on.get("observe", ())):
            notify(listener, method)

    def _remove(self, method, listener):
        self.view._on["observe"] = [item for item in self.view._on.get("observe", ()) if item[0] != method or item[1] is not listener and item[1] != listener]

    def addOnGlobalLayoutListener(self, listener):
        self._add("onGlobalLayout", listener)

    def addOnPreDrawListener(self, listener):
        self._add("onPreDraw", listener)

    def addOnDrawListener(self, listener):
        self._add("onDraw", listener)

    def addOnScrollChangedListener(self, listener):
        self.view._on.setdefault("observe", []).append(("onScrollChanged", listener))

    def addOnWindowAttachListener(self, *args):
        pass

    addOnWindowFocusChangeListener = addOnWindowAttachListener
    removeOnWindowAttachListener = addOnWindowAttachListener
    removeOnWindowFocusChangeListener = addOnWindowAttachListener

    def removeOnGlobalLayoutListener(self, listener):
        self._remove("onGlobalLayout", listener)

    removeGlobalOnLayoutListener = removeOnGlobalLayoutListener

    def removeOnPreDrawListener(self, listener):
        self._remove("onPreDraw", listener)

    def removeOnDrawListener(self, listener):
        self._remove("onDraw", listener)

    def removeOnScrollChangedListener(self, listener):
        self._remove("onScrollChanged", listener)

    def isAlive(self):
        return True


def _inside(view):
    return list(view._children) + list((view.__dict__.get("_parts") or {}).values())


def _attach(view):
    view._state()
    if view._attached:
        return
    view._attached = True
    _ayu.guard(view.onAttachedToWindow)
    for listener in list(view._on.get("attach", ())):
        if implements(listener, "onViewAttachedToWindow"):
            notify(listener, "onViewAttachedToWindow", view)
    for child in _inside(view):
        _attach(child)


def _detach(view):
    if not view.__dict__.get("_attached"):
        return
    for child in _inside(view):
        _detach(child)
    view._attached = False
    view._painting = None
    _ayu.guard(view._left)
    _ayu.guard(view.onDetachedFromWindow)
    for listener in list(view._on.get("attach", ())):
        if implements(listener, "onViewDetachedFromWindow"):
            notify(listener, "onViewDetachedFromWindow", view)


def _drop(views):
    for view in views:
        _detach(view)
        for item in _walk(view):
            _views.pop(item._id, None)


def _shut(space):
    for identifier, owner in list(_surfaces.items()):
        if getattr(owner, "_space", None) is space:
            _surfaces.pop(identifier, None)
            root = owner.__dict__.get("_root")
            for item in _walk(root) if root is not None else ():
                _views.pop(item._id, None)


_ayu.closers.append(_shut)


def _draws(view):
    return view._sketched or view._exotic or view._foreground is not None or _custom(view, "onDraw") or _custom(view, "dispatchDraw") or _custom(view, "draw") or _custom(view, "onDrawForeground")


def _measures(view):
    return view._kind != "cell" and (view._exotic or _custom(view, "onMeasure"))


def _outlined(view):
    if view._shape is None or view._frame is None:
        return
    outline = art.Outline()
    notify(view._shape, "getOutline", view, outline)
    if outline.shape is None:
        view._set("corner", None)
        return
    left, top, right, bottom, radius = outline.shape
    view._set("corner", [points(left), points(top), points(right - left), points(bottom - top), points(radius)])


def _room(parent, screen):
    if parent is None:
        return int(screen[0] * DENSITY), int(screen[1] * DENSITY)
    if parent._frame is not None:
        width, height = parent._frame[2] - parent._frame[0], parent._frame[3] - parent._frame[1]
    else:
        width, height = _room(parent._parent, screen)
        params = parent._params
        if params is not None:
            width = int(params.width) if params.width > 0 else width if width is None else width - int(params.leftMargin) - int(params.rightMargin)
            height = int(params.height) if params.height > 0 else height if height is None else height - int(params.topMargin) - int(params.bottomMargin)
    width = None if width is None else max(0, width - parent.getPaddingLeft() - parent.getPaddingRight())
    height = None if height is None else max(0, height - parent.getPaddingTop() - parent.getPaddingBottom())
    if parent._kind in ("scroll", "list"):
        return (width, None) if parent._props.get("vertical") else (None, height)
    return width, height


def _specs_of(view):
    params, parent = view._params, view._parent
    room = _room(parent, view._screen())
    owner = _surfaces.get(view._surface) if parent is None else None
    out = []
    for axis in (0, 1):
        available = room[axis]
        value = (params.width if axis == 0 else params.height) if params is not None else (-1 if axis == 0 and (parent is None or parent._kind not in ("relative",)) and not (parent is not None and parent._kind in ("linear", "scroll") and not parent._props.get("vertical")) else -2)
        margins = 0 if params is None else int(params.leftMargin) + int(params.rightMargin) if axis == 0 else int(params.topMargin) + int(params.bottomMargin)
        own = None if view._frame is None else view._frame[axis + 2] - view._frame[axis]
        if parent is not None and parent._kind == "pager" and available is not None:
            out.append(_spec(max(0, available - margins), EXACTLY))
        elif value > 0 or value == 0 and not (params is not None and params.weight):
            out.append(_spec(value, EXACTLY))
        elif value == 0:
            out.append(_spec(own if own is not None else available or 0, EXACTLY if own is not None else AT_MOST))
        elif available is None or parent is None and axis == 1 and isinstance(owner, Inline):
            out.append(_spec(0, 0))
        else:
            size = own if parent is None and axis == 0 and own is not None else max(0, available - margins)
            out.append(_spec(size, EXACTLY if value == -1 else AT_MOST))
    return tuple(out)


def _remeasure(view, sends=True):
    if sends and not view._attached:
        return
    specs = _specs_of(view)
    if view._specs == specs and view._measured is not None:
        return
    view._specs = specs
    _ayu.guard(view.measure, *specs)
    if view._measured is None:
        return
    value = [-1 if _spec_mode(spec) == EXACTLY and _spec_size(spec) == size else points(size) for spec, size in zip(specs, view._measured)]
    value = None if value == [-1, -1] else value
    if sends:
        view._set("measured", value)
    elif value is not None or "measured" in view._props:
        view._props["measured"] = value


def _settled(view, before):
    frame = view._frame
    size = (frame[2] - frame[0], frame[3] - frame[1])
    previous = (before[2] - before[0], before[3] - before[1]) if before is not None else (0, 0)
    if size != previous and _custom(view, "onSizeChanged"):
        _ayu.guard(view.onSizeChanged, *size, *previous)
    if size != previous:
        _ayu.guard(view._sized, size, previous)
    if view._shape is not None:
        _outlined(view)
    if view._kind != "cell" and (_custom(view, "onLayout") or view._children and not view.isAttachedToWindow()):
        _ayu.guard(view.onLayout, frame != before, *frame)
    for listener in list(view._on.get("layout", ())):
        notify(listener, "onLayoutChange", view, *frame, *(before or (0, 0, 0, 0)))
    if view._attached and _draws(view):
        _repaint(view)


def _framed(owner, data):
    origin = data.get("origin")
    if origin:
        owner._origin = [int(float(value) * DENSITY) for value in origin]
    moved = []
    for identifier, x, y, width, height in data.get("frames") or ():
        view = _views.get(int(identifier))
        if view is None:
            continue
        left, top = round(x * DENSITY), round(y * DENSITY)
        before, view._frame = view._frame, (left, top, left + round(width * DENSITY), top + round(height * DENSITY))
        if before != view._frame:
            moved.append((view, before))
    root = owner.__dict__.get("_root")
    if root is None:
        return
    for view, before in moved:
        if view._attached:
            _settled(view, before)
    observers = []
    for view in list(_walk(root)):
        if _measures(view):
            _remeasure(view)
        observers.extend(view._on.get("observe", ()))
    for method, listener in observers:
        if method != "onScrollChanged":
            notify(listener, method)


def _repaint(view):
    state = view._painting
    if state is None:
        view._painting = {"wanted": 0.0, "sent": 0.0, "waiting": False, "planned": True}
        _ayu.later(_paint, 0, view)
        return
    if state["planned"]:
        return
    if state["waiting"] and time.monotonic() - state["sent"] < 30.0:
        state["again"] = True
        return
    state["planned"] = True
    _ayu.later(_paint, max(0, 16 - int((time.monotonic() - state["sent"]) * 1000)), view)


def _paint(view):
    state = view._painting
    if state is None or not view._attached or view._frame is None:
        view._painting = None
        return
    state["planned"] = False
    state["again"] = False
    canvas = art.Recorder(view.getWidth(), view.getHeight(), view)
    _ayu.guard(view.draw, canvas)
    under, over = canvas.parts()
    bare = view._fills and not canvas.filled
    view._held = canvas.held
    view._set("bare", True if bare else None)
    if not under and not over:
        view._set("drawing", None)
        state["waiting"] = False
        return
    state["waiting"] = True
    state["sent"] = time.monotonic()
    view._props["drawing"] = {"under": under, "over": over, "stamp": _next()}
    view._changed()


def _painted(view):
    state = view._painting
    if state is None:
        return
    state["waiting"] = False
    if state.pop("again", False):
        _repaint(view)


def _walk(view):
    pending = collections.deque((view,))
    while pending:
        item = pending.popleft()
        yield item
        pending.extend(item._children)


def flush():
    waiting = _ayu.current().state
    with _dirty:
        pending = waiting.pop("dirty", {})
    changes = {}
    covered = set()
    for key, (view, structure) in pending.items():
        if structure == FULL:
            for item in _walk(view):
                if item is not view:
                    covered.add(item._id)
    for key, (view, structure) in pending.items():
        if key in covered:
            continue
        root = view.getRootView()
        if root._surface is None:
            continue
        entry = view._describe() if structure == FULL else {"id": view._id, "props": dict(view._props)}
        entry["full"] = structure == FULL
        if structure == LAYOUT:
            entry["layout"] = view._params.describe() if view._params is not None else None
        glide = view._glide if structure == FULL else view._parent._glide if structure and view._parent is not None else 0
        if glide:
            entry.setdefault("props", {})["glide"] = glide
        changes.setdefault(root._surface, []).append(entry)
        view._props.pop("glide", None)
        for name in [name for name, value in view._props.items() if value is None]:
            view._props.pop(name)
    for surface, entries in changes.items():
        _ayu.call_quiet("ui.update", {"surface": surface, "changes": entries})


def focus(view, value):
    if isinstance(view, View):
        view._props["focused"] = bool(value)
        view._changed()
        return True
    return False


def handle_event(surface, view_id, name, data):
    owner = _surfaces.get(surface)
    if not view_id:
        if name == "frames":
            if owner is not None:
                _framed(owner, data)
        elif name == "span":
            span = _spans.get(int(data.get("span") or 0))
            if span is not None:
                notify(span, "onClick", None)
        elif owner is not None:
            owner._surface_event(name, data)
        return
    view = _views.get(view_id)
    if view is None:
        return
    view._event(name, data)


def _touched(view, data):
    import _ayu_widgets
    event = _ayu_widgets.motion(view, data)
    action = event.getActionMasked()
    view._streamed = time.monotonic()
    chain = [view]
    if action == 0:
        item = view
        while item is not None:
            item._calm = item._taken = item._pressed = item._clicked = False
            item = item._parent
        view._own = data.get("own") is not False
        view._target = view if not view._own else None
        item = view._parent if view._own else None
        while item is not None:
            chain.append(item)
            item = item._parent
    elif view._target is None:
        return
    for item in chain if action == 0 else [view._target]:
        if item is not view and item._props.get("touchable") == 2:
            continue
        if _ayu.guard(item.dispatchTouchEvent, event if item is view else _ayu_widgets.lifted(view, item, data)) and action == 0:
            view._target = item
            break
    if action == 0 and view._own and view._target is None and getattr(_surfaces.get(view.getRootView()._surface), "_passes", False):
        view._set("idle", True)
    if action in (1, 3):
        if view._props.get("idle"):
            view._set("idle", None)
        view._target = None


def _event(self, name, data):
    if name == "click":
        if time.monotonic() - self._streamed > 1.0 or self._clicked:
            self._clicked = False
            self.performClick()
    elif name == "touch":
        _touched(self, data)
    elif name == "drawn":
        _painted(self)
    elif name == "longClick":
        if time.monotonic() - self._streamed > 1.0 or self._pressed:
            self.performLongClick()
    elif name == "span":
        span = _spans.get(int(data.get("span") or 0))
        if span is not None:
            notify(span, "onClick", self)
    elif name == "refresh":
        self._props["refreshing"] = True
        run_callable(self._on.get("refresh"))
    elif name == "focus":
        self._props["focused"] = bool(data.get("value"))
        notify(self._on.get("focus"), "onFocusChange", self, bool(data.get("value")))


View._event = _event
View._answer = lambda self, name, data: None
View._sized = lambda self, size, previous: None
View._left = lambda self: None


def placed(args):
    params = next((item for item in args if isinstance(item, LayoutParams)), None)
    numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
    if params is None and len(numbers) >= 2:
        params = LayoutParams(numbers[-2], numbers[-1])
        numbers = numbers[:-2]
    return params, numbers[0] if numbers else None


class ViewGroup(View):
    _path = "android.view.ViewGroup"
    _kind = "frame"
    LayoutParams = LayoutParams
    MarginLayoutParams = LayoutParams
    FOCUS_BLOCK_DESCENDANTS = 393216
    VERTICAL = 1
    HORIZONTAL = 0
    SHOW_DIVIDER_NONE = 0

    def addView(self, child, *args):
        if not isinstance(child, View) or len(self._children) >= 1000:
            return
        ancestor = self
        while ancestor is not None:
            if ancestor is child:
                return
            ancestor = ancestor._parent
        child._state()
        if child._parent is not None:
            child._parent.removeView(child)
        params, index = placed(args)
        if params is not None:
            child._params = params
        if index is not None and 0 <= index < len(self._children):
            self._children.insert(index, child)
        else:
            self._children.append(child)
        child._parent = self
        if self.isAttachedToWindow():
            _attach(child)
        self._changed(FULL)

    addViewInLayout = addView

    def attachViewToParent(self, child, index, params):
        self.addView(child, index, params)

    def getChildCount(self):
        return len(self._children)

    def getChildAt(self, index):
        return self._children[index] if 0 <= index < len(self._children) else None

    def indexOfChild(self, child):
        return self._children.index(child) if child in self._children else -1

    def removeAllViews(self):
        children, self._children = self._children, []
        _drop(children)
        for child in children:
            child._parent = None
        self._changed(FULL)

    removeAllViewsInLayout = removeAllViews

    def removeView(self, child):
        if child in self._children:
            self._children.remove(child)
            _drop([child])
            child._parent = None
            self._changed(FULL)

    removeViewInLayout = removeView

    def removeViewAt(self, index):
        if 0 <= int(index) < len(self._children):
            self.removeView(self._children[int(index)])

    def bringChildToFront(self, child):
        child.bringToFront()

    def _ignore(self, *args):
        pass

    setClipChildren = _ignore
    setClipToPadding = _ignore
    setDescendantFocusability = _ignore
    setMotionEventSplittingEnabled = _ignore

    def setLayoutTransition(self, value):
        self._state()
        value = real(value)
        self._on["transition"] = value
        self._glide = int(value.getDuration()) if isinstance(value, motion.LayoutTransition) else 0

    def getLayoutTransition(self):
        return self._on.get("transition")

    def setLayoutAnimation(self, value):
        self._state()
        self._on["cascade"] = value = real(value)
        if value is not None:
            _ayu.later(self.startLayoutAnimation, 0)

    def getLayoutAnimation(self):
        return self._on.get("cascade")

    def startLayoutAnimation(self):
        value = self._on.get("cascade")
        if isinstance(value, motion.LayoutAnimationController):
            value.run([child for child in self._children if child._visible == 0])

    def requestDisallowInterceptTouchEvent(self, value):
        if value and not self._calm:
            self._set("holds", _next())
        item = self
        while item is not None:
            item._calm = bool(value)
            item = item._parent

    def dispatchTouchEvent(self, event):
        action = event.getActionMasked()
        if not self._taken and not self._calm and (action == 0 or not self._own) and _ayu.guard(self.onInterceptTouchEvent, event):
            self._taken = True
            if event.native and not self._own:
                self._set("takes", _next())
            if action != 0:
                return True
        if self._taken or self._own:
            return super().dispatchTouchEvent(event)
        return True

    @staticmethod
    def getChildMeasureSpec(spec, padding, dimension):
        mode, size = _spec_mode(spec), max(0, _spec_size(spec) - int(padding))
        if dimension >= 0:
            return _spec(dimension, EXACTLY)
        if mode == 0:
            return _spec(size, 0)
        return _spec(size, mode if dimension == -1 else AT_MOST)

    def measureChild(self, child, width, height):
        params = child._params or LayoutParams(-1, -2)
        child.measure(self.getChildMeasureSpec(width, self.getPaddingLeft() + self.getPaddingRight(), params.width), self.getChildMeasureSpec(height, self.getPaddingTop() + self.getPaddingBottom(), params.height))

    def measureChildren(self, width, height):
        for child in self._children:
            if child._visible != 8:
                self.measureChild(child, width, height)

    def measureChildWithMargins(self, child, width, used, height, taken):
        params = child._params or LayoutParams(-1, -2)
        child.measure(self.getChildMeasureSpec(width, self.getPaddingLeft() + self.getPaddingRight() + params.leftMargin + params.rightMargin + used, params.width), self.getChildMeasureSpec(height, self.getPaddingTop() + self.getPaddingBottom() + params.topMargin + params.bottomMargin + taken, params.height))

    def _outer(self, child):
        params = child._params
        margins = (0, 0) if params is None else (int(params.leftMargin + params.rightMargin), int(params.topMargin + params.bottomMargin))
        return child._measured[0] + margins[0], child._measured[1] + margins[1]

    def _shown(self):
        found = [child for child in self._children if child._visible != 8]
        for child in found:
            child._state()
        return found

    def _fit(self, wide, tall, width, height):
        self.setMeasuredDimension(_resolved(max(wide + self.getPaddingLeft() + self.getPaddingRight(), self.getSuggestedMinimumWidth()), width), _resolved(max(tall + self.getPaddingTop() + self.getPaddingBottom(), self.getSuggestedMinimumHeight()), height))

    def onMeasure(self, width, height):
        free = _spec(_spec_size(height), 0) if self._kind in ("scroll", "list") and self._props.get("vertical") else height
        wide = tall = 0
        for child in self._shown():
            self.measureChildWithMargins(child, width, 0, free, 0)
            size = self._outer(child)
            wide, tall = max(wide, size[0]), max(tall, size[1])
        self._fit(wide, tall, width, height)

    def onLayout(self, changed, left, top, right, bottom):
        if self._frame is not None and not self.isAttachedToWindow():
            for child in self._shown():
                if child._measured is None:
                    self.measureChildWithMargins(child, _spec(right - left, EXACTLY), 0, _spec(bottom - top, EXACTLY), 0)
            self._arrange(right - left, bottom - top)

    def _arrange(self, width, height):
        left, top, right, bottom = self.getPaddingLeft(), self.getPaddingTop(), width - self.getPaddingRight(), height - self.getPaddingBottom()
        for child in self._shown():
            params = child._params or LayoutParams(-1, -2)
            wide, tall = child._measured
            gravity = int(params.gravity or 0)
            x = {1: left + (right - left - wide) // 2 + int(params.leftMargin) - int(params.rightMargin), 5: right - wide - int(params.rightMargin)}.get(gravity & 7, left + int(params.leftMargin))
            y = {16: top + (bottom - top - tall) // 2 + int(params.topMargin) - int(params.bottomMargin), 80: bottom - tall - int(params.bottomMargin)}.get(gravity & 112, top + int(params.topMargin))
            child.layout(x, y, x + wide, y + tall)

    def drawChild(self, canvas, child, *args):
        art.draw_child(canvas, self, child)
        return False


class FrameLayout(ViewGroup):
    _path = "android.widget.FrameLayout"


class RelativeLayout(ViewGroup):
    _path = "android.widget.RelativeLayout"
    _kind = "relative"
    TRUE = -1
    LEFT_OF, RIGHT_OF, ABOVE, BELOW = 0, 1, 2, 3
    ALIGN_PARENT_LEFT, ALIGN_PARENT_TOP, ALIGN_PARENT_RIGHT, ALIGN_PARENT_BOTTOM = 9, 10, 11, 12
    CENTER_IN_PARENT, CENTER_HORIZONTAL, CENTER_VERTICAL = 13, 14, 15
    ALIGN_PARENT_START, ALIGN_PARENT_END = 20, 21
    ALIGN_LEFT, ALIGN_TOP, ALIGN_RIGHT, ALIGN_BOTTOM = 5, 6, 7, 8
    START_OF, END_OF, ALIGN_START, ALIGN_END = 16, 17, 18, 19

    def _spots(self, width, height):
        left, top, right, bottom = self.getPaddingLeft(), self.getPaddingTop(), width - self.getPaddingRight(), height - self.getPaddingBottom()
        spots = {}
        waiting = self._shown()
        names = {child._android_id: child for child in waiting if child._android_id != -1}
        same = {16: 0, 17: 1, 18: 5, 19: 7, 20: 9, 21: 11}
        for attempt in range(len(waiting) + 1):
            later = []
            for child in waiting:
                params = child._params or LayoutParams(-2, -2)
                rules = {same.get(int(key), int(key)): value for key, value in params.rules.items() if value}
                anchors = {key: names[value] for key, value in rules.items() if key < 9 and value in names and names[value] is not child}
                if attempt < len(self._children) and any(anchor not in spots for anchor in anchors.values()):
                    later.append(child)
                    continue
                edge = {key: spots[anchor] for key, anchor in anchors.items() if anchor in spots}
                wide, tall = child._measured
                x, y = left + int(params.leftMargin), top + int(params.topMargin)
                if 13 in rules or 14 in rules:
                    x = left + (right - left - wide) // 2
                if 13 in rules or 15 in rules:
                    y = top + (bottom - top - tall) // 2
                if 1 in edge:
                    x = edge[1][2] + int(params.leftMargin)
                elif 5 in edge:
                    x = edge[5][0] + int(params.leftMargin)
                elif 0 in edge:
                    x = edge[0][0] - wide - int(params.rightMargin)
                elif 7 in edge:
                    x = edge[7][2] - wide - int(params.rightMargin)
                elif 11 in rules and 9 not in rules:
                    x = right - wide - int(params.rightMargin)
                if 3 in edge:
                    y = edge[3][3] + int(params.topMargin)
                elif 6 in edge:
                    y = edge[6][1] + int(params.topMargin)
                elif 2 in edge:
                    y = edge[2][1] - tall - int(params.bottomMargin)
                elif 8 in edge:
                    y = edge[8][3] - tall - int(params.bottomMargin)
                elif 12 in rules and 10 not in rules:
                    y = bottom - tall - int(params.bottomMargin)
                spots[child] = (x, y, x + wide, y + tall)
            waiting = later
            if not waiting:
                break
        return spots

    def onMeasure(self, width, height):
        super().onMeasure(width, height)
        spots = self._spots(*self._measured)
        wide = max([0] + [spot[2] + int(child._params.rightMargin if child._params else 0) for child, spot in spots.items()])
        tall = max([0] + [spot[3] + int(child._params.bottomMargin if child._params else 0) for child, spot in spots.items()])
        self._fit(wide - self.getPaddingLeft(), tall - self.getPaddingTop(), width, height)

    def _arrange(self, width, height):
        for child, spot in self._spots(width, height).items():
            child.layout(*spot)


class LinearLayout(ViewGroup):
    _path = "android.widget.LinearLayout"
    _kind = "linear"

    def __init__(self, context=None, *args):
        super().__init__(context, *args)
        self._props["vertical"] = False

    def onMeasure(self, width, height):
        vertical = bool(self._props.get("vertical"))
        axis = 1 if vertical else 0
        spec = height if vertical else width
        used = weights = 0
        items = []
        for child in self._shown():
            params = child._params or LayoutParams(-1 if vertical else -2, -2)
            share = float(params.weight or 0)
            weights += share
            empty = share and (params.height if vertical else params.width) == 0 and _spec_mode(spec) == EXACTLY
            if empty:
                child._measured = (0, 0)
            else:
                self.measureChildWithMargins(child, width, 0 if vertical else used, height, used if vertical else 0)
            items.append((child, share))
            used += self._outer(child)[axis]
        rims = self.getPaddingTop() + self.getPaddingBottom() if vertical else self.getPaddingLeft() + self.getPaddingRight()
        spare = _resolved(used + rims, spec) - used - rims
        if weights and spare:
            total = float(self._props.get("weightSum") or 0) or weights
            for child, share in items:
                if share:
                    params = child._params
                    size = _spec(max(0, child._measured[axis] + int(spare * share / total)), EXACTLY)
                    if vertical:
                        child.measure(self.getChildMeasureSpec(width, self.getPaddingLeft() + self.getPaddingRight() + params.leftMargin + params.rightMargin, params.width), size)
                    else:
                        child.measure(size, self.getChildMeasureSpec(height, self.getPaddingTop() + self.getPaddingBottom() + params.topMargin + params.bottomMargin, params.height))
        sizes = [self._outer(child) for child, _ in items]
        along, across = sum(size[axis] for size in sizes), max([0] + [size[1 - axis] for size in sizes])
        self._fit(across if vertical else along, along if vertical else across, width, height)

    def _arrange(self, width, height):
        vertical = bool(self._props.get("vertical"))
        left, top, right, bottom = self.getPaddingLeft(), self.getPaddingTop(), width - self.getPaddingRight(), height - self.getPaddingBottom()
        gravity = int(self._props.get("gravity") or 0)
        items = self._shown()
        total = sum(self._outer(child)[1 if vertical else 0] for child in items)
        if vertical:
            place = {16: top + (bottom - top - total) // 2, 80: bottom - total}.get(gravity & 112, top)
        else:
            place = {1: left + (right - left - total) // 2, 5: right - total}.get(gravity & 7, left)
        for child in items:
            params = child._params or LayoutParams(-1 if vertical else -2, -2)
            wide, tall = child._measured
            own = int(params.gravity or 0)
            if vertical:
                x = {1: left + (right - left - wide) // 2 + int(params.leftMargin) - int(params.rightMargin), 5: right - wide - int(params.rightMargin)}.get(own & 7 or gravity & 7, left + int(params.leftMargin))
                y = place + int(params.topMargin)
                place = y + tall + int(params.bottomMargin)
            else:
                x = place + int(params.leftMargin)
                y = {16: top + (bottom - top - tall) // 2 + int(params.topMargin) - int(params.bottomMargin), 80: bottom - tall - int(params.bottomMargin)}.get(own & 112 or gravity & 112, top + int(params.topMargin))
                place = x + wide + int(params.rightMargin)
            child.layout(x, y, x + wide, y + tall)

    def setOrientation(self, value):
        self._set("vertical", int(value) == 1)

    def getOrientation(self):
        return 1 if self._props.get("vertical") else 0

    def setGravity(self, value):
        self._set("gravity", int(value))

    def setWeightSum(self, value):
        self._set("weightSum", float(value))

    def setBaselineAligned(self, *args):
        pass

    setShowDividers = setBaselineAligned
    setDividerDrawable = setBaselineAligned


class _Rolling:
    def _jump(self, smooth=True, **target):
        self._set("jump", {key: value for key, value in dict(target, stamp=_next(), still=None if smooth else True).items() if value is not None})

    def smoothScrollTo(self, x, y, *args):
        self._jump(to=points(y if self._props.get("vertical") else x))

    def scrollTo(self, x, y):
        self._jump(False, to=points(y if self._props.get("vertical") else x))

    def scrollBy(self, x, y):
        self._set("reportsScroll", True)
        self.scrollTo(self._scroll[0] + int(x), self._scroll[1] + int(y))

    def smoothScrollBy(self, x, y, *args):
        self._set("reportsScroll", True)
        self.smoothScrollTo(self._scroll[0] + int(x), self._scroll[1] + int(y))

    def setScrollX(self, value):
        self.scrollTo(value, self._scroll[1])

    def setScrollY(self, value):
        self.scrollTo(self._scroll[0], value)

    def fullScroll(self, direction):
        self._jump(to=1000000 if direction in (130, 66) else 0)
        return True

    pageScroll = fullScroll

    def arrowScroll(self, direction):
        far = self.getHeight() // 2 if self._props.get("vertical") else self.getWidth() // 2
        self.smoothScrollBy(*[far * (1 if direction in (130, 66) else -1)] * 2)
        return True

    def getScrollX(self):
        self._set("reportsScroll", True)
        return self._scroll[0]

    def getScrollY(self):
        self._set("reportsScroll", True)
        return self._scroll[1]


class ScrollView(_Rolling, ViewGroup):
    _path = "android.widget.ScrollView"
    _kind = "scroll"

    def __init__(self, context=None, *args):
        super().__init__(context, *args)
        self._props["vertical"] = True

    def setFillViewport(self, value):
        self._set("fill", bool(value))

    def setVerticalScrollBarEnabled(self, value):
        self._set("bars", bool(value))

    setHorizontalScrollBarEnabled = setVerticalScrollBarEnabled

    def setOverScrollMode(self, *args):
        pass

    def getMaxScrollAmount(self):
        return self.getHeight() // 2

    def canScrollVertically(self, direction=1):
        if not self._props.get("vertical"):
            return False
        content = sum(child.getHeight() for child in self._children)
        return self._scroll[1] > 0 if direction < 0 else self._scroll[1] + self.getHeight() < content

    def _event(self, name, data):
        if name == "scroll":
            _scrolled(self, data)
            return
        super()._event(name, data)


def _scrolled(view, data):
    offset = int(float(data.get("y") or 0) * DENSITY)
    before = view._scroll
    view._scroll = (0, offset) if view._props.get("vertical") else (offset, 0)
    listeners = list(view._on.get("scrolled", ()))
    state = 0 if data.get("done") else 1
    changed, view._rolling = state != view.__dict__.get("_rolling", 0), state

    def turned():
        for listener in listeners:
            if implements(listener, "onScrollStateChanged"):
                notify(listener, "onScrollStateChanged", view, state)
    if changed and state:
        turned()
    if view._scroll != before:
        if _custom(view, "onScrollChanged"):
            _ayu.guard(view.onScrollChanged, *view._scroll, *before)
        notify(view._on.get("scroll"), "onScrollChange", view, *view._scroll, *before)
        for item in _walk(view.getRootView()):
            for method, listener in list(item._on.get("observe", ())):
                if method == "onScrollChanged":
                    notify(listener, method)
        for listener in listeners:
            if implements(listener, "onScrolled"):
                notify(listener, "onScrolled", view, view._scroll[0] - before[0], view._scroll[1] - before[1])
    if changed and not state:
        turned()


class HorizontalScrollView(ScrollView):
    _path = "android.widget.HorizontalScrollView"

    def __init__(self, context=None, *args):
        super().__init__(context, *args)
        self._props["vertical"] = False


class _Text(str):
    def toString(self):
        return str(self)

    def length(self):
        return len(self)


class _Pen(art.TextPaint):
    _path = "android.text.TextPaint"
    _owner = None

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        view = self._owner() if self._owner is not None and not name.startswith("_") else None
        if view is not None and not view._styling:
            view._styling = True
            _ayu.later(view._restyled, 0)

    def _odd(self):
        return self.shader is not None or self.mask is not None or self.shadow is not None or self.mode is not None or self.effect is not None or self.filter is not None or self.style is not art.Paint.Style.FILL or self.stretch != 1.0 or self.slant != 0.0


class TextView(View):
    _path = "android.widget.TextView"
    _kind = "text"
    AUTO_SIZE_TEXT_TYPE_NONE = 0
    _fills = True
    _pen = None
    _face = None
    _rich = None
    _styling = False
    _sides = (None, None, None, None)
    _lined = None

    def __init__(self, context=None, *args):
        super().__init__(context, *args)
        self._watchers = []

    def setText(self, text, *args):
        value, spans = text_out(text)
        if isinstance(text, int) and not isinstance(text, bool) and hasattr(text, "kind"):
            value = phantom("org.telegram.messenger.LocaleController").getString(text)
        before, self._text = self._text, value[:20000]
        self._rich = text if implements(text, "describe") and text.spans else None
        self._set("spans", spans)
        self._set("text", self._text)
        self._restyle()
        if before != self._text:
            self._told(before, 0, len(before), len(self._text))

    def _told(self, before, start, removed, added):
        if _custom(self, "onTextChanged"):
            _ayu.guard(self.onTextChanged, _Text(self._text), start, removed, added)
        for watcher in list(self._watchers):
            if implements(watcher, "beforeTextChanged"):
                notify(watcher, "beforeTextChanged", _Text(before), start, removed, added)
        for watcher in list(self._watchers):
            if implements(watcher, "onTextChanged"):
                notify(watcher, "onTextChanged", _Text(self._text), start, removed, added)
        for watcher in list(self._watchers):
            if implements(watcher, "afterTextChanged") or callable(watcher):
                notify(watcher, "afterTextChanged", self.getText() if isinstance(self, EditText) else phantom("android.text.SpannableStringBuilder")(self._text))

    def onTextChanged(self, text, start, removed, added):
        pass

    def getText(self):
        return self._rich if self._rich is not None else _Text(self._text)

    def _restyled(self):
        self._styling = False
        pen = self._pen
        if pen.size != self.getTextSize():
            self._set("textSize", round(pen.size / DENSITY, 3))
        if pen.color != self._shown_color():
            self._set("textColor", pen.color)
        if pen.face is not self._face and pen.face is not None:
            self._face = pen.face
            self._set("font", pen.face._look())
        if pen.spacing != float(self._props.get("letterSpacing") or 0):
            self._set("letterSpacing", pen.spacing)
        self._restyle()

    def _restyle(self):
        pen = self._pen
        self._lined = None
        self._set("marks", pen.flags & 56 or None if pen is not None else None)
        exotic = self._kind == "text" and (pen is not None and pen._odd() or self._rich is not None and art.exotic(self._rich))
        if exotic or self._exotic:
            self._exotic = exotic
            self._specs = None
            if exotic and self._attached:
                _ayu.later(_remeasure, 0, self)
            elif not exotic and not _custom(self, "onMeasure"):
                self._set("measured", None)
            self._refreshed()

    def _tuned(self, name, value):
        pen = self._pen
        if pen is not None:
            self._styling, before = True, self._styling
            setattr(pen, name, value)
            self._styling = before
        self._restyle()

    def _shown_color(self):
        color = self._props.get("textColor")
        return int(color) if color is not None else Theme.getColor("windowBackgroundWhiteBlackText")

    def length(self):
        return len(self._text)

    def append(self, text, *args):
        value = phantom("android.text.SpannableStringBuilder")(self.getText())
        value.append(text)
        self.setText(value)

    def setHint(self, hint):
        self._set("hint", text_out(hint)[0][:300])

    def getHint(self):
        return self.hint

    def setTextColor(self, value):
        self._set("textColor", kit.single(value))
        self._tuned("color", kit.single(value))

    def getCurrentTextColor(self):
        return self._shown_color()

    def getTextColors(self):
        return kit.ColorStateList.valueOf(self._shown_color())

    def setHintTextColor(self, value):
        self._set("hintColor", kit.single(value))

    setHintColor = setHintTextColor

    def setLinkTextColor(self, value):
        self._set("linkColor", kit.single(value))

    def setHighlightColor(self, value):
        pass

    def setTextSize(self, *args):
        size = float(args[-1]) / (DENSITY if len(args) == 2 and int(args[0]) == 0 else 1)
        self._set("textSize", round(size, 3))
        self._tuned("size", size * DENSITY)

    def getTextSize(self):
        return float(self._props.get("textSize", 14)) * DENSITY

    def setTypeface(self, face=None, style=0):
        if not isinstance(face, art.Typeface) or style:
            face = art.Typeface.create(face, style)
        self._face = face
        self._set("font", face._look())
        self._tuned("face", face)

    def getTypeface(self):
        return self._face

    def setGravity(self, value):
        self._set("gravity", int(value))
        self._restyle()

    def getGravity(self):
        return int(self._props.get("gravity") or 51)

    def setTextAlignment(self, value):
        self._set("gravity", {4: 1, 5: 3, 6: 5}.get(int(value), 3))
        self._restyle()

    def setMaxLines(self, value):
        self._set("maxLines", int(value))
        self._restyle()

    def getMaxLines(self):
        return int(self._props.get("maxLines") or 0) or 2147483647

    setLines = setMaxLines

    def setMinLines(self, value):
        self._set("minLines", int(value))

    def setSingleLine(self, value=True):
        self._set("maxLines", 1 if value else 0)
        self._restyle()

    def setEllipsize(self, value):
        self._set("ellipsize", str(value) if real(value) is not None else None)
        self._restyle()

    def setLineSpacing(self, extra, multiplier=1.0):
        self._set("lineSpacing", round(float(extra) / DENSITY, 3))
        self._set("lineScale", float(multiplier) if float(multiplier) != 1.0 else None)
        self._restyle()

    def setLetterSpacing(self, value):
        self._set("letterSpacing", float(value))
        self._tuned("spacing", float(value))

    def setMaxWidth(self, value):
        self._set("maxWidth", points(value))

    setMaxEms = setMaxWidth

    def setAllCaps(self, value):
        self._set("caps", bool(value))
        self._restyle()

    def setTextIsSelectable(self, value):
        self._set("selectable", bool(value))

    def setMovementMethod(self, value):
        pass

    setIncludeFontPadding = setMovementMethod
    setAutoLinkMask = setMovementMethod
    setBreakStrategy = setMovementMethod
    setLinksClickable = setMovementMethod
    setHyphenationFrequency = setMovementMethod
    setFallbackLineSpacing = setMovementMethod

    def setPaintFlags(self, value):
        self.getPaint().setFlags(value)
        self._restyle()

    def getPaintFlags(self):
        return self.getPaint().getFlags()

    def setShadowLayer(self, radius, x, y, color):
        self.getPaint().setShadowLayer(radius, x, y, color)
        self._restyle()

    def getPaint(self):
        if self._pen is None:
            pen = self._inked(_Pen(1))
            pen._owner = weakref.ref(self)
            self._pen = pen
        return self._pen

    def _inked(self, pen):
        pen.size = self.getTextSize()
        pen.color = self._shown_color()
        pen.face = self._face
        pen.spacing = float(self._props.get("letterSpacing") or 0)
        return pen

    def _lines(self, width):
        key = (int(width), len(self._text))
        if self._lined is not None and self._lined[0] == key:
            return self._lined[1]
        pen = art.TextPaint(self._pen) if self._pen is not None else self._inked(art.TextPaint(1))
        text = self._rich if self._rich is not None else self._text
        if not self._text and self._props.get("hint"):
            text = str(self._props["hint"])
            pen.color = int(self._props.get("hintColor") or Theme.getColor("windowBackgroundWhiteGrayText"))
        if self._props.get("caps"):
            text = str(text).upper()
        limit = int(self._props.get("maxLines") or 0)
        gravity = int(self._props.get("gravity") or 0) & 7
        layout = art.StaticLayoutBuilder(text, 0, len(str(text)), pen, max(1, int(width))).setAlignment({1: art.Alignment.ALIGN_CENTER, 5: art.Alignment.ALIGN_OPPOSITE}.get(gravity, art.Alignment.ALIGN_NORMAL)).setLineSpacing(float(self._props.get("lineSpacing") or 0) * DENSITY, float(self._props.get("lineScale") or 1.0)).setMaxLines(limit or 2147483647).setEllipsize(self._props.get("ellipsize") or ("END" if limit else None)).build()
        self._lined = (key, layout)
        return layout

    def getLayout(self):
        if self._frame is None and self._measured is None:
            return None
        return self._lines(max(1, self.getMeasuredWidth() - self.getCompoundPaddingLeft() - self.getCompoundPaddingRight()))

    def getLineCount(self):
        layout = self.getLayout()
        return layout.getLineCount() if layout is not None else self._text.count("\n") + 1

    def getLineHeight(self):
        entry = self.getPaint()._font()
        return round((entry[1] + entry[2]) * float(self._props.get("lineScale") or 1.0) + float(self._props.get("lineSpacing") or 0) * DENSITY)

    def _side_size(self, index):
        item = self._sides[index]
        if item is None:
            return 0, 0
        box = item.getBounds()
        width, height = (box.width(), box.height()) if not box.isEmpty() else kit.natural(item)
        gap = int(float(self._props.get("iconPadding") or 0) * DENSITY)
        return width + (gap if index % 2 == 0 else 0), height + (gap if index % 2 else 0)

    def getCompoundPaddingLeft(self):
        return self.getPaddingLeft() + self._side_size(0)[0]

    def getCompoundPaddingTop(self):
        return self.getPaddingTop() + self._side_size(1)[1]

    def getCompoundPaddingRight(self):
        return self.getPaddingRight() + self._side_size(2)[0]

    def getCompoundPaddingBottom(self):
        return self.getPaddingBottom() + self._side_size(3)[1]

    def getCompoundDrawables(self):
        return ArrayList(self._sides)

    getCompoundDrawablesRelative = getCompoundDrawables

    def onMeasure(self, width, height):
        across, down = self.getCompoundPaddingLeft() + self.getCompoundPaddingRight(), self.getCompoundPaddingTop() + self.getCompoundPaddingBottom()
        mode, size = _spec_mode(width), _spec_size(width)
        limit = size - across if mode else 1 << 20
        if self._props.get("maxWidth"):
            limit = min(limit, int(float(self._props["maxWidth"]) * DENSITY) - across)
        layout = self._lines(max(1, limit))
        wide = max([0] + [int(-(-line["width"] // 1)) for line in layout.lines]) + across
        wide = size if mode == EXACTLY else _resolved(max(wide, self.getSuggestedMinimumWidth()), width)
        if mode != EXACTLY and layout.getAlignment() is not art.Alignment.ALIGN_NORMAL:
            layout = self._lines(max(1, wide - across))
        least = int(self._props.get("minLines") or 0) * self.getLineHeight() if self._props.get("minLines") else 0
        tall = max(layout.getHeight(), least, self._side_size(0)[1], self._side_size(2)[1]) + down
        self.setMeasuredDimension(wide, _resolved(max(tall, self.getSuggestedMinimumHeight()), height))

    def onDraw(self, canvas):
        if getattr(canvas, "_view", None) is self and not self._exotic:
            canvas.filled = True
            canvas._split(self)
            return
        if self._frame is None:
            return
        left, top = self.getCompoundPaddingLeft(), self.getCompoundPaddingTop()
        width, height = self.getWidth() - left - self.getCompoundPaddingRight(), self.getHeight() - top - self.getCompoundPaddingBottom()
        spots = {0: lambda w, h: (self.getPaddingLeft(), top + (height - h) // 2), 1: lambda w, h: (left + (width - w) // 2, self.getPaddingTop()), 2: lambda w, h: (self.getWidth() - self.getPaddingRight() - w, top + (height - h) // 2), 3: lambda w, h: (left + (width - w) // 2, self.getHeight() - self.getPaddingBottom() - h)}
        for index, item in enumerate(self._sides):
            if item is None:
                continue
            box = art.Rect(item.getBounds())
            wide, tall = (box.width(), box.height()) if not box.isEmpty() else kit.natural(item)
            x, y = spots[index](wide, tall)
            item.setBounds(x, y, x + wide, y + tall)
            item.draw(canvas)
            item.setBounds(box)
        layout = self._lines(max(1, width))
        gravity = int(self._props.get("gravity") or 0) & 112
        spare = height - layout.getHeight()
        canvas.save()
        canvas.translate(left, top + (spare // 2 if gravity == 16 or self._kind == "button" else spare if gravity == 80 else 0))
        layout.draw(canvas)
        canvas.restore()

    def setCompoundDrawables(self, left=None, top=None, right=None, bottom=None):
        sides = []
        for item in (left, top, right, bottom):
            item = real(item)
            item = kit.BitmapDrawable(item) if isinstance(item, art.Bitmap) else kit.resource_drawable(item) if item else None
            if item is not None:
                item.setCallback(self)
            sides.append(item)
        self._sides = tuple(sides)
        self._send_sides()

    setCompoundDrawablesRelative = setCompoundDrawables

    def setCompoundDrawablesWithIntrinsicBounds(self, left=None, top=None, right=None, bottom=None):
        items = [kit.resource_drawable(real(item)) if item else None for item in (left, top, right, bottom)]
        for item in items:
            if item is not None and item.getIntrinsicWidth() > 0:
                item.setBounds(0, 0, item.getIntrinsicWidth(), item.getIntrinsicHeight())
        self.setCompoundDrawables(*items)

    setCompoundDrawablesRelativeWithIntrinsicBounds = setCompoundDrawablesWithIntrinsicBounds

    def _send_sides(self):
        icons = []
        for item in self._sides:
            out = image_out(item)
            if out is not None and item.getBounds().width() > 0 and "drawable" not in out:
                out = _image(dict(out, side=[round(item.getBounds().width() / DENSITY, 3), round(item.getBounds().height() / DENSITY, 3)]), *getattr(out, "held", ()))
            icons.append(out)
        self._set("icons", icons if any(icons) else None)
        self._restyle()

    def invalidateDrawable(self, value):
        if any(item is value for item in self._sides):
            self._send_sides()
        else:
            super().invalidateDrawable(value)

    def setCompoundDrawablePadding(self, value):
        self._set("iconPadding", points(value))

    def getCompoundDrawablePadding(self):
        return int(float(self._props.get("iconPadding") or 0) * DENSITY)

    def addTextChangedListener(self, watcher):
        self._watchers.append(watcher)

    def removeTextChangedListener(self, watcher):
        if watcher in self._watchers:
            self._watchers.remove(watcher)

    def setOnEditorActionListener(self, listener):
        self._on["action"] = real(listener)

    def setInputType(self, value):
        self._set("inputType", int(value))

    def getInputType(self):
        return int(self._props.get("inputType", 1))

    def setImeOptions(self, value):
        self._set("ime", int(value))

    def setFilters(self, *args):
        pass

    def setTransformationMethod(self, *args):
        pass


class Button(TextView):
    _path = "android.widget.Button"
    _kind = "button"


_editables = []


def _editable():
    if _editables:
        return _editables[0]
    base = phantom("android.text.SpannableStringBuilder")

    class Editable(base):
        _path = "android.text.Editable"

        def __init__(self, view, text):
            self._view = None
            super().__init__(text)
            self._view = view

        def _apply(self, start, end, text, first=None, last=None):
            super().replace(start, end, text, first, last)

        def replace(self, start, end, text="", first=None, last=None):
            if self._view is None:
                return super().replace(start, end, text, first, last)
            self._view._edit(int(start), int(end), text, first, last)
            return self

    _editables.append(Editable)
    return Editable


def _units(text, index):
    return len(text[:index].encode("utf-16-le", "surrogatepass")) // 2


def _index(text, units):
    return len(text.encode("utf-16-le", "surrogatepass")[:max(0, int(units)) * 2].decode("utf-16-le", "ignore"))


class EditText(TextView):
    _path = "android.widget.EditText"
    _kind = "edit"
    _filters = ()
    _keys = None
    _method = None
    _cursor = (0, 0)

    def _sift(self, before, start, end, piece, typed=False):
        filters = list(self._filters)
        if typed and self._keys is not None:
            filters.append(self._keys)
        for item in filters:
            found = notify(item, "filter", piece, 0, len(piece), before, start, end)
            if found is not None and not is_phantom(found):
                piece = found if implements(found, "describe") else str(found)
        return piece

    def _draft_of(self):
        draft = self.__dict__.get("_draft")
        if draft is None:
            draft = self._draft = _editable()(self, self._rich if self._rich is not None else self._text)
        return draft

    def _send(self, cursor):
        self._cursor = cursor
        self._set("text", self._text)
        self._set("stamp", _next())
        self._set("selection", [_units(self._text, cursor[0]), _units(self._text, cursor[1]), _next()])

    def _edit(self, start, end, text, first=None, last=None):
        draft = self._draft_of()
        before = draft.text
        size = len(before)
        start, end = max(0, min(size, start)), max(0, min(size, end))
        piece = "" if text is None else text
        if first is not None or last is not None:
            piece = piece[int(first or 0):int(len(piece) if last is None else last)]
        kept = self._sift(before, start, end, piece)
        count = len(kept) - (end - start)
        cursor = tuple(item if item < start else item + count if item >= end else start + len(kept) for item in self._cursor)
        draft._apply(start, end, kept)
        self._text = draft.text[:20000]
        self._send(cursor)
        self._restyle()
        if before != self._text:
            self._told(before, start, end - start, len(kept))

    def setText(self, text, *args):
        if isinstance(text, int) and not isinstance(text, bool) and hasattr(text, "kind"):
            text = phantom("org.telegram.messenger.LocaleController").getString(text)
        value = text if implements(text, "describe") else text_out(text)[0]
        kept = self._sift("", 0, 0, value)
        draft = self._draft_of()
        before = draft.text
        draft._apply(0, len(before), kept)
        self._text = draft.text[:20000]
        self._cursor = (0, 0)
        self._set("text", self._text)
        self._set("stamp", _next())
        self._restyle()
        if before != self._text:
            self._told(before, 0, len(before), len(self._text))

    def append(self, text, *args):
        self._edit(len(self._text), len(self._text), text, *args)

    def getText(self):
        return self._draft_of()

    getEditableText = getText

    def _typed(self, value, cursor):
        draft = self._draft_of()
        before = draft.text
        if value == before:
            self._cursor = cursor
            return
        most = min(len(before), len(value))
        tail = 0
        while tail < min(most, len(value) - cursor[1]) and before[-1 - tail] == value[-1 - tail]:
            tail += 1
        head = 0
        while head < most - tail and before[head] == value[head]:
            head += 1
        end, piece = len(before) - tail, value[head:len(value) - tail]
        kept = str(self._sift(before, head, end, piece, True))
        draft._apply(head, end, kept)
        self._text = draft.text
        if kept != piece:
            self._send((head + len(kept),) * 2)
        else:
            self._props["text"] = value
            self._cursor = cursor
        if before != self._text:
            self._told(before, head, end - head, len(kept))

    def setSelection(self, start, stop=None, *args):
        size = len(self._text)
        start = max(0, min(size, int(start)))
        stop = start if stop is None else max(0, min(size, int(stop)))
        self._set("selection", [_units(self._text, start), _units(self._text, stop), _next()])
        self._select(start, stop)

    def _select(self, start, stop):
        if (start, stop) != self._cursor:
            self._cursor = (start, stop)
            if _custom(self, "onSelectionChanged"):
                _ayu.guard(self.onSelectionChanged, start, stop)

    def onSelectionChanged(self, start, stop):
        pass

    def getSelectionStart(self):
        return min(self._cursor[0], len(self._text))

    def getSelectionEnd(self):
        return min(self._cursor[1], len(self._text))

    def hasSelection(self):
        return self.getSelectionStart() != self.getSelectionEnd()

    def selectAll(self):
        self.setSelection(0, len(self._text))

    def extendSelection(self, stop):
        self.setSelection(self.getSelectionStart(), stop)

    def setFilters(self, values):
        self._filters = tuple(item for item in map(real, values or ()) if item is not None)
        limit = next((item.limit for item in self._filters if implements(item, "limit")), None)
        self._set("maxLength", int(limit) if limit is not None else None)

    def getFilters(self):
        return ArrayList(self._filters)

    def setKeyListener(self, value):
        self._keys = value = real(value)
        if value is not None and implements(value, "getInputType"):
            self.setInputType(value.getInputType())

    def getKeyListener(self):
        return self._keys

    def setTransformationMethod(self, value):
        self._method = real(value)
        self._set("password", value == "password" or getattr(self._method, "_secret", False) is True)

    def getTransformationMethod(self):
        return self._method

    def setError(self, text, *args):
        self._set("error", str(text) if text is not None else None)

    def _ignore(self, *args):
        pass

    setCursorColor = _ignore
    setCursorSize = _ignore
    setCursorWidth = _ignore
    setHandlesColor = _ignore
    setLineColors = _ignore
    setTransformHintToHeader = _ignore
    setHeaderHintColor = _ignore
    setErrorText = _ignore
    setShowSoftInputOnFocus = _ignore

    def _event(self, name, data):
        if name == "text":
            value = str(data.get("value") or "")
            last = _units(value, len(value))
            self._typed(value, (_index(value, data.get("start", last)), _index(value, data.get("end", last))))
            return
        if name == "select":
            self._select(_index(self._text, data.get("start") or 0), _index(self._text, data.get("end") or 0))
            return
        if name == "submit":
            notify(self._on.get("action"), "onEditorAction", self, int(self._props.get("ime") or 6), None)
            return
        super()._event(name, data)


class ImageView(View):
    _path = "android.widget.ImageView"
    _kind = "image"
    _fills = True
    _drawable = None
    _source = None
    _filter = None
    _matrix = None
    _opacity = 255
    _paints = True

    def _show(self, value):
        self._state()
        value = real(value)
        if isinstance(value, art.Bitmap):
            value = kit.BitmapDrawable(value)
        elif isinstance(value, int):
            value = kit.resource_drawable(value)
        before, self._drawable = self._drawable, value if isinstance(value, kit.Drawable) else None
        if before is not None and before is not self._drawable:
            before.setCallback(None)
        self._source = image_out(value) if self._drawable is None else None
        if self._drawable is not None:
            if self._filter is not None:
                self._drawable.setColorFilter(self._filter)
            if self._opacity != 255:
                self._drawable.setAlpha(self._opacity)
            self._drawable.setCallback(self)
        self._refresh()

    def _refresh(self):
        out, value = self._source, self._drawable
        if value is not None and self._paints:
            kind = self._props.get("scaleType")
            out = _simple_out(value)
            if out is not None and "bitmap" in out and (kind in ("MATRIX", "FIT_START", "FIT_END", "CENTER_INSIDE") or kind == "CENTER" and "tint" in out):
                out = None
            self._exotic = out is None
            wide, tall = value.getIntrinsicWidth(), value.getIntrinsicHeight()
            self._set("natural", [round(wide / DENSITY, 3), round(tall / DENSITY, 3)] if self._exotic and wide > 0 and tall > 0 else None)
        elif value is not None:
            out = image_out(value)
        else:
            self._exotic = False
        self._set("image", out)
        self._refreshed()

    def setImageDrawable(self, value):
        self._show(value)

    def setImageBitmap(self, value):
        self._show(value)

    def setImageResource(self, value):
        self._show(value)

    setImageURI = setImageResource

    def setImageIcon(self, *args):
        pass

    def setAnimation(self, value, *args):
        if value is not None and not is_phantom(value):
            self._show(value)

    def invalidateDrawable(self, value):
        if value is self._drawable:
            self._refresh()
        else:
            super().invalidateDrawable(value)

    def verifyDrawable(self, value):
        return value is self._drawable or super().verifyDrawable(value)

    def invalidate(self, *args):
        shown = self._props.get("image")
        if shown and "bitmap" in shown and isinstance(self._drawable, kit.BitmapDrawable) and self._drawable.bitmap is not None and self._drawable.bitmap._stamp != shown.get("stamp"):
            self._refresh()
            return
        super().invalidate()

    def getDrawable(self):
        return self._drawable

    def setImageLevel(self, value):
        if self._drawable is not None:
            self._drawable.setLevel(value)

    def setImageState(self, value, *args):
        if self._drawable is not None:
            self._drawable.setState(value)

    def setImageAlpha(self, value):
        self._opacity = max(0, min(255, int(value)))
        if self._drawable is not None:
            self._drawable.setAlpha(self._opacity)

    def getImageAlpha(self):
        return self._opacity

    def setColorFilter(self, value=None, mode=None):
        value = real(value)
        if value is not None and not isinstance(value, art.ColorFilter):
            value = art.PorterDuffColorFilter(kit.single(value), mode if mode is not None else art.PorterDuff.Mode.SRC_ATOP)
        self._filter = value
        if self._drawable is not None:
            self._drawable.setColorFilter(value)
        else:
            self._set("tint", value.color if isinstance(value, art.PorterDuffColorFilter) else None)

    def getColorFilter(self):
        return self._filter

    def clearColorFilter(self):
        self.setColorFilter(None)

    def setImageTintList(self, value):
        value = real(value)
        self.setColorFilter(art.PorterDuffColorFilter(kit.single(value), art.PorterDuff.Mode.SRC_IN) if value is not None else None)

    def setImageMatrix(self, value):
        self._matrix = art.Matrix(value) if isinstance(value, art.Matrix) else None
        self._refresh()

    def getImageMatrix(self):
        return self._matrix if self._matrix is not None else art.Matrix()

    def setScaleType(self, value):
        self._set("scaleType", str(value))
        self._refresh()

    def getScaleType(self):
        return getattr(ImageView.ScaleType, str(self._props.get("scaleType") or "FIT_CENTER"))

    def onMeasure(self, width, height):
        across, down = self.getPaddingLeft() + self.getPaddingRight(), self.getPaddingTop() + self.getPaddingBottom()
        wide, tall = kit.natural(self._drawable, (0, 0)) if self._drawable is not None and self._drawable.getIntrinsicWidth() > 0 else (0, 0)
        most = [int(float(self._props.get(name) or 1 << 16) * DENSITY) for name in ("maxWidth", "maxHeight")]
        if self._props.get("adjust") and wide and tall:
            room = [size for size in (_spec_size(width) - across if _spec_mode(width) else 1 << 20, most[0] - across)]
            down_room = min(_spec_size(height) - down if _spec_mode(height) else 1 << 20, most[1] - down)
            share = min(1.0, min(room) / wide, down_room / tall)
            if _spec_mode(width) == EXACTLY:
                share = (_spec_size(width) - across) / wide
            elif _spec_mode(height) == EXACTLY:
                share = (_spec_size(height) - down) / tall
            wide, tall = int(wide * share), int(tall * share)
        wide, tall = min(most[0], max(wide + across, self.getSuggestedMinimumWidth())), min(most[1], max(tall + down, self.getSuggestedMinimumHeight()))
        self.setMeasuredDimension(_resolved(wide, width), _resolved(tall, height))

    def onDraw(self, canvas):
        if getattr(canvas, "_view", None) is self and not self._exotic:
            canvas.filled = True
            canvas._split(self)
            return
        value = self._drawable
        if value is None or self._frame is None:
            return
        left, top = self.getPaddingLeft(), self.getPaddingTop()
        width, height = self.getWidth() - left - self.getPaddingRight(), self.getHeight() - top - self.getPaddingBottom()
        if width <= 0 or height <= 0:
            return
        kind = self._props.get("scaleType") or "FIT_CENTER"
        wide, tall = value.getIntrinsicWidth(), value.getIntrinsicHeight()
        canvas.save()
        canvas.translate(left, top)
        radius = float(self._props.get("radius") or 0) * DENSITY
        if radius:
            rim = art.Path()
            rim.addRoundRect(art.RectF(0, 0, width, height), radius, radius, art.Path.Direction.CW)
            canvas.clipPath(rim)
        else:
            canvas.clipRect(0, 0, width, height)
        if wide <= 0 or tall <= 0 or kind == "FIT_XY":
            wide, tall = width, height
        elif kind == "MATRIX":
            canvas.concat(self.getImageMatrix())
        else:
            share = min(width / wide, height / tall)
            scale = {"CENTER": 1.0, "CENTER_CROP": max(width / wide, height / tall), "CENTER_INSIDE": min(1.0, share)}.get(kind, share)
            spare = (width - wide * scale, height - tall * scale)
            part = {"FIT_START": 0.0, "FIT_END": 1.0}.get(kind, 0.5)
            canvas.translate(round(spare[0] * part), round(spare[1] * part))
            if scale != 1.0:
                canvas.scale(scale, scale)
        value.setBounds(0, 0, int(wide), int(tall))
        value.draw(canvas)
        canvas.restore()

    def setAdjustViewBounds(self, value):
        self._set("adjust", bool(value))

    def setMaxHeight(self, value):
        self._set("maxHeight", points(value))

    def setMaxWidth(self, value):
        self._set("maxWidth", points(value))

    def setRoundRadius(self, *args):
        self._set("radius", points(max([float(item) for item in args] or [0])))

    def setImage(self, *args):
        source = args[0] if args else None
        reference = getattr(source, "reference", None)
        if isinstance(source, (str, art.Bitmap, kit.Drawable)):
            self._show(source)
        elif isinstance(reference, dict):
            self._show({"media": reference})
        else:
            import _ayu_tg
            found = _ayu_tg.media_reference(source)
            self._show({"media": found} if found else next((item for item in args[1:] if isinstance(item, (art.Bitmap, kit.Drawable))), None))

    def setForUserOrChat(self, value, *args):
        import _ayu_tg
        self._show({"media": {"avatar": str(_ayu_tg.dialog_id_of(value))}})

    def getImageReceiver(self):
        return self

    def setSize(self, *args):
        pass

    playAnimation = setSize
    stopAnimation = setSize
    setAutoRepeat = setSize
    setProgress = setSize
    setLayerColor = setSize


class ImageButton(ImageView):
    _path = "android.widget.ImageButton"


ImageView.ScaleType = _ayu_java.java_enum("android.widget.ImageView.ScaleType", ("MATRIX", "FIT_XY", "FIT_START", "FIT_CENTER", "FIT_END", "CENTER", "CENTER_CROP", "CENTER_INSIDE"))


class Toggle(TextView):
    _path = "android.widget.CompoundButton"
    _kind = "switch"

    def __init__(self, *args):
        super().__init__(*args)
        self._checked = False
        self._props["checked"] = False

    @property
    def checked(self):
        return self._checked

    def isChecked(self):
        return self._checked

    def setChecked(self, value, *args):
        if self._checked != bool(value):
            self._checked = bool(value)
            self._set("checked", self._checked)
            notify(self._on.get("changed"), "onCheckedChanged", self, self._checked)

    def toggle(self):
        self.setChecked(not self._checked)

    def setOnCheckedChangeListener(self, listener):
        self._on["changed"] = real(listener)

    def setColors(self, *args):
        pass

    setButtonTintList = setColors
    setDrawIconType = setColors
    setButtonDrawable = setColors

    def performClick(self):
        if not self._enabled:
            return False
        self.setChecked(not self._checked)
        View.performClick(self)
        return True

    def _event(self, name, data):
        if name == "checked":
            value = bool(data.get("value"))
            if value != self._checked:
                self._checked = value
                self._props["checked"] = value
                notify(self._on.get("changed"), "onCheckedChanged", self, value)
                View.performClick(self)
            return
        super()._event(name, data)


class Switch(Toggle):
    _path = "android.widget.Switch"


class CheckBox(Toggle):
    _path = "android.widget.CheckBox"
    _kind = "checkbox"


class RadioButton(Toggle):
    _path = "android.widget.RadioButton"
    _kind = "radio"

    def performClick(self):
        if not self._checked:
            self.setChecked(True)
        View.performClick(self)
        return True


class RadioGroup(LinearLayout):
    _path = "android.widget.RadioGroup"

    def __init__(self, *args):
        super().__init__(*args)
        self._props["vertical"] = True

    def getCheckedRadioButtonId(self):
        return next((item._android_id for item in self._children if isinstance(item, RadioButton) and item._checked), -1)

    def setOnCheckedChangeListener(self, listener):
        self._on["changed"] = real(listener)

    def check(self, value):
        for item in self._children:
            if isinstance(item, RadioButton):
                item.setChecked(item._android_id == int(value))

    def addView(self, child, *args):
        super().addView(child, *args)
        if isinstance(child, RadioButton):
            previous = child._on.get("changed")

            def changed(view, value):
                if value:
                    for item in self._children:
                        if item is not child and isinstance(item, RadioButton):
                            item.setChecked(False)
                    notify(self._on.get("changed"), "onCheckedChanged", self, child._android_id)
                notify(previous, "onCheckedChanged", view, value)
            child._on["changed"] = changed


class SeekBar(View):
    _path = "android.widget.SeekBar"
    _kind = "seek"

    def __init__(self, *args):
        super().__init__(*args)
        self._progress = 0
        self._limit = 100
        self._least = 0
        self._props.update({"progress": 0, "max": 100, "min": 0})

    def setMax(self, value):
        self._limit = value
        self._set("max", float(value))

    def getMax(self):
        return self._limit

    def setMin(self, value):
        self._least = value
        self._set("min", float(value))

    def getMin(self):
        return self._least

    def setProgress(self, value, *args):
        self._progress = value
        self._set("progress", float(value))
        notify(self._on.get("seek"), "onProgressChanged", self, value, False) if self._on.get("seek") is not None else None

    def getProgress(self):
        return self._progress

    def setOnSeekBarChangeListener(self, listener):
        self._on["seek"] = real(listener)

    def _ignore(self, *args):
        pass

    setThumb = _ignore
    setProgressDrawable = _ignore
    setProgressTintList = _ignore
    setThumbTintList = _ignore
    setProgressBackgroundTintList = _ignore

    def _event(self, name, data):
        listener = self._on.get("seek")
        if name == "seek":
            value = float(data.get("value") or 0)
            self._progress = int(round(value)) if isinstance(self._limit, int) else value
            self._props["progress"] = value
            notify(listener, "onProgressChanged", self, self._progress, True)
        elif name == "seekStart":
            if implements(listener, "onStartTrackingTouch"):
                notify(listener, "onStartTrackingTouch", self)
        elif name == "seekEnd":
            if implements(listener, "onStopTrackingTouch"):
                notify(listener, "onStopTrackingTouch", self)
        else:
            super()._event(name, data)


class SeekBarView(SeekBar):
    _path = "org.telegram.ui.Components.SeekBarView"

    def __init__(self, *args):
        super().__init__(*args)
        self._limit = 1.0
        self._props["max"] = 1.0

    def setDelegate(self, listener):
        self._on["delegate"] = real(listener)

    def setReportChanges(self, *args):
        pass

    def _event(self, name, data):
        super()._event(name, data)
        if name in ("seek", "seekEnd"):
            notify(self._on.get("delegate"), "onSeekBarDrag", name == "seekEnd", float(self._progress))


class ProgressBar(View):
    _path = "android.widget.ProgressBar"
    _kind = "progress"

    def __init__(self, *args):
        super().__init__(*args)
        self._props.update({"indeterminate": len(args) < 3, "max": 100, "progress": 0})

    def setIndeterminate(self, value):
        self._set("indeterminate", bool(value))

    def setMax(self, value):
        self._set("max", float(value))

    def getMax(self):
        return int(self._props.get("max") or 0)

    def setProgress(self, value, *args):
        self._props["indeterminate"] = False
        self._set("progress", float(value))

    def getProgress(self):
        return int(self._props.get("progress") or 0)

    def incrementProgressBy(self, value):
        self.setProgress(self.getProgress() + value)

    def setProgressColor(self, value, *args):
        self._set("tint", int(value))

    def setIndeterminateTintList(self, value):
        self._set("tint", int(getattr(value, "color", 0)))

    setProgressTintList = setIndeterminateTintList

    def setSize(self, value):
        self._set("size", points(value))


class LineProgress(ProgressBar):
    _path = "org.telegram.ui.Components.LineProgressView"

    def __init__(self, *args):
        super().__init__(*args)
        self._props.update({"indeterminate": False, "max": 1.0})


class Space(View):
    _path = "android.widget.Space"


class _Label(TextView):
    _slots = {
        "text": {"text": "text", "spans": "spans", "textColor": "textColor", "textSize": "textSize", "font": "font", "maxLines": "maxLines"},
        "value": {"text": "value", "textColor": "valueColor"},
        "subtitle": {"text": "subtitle", "textColor": "subtitleColor"}
    }

    def __init__(self, cell, slot):
        self.__dict__["_cell"] = cell
        self.__dict__["_slot"] = slot
        super().__init__(cell._context)
        self._parent = cell
        self.__dict__["_born"] = True

    @property
    def _text(self):
        if self._slot == "text":
            return self._cell._text
        return self.__dict__.get("_kept") or str(self._cell._props.get(self._slot) or "")

    @_text.setter
    def _text(self, value):
        if "_born" not in self.__dict__:
            return
        if self._slot == "text":
            self._cell._text = value
        else:
            self.__dict__["_kept"] = value

    def _set(self, name, value):
        self._props[name] = value
        target = self._slots[self._slot].get(name)
        if name == "visible" and self._slot != "text":
            self._cell._set(self._slot, None if value else self._text or None)
        if target is not None:
            if name == "text" and self._slot != "text":
                value = (value or None) if self._visible == 0 else None
            self._cell._set(target, value)

    def getVisibility(self):
        return self._visible if self._text or self._slot == "text" else 8


class _Picture(ImageView):
    _paints = False

    def __init__(self, cell):
        self.__dict__["_cell"] = cell
        super().__init__(cell._context)
        self._parent = cell

    def _set(self, name, value):
        self._props[name] = value
        if name == "image":
            self._cell._set("icon", value)
        elif name == "tint":
            self._cell._set("iconTint", value)
        elif name == "visible":
            self._cell._set("icon", None if value else self._props.get("image"))

    def getVisibility(self):
        return self._visible if self._cell._props.get("icon") else 8


class _Parts:
    def _part(self, name):
        parts = self.__dict__.setdefault("_parts", {})
        if name not in parts:
            parts[name] = _Picture(self) if name == "icon" else _CellSwitch(self) if name == "switch" else _Label(self, name)
        return parts[name]

    textView = property(lambda self: self._part("text"))
    valueTextView = property(lambda self: self._part("value"))
    subtitleView = property(lambda self: self._part("subtitle"))
    imageView = property(lambda self: self._part("icon"))

    def getTextView(self):
        return self.textView

    def getValueTextView(self):
        return self.valueTextView

    def getImageView(self):
        return self.imageView


class SettingsCell(_Parts, TextView):
    _path = "org.telegram.ui.Cells.TextSettingsCell"
    _kind = "cell"

    def _title(self, value):
        self.setText(value)

    def setValue(self, value, *args):
        self._set("value", text_out(value)[0][:400])

    def _divider(self, args):
        flags = [item for item in args if isinstance(item, bool)]
        self._set("divider", flags[-1] if flags else False)

    def _icon(self, value):
        self._set("icon", image_out(value))

    def setTextAndValue(self, text, value, *args):
        self.setText(text)
        self.setValue(value)
        self._divider(args)

    def setTextAndIcon(self, text, icon=None, *args):
        self.setText(text)
        self._icon(icon)
        self._divider(args)

    def setTextAndValueAndIcon(self, text, value, icon=None, *args):
        self.setText(text)
        self.setValue(value)
        values = [item for item in (icon,) + args if not isinstance(item, bool)]
        self._icon(values[-1] if values else None)
        self._divider(args)

    def _colorful(self, args):
        values = [item for item in args if not isinstance(item, bool)]
        color = next((item for item in values if isinstance(item, int) and not hasattr(item, "name") and not 0 <= item <= 0xffffff), None)
        self._set("iconBackground", art.signed(color) if color is not None else None)
        self._icon(next((item for item in values if item is not color and image_out(item) is not None), None))

    def setTextAndColorfulIcon(self, text, *args):
        self.setText(text)
        self._colorful(args)
        self._divider(args)

    def setTextAndValueAndColorfulIcon(self, text, value, *args):
        self.setText(text)
        self.setValue(value)
        self._colorful(args)
        self._divider(args)

    def setColorfulIcon(self, *args):
        self._colorful(args)

    def setIcon(self, value):
        self._icon(value)

    def setNeedDivider(self, value):
        self._set("divider", bool(value))

    def setColors(self, *args):
        if any("Red" in str(getattr(item, "name", item)) for item in args):
            self._set("red", True)

    def setSubtitle(self, text, *args):
        self.subtitleView.setText(text)


class TextCell(SettingsCell):
    _path = "org.telegram.ui.Cells.TextCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        flags = [item for item in args if isinstance(item, bool)]
        self.leftPadding = numbers[0] if numbers else 23
        self.offsetFromImage = 71
        self.imageLeft = 21
        self.heightDp = 50
        self._checked = False
        self._switch = None
        if len(flags) > 1 and flags[1]:
            self._toggle()

    valueSpoilersTextView = _Parts.valueTextView
    valueImageView = None

    def _toggle(self):
        if self._switch is None:
            self._switch = _CellSwitch(self)
            self._set("toggle", True)
            self._set("checked", self._checked)
        return self._switch

    @property
    def checkBox(self):
        return self._switch

    def getCheckBox(self):
        return self._switch

    def isChecked(self):
        return self._checked

    def setChecked(self, value, *args):
        self._toggle()
        self._checked = bool(value)
        self._set("checked", self._checked)

    def setTextAndCheck(self, text, checked, *args):
        self.setText(text)
        self.setChecked(checked)
        self._divider(args)

    def setTextAndCheckAndIcon(self, text, checked, icon=None, *args):
        self.setTextAndCheck(text, checked, *args)
        self._icon(icon)

    setTextAndCheckAndColorfulIcon = setTextAndCheckAndIcon

    def setCheck(self, value, *args):
        self.setChecked(value)

    def setTextColor(self, value):
        self.textView.setTextColor(value)

    def setLockLevel(self, *args):
        pass

    setPrioritizeTitleOverValue = setLockLevel
    setOffsetFromImage = setLockLevel
    setImageLeft = setLockLevel

    def _event(self, name, data):
        if name == "checked":
            if self._on.get("click") is not None:
                self._props["checked"] = _MISSING
                View.performClick(self)
                self._set("checked", self._checked)
            else:
                self._checked = bool(data.get("value"))
                self._props["checked"] = self._checked
                notify(self._switch._on.get("changed") if self._switch is not None else None, "onCheckedChanged", self._switch, self._checked)
            return
        super()._event(name, data)


class DetailCell(SettingsCell):
    _path = "org.telegram.ui.Cells.TextDetailSettingsCell"

    def __init__(self, *args):
        super().__init__(*args)
        self._props["detail"] = True

    def setMultilineDetail(self, *args):
        pass


class _CellSwitch(Toggle):
    def __init__(self, cell):
        self.__dict__["_cell"] = cell
        super().__init__(cell._context)
        self._parent = cell
        self._props["checked"] = cell._checked
        self.__dict__["_born"] = True

    @property
    def _checked(self):
        return self._cell._checked

    @_checked.setter
    def _checked(self, value):
        if "_born" in self.__dict__:
            self._cell._checked = value

    def _set(self, name, value):
        self._props[name] = value
        if name == "checked":
            self._cell._set("checked", bool(value))


class CheckCell(_Parts, Toggle):
    _path = "org.telegram.ui.Cells.TextCheckCell"
    _kind = "cell"

    def __init__(self, *args):
        super().__init__(*args)
        self._props["toggle"] = True

    setValue = SettingsCell.setValue
    _divider = SettingsCell._divider
    _icon = SettingsCell._icon
    setNeedDivider = SettingsCell.setNeedDivider

    @property
    def checkBox(self):
        return self._part("switch")

    def getCheckBox(self):
        return self.checkBox

    def setTextAndCheck(self, text, checked, *args):
        self.setTextAndValueAndCheck(text, None, checked, *args)

    def setTextAndValueAndCheck(self, text, value, checked, *args):
        self.setText(text)
        self.setValue(value)
        self._divider(args)
        self.setChecked(checked)

    def setTextAndCheckAndIcon(self, text, checked, icon, *args):
        self.setText(text)
        self._icon(icon)
        self._divider(args)
        self.setChecked(checked)

    def performClick(self):
        if self._on.get("click") is not None:
            return View.performClick(self)
        return super().performClick()

    def _event(self, name, data):
        if name == "checked" and self._on.get("click") is not None:
            self._props["checked"] = bool(data.get("value"))
            View.performClick(self)
            self._props["checked"] = _MISSING
            self._set("checked", self._checked)
            return
        super()._event(name, data)


class HeaderCell(TextView):
    _path = "org.telegram.ui.Cells.HeaderCell"
    _kind = "header"

    def setText2(self, text):
        self._set("value", text_out(text)[0])


class InfoCell(TextView):
    _path = "org.telegram.ui.Cells.TextInfoPrivacyCell"
    _kind = "info"

    def setFixedSize(self, *args):
        pass


class ShadowCell(View):
    _path = "org.telegram.ui.Cells.ShadowSectionCell"
    _kind = "shadow"


class RadioCell(SettingsCell):
    _path = "org.telegram.ui.Cells.RadioCell"

    def setText(self, text, *args):
        super().setText(text)
        if args and isinstance(args[0], bool):
            self._set("mark", args[0])
            self._divider(args[1:])

    def setChecked(self, value, *args):
        self._set("mark", bool(value))

    def isChecked(self):
        return bool(self._props.get("mark"))


class ButtonWithCounter(TextView):
    _path = "org.telegram.ui.Stories.recorder.ButtonWithCounterView"
    _kind = "action"

    def __init__(self, *args):
        super().__init__(*args)
        flags = [item for item in args if isinstance(item, bool)]
        self._props["filled"] = flags[0] if flags else True

    def setText(self, text, *args):
        super().setText(text)

    def setSubText(self, text, *args):
        self._set("subtitle", text_out(text)[0])

    def setLoading(self, value):
        self._set("loading", bool(value))

    def isLoading(self):
        return bool(self._props.get("loading"))

    def setCount(self, value, *args):
        self._set("count", str(value))

    def setRound(self, *args):
        pass

    setShowZero = setRound


class Adapter(JavaObject):
    _path = "androidx.recyclerview.widget.RecyclerView.Adapter"

    def __init__(self, *args):
        self._list = None

    def getItemViewType(self, position):
        return 0

    def getItemId(self, position):
        return position

    def notifyDataSetChanged(self, *args):
        owner = self.__dict__.get("_list")
        if owner is not None:
            owner.rebuild()

    notifyItemChanged = notifyDataSetChanged
    notifyItemInserted = notifyDataSetChanged
    notifyItemRemoved = notifyDataSetChanged
    notifyItemMoved = notifyDataSetChanged
    notifyItemRangeChanged = notifyDataSetChanged
    notifyItemRangeInserted = notifyDataSetChanged
    notifyItemRangeRemoved = notifyDataSetChanged


class ViewHolder(JavaObject):
    _path = "androidx.recyclerview.widget.RecyclerView.ViewHolder"

    def __init__(self, view=None):
        self.itemView = view
        self._position = 0
        self._type = 0

    def getAdapterPosition(self):
        return self._position

    getBindingAdapterPosition = getAdapterPosition
    getLayoutPosition = getAdapterPosition

    def getItemViewType(self):
        return self._type


class ArrayAdapter(Adapter):
    _path = "android.widget.ArrayAdapter"

    def __init__(self, context=None, *args):
        super().__init__()
        self._context = context
        self._values = ArrayList(next((item for item in args if isinstance(item, (list, tuple))), []))

    def getCount(self):
        return len(self._values)

    def getItem(self, position):
        return self._values[int(position)]

    def add(self, value):
        self._values.append(value)
        self.notifyDataSetChanged()

    def addAll(self, *values):
        self._values.extend(values[0] if len(values) == 1 and isinstance(values[0], (list, tuple)) else values)
        self.notifyDataSetChanged()

    def clear(self):
        self._values.clear()
        self.notifyDataSetChanged()

    def getView(self, position, convert, parent):
        view = SettingsCell(self._context)
        view.setText(str(self._values[int(position)]))
        return view


class ListView(_Rolling, ViewGroup):
    _path = "androidx.recyclerview.widget.RecyclerView"
    _kind = "list"
    VERTICAL = 1
    HORIZONTAL = 0
    SCROLL_STATE_IDLE = 0
    SCROLL_STATE_DRAGGING = 1
    SCROLL_STATE_SETTLING = 2
    CHOICE_MODE_SINGLE = 1

    def __init__(self, context=None, *args):
        super().__init__(context, *args)
        self._adapter = None
        self._holders = []
        self._decor = []
        self._manager = None
        self._props["vertical"] = True

    def setAdapter(self, adapter):
        self._adapter = real(adapter)
        if self._adapter is not None:
            self._adapter._list = self
        self.rebuild()

    def getAdapter(self):
        return self._adapter

    def setLayoutManager(self, manager):
        manager = real(manager)
        self._manager = manager
        if isinstance(manager, Manager):
            manager._list = self
        self._set("vertical", getattr(manager, "orientation", 1) != 0)
        columns = getattr(manager, "columns", 0)
        self._set("columns", columns if isinstance(columns, int) and columns > 1 else None)
        self._spread()

    def _spread(self):
        sizes = getattr(self._manager, "_sizes", None) if isinstance(self._manager, Manager) else None
        for position, child in enumerate(self._children):
            size = _ayu.guard(sizes.getSpanSize, position) if sizes is not None else 1
            child._set("span", int(size) if isinstance(size, int) and size > 1 else None)

    def getLayoutManager(self):
        if self._manager is None:
            self._manager = Manager()
            self._manager.orientation = 1 if self._props.get("vertical") else 0
            self._manager._list = self
        return self._manager

    def setNumColumns(self, value):
        self._set("columns", max(1, int(value)))

    def setOnItemClickListener(self, listener):
        self._on["item"] = real(listener)
        self._bind_all()

    def setOnItemLongClickListener(self, listener):
        self._on["itemLong"] = real(listener)
        self._bind_all()

    def _bind_all(self):
        for position, view in enumerate(self._children):
            self._bind(view, position)

    def _seek(self, position, smooth, shift=0):
        if 0 <= int(position) < len(self._children):
            self._jump(smooth, view=self._children[int(position)]._id, shift=points(shift) or None)

    def scrollToPosition(self, position):
        self._seek(position, False)

    setSelection = scrollToPosition

    def smoothScrollToPosition(self, position, *args):
        self._seek(position, True)

    def setSelectionFromTop(self, position, offset):
        self._seek(position, False, offset)

    def smoothScrollBy(self, *args):
        super().smoothScrollBy(*(args if len(args) > 1 and self._manager is not None else (0, args[0])))

    def addItemDecoration(self, value, *args):
        self._decor.append(value)
        for child in self._children:
            self._offset(child, value)

    def removeItemDecoration(self, value):
        if value in self._decor:
            self._decor.remove(value)
            self.rebuild()

    def getItemDecorationCount(self):
        return len(self._decor)

    def _offset(self, view, value):
        if not implements(value, "getItemOffsets"):
            return
        room = art.Rect()
        _ayu.guard(value.getItemOffsets, room, view, self, None)
        if room.left or room.top or room.right or room.bottom:
            params = type(view._params)(view._params) if view._params is not None else LayoutParams(-1, -2)
            params.setMargins(params.leftMargin + room.left, params.topMargin + room.top, params.rightMargin + room.right, params.bottomMargin + room.bottom)
            view.setLayoutParams(params)

    def _ignore(self, *args):
        pass

    setItemAnimator = _ignore
    getItemAnimator = _ignore
    setRecycledViewPool = _ignore
    setItemViewCacheSize = _ignore
    setNestedScrollingEnabled = _ignore
    addOnItemTouchListener = _ignore
    invalidateItemDecorations = _ignore
    setEmptyView = _ignore

    def addOnScrollListener(self, listener):
        self._on.setdefault("scrolled", []).append(listener)
        self._set("reportsScroll", True)

    setOnScrollListener = addOnScrollListener

    def removeOnScrollListener(self, listener):
        if listener in self._on.get("scrolled", ()):
            self._on["scrolled"].remove(listener)

    def computeVerticalScrollOffset(self):
        self._set("reportsScroll", True)
        return self._scroll[1]

    getScrollY = computeVerticalScrollOffset

    def computeVerticalScrollRange(self):
        return max([self.getHeight()] + [child._frame[3] for child in self._children if child._frame is not None])

    def computeVerticalScrollExtent(self):
        return self.getHeight()

    def clearOnScrollListeners(self):
        self._on.pop("scrolled", None)

    def _seen(self, entire=False):
        self._set("reportsScroll", True)
        axis = 1 if self._props.get("vertical") else 0
        first = self._scroll[axis]
        last = first + (self.getHeight() if axis else self.getWidth())
        shown = [index for index, child in enumerate(self._children) if child._frame is not None and (child._frame[axis] >= first and child._frame[axis + 2] <= last if entire else child._frame[axis + 2] > first and child._frame[axis] < last)]
        return (shown[0], shown[-1]) if shown else (-1, -1)

    def getFirstVisiblePosition(self):
        return self._seen()[0]

    def getLastVisiblePosition(self):
        return self._seen()[1]

    def findChildViewUnder(self, x, y):
        across, down = int(x) + self._scroll[0], int(y) + self._scroll[1]
        return next((child for child in self._children if child._frame is not None and child._frame[0] <= across < child._frame[2] and child._frame[1] <= down < child._frame[3]), None)

    def findViewHolderForAdapterPosition(self, position):
        return next((item for item in self._holders if item._position == int(position)), None)

    findViewHolderForLayoutPosition = findViewHolderForAdapterPosition

    def getChildAdapterPosition(self, child):
        return self.indexOfChild(child)

    getChildLayoutPosition = getChildAdapterPosition

    def getChildViewHolder(self, child):
        return next((item for item in self._holders if item.itemView is child), None)

    def _event(self, name, data):
        if name == "scroll":
            _scrolled(self, data)
            return
        super()._event(name, data)

    setHasFixedSize = _ignore
    setDivider = _ignore
    setDividerHeight = _ignore
    setVerticalScrollBarEnabled = _ignore
    setGlowColor = _ignore
    setSelectorDrawableColor = _ignore
    setSelectorRadius = _ignore
    setSections = _ignore
    stopScroll = _ignore
    hideSelector = _ignore

    def rebuild(self):
        adapter = self._adapter
        if adapter is None:
            return
        children, self._children = self._children, []
        _drop(children)
        self._holders = []
        counter = getattr(adapter, "getItemCount", None)
        recycled = callable(counter) and not is_phantom(counter)
        if not recycled:
            counter = getattr(adapter, "getCount", None)
        total = min(int(_ayu.guard(counter) or 0), 500) if callable(counter) and not is_phantom(counter) else 0
        for position in range(total):
            if recycled:
                kind = _ayu.guard(adapter.getItemViewType, position) or 0
                holder = _ayu.guard(adapter.onCreateViewHolder, self, kind)
                if holder is None:
                    continue
                holder._position = position
                holder._type = kind
                self._holders.append(holder)
                _ayu.guard(adapter.onBindViewHolder, holder, position)
                view = holder.itemView
            else:
                view = _ayu.guard(adapter.getView, position, None, self)
            self._place(view, position)
        self._spread()
        self._changed(FULL)

    def _place(self, view, position):
        if not isinstance(view, View):
            return
        view._state()
        view._parent = self
        self._children.append(view)
        self._bind(view, position)
        for value in self._decor:
            self._offset(view, value)
        if self.isAttachedToWindow():
            _attach(view)

    def _bind(self, view, position):
        if self._on.get("item") is not None and view._on.get("click") is None:
            def clicked(item, at=position):
                listener = self._on.get("item")
                code = getattr(getattr(type(listener), "onItemClick", None), "__code__", None)
                arguments = (self, item, at, at) if code is not None and code.co_argcount == 5 and not isinstance(self, UniversalList) else (item, at, 0.0, 0.0)
                notify(listener, "onItemClick", *arguments)
            view.setOnClickListener(clicked)
        if self._on.get("itemLong") is not None and view._on.get("longClick") is None:
            view.setOnLongClickListener(lambda item, at=position: bool(notify(self._on.get("itemLong"), "onItemClick", item, at)))


class UItem(JavaObject):
    _path = "org.telegram.ui.Components.UItem"

    def __init__(self, kind="custom", **values):
        self.kind = kind
        self.id = 0
        self.text = None
        self.subtext = None
        self.textValue = None
        self.iconResId = None
        self.checked = False
        self.view = None
        self.object = None
        self.object2 = None
        self.red = False
        self.accent = False
        self.enabled = True
        self.clickCallback = None
        self.__dict__.update(values)

    def _flag(self, name, value=True):
        setattr(self, name, value)
        return self

    def setChecked(self, value):
        return self._flag("checked", bool(value))

    def setEnabled(self, value):
        return self._flag("enabled", bool(value))

    def setClickCallback(self, callback):
        return self._flag("clickCallback", callback)

    def accent_(self):
        return self._flag("accent")

    def withObject(self, value):
        return self._flag("object", value)

    def _same(self, *args):
        return self

    pad = _same
    setSpanCount = _same
    setSearchable = _same
    setCloseToBottom = _same
    onBind = _same

    @staticmethod
    def _split(args):
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        texts = [item for item in args if isinstance(item, str) or implements(item, "describe")]
        flags = [item for item in args if isinstance(item, bool)]
        return numbers, texts, flags

    @staticmethod
    def asHeader(*args):
        numbers, texts, flags = UItem._split(args)
        return UItem("header", text=texts[0] if texts else "")

    asGraySection = asHeader
    asBlackHeader = asHeader
    asAnimatedHeader = asHeader
    asLargeHeader = asHeader

    @staticmethod
    def asShadow(*args):
        numbers, texts, flags = UItem._split(args)
        return UItem("shadow" if not texts else "info", text=texts[0] if texts else None)

    asInfo = asShadow
    asLargeShadow = asShadow

    @staticmethod
    def asButton(*args):
        numbers, texts, flags = UItem._split(args)
        icon = next((item for item in args[1:] if (isinstance(item, int) and not isinstance(item, bool)) or implements(item, "getIntrinsicWidth")), None)
        return UItem("button", id=numbers[0] if numbers else 0, iconResId=icon, text=texts[0] if texts else "", textValue=texts[1] if len(texts) > 1 else None)

    asSettingsCell = asButton
    asStickerButton = asButton

    @staticmethod
    def asCheck(*args):
        numbers, texts, flags = UItem._split(args)
        return UItem("check", id=numbers[0] if numbers else 0, text=texts[0] if texts else "", subtext=texts[1] if len(texts) > 1 else None, checked=flags[0] if flags else False)

    asRippleCheck = asCheck
    asButtonCheck = asCheck
    asSwitch = asCheck
    asRoundCheckbox = asCheck

    @staticmethod
    def asRadio(*args):
        item = UItem.asCheck(*args)
        item.kind = "radio"
        return item

    asRadioButton = asRadio

    @staticmethod
    def asCustom(*args):
        numbers, texts, flags = UItem._split(args)
        return UItem("custom", id=numbers[0] if numbers else 0, view=next((item for item in args if isinstance(item, View)), None))

    asFullyCustom = asCustom
    asFullscreenCustom = asCustom

    @staticmethod
    def asSpace(*args):
        return UItem("space", height=args[-1] if args else 0)

    @staticmethod
    def asProfileCell(value, *args):
        return UItem("user", object=value)

    asUserCheckbox = asProfileCell
    asFilterChat = staticmethod(lambda *args: UItem("user", object=args[-1]))
    asAddChat = asFilterChat

    @staticmethod
    def asSlideView(*args):
        numbers, texts, flags = UItem._split(args)
        choices = next((item for item in args if isinstance(item, (list, tuple))), texts)
        return UItem("slide", object=choices, intValue=numbers[-1] if numbers else 0, intCallback=UItem._callback(args))

    @staticmethod
    def asIntSlideView(*args):
        numbers, texts, flags = UItem._split(args)
        style, least, value, most = (numbers + [0, 0, 0, 0])[:4]
        calls = [item for item in args if real(item) is not None and not isinstance(item, (int, float, str))]
        return UItem("range", object=(style, least, most, calls[0] if len(calls) > 1 else None), intValue=value, intCallback=calls[-1] if calls else None)

    @staticmethod
    def asTopView(*args):
        numbers, texts, flags = UItem._split(args)
        return UItem("top", text=next((item for item in args if isinstance(item, str) or implements(item, "describe")), ""), iconResId=next((item for item in args if hasattr(item, "name") and isinstance(item, int)), None))

    @staticmethod
    def asFlicker(*args):
        return UItem("flicker")

    @staticmethod
    def asExpandableSwitch(*args):
        numbers, texts, flags = UItem._split(args)
        return UItem("check", id=numbers[0] if numbers else 0, text=texts[0] if texts else "", subtext=texts[1] if len(texts) > 1 else None)

    asRightIconText = asButton

    @staticmethod
    def ofFactory(value):
        found = value.target if isinstance(value, _ayu_java.JavaClass) else value
        if isinstance(found, type):
            found = UItemFactory._made.get(found) or UItemFactory._made.setdefault(found, found())
        return UItem("factory", factory=found)

    @staticmethod
    def _callback(args):
        return next((item for item in reversed(args) if real(item) is not None and not isinstance(item, (int, float, str, list, tuple))), None)

    def clickable(self):
        if self.kind == "factory":
            return _ayu.guard(self.factory.isClickable) is not False
        return self.kind in ("button", "check", "radio", "user")

    def _special(self, context, owner):
        if self.kind == "factory":
            view = _ayu.guard(self.factory.createView, context, owner, 0, 0, None)
            if isinstance(view, View):
                _ayu.guard(self.factory.bindView, view, self, False, getattr(owner, "adapter", None), owner)
            return view
        if self.kind == "slide":
            view = phantom("org.telegram.ui.Components.SlideChooseView")(context)
            view.setOptions(self.intValue, list(self.object or []))
            view.setCallback(self.intCallback)
        elif self.kind == "range":
            view = phantom("org.telegram.ui.Cells.SlideIntChooseView")(context)
            style, least, most, text = self.object
            view.set(self.intValue, type(view).Options.make(style, least, most, text), self.intCallback)
        elif self.kind == "flicker":
            view = phantom("org.telegram.ui.Components.FlickerLoadingView")(context)
        else:
            view = phantom("org.telegram.ui.Components.StickerEmptyView")(context)
            view.setPadding(0, int(16 * DENSITY), 0, int(16 * DENSITY))
            view.title.setText(self.text)
            view.subtitle.setVisibility(8)
            if real(self.iconResId) is not None:
                view.stickerView.setImageResource(self.iconResId)
        return view

    def build(self, context=None, owner=None):
        if self.kind == "custom":
            return self.view
        if self.kind in ("factory", "slide", "range", "flicker", "top"):
            return self._special(context, owner)
        cell = {"header": HeaderCell, "shadow": ShadowCell, "info": InfoCell, "check": CheckCell, "radio": RadioCell, "user": phantom("org.telegram.ui.Cells.UserCell"), "space": Space}.get(self.kind, SettingsCell)(context)
        if self.kind == "space":
            cell.setLayoutParams(LayoutParams(-1, real(self.height, 0)))
        elif self.kind == "check":
            cell.setTextAndValueAndCheck(self.text, self.subtext, self.checked)
        elif self.kind == "radio":
            cell.setText(self.text, bool(self.checked))
        elif self.kind == "user":
            cell.setData(self.object)
        elif self.kind != "shadow":
            cell.setText(self.text)
        if self.kind == "button":
            cell.setValue(self.textValue)
            cell.setIcon(self.iconResId)
            if self.red:
                cell._set("red", True)
            if self.accent:
                cell._set("accent", True)
        if not self.enabled:
            cell.setEnabled(False)
        return cell


class UItemFactory(JavaObject):
    _path = "org.telegram.ui.Components.UItem.UItemFactory"
    _made = {}

    @staticmethod
    def setup(factory):
        pass

    def createView(self, context, owner, account, guid, provider):
        return None

    def bindView(self, view, item, divider, adapter, owner):
        pass

    def isClickable(self):
        return True

    def isShadow(self):
        return False


UItem.UItemFactory = UItemFactory


class UniversalList(ListView):
    _path = "org.telegram.ui.Components.UniversalRecyclerView"

    def __init__(self, *args):
        super().__init__(None)
        first = next((index for index, item in enumerate(args) if isinstance(item, _ayu_java.Proxy) or callable(item) and not isinstance(item, (JavaObject, type)) and not is_phantom(item)), len(args))
        self._fill, self._clicked, self._held = (list(map(real, args[first:first + 3])) + [None] * 3)[:3]
        self._items = ArrayList()
        self.adapter = _UniversalAdapter(self)
        self.rebuild()

    def rebuild(self):
        self._items = ArrayList()
        children, self._children = self._children, []
        _drop(children)
        notify(self._fill, "run", self._items, self.adapter)
        for position, item in enumerate(self._items):
            if not isinstance(item, UItem):
                continue
            view = item.build(None, self)
            if not isinstance(view, View):
                continue
            view._state()
            view._parent = self
            self._children.append(view)
            if self.isAttachedToWindow():
                _attach(view)
            if item.clickable():
                view.setOnClickListener(lambda target, entry=item, at=position: self._tap(entry, target, at))
                if self._held is not None:
                    view.setOnLongClickListener(lambda target, entry=item, at=position: bool(notify(self._held, "run", entry, target, at, 0.0, 0.0)))
        self._changed(FULL)

    def _tap(self, item, view, position):
        if item.clickCallback is not None:
            notify(item.clickCallback, "onClick", view)
            return
        notify(self._clicked, "run", item, view, position, 0.0, 0.0)


class _UniversalAdapter(Adapter):
    _path = "org.telegram.ui.Components.UniversalAdapter"

    def __init__(self, owner=None, *args):
        super().__init__()
        self._list = owner if isinstance(owner, UniversalList) else None

    def update(self, *args):
        if self._list is not None:
            self._list.rebuild()

    def getItem(self, position):
        return self._list._items[int(position)]

    def getItemCount(self):
        return len(self._list._items) if self._list is not None else 0

    def whiteSectionStart(self, *args):
        pass

    whiteSectionEnd = whiteSectionStart
    setApplyBackground = whiteSectionStart


class Surface(JavaObject):
    _path = "android.app.Dialog"
    _style = "alert"
    _passes = False
    BUTTON_POSITIVE = -1
    BUTTON_NEGATIVE = -2
    BUTTON_NEUTRAL = -3

    def _present(self, options, root=None):
        self._surface_id = self.__dict__.get("_surface_id") or _next()
        self._space = _ayu.current()
        _surfaces[self._surface_id] = self
        self._root = root
        if root is not None:
            root._state()
            if root._parent is not None:
                root._parent.removeView(root)
            _attach(root)
            options["view"] = root._describe()
            root._surface = self._surface_id
        options["surface"] = self._surface_id
        options["style"] = options.get("style") or self._style
        _ayu.call_quiet("ui.present", options)
        self._visible_now = True

    def _close(self):
        identifier = self.__dict__.get("_surface_id")
        if identifier is not None and self.__dict__.get("_visible_now"):
            _ayu.call_quiet("ui.dismiss", identifier)
        self._forget()

    def _forget(self):
        identifier = self.__dict__.pop("_surface_id", None)
        _surfaces.pop(identifier, None)
        self._visible_now = False
        root = self.__dict__.get("_root")
        if root is not None and root._surface == identifier:
            root._surface = None
            _drop([root])

    def _surface_event(self, name, data):
        pass


class Inline(Surface):
    _path = "org.telegram.ui.Components.InlineView"
    _style = "inline"

    def __init__(self, view):
        self.identifier = _next()
        self._surface_id = self.identifier
        self._space = _ayu.current()
        self._visible_now = True
        _surfaces[self.identifier] = self
        view._state()
        if view._parent is not None:
            view._parent.removeView(view)
        self._root = view
        _attach(view)
        self.tree = view._describe()
        view._surface = self.identifier

    def release(self):
        self._forget()


from ui.alert import AlertDialogBuilder


class Dialog(AlertDialogBuilder):
    _path = "org.telegram.ui.ActionBar.AlertDialog"

    def __init__(self, context=None, *args):
        style = next((item for item in args if isinstance(item, int) and not isinstance(item, bool)), 0)
        super().__init__(context, style if style in (0, 1, 2, 3) else 0)
        self._window = None

    def setTitle(self, title, *args):
        return self.set_title(title)

    def setItems(self, items, *args):
        listeners = [item for item in args if item is not None and not isinstance(item, (list, tuple))]
        icons = next((item for item in args if isinstance(item, (list, tuple))), None)
        return self.set_items(items, listeners[-1] if listeners else None, icons)

    def setCustomView(self, view, *args):
        return self.set_view(view)

    setView = setCustomView
    setContentView = setCustomView
    setMessage = AlertDialogBuilder.set_message
    setPositiveButton = AlertDialogBuilder.set_positive_button
    setNeutralButton = AlertDialogBuilder.set_neutral_button
    setNegativeButton = AlertDialogBuilder.set_negative_button
    setCancelable = AlertDialogBuilder.set_cancelable
    setCanceledOnTouchOutside = AlertDialogBuilder.set_canceled_on_touch_outside
    setOnDismissListener = AlertDialogBuilder.set_on_dismiss_listener
    setOnPreDismissListener = AlertDialogBuilder.set_on_dismiss_listener
    setOnCancelListener = AlertDialogBuilder.set_on_cancel_listener
    setOnHideListener = AlertDialogBuilder.set_on_dismiss_listener
    getContext = AlertDialogBuilder.get_context
    getDialog = AlertDialogBuilder.get_dialog
    isShowing = AlertDialogBuilder.is_showing
    getButton = AlertDialogBuilder.get_button
    setProgress = AlertDialogBuilder.set_progress
    makeButtonRed = AlertDialogBuilder.make_button_red
    makeRed = AlertDialogBuilder.make_button_red
    setTopImage = AlertDialogBuilder.set_top_image
    setTopAnimation = AlertDialogBuilder.set_top_animation
    setTopDrawable = AlertDialogBuilder.set_top_drawable

    def _decor(self):
        return self.view

    def setOnShowListener(self, listener):
        self.on_show = listener
        return self

    def setSingleChoiceItems(self, items, checked, *args):
        listener = next((item for item in reversed(args) if item is not None and not isinstance(item, (int, list, tuple))), None)
        labels = [("\u2713 " if index == checked else "") + str(item) for index, item in enumerate(items or [])]
        return self.set_items(labels, listener)

    def getWindow(self):
        if self._window is None:
            self._window = phantom("android.view.Window")(self)
        return self._window

    def getOwnerActivity(self):
        return None

    def hide(self):
        self.dismiss()

    def cancel(self):
        notify(self.on_cancel, "onCancel", self)
        self.dismiss()

    def getClass(self):
        return _ayu_java.class_of(Dialog)

    def __getattr__(self, name):
        if name.startswith("_") or name in ("on_show",):
            if name == "on_show":
                return None
            raise AttributeError(name)
        if name.startswith("set"):
            return lambda *args: self
        return phantom("org.telegram.ui.ActionBar.AlertDialog." + name)


class BottomSheet(Dialog):
    _path = "org.telegram.ui.ActionBar.BottomSheet"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.sheet = True

    def setBackgroundColor(self, *args):
        return self

    setApplyBottomPadding = setBackgroundColor
    setApplyTopPadding = setBackgroundColor
    setAllowNestedScroll = setBackgroundColor
    setUseFullscreen = setBackgroundColor
    setDimBehind = setBackgroundColor
    fixNavigationBar = setBackgroundColor
    setCanDismissWithSwipe = setBackgroundColor


Dialog.Builder = Dialog
BottomSheet.Builder = BottomSheet


class ActionBarItem(JavaObject):
    _path = "org.telegram.ui.ActionBar.ActionBarMenuItem"

    def __init__(self, identifier=0, icon=None, text="", bar=None):
        self.identifier = identifier
        self.icon = icon
        self.text = text
        self.bar = bar
        self.items = []
        self.listener = None
        self.shown = True

    def addSubItem(self, identifier, *args):
        text = next((item for item in args if isinstance(item, str)), "")
        icon = next((item for item in args if isinstance(item, int) and not isinstance(item, bool)), None)
        icon = icon if icon is not None else next((item for item in args if isinstance(item, kit.Drawable)), None)
        entry = ActionBarItem(int(identifier), icon, text, self.bar)
        self.items.append(entry)
        self._changed()
        return entry

    @staticmethod
    def addItem(*args):
        owner = next((item for item in args if isinstance(item, ViewGroup)), None)
        cell = phantom("org.telegram.ui.ActionBar.ActionBarMenuSubItem")(None)
        cell.setTextAndIcon(next((item for item in args if isinstance(item, str) or implements(item, "describe")), ""), next((item for item in args if isinstance(item, int) and hasattr(item, "name") or isinstance(item, kit.Drawable)), None))
        if owner is not None:
            owner.addView(cell, LayoutParams(-1, -2))
        return cell

    @staticmethod
    def addGap(*args):
        owner = next((item for item in args if isinstance(item, ViewGroup)), None)
        view = ShadowCell(None)
        if owner is not None:
            owner.addView(view, LayoutParams(-1, int(8 * DENSITY)))
        return view

    addColoredGap = addGap

    @staticmethod
    def addText(*args):
        owner = next((item for item in args if isinstance(item, ViewGroup)), None)
        view = TextView(None)
        view.setTextSize(1, 13)
        view.setPadding(int(13 * DENSITY), int(8 * DENSITY), int(13 * DENSITY), int(8 * DENSITY))
        view.setText(next((item for item in args if isinstance(item, str) or implements(item, "describe")), ""))
        if owner is not None:
            owner.addView(view, LayoutParams(-1, -2))
        return view

    def setOnClickListener(self, listener):
        self.listener = listener

    def setVisibility(self, value):
        self.shown = int(value) == 0
        self._changed()

    def setIcon(self, value, *args):
        self.icon = value
        self._changed()

    def setText(self, value):
        self.text = str(value)
        self._changed()

    def setContentDescription(self, *args):
        pass

    setAllowCloseAnimation = setContentDescription
    setIsSearchField = lambda self, *args: self
    setActionBarMenuItemSearchListener = lambda self, *args: self

    def _changed(self):
        if self.bar is not None:
            self.bar._altered()

    def _sub(self, identifier):
        return next((item for item in self.items if item.identifier == int(identifier)), None)

    getSubItem = _sub

    def setSubItemShown(self, identifier, value):
        item = self._sub(identifier)
        if item is not None:
            item.setVisibility(0 if value else 8)

    def showSubItem(self, identifier, *args):
        self.setSubItemShown(identifier, True)

    def hideSubItem(self, identifier):
        self.setSubItemShown(identifier, False)

    def isSubItemVisible(self, identifier):
        item = self._sub(identifier)
        return item is not None and item.shown

    def hideAllSubItems(self):
        for item in self.items:
            item.shown = False
        self._changed()

    def removeAllSubItems(self):
        self.items = []
        self._changed()

    def hasSubMenu(self):
        return bool(self.items)

    def getVisibility(self):
        return 0 if self.shown else 8

    def openSubMenu(self):
        options = ItemOptions()
        for item in self.items:
            if item.shown and (item.text or item.icon is not None):
                options.add(item.icon, str(item.text), lambda item=item: self.bar._pick(item))
        options.show()

    toggleSubMenu = lambda self, *args: self.openSubMenu()

    def setTextAndIcon(self, text, icon, *args):
        self.text, self.icon = str(text), icon
        self._changed()

    def setTag(self, *args):
        self.tag = args[-1]

    def getTag(self, *args):
        return self.__dict__.get("tag")

    def getId(self):
        return self.identifier

    def _keep(self, *args):
        return None

    closeSubMenu = setSubMenuOpenSide = setColors = setTextColor = setIconColor = setItemHeight = setMinimumWidth = setEnabled = setAlpha = setPopupItemsColor = redrawPopup = setSelectorColor = requestLayout = invalidate = addColoredGapWidth = setShowSubmenuByMove = setAdditionalYOffset = setAdditionalXOffset = setLongClickEnabled = _keep

    def describe(self):
        return {"id": self.identifier, "text": self.text, "icon": image_out(self.icon), "items": [item.describe() for item in self.items if item.shown]}


class ActionBar(ViewGroup):
    _path = "org.telegram.ui.ActionBar.ActionBar"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._title = ""
        self._subtitle = ""
        self._listener = None
        self._entries = []
        self._fragment = None

    @staticmethod
    def getCurrentActionBarHeight():
        return int(44 * DENSITY)

    def setTitle(self, text, *args):
        self._title = text_out(text)[0]
        self._altered()

    setTitleAnimated = setTitle

    def getTitle(self):
        return self._title

    def setSubtitle(self, text, *args):
        self._subtitle = text_out(text)[0]
        self._altered()

    def createMenu(self):
        return self

    def addItem(self, identifier, icon=None, *args):
        entry = ActionBarItem(int(identifier), icon, "" if not isinstance(icon, str) else icon, self)
        self._entries.append(entry)
        self._altered()
        return entry

    addItemWithWidth = addItem

    def setActionBarMenuOnItemClick(self, listener):
        self._listener = real(listener)

    def getItem(self, identifier):
        return next((item for item in self._entries if item.identifier == int(identifier)), None)

    def clearItems(self):
        self._entries = []
        self._altered()

    def _pick(self, entry):
        self.tapped(entry.identifier)

    def _altered(self):
        fragment = self.__dict__.get("_fragment")
        if fragment is not None and fragment.__dict__.get("_visible_now"):
            _ayu.call_quiet("ui.update", {"surface": fragment._surface_id, "bar": self.describe()})

    def _changed(self, *args):
        self._altered()

    def describe(self):
        return {"title": self._title, "subtitle": self._subtitle, "menu": [item.describe() for item in self._entries if item.shown]}

    def tapped(self, identifier):
        pending = list(self._entries)
        while pending:
            entry = pending.pop(0)
            if entry.identifier == identifier and entry.listener is not None:
                notify(entry.listener, "onClick", entry)
                return
            pending.extend(entry.items)
        notify(self._listener, "onItemClick", identifier)


for _name in ("setBackButtonImage", "setBackButtonDrawable", "setAllowOverlayTitle", "setItemsBackgroundColor", "setItemsColor", "setTitleColor", "setCastShadows", "setAddToContainer", "setOccupyStatusBar", "setBackButtonContentDescription", "closeSearchField", "openSearchField"):
    setattr(ActionBar, _name, lambda self, *args: None)
ActionBar.ActionBarMenuOnItemClick = provide("org.telegram.ui.ActionBar.ActionBar.ActionBarMenuOnItemClick")


class Fragment(Surface):
    _path = "org.telegram.ui.ActionBar.BaseFragment"
    _style = "page"

    def __init__(self, arguments=None, *args):
        self.arguments = arguments if isinstance(arguments, dict) else phantom("android.os.Bundle")()
        self.actionBar = ActionBar()
        self.actionBar._fragment = self
        self.fragmentView = None
        self.classGuid = _next()
        self.currentAccount = 0
        self.parentLayout = None
        self.resourceProvider = None
        self.resourcesProvider = None
        self.isPaused = False
        self.visibleDialog = None

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

    def _ready(self):
        if "actionBar" not in self.__dict__:
            Fragment.__init__(self)

    def getArguments(self):
        return self.arguments

    def onFragmentCreate(self):
        return True

    def onFragmentDestroy(self):
        pass

    def onResume(self):
        pass

    def onPause(self):
        pass

    def onBackPressed(self, *args):
        return True

    def onActivityResultFragment(self, *args):
        pass

    def createView(self, context):
        return FrameLayout(context)

    def createActionBar(self, context):
        return self.actionBar

    def getActionBar(self):
        self._ready()
        return self.actionBar

    def getFragmentView(self):
        return self.__dict__.get("fragmentView")

    def getParentActivity(self):
        return phantom("org.telegram.ui.LaunchActivity").instance

    def getContext(self):
        return self.getParentActivity()

    def getParentLayout(self):
        return None

    def getResourceProvider(self):
        return None

    def getThemedColor(self, key):
        return Theme.getColor(key)

    def getClassGuid(self):
        return self.classGuid

    def getCurrentAccount(self):
        return 0

    def showDialog(self, dialog, *args):
        if isinstance(dialog, AlertDialogBuilder):
            dialog.show()
            return dialog
        show = getattr(dialog, "show", None)
        if callable(show) and not is_phantom(show):
            show()
            return dialog
        _ayu.log("warn", "This Android dialog is not supported on iOS")
        return None

    def dismissCurrentDialog(self):
        pass

    def presentFragment(self, fragment, *args):
        present(fragment)
        return True

    def finishFragment(self, *args):
        self._close()
        return True

    finishFragmentAnimated = finishFragment
    removeSelfFromStack = finishFragment

    def isLastFragment(self):
        return True

    def getLastStoryViewer(self):
        return None

    def _surface_event(self, name, data):
        if name == "menu":
            self.actionBar.tapped(int(data.get("id") or 0))
        elif name == "back":
            if _ayu.guard(self.onBackPressed) is not False:
                self.finishFragment()
            elif self.__dict__.get("_visible_now"):
                _ayu.call_quiet("ui.update", {"surface": self._surface_id, "stay": True})
        elif name == "dismiss":
            self._forget()
            _ayu.guard(self.onPause)
            _ayu.guard(self.onFragmentDestroy)


for _name in ("MessagesController", "ContactsController", "MediaDataController", "ConnectionsManager", "LocationController", "NotificationsController", "MessagesStorage", "SendMessagesHelper", "FileLoader", "SecretChatHelper", "DownloadController", "NotificationCenter", "UserConfig", "AccountInstance"):
    def _getter(self, _target=_name):
        return phantom(("org.telegram.tgnet." if _target == "ConnectionsManager" else "org.telegram.messenger.") + _target).getInstance()
    setattr(Fragment, "get" + _name, _getter)


def present(fragment):
    if not isinstance(fragment, Fragment):
        _ayu.log("warn", "This Android screen has no iOS counterpart")
        return
    fragment._ready()
    if isinstance(fragment, _NativeScreen):
        fragment.open()
        return
    if _ayu.guard(fragment.onFragmentCreate) is False:
        return
    view = _ayu.guard(fragment.createView, fragment.getContext())
    if not isinstance(view, View):
        view = fragment.__dict__.get("fragmentView")
    if not isinstance(view, View):
        _ayu.log("warn", "The Android screen returned no view")
        return
    fragment.fragmentView = view
    if not supported():
        Dialog(None).set_title(fragment.actionBar._title).set_view(view).show()
        return
    fragment._present({"bar": fragment.actionBar.describe(), "guarded": type(fragment).onBackPressed is not Fragment.onBackPressed}, view)
    _ayu.guard(fragment.onResume)


class _NativeScreen(Fragment):
    _scene = None

    def open(self):
        pass

    def getParentLayout(self):
        return LaunchActivity.instance

    def getLayoutContainer(self):
        return self.__dict__.get("fragmentView")

    def finishFragment(self, *args):
        if self._scene is not None and self._scene.kind not in ("dialogs", "settings"):
            _ayu.call_quiet("chat.back")
        return True


class ChatActivity(_NativeScreen):
    _path = "org.telegram.ui.ChatActivity"
    MODE_DEFAULT = 0
    MODE_SCHEDULED = 1
    MODE_PINNED = 2
    MODE_SAVED = 3

    def _dialog(self):
        arguments = self.arguments
        found = int(arguments.get("dialog_id") or arguments.get("user_id") or 0)
        return found or -int(arguments.get("chat_id") or 0)

    @staticmethod
    def of(dialog_id, *args):
        bundle = phantom("android.os.Bundle")()
        bundle["dialog_id"] = int(dialog_id)
        return ChatActivity(bundle)

    def open(self):
        message = int(self.arguments.get("message_id") or 0)
        _ayu.call_quiet("chat.openPeer", str(self._dialog()), {"messageId": message} if message else {})

    def getDialogId(self):
        return self._dialog()

    @property
    def dialog_id(self):
        return self._dialog()

    def getCurrentUser(self):
        import _ayu_tg
        return _ayu_tg.user_of(self._dialog()) if self._dialog() > 0 else None

    def getCurrentChat(self):
        import _ayu_tg
        return _ayu_tg.chat_of(-self._dialog()) if self._dialog() < 0 else None

    @property
    def currentUser(self):
        return self.getCurrentUser()

    @property
    def currentChat(self):
        return self.getCurrentChat()

    def getCurrentUserInfo(self):
        return phantom("org.telegram.messenger.MessagesController").getInstance().getUserFull(self._dialog()) if self._dialog() > 0 else None

    def getCurrentChatInfo(self):
        return phantom("org.telegram.messenger.MessagesController").getInstance().getChatFull(-self._dialog()) if self._dialog() < 0 else None

    def getTopicId(self):
        return int(self.arguments.get("thread_id") or 0)

    getThreadId = getTopicId

    def getThreadMessage(self):
        thread = self.getTopicId()
        if not thread or not self._dialog():
            return None
        import _ayu_tg
        return _ayu_tg.MessageObject({"dialogId": self._dialog(), "messageId": thread})

    def getReplyMessage(self):
        return None

    getReplyQuote = getReplyMessage
    getCurrentEncryptedChat = getReplyMessage

    def getSendMonoForumPeerId(self):
        return 0

    def isInScheduleMode(self):
        return False

    isThreadChat = isInScheduleMode
    isSecretChat = isInScheduleMode
    isInPreviewMode = isInScheduleMode

    def isForumTopic(self):
        return bool(self.getTopicId())

    def getChatMode(self):
        return 0

    def getChatActivityEnterView(self):
        return self._scene.enter if self._scene is not None else _ayu_java.build(EnterView, self)

    chatActivityEnterView = property(getChatActivityEnterView)

    def getChatListView(self):
        return self.__dict__.get("chatListView")

    def scrollToMessageId(self, message_id, *args):
        _ayu.call_quiet("chat.openPeer", str(self._dialog()), {"messageId": int(message_id)})

    def getSelectedMessagesIds(self, *args):
        import _ayu_tg
        out = ArrayList([phantom("android.util.SparseArray")(), phantom("android.util.SparseArray")()])
        for message in _ayu_tg._ayu_tl.native_objects("chat.selected"):
            out[0][int(message.id)] = _ayu_tg.MessageObject(message)
        return out

    selectedMessagesIds = property(getSelectedMessagesIds)

    def clearSelectionMode(self, *args):
        _ayu.call_quiet("chat.clearSelection")

    def finishFragment(self, *args):
        _ayu.call_quiet("chat.back")
        return True

    def getMessagesForChat(self):
        import _ayu_tg
        return ArrayList([_ayu_tg.MessageObject(item) for item in _ayu_tg._ayu_tl.native_objects("tg.history", str(self._dialog()), {"limit": 50})])

    @property
    def messages(self):
        return self.getMessagesForChat()


class EnterView(FrameLayout):
    _path = "org.telegram.ui.Components.ChatActivityEnterView"

    def __init__(self, *args):
        FrameLayout.__init__(self, None)
        self._owner = next((item for item in args if isinstance(item, Fragment)), None)

    def getFieldText(self):
        return str(_ayu.call_quiet("chat.input") or "") or None

    getDraftText = getFieldText

    def hasText(self):
        return bool(self.getFieldText())

    def setFieldText(self, text, *args):
        _ayu.call_quiet("chat.setInput", str(text or ""))

    def getEditField(self):
        return _InputField(self)

    getEditText = getEditField
    messageEditText = property(getEditField)

    def getCursorPosition(self):
        return len(self.getFieldText() or "")

    def replaceWithText(self, start, count, text, *args):
        value = self.getFieldText() or ""
        self.setFieldText(value[:int(start)] + str(text) + value[int(start) + int(count):])

    def openKeyboard(self):
        _ayu.call_quiet("chat.focusInput", True)

    def closeKeyboard(self):
        _ayu.call_quiet("chat.focusInput", False)

    def getSendButton(self):
        return self

    def processSendingText(self, text, *args):
        import client_utils
        client_utils.send_text(self._owner.getDialogId() if self._owner is not None else client_utils.get_current_dialog_id(), text)
        return True


class _InputField(EditText):
    def __init__(self, owner):
        super().__init__(None)
        self._owner = owner
        self._follow()

    def _follow(self):
        self._text = self._owner.getFieldText() or ""
        self._draft = None

    def setText(self, text, *args):
        self._text = str(text or "")
        self._owner.setFieldText(self._text)


class _Computed:
    def __init__(self, get):
        self.get = get

    def __get__(self, one, owner=None):
        return self if one is None else self.get(one)


class ProfileActivity(_NativeScreen):
    _path = "org.telegram.ui.ProfileActivity"

    def getDialogId(self):
        return ChatActivity._dialog(self)

    getUserInfo = lambda self: phantom("org.telegram.messenger.MessagesController").getInstance().getUserFull(self.getDialogId())
    getCurrentChat = lambda self: phantom("org.telegram.messenger.MessagesController").getInstance().getChat(-self.getDialogId()) if self.getDialogId() < 0 else None

    @property
    def userId(self):
        return max(0, self.getDialogId())

    @property
    def chatId(self):
        return max(0, -self.getDialogId())

    def open(self):
        _ayu.call_quiet("chat.openPeer", str(self.getDialogId()), {"profile": True})

    rowCount = 0

    def _board(self):
        return self._scene.board if self._scene is not None else None

    @_ayu_java.hooked
    def updateRowsIds(self):
        if self._board() is not None:
            self._board().source.fill(self)

    @_ayu_java.hooked
    def updateListAnimated(self, *args):
        if self._board() is not None:
            self._board().source.changed()

    topicId = 0
    isTopic = False
    banFromGroup = 0
    botInfo = None
    currentEncryptedChat = None

    @_Computed
    def dialogId(self):
        return self.getDialogId()

    @_Computed
    def currentChat(self):
        return self.getCurrentChat()

    @_Computed
    def userInfo(self):
        return self.getUserInfo() if self.getDialogId() > 0 else None

    @_Computed
    def chatInfo(self):
        return phantom("org.telegram.messenger.MessagesController").getInstance().getChatFull(-self.getDialogId()) if self.getDialogId() < 0 else None

    @_Computed
    def isBot(self):
        import _ayu_tg
        return bool(getattr(_ayu_tg.user_of(self.getDialogId()), "bot", False)) if self.getDialogId() > 0 else False

    @_Computed
    def myProfile(self):
        return self.isMyProfile()

    @_ayu_java.hooked
    def processOnClickOrPress(self, *args):
        return False

    def isSettings(self):
        return False

    def isMyProfile(self):
        return self.getDialogId() == _ayu.state["me"]


class DialogsActivity(_NativeScreen):
    _path = "org.telegram.ui.DialogsActivity"
    folderId = 0
    initialDialogsType = 0
    onlySelect = False
    searchString = None

    def isMainDialogList(self):
        return True

    def isArchive(self):
        return False

    @_ayu_java.hooked
    def onItemClick(self, *args):
        return None

    def setDelegate(self, delegate):
        self._delegate = real(delegate)

    def open(self):
        import _ayu_tg

        def done(value, error=None):
            if value:
                keys = ArrayList([phantom("org.telegram.messenger.MessagesStorage").TopicKey(int(item), 0) for item in value])
                notify(self.__dict__.get("_delegate"), "didSelectDialogs", self, keys, None, False, True, 0, None)
        _ayu.call_async("chat.pickPeer", [{"multiple": True}], done)


class LaunchActivity(phantom("android.content.Context")):
    _path = "org.telegram.ui.LaunchActivity"
    RESULT_OK = -1
    RESULT_CANCELED = 0

    @staticmethod
    def getLastFragment():
        return last_fragment()

    getSafeLastFragment = getLastFragment

    def presentFragment(self, fragment, *args):
        present(fragment)

    def getActionBarLayout(self):
        return self

    def getParentActivity(self):
        return self

    def getView(self, *args):
        return self._decor()

    def getMainContainerFrameLayout(self):
        return self._decor()

    frameLayout = drawerLayoutContainer = property(getMainContainerFrameLayout)

    def _decor(self):
        import _ayu_live
        return _ayu_live.window().root if _ayu_live.enabled() else None

    def findViewById(self, value):
        root = self._decor()
        return root.findViewById(value) if root is not None else None

    def addContentView(self, view, params=None):
        root = self._decor()
        if root is None:
            _ayu.unsupported("LaunchActivity.addContentView")
        elif params is None:
            root.addView(view)
        else:
            root.addView(view, params)

    getLayersActionBarLayout = getActionBarLayout
    getRightActionBarLayout = getActionBarLayout

    def getFragmentStack(self):
        return ArrayList([last_fragment()])

    def isFinishing(self):
        return False

    isDestroyed = isFinishing
    isInPictureInPictureMode = isFinishing

    def getWindow(self):
        found = _ayu.state.get("window")
        if found is None:
            found = _ayu.state["window"] = phantom("android.view.Window")(self)
        return found

    def getWindowManager(self):
        return phantom("android.view.WindowManager")()

    def getCurrentFocus(self):
        return None

    def recreate(self):
        pass

    rebuildAllFragments = recreate
    finish = recreate
    overridePendingTransition = recreate
    setRequestedOrientation = recreate

    def requestPermissions(self, *args):
        pass

    def getIntent(self):
        return phantom("android.content.Intent")()

    def onNewIntent(self, intent, *args):
        phantom("android.content.Context").startActivity(self, intent)


LaunchActivity.instance = LaunchActivity()


_standing = threading.local()


class standing:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        self.before = getattr(_standing, "data", None)
        _standing.data = self.data if self.data is not None else self.before

    def __exit__(self, *args):
        _standing.data = self.before


def native_screen(kind, data):
    dialog, thread = int(data.get("dialogId") or 0), int(data.get("threadId") or 0)
    bundle = phantom("android.os.Bundle")()
    if dialog:
        bundle["dialog_id"] = dialog
        bundle["user_id" if dialog > 0 else "chat_id"] = abs(dialog)
    if thread:
        bundle["thread_id"] = thread
    if kind == "settings":
        return _ayu_java.build(phantom("org.telegram.ui.SettingsActivity"), bundle)
    return _ayu_java.build({"chat": ChatActivity, "profile": ProfileActivity, "dialogs": DialogsActivity}.get(kind, _HostFragment), bundle)


def last_fragment():
    given = getattr(_standing, "data", None)
    data = given if given is not None else _ayu.call_quiet("chat.current") or {}
    if data.get("screen"):
        import _ayu_live
        return _ayu_live.stages().scene(data).fragment
    kind = str(data.get("kind") or "")
    if not kind and given is None:
        dialog = int(_ayu.call_quiet("messages.currentDialog") or 0)
        kind, data = "chat" if dialog else "", {"dialogId": dialog}
    return native_screen(kind, data)


class _HostFragment(_NativeScreen):
    _path = "org.telegram.ui.ActionBar.BaseFragment"


class LayoutHelper(JavaObject):
    _path = "org.telegram.ui.Components.LayoutHelper"
    MATCH_PARENT = -1
    WRAP_CONTENT = -2

    @staticmethod
    def _size(value):
        value = float(real(value, -2))
        return int(value) if value in (-1, -2) else int(-(-value * DENSITY // 1))

    @staticmethod
    def _build(width, height, weight=0.0, gravity=0, margins=(0, 0, 0, 0)):
        params = LayoutParams(LayoutHelper._size(width), LayoutHelper._size(height))
        params.weight = float(weight)
        params.gravity = int(gravity)
        params.setMargins(*[float(value) * DENSITY for value in margins])
        return params

    @staticmethod
    def createFrame(width, height, gravity=0, *margins):
        return LayoutHelper._build(width, height, 0.0, gravity, margins if len(margins) == 4 else (0, 0, 0, 0))

    createFrameRelatively = createFrame

    @staticmethod
    def createFrameWrapContent(gravity=0, *margins):
        return LayoutHelper.createFrame(-2, -2, gravity, *margins)

    @staticmethod
    def createFrameMatchParent():
        return LayoutHelper._build(-1, -1)

    @staticmethod
    def createLinear(width, height, *args):
        values = list(args)
        weight = 0.0
        gravity = 0
        if len(values) in (4, 5, 6):
            margins = values[-4:]
            head = values[:-4]
        elif len(values) in (1, 2):
            margins = (0, 0, 0, 0)
            head = values
        else:
            margins = (0, 0, 0, 0)
            head = []
        if len(head) == 2:
            weight, gravity = float(head[0]), int(head[1])
        elif len(head) == 1:
            if isinstance(head[0], float):
                weight = head[0]
            else:
                gravity = int(head[0])
        return LayoutHelper._build(width, height, weight, gravity, margins)

    createLinearRelatively = createLinear

    @staticmethod
    def createScroll(width, height, gravity=0, *margins):
        return LayoutHelper.createFrame(width, height, gravity, *margins)

    @staticmethod
    def createRelative(width, height, *args):
        values = list(args)
        margins = (0, 0, 0, 0)
        if len(values) >= 4:
            margins, values = values[:4], values[4:]
        params = LayoutHelper._build(width, height, 0.0, 0, margins)
        if values:
            params.addRule(values[0])
        if len(values) >= 3:
            params.addRule(values[1], values[2])
        return params


class Gravity(JavaObject):
    _path = "android.view.Gravity"
    NO_GRAVITY = 0
    CENTER_HORIZONTAL = 1
    LEFT = 3
    RIGHT = 5
    FILL_HORIZONTAL = 7
    CENTER_VERTICAL = 16
    CENTER = 17
    TOP = 48
    BOTTOM = 80
    FILL = 119
    START = 8388611
    END = 8388613


class ThemeKey(int):
    def __new__(cls, name):
        value = 5381
        for char in name:
            value = (value * 33 + ord(char)) & 0x1fffffff
        out = int.__new__(cls, value)
        out.name = name
        return out


_RULES = (
    ("Selector", "selection"), ("Red", "destructive"), ("text_RedBold", "destructive"), ("Ripple", "selection"),
    ("windowBackgroundWhiteGrayText", "secondary"), ("windowBackgroundWhiteBlueText", "accent"), ("windowBackgroundWhiteBlueHeader", "accent"), ("windowBackgroundWhiteBlueButton", "accent"), ("windowBackgroundWhiteBlueIcon", "accent"), ("windowBackgroundWhiteGreenText", "positive"), ("windowBackgroundWhiteLinkText", "accent"), ("windowBackgroundWhiteHintText", "placeholder"), ("windowBackgroundWhiteInputField", "separator"), ("windowBackgroundWhiteBlackText", "text"), ("windowBackgroundWhiteValueText", "accent"), ("windowBackgroundWhiteGrayIcon", "icon"), ("windowBackgroundWhiteBlueText4", "accent"), ("windowBackgroundWhite", "background"), ("windowBackgroundGrayShadow", "separator"), ("windowBackgroundGray", "grouped"), ("divider", "separator"),
    ("dialogTextBlack", "text"), ("dialogTextGray", "secondary"), ("dialogTextHint", "placeholder"), ("dialogTextBlue", "accent"), ("dialogTextLink", "accent"), ("dialogButton", "accent"), ("dialogIcon", "icon"), ("dialogBackgroundGray", "grouped"), ("dialogBackground", "dialog"), ("dialogInputField", "separator"), ("dialogGrayLine", "separator"),
    ("featuredStickers_buttonText", "onAccent"), ("featuredStickers_addButton", "accent"), ("switchTrackChecked", "accent"), ("switchTrack", "separator"), ("switch2Track", "separator"), ("checkboxCheck", "onAccent"), ("checkbox", "accent"), ("radioBackgroundChecked", "accent"), ("radioBackground", "separator"),
    ("actionBarDefaultSubmenuItemIcon", "icon"), ("actionBarDefaultSubmenuItem", "text"), ("actionBarDefaultSubmenuBackground", "dialog"), ("actionBarDefaultTitle", "text"), ("actionBarDefaultSubtitle", "secondary"), ("actionBarDefaultIcon", "accent"), ("actionBarDefault", "bar"),
    ("chat_messageLink", "accent"), ("chat_messageText", "text"), ("chat_inBubble", "incoming"), ("chat_outBubble", "outgoing"), ("chat_messagePanelBackground", "bar"), ("chat_messagePanelText", "text"), ("chat_messagePanelHint", "placeholder"), ("chat_messagePanelIcons", "icon"), ("chats_menuItemText", "text"), ("chats_menuItemIcon", "icon"), ("chats_menuBackground", "background"), ("chats_actionBackground", "accent"), ("chats_actionIcon", "onAccent"), ("chats_name", "text"), ("chats_message", "secondary"), ("chats_date", "secondary"), ("undo_background", "toast"), ("undo", "onDark"), ("progressCircle", "accent"), ("player_", "accent"), ("avatar_background", "accent"), ("avatar_text", "onAccent"), ("listSelector", "selection"), ("fastScroll", "accent"), ("graySectionText", "secondary"), ("graySection", "grouped"), ("groupcreate", "accent"), ("chat_serviceBackground", "veil"), ("chat_service", "onDark"), ("chat_mediaTimeBackground", "veil"), ("chat_mediaTimeText", "onDark"), ("chat_mediaInfoText", "onDark"), ("chat_linkSelectBackground", "selection"), ("chat_textSelectBackground", "selection"), ("chat_botButtonText", "onDark"), ("TimeText", "secondary"), ("NameText", "accent"), ("Text", "text"), ("Icon", "icon"), ("Background", "background")
)
_FALLBACK = {"text": 0xff000000, "background": 0xffffffff, "grouped": 0xffefeff4, "secondary": 0xff8e8e93, "placeholder": 0xffc7c7cd, "accent": 0xff007aff, "onAccent": 0xffffffff, "destructive": 0xffff3b30, "positive": 0xff34c759, "separator": 0xffc8c7cc, "icon": 0xff8e8e93, "dialog": 0xffffffff, "bar": 0xfff7f7f7, "selection": 0x1f000000, "incoming": 0xffffffff, "outgoing": 0xffe1ffc7, "toast": 0xee1c1c1e, "onDark": 0xffffffff, "veil": 0x66000000}
_PAINTS = {
    "chat_msgTextPaint": (0, False, "chat_messageTextIn"), "chat_msgGameTextPaint": (14, False, "chat_messageTextIn"), "chat_msgBotButtonPaint": (15, True, "chat_botButtonText"),
    "chat_infoPaint": (12, False, "chat_inFileInfoText"), "chat_livePaint": (12, True, "chat_inTimeText"), "chat_docNamePaint": (15, True, "chat_inFileNameText"), "chat_locationTitlePaint": (15, True, "chat_messageTextIn"), "chat_locationAddressPaint": (13, False, "chat_inTimeText"),
    "chat_durationPaint": (12, False, "chat_mediaTimeText"), "chat_gamePaint": (13, True, "chat_mediaTimeText"), "chat_shipmentPaint": (13, False, "chat_mediaTimeText"), "chat_instantViewPaint": (13, True, "chat_inPreviewInstantNameText"),
    "chat_namePaint": (14, True, "chat_inForwardedNameText"), "chat_replyNamePaint": (14, True, "chat_inReplyNameText"), "chat_replyTextPaint": (14, False, "chat_messageTextIn"), "chat_forwardNamePaint": (14, False, "chat_inForwardedNameText"), "chat_adminPaint": (13, False, "chat_inTimeText"), "chat_timePaint": (12, False, "chat_inTimeText"),
    "chat_audioTimePaint": (12, False, "chat_inTimeText"), "chat_audioTitlePaint": (16, True, "chat_messageTextIn"), "chat_audioPerformerPaint": (15, False, "chat_messageTextIn"), "chat_botButtonPaint": (15, True, "chat_botButtonText"), "chat_contactNamePaint": (15, True, "chat_inContactNameText"), "chat_contactPhonePaint": (13, False, "chat_messageTextIn"),
    "chat_contextResult_titleTextPaint": (15, True, "windowBackgroundWhiteBlackText"), "chat_contextResult_descriptionTextPaint": (13, False, "windowBackgroundWhiteGrayText2"), "chat_actionTextPaint": (14, True, "chat_serviceText"), "chat_actionTextPaint2": (14, False, "chat_serviceText"),
    "dialogs_namePaint": (17, True, "chats_name", 2), "dialogs_nameEncryptedPaint": (17, True, "chats_name", 2), "dialogs_messagePaint": (16, False, "chats_message", 2), "dialogs_messagePrintingPaint": (16, False, "chats_actionBackground", 2), "dialogs_searchNamePaint": (16, True, "chats_name"), "dialogs_searchNameEncryptedPaint": (16, True, "chats_name"), "dialogs_messageNamePaint": (14, True, "windowBackgroundWhiteBlueText"),
    "dialogs_timePaint": (13, False, "chats_date"), "dialogs_countTextPaint": (13, True, "chats_actionIcon"), "dialogs_archiveTextPaint": (13, True, "chats_actionIcon"), "dialogs_archiveTextPaintSmall": (11, True, "chats_actionIcon"), "dialogs_tagTextPaint": (10, True, "chats_actionIcon"), "dialogs_onlinePaint": (15, False, "windowBackgroundWhiteBlueText"), "dialogs_offlinePaint": (15, False, "windowBackgroundWhiteGrayText"),
    "chat_msgTextPaintEmoji": ((81.6, 55.2, 40.8, 33.6, 26.4, 22.8), False, "chat_messageTextIn"), "chat_msgTextPaintOneEmoji": (81.6, False, "chat_messageTextIn"), "chat_msgTextPaintTwoEmoji": (55.2, False, "chat_messageTextIn"), "chat_msgTextPaintThreeEmoji": (40.8, False, "chat_messageTextIn")
}
_FILLS = {
    "dividerPaint": ("divider", 0), "dividerExtraPaint": ("divider", 0), "linkSelectionPaint": ("chat_linkSelectBackground", 0), "avatar_backgroundPaint": ("avatar_background", 0), "checkboxSquare_backgroundPaint": ("checkbox", 0), "checkboxSquare_checkPaint": ("checkboxCheck", 2),
    "dialogs_tabletSeletedPaint": ("chats_tabletSelectedOverlayRipple", 0), "dialogs_pinnedPaint": ("windowBackgroundGray", 0), "dialogs_countPaint": ("chats_actionBackground", 0), "dialogs_reactionsCountPaint": ("chats_actionBackground", 0), "dialogs_countGrayPaint": ("windowBackgroundWhiteGrayText", 0), "dialogs_errorPaint": ("text_RedBold", 0),
    "chat_docBackPaint": ("chat_inBubble", 0), "chat_deleteProgressPaint": ("chat_mediaTimeText", 0), "chat_botProgressPaint": ("chat_botButtonText", 2), "chat_urlPaint": ("chat_linkSelectBackground", 0), "chat_outUrlPaint": ("chat_linkSelectBackground", 0), "chat_textSearchSelectionPaint": ("chat_textSelectBackground", 0), "chat_replyLinePaint": ("windowBackgroundWhiteBlueText", 0), "chat_msgErrorPaint": ("text_RedBold", 0),
    "chat_statusPaint": ("windowBackgroundWhiteBlueText", 0), "chat_statusRecordPaint": ("windowBackgroundWhiteBlueText", 2), "chat_actionBackgroundPaint": ("chat_serviceBackground", 0), "chat_actionBackgroundSelectedPaint": ("chat_serviceBackground", 0), "chat_actionBackgroundGradientDarkenPaint": ("chat_serviceBackground", 0), "chat_timeBackgroundPaint": ("chat_mediaTimeBackground", 0), "chat_composeBackgroundPaint": ("chat_messagePanelBackground", 0), "chat_radialProgressPaint": ("chat_mediaTimeText", 3), "chat_radialProgress2Paint": ("windowBackgroundWhiteBlueText", 2)
}


def _written(size, bold, key, count=0):
    size = size or int(phantom("org.telegram.messenger.SharedConfig").fontSize) or 16
    if isinstance(size, tuple):
        return [_written(item, bold, key) for item in size]
    if count:
        return [_written(size, bold, key) for _ in range(count)]
    paint = art.TextPaint(1)
    paint.setTextSize(size * DENSITY)
    if bold:
        paint.setTypeface(art.Typeface.DEFAULT_BOLD)
    paint._key, paint._shade = key, paint.color
    return paint


def _filled(key, width):
    paint = art.Paint(1)
    if width:
        paint.setStyle(art.Paint.Style.STROKE)
        paint.setStrokeCap(art.Paint.Cap.ROUND)
        paint.setStrokeWidth(width * DENSITY)
    paint._key, paint._shade = key, paint.color
    return paint


def theme_paint(name):
    held = _ayu.current().state.setdefault("paints", {})
    found = held.get(name)
    if found is None:
        found = held[name] = _written(*_PAINTS[name]) if name in _PAINTS else _filled(*_FILLS[name]) if name in _FILLS else _written(14, "ame" in name or "itle" in name, name)
    for paint in found if isinstance(found, list) else [found]:
        if paint.color == paint._shade:
            paint.setColor(Theme.getColor(paint._key))
            paint._shade = paint.color
    return found


class _ThemeMeta(_ayu_java.JavaMeta):
    def __getattr__(cls, name):
        if name.startswith("key_"):
            value = ThemeKey(name[4:])
            setattr(cls, name, value)
            return value
        if "Paint" in name and name[:1].islower() and not name.startswith(("get", "set", "create")):
            return theme_paint(name)
        return super().__getattr__(name)


class Theme(JavaObject, metaclass=_ThemeMeta):
    _path = "org.telegram.ui.ActionBar.Theme"
    RIPPLE_MASK_ALL = 2
    RIPPLE_MASK_CIRCLE_20DP = 1
    AUTO_NIGHT_TYPE_NONE = 0
    _names = {}

    @staticmethod
    def getColor(key=0, *args):
        name = str(getattr(key, "name", "") or (key if isinstance(key, str) else ""))
        kind = Theme._names.get(name)
        if kind is None:
            kind = next((value for prefix, value in _RULES if prefix in name), "text")
            Theme._names[name] = kind
        colors = _ayu.theme()
        value = colors.get(kind)
        if value is None:
            value = _FALLBACK.get(kind, 0xff000000)
        value = int(value) & 0xffffffff
        return value - 4294967296 if value > 2147483647 else value

    getColorOrDefault = getColor
    getThemedColor = getColor

    @staticmethod
    def getThemePaint(key, *args):
        name = str(getattr(key, "name", "") or key)
        kinds = {"paintDivider": "dividerPaint", "paintChatActionBackground": "chat_actionBackgroundPaint", "paintChatActionBackgroundSelected": "chat_actionBackgroundSelectedPaint", "paintChatActionText": "chat_actionTextPaint", "paintChatActionText2": "chat_actionTextPaint2", "paintChatBotButton": "chat_botButtonPaint", "paintChatComposeBackground": "chat_composeBackgroundPaint", "paintChatTimeBackground": "chat_timeBackgroundPaint"}
        return theme_paint(kinds[name]) if name in kinds else None

    @staticmethod
    def hasThemeKey(*args):
        return True

    @staticmethod
    def isCurrentThemeDark():
        return bool(_ayu.theme().get("dark"))

    isCurrentThemeNight = isCurrentThemeDark

    @staticmethod
    def getActiveTheme():
        return ThemeInfo()

    getCurrentTheme = getActiveTheme
    getCurrentNightTheme = getActiveTheme

    @staticmethod
    def getAverageColor(first, second):
        first, second = int(first), int(second)
        found = sum(((first >> shift & 255) + (second >> shift & 255)) // 2 << shift for shift in (0, 8, 16)) | 255 << 24
        return found - (1 << 32)

    @staticmethod
    def multAlpha(color, alpha):
        color = int(color)
        return phantom("androidx.core.graphics.ColorUtils").setAlphaComponent(color, int((color >> 24 & 255) * float(alpha)))

    @staticmethod
    def blendOver(back, front):
        return phantom("androidx.core.graphics.ColorUtils").compositeColors(front, back)

    @staticmethod
    def _shape(color, radius=0.0, ripple=False):
        shape = phantom("android.graphics.drawable.GradientDrawable")()
        shape.setColor(color)
        shape.setCornerRadius(radius)
        return phantom("android.graphics.drawable.RippleDrawable")(None, shape) if ripple else shape

    @staticmethod
    def createRoundRectDrawable(radius, *args):
        return Theme._shape(args[-1], radius)

    @staticmethod
    def createSimpleSelectorRoundRectDrawable(radius, color=0, *args):
        return Theme._shape(color, radius, True)

    createSimpleSelectorDrawable = createSimpleSelectorRoundRectDrawable

    @staticmethod
    def createRadSelectorDrawable(color, *args):
        return Theme._shape(0, args[-1] * DENSITY if args else 0, True)

    @staticmethod
    def createSelectorDrawable(color, *args):
        return Theme._shape(0, 0, True)

    @staticmethod
    def createSimpleSelectorCircleDrawable(size, color=0, *args):
        return Theme._shape(color, size / 2, True)

    @staticmethod
    def createCircleDrawable(size, color=0, *args):
        return Theme._shape(color, size / 2)

    @staticmethod
    def getSelectorDrawable(*args):
        color = next((int(item) for item in args if isinstance(item, int) and not isinstance(item, bool)), 0)
        return Theme._shape(color if any(item is True for item in args) else 0, 0, True)

    @staticmethod
    def createRoundRectDrawableShadowed(radius, color, *args):
        return Theme._shape(color, radius)

    @staticmethod
    def getCachedWallpaper(*args):
        return None

    @staticmethod
    def createChatResources(*args):
        pass

    createDialogsResources = createChatResources
    createCommonResources = createChatResources
    applyTheme = createChatResources


class ThemeInfo(JavaObject):
    _path = "org.telegram.ui.ActionBar.Theme.ThemeInfo"
    currentAccentId = 0

    def isDark(self):
        return Theme.isCurrentThemeDark()

    def getName(self):
        return "Night" if self.isDark() else "Day"

    getKey = getName


Theme.ThemeInfo = ThemeInfo
Theme.ResourcesProvider = provide("org.telegram.ui.ActionBar.Theme.ResourcesProvider")


class AdaptiveRipple(JavaObject):
    _path = "org.telegram.ui.ActionBar.Theme.AdaptiveRipple"

    @staticmethod
    def filledRect(color, *args):
        return Theme._shape(color if not isinstance(color, ThemeKey) else Theme.getColor(color), max([float(item) for item in args] or [0]) * DENSITY, True)

    filledRectByKey = filledRect

    @staticmethod
    def rect(*args):
        return Theme._shape(0, 0, True)

    createRect = rect


Theme.AdaptiveRipple = AdaptiveRipple


class Toast(JavaObject):
    _path = "android.widget.Toast"
    LENGTH_SHORT = 0
    LENGTH_LONG = 1

    def __init__(self, context=None):
        self.text = ""

    @classmethod
    def makeText(cls, context, text, duration=0):
        toast = cls()
        toast.setText(text)
        return toast

    def setText(self, text):
        self.text = str(phantom("org.telegram.messenger.LocaleController").getString(text) if hasattr(text, "kind") else text)[:600]

    def setGravity(self, *args):
        pass

    setDuration = setGravity
    setView = setGravity
    cancel = setGravity

    def show(self):
        _ayu.call_quiet("ui.androidToast", self.text)


class Bulletin(JavaObject):
    _path = "org.telegram.ui.Components.Bulletin"
    DURATION_SHORT = 1500
    DURATION_LONG = 2750
    DURATION_PROLONG = 5000
    TYPE_ERROR = 1

    def __init__(self, text="", subtitle="", icon=None, button=None, action=None):
        self.text = text
        self.subtitle = subtitle
        self.icon = icon
        self.button = button
        self.action = action
        self.duration = 0
        self.hidden = None
        self.identifier = None

    def setDuration(self, value):
        self.duration = int(value)
        return self

    def setOnHideListener(self, listener):
        self.hidden = listener
        return self

    def show(self, *args):
        show_bulletin(self.text, self.subtitle, self.icon, self.button, self.action, self.duration)
        if self.hidden is not None:
            _ayu.later(run_callable, self.duration or 2750, self.hidden)
        return self

    def hide(self, *args):
        pass

    def isShowing(self):
        return False

    @staticmethod
    def hideVisible(*args):
        pass

    @staticmethod
    def make(*args):
        return Bulletin()

    @staticmethod
    def getVisibleBulletin():
        return None


def show_bulletin(text, subtitle="", icon=None, button=None, action=None, duration=0, closed=None):
    text = text_out(text)[0] or str(real(text, "") or "")
    subtitle = text_out(subtitle)[0]
    if not text and not subtitle:
        return
    options = {"text": text, "subtitle": subtitle, "icon": str(getattr(icon, "name", icon if isinstance(icon, str) else "") or ""), "duration": int(duration or 0)}
    if button is not None and action is not None:
        options["button"] = str(button)

    def done(value, error=None):
        run_callable(action if value else closed)
    if _ayu.host().get("bulletin"):
        _ayu.call_async("ui.bulletin", [options], done if action is not None or closed is not None else None)
    elif action is not None and button is not None:
        _ayu.call_async("ui.dialog", [{"title": "", "text": text + ("\n" + subtitle if subtitle else ""), "buttons": [str(button)], "cancel": True}], lambda value, error=None: done(value is not None and value >= 0))
    else:
        _ayu.call_quiet("ui.toast", text + ("\n" + subtitle if subtitle else ""))


class BulletinFactory(JavaObject):
    _path = "org.telegram.ui.Components.BulletinFactory"

    @staticmethod
    def of(*args):
        return BulletinFactory()

    @staticmethod
    def getGlobal():
        return BulletinFactory()

    @staticmethod
    def canShowBulletin(*args):
        return True

    def createSimpleBulletin(self, icon=0, *args):
        texts = [item for item in args if isinstance(item, str) or implements(item, "describe")]
        actions = [item for item in args if item is not None and not isinstance(item, (str, int, float)) and not implements(item, "describe")]
        title = texts[0] if texts else ""
        if actions and len(texts) > 1:
            return Bulletin(title, texts[1] if len(texts) > 2 else "", icon, texts[-1], actions[-1])
        return Bulletin(title, texts[1] if len(texts) > 1 else "", icon)

    createSimpleMultiBulletin = createSimpleBulletin

    def createErrorBulletin(self, text, *args):
        return Bulletin(text, "", "error")

    def createErrorBulletinSubtitle(self, text, subtitle, *args):
        return Bulletin(text, subtitle, "error")

    def createSuccessBulletin(self, text, *args):
        return Bulletin(text, "", "contact_check")

    def createCopyBulletin(self, text, *args):
        return Bulletin(text, "", "copy")

    def createCopyLinkBulletin(self, *args):
        return Bulletin(phantom("org.telegram.messenger.LocaleController").getString("LinkCopied"), "", "voip_invite")

    def createUndoBulletin(self, text, *args):
        actions = [item for item in args if item is not None and not isinstance(item, (str, int, bool)) and not implements(item, "describe")]
        result = Bulletin(text, "", "undo", "Undo", actions[0] if actions else None)
        if len(actions) > 1:
            result.setOnHideListener(actions[1])
        return result

    createCaptionLimitBulletin = createErrorBulletin


setattr(BulletinFactory, "global", staticmethod(BulletinFactory.getGlobal))
BulletinFactory.global_ = staticmethod(BulletinFactory.getGlobal)


class ItemOptions(JavaObject):
    _path = "org.telegram.ui.Components.ItemOptions"

    def __init__(self, *args):
        self.entries = []
        self.heading = ""
        self.closed = None

    @staticmethod
    def makeOptions(*args):
        return ItemOptions()

    def add(self, *args):
        text = next((item for item in args if isinstance(item, str) or implements(item, "describe")), "")
        icon = next((item for item in args if isinstance(item, int) and not isinstance(item, bool)), None)
        action = next((item for item in reversed(args) if item is not None and not isinstance(item, (int, str)) and not implements(item, "describe")), None)
        self.entries.append([str(text), icon, action, args[1] is True if len(args) > 1 and isinstance(args[1], bool) else False])
        return self

    def addIf(self, condition, *args):
        return self.add(*args) if condition else self

    def addChecked(self, checked, text, action):
        return self.add(("\u2713 " if checked else "") + str(text), action)

    def _same(self, *args):
        return self

    def addText(self, text, *args):
        self.heading = str(text)
        return self

    def setOnDismiss(self, action):
        self.closed = action
        return self

    addGap = _same
    addView = _same
    setGravity = _same
    setDrawScrim = _same
    setMinWidth = _same
    setDimAlpha = _same
    setBlur = _same
    translate = _same
    addProfile = _same

    def getItemsCount(self):
        return len(self.entries)

    def dismiss(self):
        pass

    def isShown(self):
        return False

    def show(self):
        entries = [item for item in self.entries if item[2] is not None]
        if not entries:
            return self

        def done(value, error=None):
            if isinstance(value, int) and 0 <= value < len(entries):
                run_callable(entries[value][2])
            run_callable(self.closed)
        _ayu.call_async("ui.dialog", [{"title": "", "text": self.heading, "buttons": [item[0][:120] for item in entries], "destructive": [index for index, item in enumerate(entries) if item[3]], "cancel": True, "sheet": True, "icons": [str(getattr(item[1], "name", "") or "") for item in entries]}], done)
        return self


class AlertsCreator(JavaObject):
    _path = "org.telegram.ui.Components.AlertsCreator"

    @staticmethod
    def createSimpleAlert(context, title=None, text=None, *args):
        dialog = Dialog(context)
        if text is None:
            title, text = "AyuGram", title
        dialog.set_title(title)
        dialog.set_message(text)
        dialog.set_positive_button("OK", None)
        return dialog

    @staticmethod
    def showSimpleAlert(fragment, title=None, text=None, *args):
        return AlertsCreator.createSimpleAlert(None, title, text).show()

    @staticmethod
    def showSimpleToast(fragment, text):
        _ayu.call_quiet("ui.toast", str(text))

    @staticmethod
    def showOpenUrlAlert(fragment, url, *args):
        _ayu.call_quiet("chat.openURL", str(url))

    @staticmethod
    def processError(account, error, *args):
        _ayu.call_quiet("ui.toast", str(getattr(error, "text", error)))
        return None


def rows(view):
    pending = [(view, None)]
    seen = set()
    result = []
    while pending and len(seen) < 96:
        item, group = pending.pop()
        if not isinstance(item, View) or not item.visible or id(item) in seen:
            continue
        seen.add(id(item))
        text = item.text or item.description
        if item.detail:
            text = (text + " \u00b7 " + item.detail) if text else item.detail
        if isinstance(item, EditText):
            text = item.hint or item.description or "\u270e"
        elif isinstance(item, Toggle):
            text = ("\u2713 " if item.checked else "\u25cb ") + (text or item.hint)
        if item.enabled and (item.click is not None or isinstance(item, (EditText, Toggle))):
            group = len(result)
            result.append((text[:120], item))
        elif text and group is not None:
            previous, action = result[group]
            result[group] = ((previous + " " + text).strip()[:120], action)
        elif text:
            result.append((text[:1000], None))
        pending.extend((child, group) for child in reversed(item._children[:64]))
    return [(label, item) for label, item in result if label.strip()]


Layout = ViewGroup


class KeyEvent(JavaObject):
    _path = "android.view.KeyEvent"
    ACTION_DOWN = 0
    ACTION_UP = 1
    KEYCODE_BACK = 4
    KEYCODE_ENTER = 66
    KEYCODE_DEL = 67


class EditorInfo(JavaObject):
    _path = "android.view.inputmethod.EditorInfo"
    IME_ACTION_NONE = 1
    IME_ACTION_GO = 2
    IME_ACTION_SEARCH = 3
    IME_ACTION_SEND = 4
    IME_ACTION_NEXT = 5
    IME_ACTION_DONE = 6
    IME_FLAG_NO_EXTRACT_UI = 268435456
    IME_FLAG_NO_ENTER_ACTION = 1073741824


class HapticConstants(JavaObject):
    _path = "android.view.HapticFeedbackConstants"
    LONG_PRESS = 0
    VIRTUAL_KEY = 1
    KEYBOARD_TAP = 3
    CLOCK_TICK = 4
    TEXT_HANDLE_MOVE = 9
    FLAG_IGNORE_GLOBAL_SETTING = 2


class Manager(JavaObject):
    _path = "androidx.recyclerview.widget.LinearLayoutManager"
    VERTICAL = 1
    HORIZONTAL = 0
    _list = None

    def __init__(self, context=None, *args):
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        self.orientation = numbers[0] if numbers else 1
        self.columns = 0

    def _apply(self):
        if self._list is not None:
            self._list.setLayoutManager(self)

    def setOrientation(self, value):
        self.orientation = int(value)
        self._apply()

    def getOrientation(self):
        return self.orientation

    def scrollToPosition(self, position):
        if self._list is not None:
            self._list.scrollToPosition(position)

    def scrollToPositionWithOffset(self, position, offset, *args):
        if self._list is not None:
            self._list._seek(position, False, int(offset))

    def smoothScrollToPosition(self, *args):
        numbers = [item for item in args if isinstance(item, int)]
        if self._list is not None and numbers:
            self._list.smoothScrollToPosition(numbers[-1])

    def startSmoothScroll(self, scroller):
        if self._list is not None:
            self._list.smoothScrollToPosition(getattr(scroller, "_target", 0))

    def findFirstVisibleItemPosition(self):
        return self._list._seen()[0] if self._list is not None else -1

    def findLastVisibleItemPosition(self):
        return self._list._seen()[1] if self._list is not None else -1

    def findFirstCompletelyVisibleItemPosition(self):
        return self._list._seen(True)[0] if self._list is not None else -1

    def findLastCompletelyVisibleItemPosition(self):
        return self._list._seen(True)[1] if self._list is not None else -1

    def getItemCount(self):
        return len(self._list._children) if self._list is not None else 0

    getChildCount = getItemCount

    def getChildAt(self, index):
        return self._list.getChildAt(index) if self._list is not None else None

    findViewByPosition = getChildAt

    def getPosition(self, view):
        return self._list.indexOfChild(view) if self._list is not None else -1

    def canScrollVertically(self):
        return self.orientation == 1

    def canScrollHorizontally(self):
        return self.orientation == 0

    def supportsPredictiveItemAnimations(self):
        return False

    def _idle(self, *args):
        pass

    setReverseLayout = _idle
    setStackFromEnd = _idle
    setInitialPrefetchItemCount = _idle
    setItemPrefetchEnabled = _idle
    setRecycleChildrenOnDetach = _idle
    requestLayout = _idle


class GridManager(Manager):
    _path = "androidx.recyclerview.widget.GridLayoutManager"
    _sizes = None

    def __init__(self, context=None, columns=1, orientation=1, *args):
        super().__init__(context, int(real(orientation, 1)))
        self.columns = int(columns)

    def setSpanCount(self, value):
        self.columns = int(value)
        self._apply()

    def getSpanCount(self):
        return self.columns

    def setSpanSizeLookup(self, value):
        self._sizes = real(value)
        self._apply()

    def getSpanSizeLookup(self):
        return self._sizes


class StaggeredManager(GridManager):
    _path = "androidx.recyclerview.widget.StaggeredGridLayoutManager"

    def __init__(self, columns=1, orientation=1, *args):
        super().__init__(None, columns, orientation)


class SpanSizes(JavaObject):
    _path = "androidx.recyclerview.widget.GridLayoutManager.SpanSizeLookup"

    def getSpanSize(self, position):
        return 1

    def setSpanIndexCacheEnabled(self, value):
        pass


class ScrollWatcher(JavaObject):
    _path = "androidx.recyclerview.widget.RecyclerView.OnScrollListener"

    def onScrolled(self, view, x, y):
        pass

    def onScrollStateChanged(self, view, state):
        pass


class ItemDecoration(JavaObject):
    _path = "androidx.recyclerview.widget.RecyclerView.ItemDecoration"

    def getItemOffsets(self, room, view, parent, state=None):
        room.set(0, 0, 0, 0)

    def onDraw(self, canvas, parent, state=None):
        pass

    onDrawOver = onDraw


class SmoothScroller(JavaObject):
    _path = "androidx.recyclerview.widget.LinearSmoothScroller"
    SNAP_TO_START = -1
    SNAP_TO_END = 1
    SNAP_TO_ANY = 0
    _target = 0

    def __init__(self, *args):
        pass

    def setTargetPosition(self, value):
        self._target = int(value)

    def getTargetPosition(self):
        return self._target


ListView.Adapter = Adapter
ListView.ViewHolder = ViewHolder
ListView.Holder = ViewHolder
ListView.SelectionAdapter = Adapter
ListView.OnItemClickListener = provide("org.telegram.ui.Components.RecyclerListView.OnItemClickListener")
ListView.OnScrollListener = ScrollWatcher
ListView.ItemDecoration = ItemDecoration
ListView.LayoutManager = Manager
GridManager.SpanSizeLookup = SpanSizes
View.OnClickListener = provide("android.view.View.OnClickListener")
View.OnLongClickListener = provide("android.view.View.OnLongClickListener")
View.OnTouchListener = provide("android.view.View.OnTouchListener")
View.MeasureSpec = provide("android.view.View.MeasureSpec", UNSPECIFIED=0, EXACTLY=EXACTLY, AT_MOST=AT_MOST, makeMeasureSpec=staticmethod(_spec), makeSafeMeasureSpec=staticmethod(_spec), getSize=staticmethod(_spec_size), getMode=staticmethod(_spec_mode))
for _owner in (ViewGroup, FrameLayout, LinearLayout, RelativeLayout, ScrollView, ListView, RadioGroup):
    _owner.LayoutParams = LayoutParams

for _class in (View, ViewGroup, LayoutParams, FrameLayout, RelativeLayout, LinearLayout, ScrollView, HorizontalScrollView, TextView, Button, EditText, ImageView, ImageButton, Switch, CheckBox, RadioButton, RadioGroup, SeekBar, SeekBarView, ProgressBar, LineProgress, Space, SettingsCell, TextCell, DetailCell, CheckCell, HeaderCell, InfoCell, ShadowCell, RadioCell, ButtonWithCounter, Adapter, ViewHolder, ArrayAdapter, UItem, UItemFactory, UniversalList, _UniversalAdapter, Dialog, BottomSheet, ActionBar, ActionBarItem, Fragment, ChatActivity, EnterView, ProfileActivity, DialogsActivity, LaunchActivity, LayoutHelper, Gravity, Theme, ThemeInfo, AdaptiveRipple, Toast, Bulletin, BulletinFactory, ItemOptions, AlertsCreator, KeyEvent, EditorInfo, HapticConstants, Manager, GridManager, StaggeredManager, SpanSizes, ScrollWatcher, ItemDecoration, SmoothScroller):
    register({_class._path: _class})

register({
    "android.app.Activity": LaunchActivity,
    "android.app.Dialog": Dialog,
    "android.app.AlertDialog": Dialog,
    "android.app.AlertDialog.Builder": Dialog,
    "androidx.appcompat.app.AlertDialog": Dialog,
    "androidx.appcompat.app.AlertDialog.Builder": Dialog,
    "org.telegram.ui.ActionBar.AlertDialog.Builder": Dialog,
    "org.telegram.ui.ActionBar.BottomSheet.Builder": BottomSheet,
    "org.telegram.ui.Components.BottomSheet": BottomSheet,
    "org.telegram.ui.ActionBar.ActionBarMenu": ActionBar,
    "org.telegram.ui.ActionBar.SimpleTextView": TextView,
    "org.telegram.ui.ActionBar.Theme.ResourcesProvider": Theme.ResourcesProvider,
    "android.view.ViewGroup.MarginLayoutParams": LayoutParams,
    "android.widget.LinearLayout.LayoutParams": LayoutParams,
    "android.widget.FrameLayout.LayoutParams": LayoutParams,
    "android.widget.RelativeLayout.LayoutParams": LayoutParams,
    "android.widget.ScrollView.LayoutParams": LayoutParams,
    "android.widget.ListView": ListView,
    "android.widget.GridView": ListView,
    "android.widget.AbsListView": ListView,
    "android.widget.AdapterView": ListView,
    "android.widget.BaseAdapter": Adapter,
    "android.widget.ToggleButton": CheckBox,
    "android.widget.CompoundButton": Toggle,
    "android.widget.AutoCompleteTextView": EditText,
    "androidx.appcompat.widget.AppCompatTextView": TextView,
    "androidx.appcompat.widget.AppCompatEditText": EditText,
    "androidx.core.widget.NestedScrollView": ScrollView,
    "androidx.recyclerview.widget.RecyclerView": ListView,
    "org.telegram.ui.Components.RecyclerListView": ListView,
    "org.telegram.ui.Components.RecyclerListView.SelectionAdapter": Adapter,
    "org.telegram.ui.Components.RecyclerListView.Holder": ViewHolder,
    "org.telegram.ui.Components.EditTextBoldCursor": EditText,
    "org.telegram.ui.Components.EditTextCaption": EditText,
    "org.telegram.ui.Components.EditTextEmoji": EditText,
    "org.telegram.ui.Components.EditTextEffects": EditText,
    "org.telegram.ui.Components.OutlineEditText": EditText,
    "org.telegram.ui.Components.Switch": Switch,
    "org.telegram.ui.Components.CheckBox2": CheckBox,
    "org.telegram.ui.Components.CheckBoxSquare": CheckBox,
    "org.telegram.ui.Components.RadioButton": RadioButton,
    "org.telegram.ui.Components.BackupImageView": ImageView,
    "org.telegram.ui.Components.RLottieImageView": ImageView,
    "org.telegram.ui.Components.StickerImageView": ImageView,
    "org.telegram.ui.Components.RadialProgressView": ProgressBar,
    "org.telegram.ui.Components.AnimatedEmojiSpan.TextViewEmojis": TextView,
    "org.telegram.ui.Components.TextViewSwitcher": TextView,
    "org.telegram.ui.Components.SizeNotifierFrameLayout": FrameLayout,
    "org.telegram.ui.Components.spoilers.SpoilersTextView": TextView,
    "org.telegram.ui.Cells.TextDetailCell": DetailCell,
    "org.telegram.ui.Cells.TextDetailSettingsCell": DetailCell,
    "org.telegram.ui.Cells.NotificationsCheckCell": CheckCell,
    "org.telegram.ui.Cells.CheckBoxCell": CheckCell,
    "org.telegram.ui.Cells.GraySectionCell": HeaderCell,
    "org.telegram.ui.Cells.DividerCell": ShadowCell,
    "org.telegram.ui.Cells.ShadowSectionCell": ShadowCell,
    "org.telegram.ui.ActionBar.BaseFragment": Fragment,
    "com.exteragram.messenger.plugins.ui.components.templates.UniversalFragment": Fragment
})


import _ayu_widgets
import _ayu_views
import _ayu_cells
import _ayu_uimore


def install():
    pass
