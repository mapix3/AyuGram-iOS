import weakref
import _ayu
import _ayu_java
from _ayu_java import JavaObject, ArrayList, is_phantom, java_enum, notify, phantom, provide, real, register, run_callable
from _ayu_graphics import DENSITY, Bitmap, BitmapFactory, Canvas, Color, ColorFilter, ColorUtils, DashPathEffect, LinearGradient, Paint, Path, PixelFormat, PorterDuff, PorterDuffColorFilter, RadialGradient, Recorder, Rect, RectF, BitmapShader, Shader, SweepGradient, filtered, signed

ENGINE = "_ayu_drawables"
STATES = {"state_focused": 16842908, "state_window_focused": 16842909, "state_enabled": 16842910, "state_checkable": 16842911, "state_checked": 16842912, "state_selected": 16842913, "state_active": 16842914, "state_pressed": 16842919, "state_activated": 16843518, "state_hovered": 16843623, "state_empty": 16842921, "state_expanded": 16842920, "state_first": 16842916, "state_last": 16842918, "state_middle": 16842917, "state_single": 16842915, "colorAccent": 16843829, "colorPrimary": 16843827, "selectableItemBackground": 16843534, "selectableItemBackgroundBorderless": 16843868, "textColorPrimary": 16842806, "windowBackground": 16842836}


class StateSet(JavaObject):
    _path = "android.util.StateSet"
    WILD_CARD = ArrayList()
    NOTHING = ArrayList([0])

    @staticmethod
    def isWildCard(spec):
        return not spec

    @staticmethod
    def stateSetMatches(spec, state):
        state = [state] if isinstance(state, int) else list(state or ())
        return _fits(spec, state)


def _fits(spec, state):
    for value in spec or ():
        value = int(real(value, 0) or 0)
        if value > 0 and value not in state or value < 0 and -value in state:
            return False
    return True


class ColorStateList(JavaObject):
    _path = "android.content.res.ColorStateList"

    def __init__(self, states=None, colors=None):
        self.states = [list(item or ()) for item in states] if states else [[]]
        self.colors = [int(value) for value in colors] if colors else [0]
        self.color = next((color for spec, color in zip(self.states, self.colors) if not spec), self.colors[0])

    @staticmethod
    def valueOf(color):
        return ColorStateList(None, [color])

    def getDefaultColor(self):
        return self.color

    def getColorForState(self, state, default=0):
        return next((color for spec, color in zip(self.states, self.colors) if _fits(spec, list(state or ()))), default)

    def isStateful(self):
        return any(self.states)

    def isOpaque(self):
        return all(color >> 24 & 255 == 255 for color in self.colors)

    def withAlpha(self, alpha):
        return ColorStateList(self.states, [ColorUtils.setAlphaComponent(color, int(alpha)) for color in self.colors])


def single(color):
    if isinstance(color, ColorStateList):
        return color.color
    return int(color or 0) if not isinstance(color, Color) else color.value


def overridden(value, name):
    found = next((item.__dict__[name] for item in type(value).__mro__ if name in item.__dict__), None)
    found = getattr(found, "__func__", found)
    return found is not None and not str(getattr(found, "__module__", "")).startswith("_ayu_")


class Drawable(JavaObject):
    _path = "android.graphics.drawable.Drawable"
    _alpha = 255
    _tint = None
    _tint_mode = None
    _filter = None
    _owner = None
    _states = ()
    _level = 0
    _shown = True
    _padding = None
    reference = None

    def __init__(self, *args):
        pass

    @property
    def tint(self):
        if isinstance(self._filter, PorterDuffColorFilter):
            return self._filter.color
        return self._tint

    def _paint_filter(self):
        if self._filter is not None:
            return self._filter
        return PorterDuffColorFilter(self._tint, self._tint_mode or PorterDuff.Mode.SRC_IN) if self._tint is not None else None

    def _shade(self, color):
        color = filtered(single(color), self._paint_filter())
        return color if self._alpha >= 255 else signed((color & 0xffffff) | (color >> 24 & 255) * self._alpha // 255 << 24)

    def describe(self):
        return None

    def mutate(self):
        return self

    getCurrent = mutate

    def setColorFilter(self, value=None, mode=None):
        value = real(value)
        if isinstance(value, ColorFilter) or value is None:
            self._filter = value
        elif isinstance(value, int):
            self._filter = PorterDuffColorFilter(value, mode)
        self.invalidateSelf()

    def getColorFilter(self):
        return self._filter

    def clearColorFilter(self):
        self.setColorFilter(None)

    def setTint(self, value):
        self._tint = single(value)
        self.invalidateSelf()

    def setTintList(self, value):
        self._tint = single(value) if real(value) is not None else None
        self.invalidateSelf()

    def setTintMode(self, value):
        self._tint_mode = value
        self.invalidateSelf()

    setTintBlendMode = setTintMode

    @property
    def bounds(self):
        return self.__dict__.setdefault("_bounds", Rect())

    def setBounds(self, *args):
        before = Rect(self.bounds)
        self.bounds.set(*args)
        if before != self.bounds:
            self.onBoundsChange(self.bounds)

    def getBounds(self):
        return self.bounds

    def copyBounds(self, target=None):
        if target is None:
            return Rect(self.bounds)
        target.set(self.bounds)

    def getDirtyBounds(self):
        return self.bounds

    def onBoundsChange(self, bounds):
        pass

    def setAlpha(self, value):
        self._alpha = max(0, min(255, int(value)))
        self.invalidateSelf()

    def getAlpha(self):
        return self._alpha

    def getOpacity(self):
        return PixelFormat.TRANSLUCENT

    @staticmethod
    def resolveOpacity(first, second):
        return min(int(first), int(second)) if first and second else 0

    def getIntrinsicWidth(self):
        return -1

    def getIntrinsicHeight(self):
        return -1

    def getMinimumWidth(self):
        return max(0, self.getIntrinsicWidth())

    def getMinimumHeight(self):
        return max(0, self.getIntrinsicHeight())

    def getPadding(self, target):
        target.set(*(self._padding or (0, 0, 0, 0)))
        return bool(self._padding and any(self._padding))

    def setCallback(self, value):
        self._owner = weakref.ref(value) if real(value) is not None else None

    def getCallback(self):
        return self._owner() if self._owner is not None else None

    def invalidateSelf(self):
        owner = self.getCallback()
        if owner is not None:
            notify(owner, "invalidateDrawable", self)

    def scheduleSelf(self, task, when):
        now = phantom("android.os.SystemClock").uptimeMillis()
        _ayu.later(run_callable, max(0, int(when) - now), task)

    def unscheduleSelf(self, task):
        phantom("org.telegram.messenger.AndroidUtilities").cancelRunOnUIThread(task)

    def setState(self, value):
        value = tuple(value or ())
        if value == self._states:
            return False
        self._states = value
        changed = bool(self.onStateChange(list(value)))
        if changed:
            self.invalidateSelf()
        return changed

    def getState(self):
        return ArrayList(self._states)

    def isStateful(self):
        return False

    def onStateChange(self, state):
        return False

    def setLevel(self, value):
        if self._level == int(value):
            return False
        self._level = int(value)
        return bool(self.onLevelChange(self._level))

    def getLevel(self):
        return self._level

    def onLevelChange(self, level):
        return False

    def setVisible(self, value, *args):
        changed = self._shown != bool(value)
        self._shown = bool(value)
        return changed

    def isVisible(self):
        return self._shown

    def getOutline(self, outline):
        outline.setRect(self.bounds)

    def getConstantState(self):
        return self

    def newDrawable(self, *args):
        return self

    def _skip(self, *args):
        pass

    jumpToCurrentState = _skip
    setHotspot = _skip
    setHotspotBounds = _skip
    setDither = _skip
    setFilterBitmap = _skip
    setAutoMirrored = _skip
    setChangingConfigurations = _skip
    setLayoutDirection = _skip
    inflate = _skip
    applyTheme = _skip

    def draw(self, canvas):
        pass

    @staticmethod
    def createFromPath(path):
        bitmap = BitmapFactory.decodeFile(path)
        return BitmapDrawable(bitmap) if bitmap is not None else None

    @staticmethod
    def createFromStream(stream, *args):
        bitmap = BitmapFactory.decodeStream(stream)
        return BitmapDrawable(bitmap) if bitmap is not None else None

    def _brush(self, color=None):
        paint = Paint(Paint.ANTI_ALIAS_FLAG)
        if color is None:
            paint.setAlpha(self._alpha)
            paint.filter = self._paint_filter()
        else:
            paint.color = self._shade(color)
        return paint


Drawable.Callback = provide("android.graphics.drawable.Drawable.Callback")
Drawable.ConstantState = Drawable


class ColorDrawable(Drawable):
    _path = "android.graphics.drawable.ColorDrawable"

    def __init__(self, color=0, *args):
        self.color = single(color)

    def setColor(self, color):
        self.color = single(color)
        self.invalidateSelf()

    def getColor(self):
        return self.color

    def describe(self):
        return {"color": self._shade(self.color)}

    def draw(self, canvas):
        canvas.drawRect(self.bounds, self._brush(self.color))


class GradientDrawable(Drawable):
    _path = "android.graphics.drawable.GradientDrawable"
    RECTANGLE = 0
    OVAL = 1
    LINE = 2
    RING = 3
    LINEAR_GRADIENT = 0
    RADIAL_GRADIENT = 1
    SWEEP_GRADIENT = 2

    def __init__(self, orientation=None, colors=None, *args):
        self.orientation = real(orientation)
        self.colors = [single(value) for value in colors] if colors else None
        self.offsets = None
        self.color = None
        self.radius = 0.0
        self.radii = None
        self.stroke = None
        self.dash = None
        self.shape = 0
        self.kind = 0
        self.reach = 0.5
        self.center = (0.5, 0.5)
        self.size = (-1, -1)

    def setColor(self, color):
        self.color = single(color)
        self.invalidateSelf()

    def getColor(self):
        return ColorStateList.valueOf(self.color or 0)

    def setColors(self, colors, offsets=None):
        self.colors = [single(value) for value in colors] if colors else None
        self.offsets = [float(value) for value in offsets] if offsets else None
        self.invalidateSelf()

    def getColors(self):
        return ArrayList(self.colors) if self.colors else None

    def setOrientation(self, value):
        self.orientation = value
        self.invalidateSelf()

    def getOrientation(self):
        return self.orientation or GradientDrawable.Orientation.TOP_BOTTOM

    def setCornerRadius(self, value):
        self.radius, self.radii = float(value), None
        self.invalidateSelf()

    def getCornerRadius(self):
        return self.radius

    def setCornerRadii(self, values):
        self.radii = [float(value) for value in values] if values else None
        self.invalidateSelf()

    def getCornerRadii(self):
        return ArrayList(self.radii) if self.radii else None

    def setStroke(self, width, color, dash=0.0, gap=0.0):
        self.stroke = [int(width), single(color)] if int(width) > 0 else None
        self.dash = (float(dash), float(gap)) if dash and gap else None
        self.invalidateSelf()

    def setShape(self, value):
        self.shape = int(value)
        self.invalidateSelf()

    def getShape(self):
        return self.shape

    def setSize(self, width, height):
        self.size = (int(width), int(height))

    def getIntrinsicWidth(self):
        return self.size[0]

    def getIntrinsicHeight(self):
        return self.size[1]

    def setGradientType(self, value):
        self.kind = int(value)
        self.invalidateSelf()

    def getGradientType(self):
        return self.kind

    def setGradientRadius(self, value):
        self.reach = float(value)
        self.invalidateSelf()

    def getGradientRadius(self):
        return self.reach

    def setGradientCenter(self, x, y):
        self.center = (float(x), float(y))
        self.invalidateSelf()

    def setPadding(self, left, top, right, bottom):
        self._padding = (int(left), int(top), int(right), int(bottom))

    def setUseLevel(self, *args):
        pass

    setInnerRadius = setUseLevel
    setThickness = setUseLevel
    setInnerRadiusRatio = setUseLevel
    setThicknessRatio = setUseLevel

    def describe(self):
        if self.dash or self.shape > 1 or self.colors and (self.kind or self.offsets or len(self.colors) < 2):
            return None
        out = {"color": self._shade(self.color or 0), "radius": round(self.radius / DENSITY, 3)}
        if self.radii:
            out["radii"] = [round(value / DENSITY, 3) for value in self.radii]
        if self.colors:
            out["colors"] = [self._shade(value) for value in self.colors]
            out["direction"] = str(self.orientation or "TOP_BOTTOM")
        if self.stroke:
            out["stroke"] = [round(self.stroke[0] / DENSITY, 3), self._shade(self.stroke[1])]
        if self.shape == 1:
            out["oval"] = True
        return out

    def _shader(self, box):
        colors = [self._shade(value) for value in self.colors]
        if len(colors) < 2:
            colors = colors * 2
        x, y = box.left + box.width() * self.center[0], box.top + box.height() * self.center[1]
        if self.kind == 1:
            return RadialGradient(x, y, max(0.01, self.reach if self.reach > 1 else self.reach * min(box.width(), box.height())), colors, self.offsets, None)
        if self.kind == 2:
            return SweepGradient(x, y, colors, self.offsets)
        name = str(self.orientation or "TOP_BOTTOM")
        ends = {"TOP_BOTTOM": (0, 0, 0, 1), "TR_BL": (1, 0, 0, 1), "RIGHT_LEFT": (1, 0, 0, 0), "BR_TL": (1, 1, 0, 0), "BOTTOM_TOP": (0, 1, 0, 0), "BL_TR": (0, 1, 1, 0), "LEFT_RIGHT": (0, 0, 1, 0), "TL_BR": (0, 0, 1, 1)}[name]
        return LinearGradient(*[(box.left, box.top)[index % 2] + (box.width(), box.height())[index % 2] * share for index, share in enumerate(ends)], colors, self.offsets, None)

    def draw(self, canvas):
        box = RectF(self.bounds)
        half = self.stroke[0] / 2 if self.stroke else 0.0
        if half:
            box.inset(half, half)
        if box.isEmpty() and self.shape != 2:
            return

        def shape(paint):
            if self.shape == 1:
                canvas.drawOval(box, paint)
            elif self.shape == 2:
                canvas.drawLine(box.left, box.centerY(), box.right, box.centerY(), paint)
            elif self.radii:
                path = Path()
                path.addRoundRect(box, self.radii, Path.Direction.CW)
                canvas.drawPath(path, paint)
            elif self.radius:
                radius = min(self.radius, box.width() / 2, box.height() / 2)
                canvas.drawRoundRect(box, radius, radius, paint)
            else:
                canvas.drawRect(box, paint)
        if self.colors:
            fill = Paint(Paint.ANTI_ALIAS_FLAG)
            fill.setShader(self._shader(box))
            shape(fill)
        elif self.color and self.shape != 2:
            shape(self._brush(self.color))
        if self.stroke:
            line = self._brush(self.stroke[1])
            line.style, line.width = Paint.Style.STROKE, float(self.stroke[0])
            if self.dash:
                line.effect = DashPathEffect(self.dash, 0.0)
            shape(line)


GradientDrawable.Orientation = java_enum("android.graphics.drawable.GradientDrawable.Orientation", ("TOP_BOTTOM", "TR_BL", "RIGHT_LEFT", "BR_TL", "BOTTOM_TOP", "BL_TR", "LEFT_RIGHT", "TL_BR"))


class BitmapDrawable(Drawable):
    _path = "android.graphics.drawable.BitmapDrawable"

    def __init__(self, *args):
        self.bitmap = next((item for item in args if isinstance(item, Bitmap)), None)
        if self.bitmap is None and args and isinstance(args[-1], str):
            self.bitmap = BitmapFactory.decodeFile(args[-1])
        self.gravity = 119
        self.tiles = None
        self.paint = Paint(Paint.FILTER_BITMAP_FLAG)

    def getBitmap(self):
        return self.bitmap

    def setBitmap(self, bitmap):
        self.bitmap = bitmap
        self.invalidateSelf()

    def getPaint(self):
        return self.paint

    def setGravity(self, value):
        self.gravity = int(value)

    def getGravity(self):
        return self.gravity

    def setTileModeX(self, value):
        self.tiles = (value, self.tiles[1] if self.tiles else Shader.TileMode.CLAMP)

    def setTileModeY(self, value):
        self.tiles = (self.tiles[0] if self.tiles else Shader.TileMode.CLAMP, value)

    def setTileModeXY(self, across, down):
        self.tiles = (across, down)

    def setAntiAlias(self, *args):
        pass

    setTargetDensity = setAntiAlias

    def getIntrinsicWidth(self):
        return self.bitmap.getWidth() if self.bitmap is not None else -1

    def getIntrinsicHeight(self):
        return self.bitmap.getHeight() if self.bitmap is not None else -1

    def draw(self, canvas):
        if self.bitmap is None or self.bounds.isEmpty():
            return
        paint = self._brush()
        if self.tiles:
            paint.setShader(BitmapShader(self.bitmap, *self.tiles))
            canvas.drawRect(self.bounds, paint)
            return
        box = Rect(self.bounds)
        width, height = self.bitmap.getWidth(), self.bitmap.getHeight()
        if self.gravity & 7 != 7 and self.gravity:
            left = {1: box.centerX() - width // 2, 5: box.right - width}.get(self.gravity & 7, box.left)
            box.left, box.right = left, left + width
        if self.gravity & 112 != 112 and self.gravity:
            top = {16: box.centerY() - height // 2, 80: box.bottom - height}.get(self.gravity & 112, box.top)
            box.top, box.bottom = top, top + height
        canvas.drawBitmap(self.bitmap, None, box, paint)


class RoundedBitmapDrawable(BitmapDrawable):
    _path = "androidx.core.graphics.drawable.RoundedBitmapDrawable"

    def __init__(self, *args):
        super().__init__(*args)
        self.radius = 0.0
        self.round = False

    def setCornerRadius(self, value):
        self.radius, self.round = float(value), False
        self.invalidateSelf()

    def getCornerRadius(self):
        return self.radius

    def setCircular(self, value):
        self.round = bool(value)
        self.invalidateSelf()

    def isCircular(self):
        return self.round

    def draw(self, canvas):
        if self.bitmap is None or self.bounds.isEmpty():
            return
        box = RectF(self.bounds)
        radius = min(box.width(), box.height()) / 2 if self.round else self.radius
        path = Path()
        path.addRoundRect(box, radius, radius, Path.Direction.CW)
        canvas.save()
        canvas.clipPath(path)
        scale = max(box.width() / self.bitmap.getWidth(), box.height() / self.bitmap.getHeight()) if self.round else 0
        if scale:
            across, down = self.bitmap.getWidth() * scale / 2, self.bitmap.getHeight() * scale / 2
            box = RectF(box.centerX() - across, box.centerY() - down, box.centerX() + across, box.centerY() + down)
        canvas.drawBitmap(self.bitmap, None, box, self._brush())
        canvas.restore()


class RoundedBitmapDrawableFactory(JavaObject):
    _path = "androidx.core.graphics.drawable.RoundedBitmapDrawableFactory"

    @staticmethod
    def create(resources, source):
        if isinstance(source, Bitmap):
            return RoundedBitmapDrawable(resources, source)
        return RoundedBitmapDrawable(resources, BitmapFactory.decodeFile(source) if isinstance(source, str) else BitmapFactory.decodeStream(source))


class DrawableWrapper(Drawable):
    _path = "android.graphics.drawable.DrawableWrapper"

    def __init__(self, inner=None, *args):
        self.setDrawable(inner)

    def setDrawable(self, inner):
        self.inner = inner if isinstance(inner, Drawable) else None
        if self.inner is not None:
            self.inner.setCallback(self)

    def getDrawable(self):
        return self.inner

    getWrappedDrawable = getDrawable
    setWrappedDrawable = setDrawable

    def invalidateDrawable(self, *args):
        self.invalidateSelf()

    def _room(self, bounds):
        return bounds

    def onBoundsChange(self, bounds):
        if self.inner is not None:
            self.inner.setBounds(self._room(Rect(bounds)))

    def onStateChange(self, state):
        return self.inner is not None and self.inner.setState(state)

    def isStateful(self):
        return self.inner is not None and self.inner.isStateful()

    def getIntrinsicWidth(self):
        return self.inner.getIntrinsicWidth() if self.inner is not None else -1

    def getIntrinsicHeight(self):
        return self.inner.getIntrinsicHeight() if self.inner is not None else -1

    def _around(self, canvas, draw):
        box = self._paint_filter()
        if self._alpha >= 255 and box is None:
            draw()
            return
        paint = Paint()
        paint.setAlpha(self._alpha)
        paint.filter = box
        canvas.saveLayer(RectF(self.bounds), paint)
        draw()
        canvas.restore()

    def draw(self, canvas):
        if self.inner is not None:
            self.inner.setBounds(self._room(Rect(self.bounds)))
            self._around(canvas, lambda: self.inner.draw(canvas))


class InsetDrawable(DrawableWrapper):
    _path = "android.graphics.drawable.InsetDrawable"

    def __init__(self, inner=None, *args):
        super().__init__(inner)
        values = [float(value) for value in args]
        self.insets = values * 4 if len(values) == 1 else values[:4] if len(values) >= 4 else [0.0] * 4

    def _room(self, bounds):
        left, top, right, bottom = [int(value * size) if 0 < value < 1 else int(value) for value, size in zip(self.insets, (bounds.width(), bounds.height()) * 2)]
        return Rect(bounds.left + left, bounds.top + top, bounds.right - right, bounds.bottom - bottom)

    def getIntrinsicWidth(self):
        width = super().getIntrinsicWidth()
        return width + int(self.insets[0] + self.insets[2]) if width >= 0 else -1

    def getIntrinsicHeight(self):
        height = super().getIntrinsicHeight()
        return height + int(self.insets[1] + self.insets[3]) if height >= 0 else -1

    def getPadding(self, target):
        target.set(*self.insets)
        return any(self.insets)

    def describe(self):
        return described(self.inner) if not any(self.insets) and self._alpha >= 255 and self._paint_filter() is None else None


class ClipDrawable(DrawableWrapper):
    _path = "android.graphics.drawable.ClipDrawable"
    HORIZONTAL = 1
    VERTICAL = 2

    def __init__(self, inner=None, gravity=3, orientation=1):
        super().__init__(inner)
        self.gravity, self.orientation = int(gravity), int(orientation)

    def onLevelChange(self, level):
        self.invalidateSelf()
        return True

    def draw(self, canvas):
        box = Rect(self.bounds)
        width, height = box.width(), box.height()
        if self.orientation & 1:
            width = width * self._level // 10000
        if self.orientation & 2:
            height = height * self._level // 10000
        left = {1: box.centerX() - width // 2, 5: box.right - width}.get(self.gravity & 7, box.left)
        top = {16: box.centerY() - height // 2, 80: box.bottom - height}.get(self.gravity & 112, box.top)
        if width > 0 and height > 0:
            canvas.save()
            canvas.clipRect(left, top, left + width, top + height)
            super().draw(canvas)
            canvas.restore()


class ScaleDrawable(DrawableWrapper):
    _path = "android.graphics.drawable.ScaleDrawable"

    def __init__(self, inner=None, gravity=3, across=-1.0, down=-1.0):
        super().__init__(inner)
        self.gravity, self.scales = int(gravity), (float(across), float(down))

    def _room(self, bounds):
        share = (10000 - self._level) / 10000
        width = bounds.width() - int(bounds.width() * share * self.scales[0]) if self.scales[0] > 0 else bounds.width()
        height = bounds.height() - int(bounds.height() * share * self.scales[1]) if self.scales[1] > 0 else bounds.height()
        left = {1: bounds.centerX() - width // 2, 5: bounds.right - width}.get(self.gravity & 7, bounds.left)
        top = {16: bounds.centerY() - height // 2, 80: bounds.bottom - height}.get(self.gravity & 112, bounds.top)
        return Rect(left, top, left + width, top + height)


class RotateDrawable(DrawableWrapper):
    _path = "android.graphics.drawable.RotateDrawable"

    def __init__(self, inner=None):
        super().__init__(inner)
        self.turns = [0.0, 360.0]
        self.pivot = [0.5, 0.5]

    def setFromDegrees(self, value):
        self.turns[0] = float(value)

    def setToDegrees(self, value):
        self.turns[1] = float(value)

    def setPivotX(self, value):
        self.pivot[0] = float(value)

    def setPivotY(self, value):
        self.pivot[1] = float(value)

    def onLevelChange(self, level):
        self.invalidateSelf()
        return True

    def draw(self, canvas):
        box = self.bounds
        canvas.save()
        canvas.rotate(self.turns[0] + (self.turns[1] - self.turns[0]) * self._level / 10000, box.left + box.width() * self.pivot[0], box.top + box.height() * self.pivot[1])
        super().draw(canvas)
        canvas.restore()


class LayerDrawable(Drawable):
    _path = "android.graphics.drawable.LayerDrawable"

    def __init__(self, layers=None, *args):
        self.layers = [item for item in layers or () if isinstance(item, Drawable)]
        self.places = {}
        self.names = {}
        for item in self.layers:
            item.setCallback(self)

    def invalidateDrawable(self, *args):
        self.invalidateSelf()

    def getNumberOfLayers(self):
        return len(self.layers)

    def getDrawable(self, index):
        return self.layers[int(index)]

    def setDrawable(self, index, value):
        self.layers[int(index)] = value
        value.setCallback(self)
        self.invalidateSelf()

    def addLayer(self, value):
        self.layers.append(value)
        value.setCallback(self)
        self.invalidateSelf()
        return len(self.layers) - 1

    def setId(self, index, value):
        self.names[int(value)] = int(index)

    def getId(self, index):
        return next((key for key, value in self.names.items() if value == int(index)), -1)

    def findDrawableByLayerId(self, value):
        index = self.names.get(int(value))
        return self.layers[index] if index is not None else None

    def setDrawableByLayerId(self, value, drawable):
        index = self.names.get(int(value))
        if index is None:
            return False
        self.setDrawable(index, drawable)
        return True

    def _spot(self, index):
        return self.places.setdefault(int(index), {"inset": [0, 0, 0, 0], "size": [-1, -1], "gravity": 0})

    def setLayerInset(self, index, left, top, right, bottom):
        self._spot(index)["inset"] = [int(left), int(top), int(right), int(bottom)]
        self.invalidateSelf()

    def setLayerInsetLeft(self, index, value):
        self._spot(index)["inset"][0] = int(value)

    def setLayerInsetTop(self, index, value):
        self._spot(index)["inset"][1] = int(value)

    def setLayerInsetRight(self, index, value):
        self._spot(index)["inset"][2] = int(value)

    def setLayerInsetBottom(self, index, value):
        self._spot(index)["inset"][3] = int(value)

    def setLayerSize(self, index, width, height):
        self._spot(index)["size"] = [int(width), int(height)]

    def setLayerWidth(self, index, value):
        self._spot(index)["size"][0] = int(value)

    def setLayerHeight(self, index, value):
        self._spot(index)["size"][1] = int(value)

    def setLayerGravity(self, index, value):
        self._spot(index)["gravity"] = int(value)

    def setPaddingMode(self, *args):
        pass

    def getIntrinsicWidth(self):
        return max([-1] + [item.getIntrinsicWidth() + self._spot(index)["inset"][0] + self._spot(index)["inset"][2] for index, item in enumerate(self.layers) if item.getIntrinsicWidth() >= 0])

    def getIntrinsicHeight(self):
        return max([-1] + [item.getIntrinsicHeight() + self._spot(index)["inset"][1] + self._spot(index)["inset"][3] for index, item in enumerate(self.layers) if item.getIntrinsicHeight() >= 0])

    def isStateful(self):
        return any(item.isStateful() for item in self.layers)

    def onStateChange(self, state):
        return any([item.setState(state) for item in self.layers])

    def describe(self):
        if len(self.layers) == 1 and not self.places and self._alpha >= 255 and self._paint_filter() is None:
            return described(self.layers[0])
        return None if self.layers else {"color": 0}

    def _put(self, canvas, index, item):
        spot = self._spot(index)
        left, top, right, bottom = spot["inset"]
        box = Rect(self.bounds.left + left, self.bounds.top + top, self.bounds.right - right, self.bounds.bottom - bottom)
        width, height = spot["size"]
        if width > 0 or height > 0:
            width, height = width if width > 0 else box.width(), height if height > 0 else box.height()
            x = {1: box.centerX() - width // 2, 5: box.right - width}.get(spot["gravity"] & 7, box.left)
            y = {16: box.centerY() - height // 2, 80: box.bottom - height}.get(spot["gravity"] & 112, box.top)
            box = Rect(x, y, x + width, y + height)
        item.setBounds(box)
        item.draw(canvas)

    def draw(self, canvas):
        def layers():
            for index, item in enumerate(self.layers):
                self._put(canvas, index, item)
        DrawableWrapper._around(self, canvas, layers)


class TransitionDrawable(LayerDrawable):
    _path = "android.graphics.drawable.TransitionDrawable"

    def __init__(self, layers=None, *args):
        super().__init__(layers)
        self.last = False

    def startTransition(self, *args):
        self.last = True
        self.invalidateSelf()

    def reverseTransition(self, *args):
        self.last = not self.last
        self.invalidateSelf()

    def resetTransition(self):
        self.last = False
        self.invalidateSelf()

    def setCrossFadeEnabled(self, *args):
        pass

    def describe(self):
        return described(self.layers[-1 if self.last else 0]) if self.layers else None

    def draw(self, canvas):
        if self.layers:
            index = len(self.layers) - 1 if self.last else 0
            self._put(canvas, index, self.layers[index])


class RippleDrawable(LayerDrawable):
    _path = "android.graphics.drawable.RippleDrawable"

    def __init__(self, color=None, content=None, mask=None):
        self.ripple = color
        super().__init__([content] if isinstance(content, Drawable) else [])

    @property
    def content(self):
        return self.layers[0] if self.layers else None

    def setColor(self, color):
        self.ripple = color

    def setRadius(self, *args):
        pass

    def describe(self):
        inner = super().describe()
        return dict(inner, ripple=True) if inner is not None else None

    def isStateful(self):
        return True


class StateListDrawable(Drawable):
    _path = "android.graphics.drawable.StateListDrawable"

    def __init__(self, *args):
        self.entries = []

    def addState(self, state, drawable):
        if isinstance(drawable, Drawable):
            self.entries.append((list(state or ()), drawable))
            drawable.setCallback(self)

    def invalidateDrawable(self, *args):
        self.invalidateSelf()

    def getCurrent(self):
        return next((item for spec, item in self.entries if _fits(spec, self._states)), None)

    def isStateful(self):
        return True

    def onStateChange(self, state):
        return True

    def getStateCount(self):
        return len(self.entries)

    def getStateDrawable(self, index):
        return self.entries[int(index)][1]

    def selectDrawable(self, index):
        return False

    def setEnterFadeDuration(self, *args):
        pass

    setExitFadeDuration = setEnterFadeDuration

    def getIntrinsicWidth(self):
        return self.getCurrent().getIntrinsicWidth() if self.getCurrent() is not None else -1

    def getIntrinsicHeight(self):
        return self.getCurrent().getIntrinsicHeight() if self.getCurrent() is not None else -1

    def describe(self):
        found = self.getCurrent()
        if found is None:
            return {"color": 0}
        inner = described(found) if self._alpha >= 255 and self._paint_filter() is None else None
        return dict(inner, ripple=True) if inner is not None and any(16842919 in spec for spec, _ in self.entries) else inner

    def draw(self, canvas):
        found = self.getCurrent()
        if found is not None:
            found.setBounds(self.bounds)
            DrawableWrapper._around(self, canvas, lambda: found.draw(canvas))


class AnimationDrawable(Drawable):
    _path = "android.graphics.drawable.AnimationDrawable"

    def __init__(self, *args):
        self.frames = []
        self.at = 0
        self.runs = False
        self.once = False

    def addFrame(self, drawable, duration):
        self.frames.append((drawable, int(duration)))

    def getNumberOfFrames(self):
        return len(self.frames)

    def getFrame(self, index):
        return self.frames[int(index)][0]

    def getDuration(self, index):
        return self.frames[int(index)][1]

    def setOneShot(self, value):
        self.once = bool(value)

    def isOneShot(self):
        return self.once

    def isRunning(self):
        return self.runs

    def start(self):
        if not self.runs and self.frames:
            self.runs, self.at = True, 0
            self.invalidateSelf()
            _ayu.later(self._next, self.frames[0][1])

    def stop(self):
        self.runs = False

    def _next(self):
        if not self.runs or self.getCallback() is None:
            self.runs = False
            return
        if self.at + 1 >= len(self.frames) and self.once:
            self.runs = False
            return
        self.at = (self.at + 1) % len(self.frames)
        self.invalidateSelf()
        _ayu.later(self._next, max(16, self.frames[self.at][1]))

    def getIntrinsicWidth(self):
        return self.frames[self.at][0].getIntrinsicWidth() if self.frames else -1

    def getIntrinsicHeight(self):
        return self.frames[self.at][0].getIntrinsicHeight() if self.frames else -1

    def draw(self, canvas):
        if self.frames:
            found = self.frames[self.at][0]
            found.setBounds(self.bounds)
            found.draw(canvas)


class ResourceDrawable(Drawable):
    _path = "android.graphics.drawable.VectorDrawable"

    def __init__(self, name=""):
        self.name = str(name)

    def getIntrinsicWidth(self):
        return int(24 * DENSITY)

    getIntrinsicHeight = getIntrinsicWidth

    def newDrawable(self, *args):
        out = ResourceDrawable(self.name)
        out._tint, out._filter, out._alpha = self._tint, self._filter, self._alpha
        return out

    def _run(self, *args):
        pass

    start = _run
    stop = _run
    registerAnimationCallback = _run

    def draw(self, canvas):
        box = self.bounds
        if not box.isEmpty():
            canvas.drawIcon(self.name, (box.left, box.top, box.right, box.bottom), self.tint, self._alpha / 255)


def resource_drawable(value):
    if value is None or is_phantom(value):
        return None
    if isinstance(value, Drawable):
        return value
    name = getattr(value, "name", value)
    return ResourceDrawable(name) if isinstance(name, str) else None


class DrawableCompat(JavaObject):
    _path = "androidx.core.graphics.drawable.DrawableCompat"

    @staticmethod
    def wrap(drawable):
        return drawable

    unwrap = wrap

    @staticmethod
    def setTint(drawable, color):
        drawable.setTint(color)

    @staticmethod
    def setTintList(drawable, colors):
        drawable.setTintList(colors)

    @staticmethod
    def setTintMode(drawable, mode):
        drawable.setTintMode(mode)

    @staticmethod
    def getAlpha(drawable):
        return drawable.getAlpha()

    @staticmethod
    def getColorFilter(drawable):
        return drawable.getColorFilter()

    @staticmethod
    def clearColorFilter(drawable):
        drawable.clearColorFilter()

    @staticmethod
    def setHotspot(*args):
        pass

    setAutoMirrored = setHotspot
    setLayoutDirection = setHotspot
    jumpToCurrentState = setHotspot


class Shape(JavaObject):
    _path = "android.graphics.drawable.shapes.Shape"

    def __init__(self, *args):
        self.size = (0.0, 0.0)

    def resize(self, width, height):
        self.size = (max(0.0, float(width)), max(0.0, float(height)))
        self.onResize(*self.size)

    def onResize(self, width, height):
        pass

    def getWidth(self):
        return self.size[0]

    def getHeight(self):
        return self.size[1]

    def hasAlpha(self):
        return True

    def getOutline(self, *args):
        pass

    def draw(self, canvas, paint):
        pass

    def _look(self):
        return None


class RectShape(Shape):
    _path = "android.graphics.drawable.shapes.RectShape"

    def rect(self):
        return RectF(0, 0, *self.size)

    def draw(self, canvas, paint):
        canvas.drawRect(self.rect(), paint)

    def _look(self):
        return {"radius": 0.0}


class OvalShape(RectShape):
    _path = "android.graphics.drawable.shapes.OvalShape"

    def draw(self, canvas, paint):
        canvas.drawOval(self.rect(), paint)

    def _look(self):
        return {"radius": 0.0, "oval": True}


class RoundRectShape(RectShape):
    _path = "android.graphics.drawable.shapes.RoundRectShape"

    def __init__(self, outer=None, inset=None, inner=None):
        super().__init__()
        self.outer = [float(value) for value in outer] if outer else None
        self.inset = RectF(inset) if isinstance(inset, Rect) else None
        self.inner = [float(value) for value in inner] if inner else None

    def draw(self, canvas, paint):
        path = Path()
        path.addRoundRect(self.rect(), self.outer or [0.0] * 8, Path.Direction.CW)
        if self.inset is not None:
            hole = self.rect()
            hole.inset(self.inset.left, self.inset.top, self.inset.right, self.inset.bottom)
            if not hole.isEmpty():
                path.addRoundRect(hole, self.inner or [0.0] * 8, Path.Direction.CCW)
        canvas.drawPath(path, paint)

    def _look(self):
        return {"radii": [round(value / DENSITY, 3) for value in self.outer or [0.0] * 8]} if self.inset is None else None


class ArcShape(RectShape):
    _path = "android.graphics.drawable.shapes.ArcShape"

    def __init__(self, start=0.0, sweep=360.0):
        super().__init__()
        self.start, self.sweep = float(start), float(sweep)

    def draw(self, canvas, paint):
        canvas.drawArc(self.rect(), self.start, self.sweep, True, paint)

    def _look(self):
        return None


class PathShape(Shape):
    _path = "android.graphics.drawable.shapes.PathShape"

    def __init__(self, path=None, width=1.0, height=1.0):
        super().__init__()
        self.path, self.base = path, (float(width) or 1.0, float(height) or 1.0)

    def draw(self, canvas, paint):
        canvas.save()
        canvas.scale(self.size[0] / self.base[0], self.size[1] / self.base[1])
        canvas.drawPath(self.path, paint)
        canvas.restore()


class ShapeDrawable(Drawable):
    _path = "android.graphics.drawable.ShapeDrawable"

    def __init__(self, shape=None, *args):
        self.shape = shape if isinstance(shape, Shape) else None
        self.paint = Paint(Paint.ANTI_ALIAS_FLAG)
        self.size = [-1, -1]

    def getPaint(self):
        return self.paint

    def getShape(self):
        return self.shape

    def setShape(self, shape):
        self.shape = shape
        self.invalidateSelf()

    def setIntrinsicWidth(self, value):
        self.size[0] = int(value)

    def setIntrinsicHeight(self, value):
        self.size[1] = int(value)

    def getIntrinsicWidth(self):
        return self.size[0]

    def getIntrinsicHeight(self):
        return self.size[1]

    def setPadding(self, *args):
        self._padding = tuple(int(value) for value in ((args[0].left, args[0].top, args[0].right, args[0].bottom) if isinstance(args[0], Rect) else args))

    def setShaderFactory(self, factory):
        self.factory = factory

    def _plain(self):
        paint = self.paint
        return paint.shader is None and paint.mask is None and paint.effect is None and paint.shadow is None and paint.mode is None and paint.style is Paint.Style.FILL and "factory" not in self.__dict__

    def describe(self):
        look = self.shape._look() if self.shape is not None else {"radius": 0.0}
        return dict(look, color=self._shade(filtered(self.paint.color, self.paint.filter))) if look is not None and self._plain() and not (self.shape is not None and overridden(self.shape, "draw")) else None

    def draw(self, canvas):
        box = self.bounds
        paint = Paint(self.paint)
        paint.setAlpha(paint.getAlpha() * self._alpha // 255)
        paint.filter = self._paint_filter() or paint.filter
        factory = self.__dict__.get("factory")
        if factory is not None:
            paint.setShader(notify(factory, "resize", box.width(), box.height()))
        if self.shape is None:
            canvas.drawRect(box, paint)
            return
        self.shape.resize(box.width(), box.height())
        canvas.save()
        canvas.translate(box.left, box.top)
        self.onDraw(self.shape, canvas, paint)
        canvas.restore()

    def onDraw(self, shape, canvas, paint):
        shape.draw(canvas, paint)


ShapeDrawable.ShaderFactory = provide("android.graphics.drawable.ShapeDrawable.ShaderFactory")


class PaintDrawable(ShapeDrawable):
    _path = "android.graphics.drawable.PaintDrawable"

    def __init__(self, color=0):
        super().__init__()
        self.paint.color = single(color)

    def setCornerRadius(self, value):
        self.shape = RoundRectShape([float(value)] * 8)

    def setCornerRadii(self, values):
        self.shape = RoundRectShape(values)


class PictureDrawable(Drawable):
    _path = "android.graphics.drawable.PictureDrawable"

    def __init__(self, picture=None):
        self.picture = picture

    def setPicture(self, picture):
        self.picture = picture
        self.invalidateSelf()

    def getPicture(self):
        return self.picture

    def getIntrinsicWidth(self):
        return self.picture.getWidth() if self.picture is not None else -1

    def getIntrinsicHeight(self):
        return self.picture.getHeight() if self.picture is not None else -1

    def draw(self, canvas):
        if self.picture is not None:
            canvas.save()
            canvas.clipRect(self.bounds)
            canvas.translate(self.bounds.left, self.bounds.top)
            self.picture.draw(canvas)
            canvas.restore()


class CombinedDrawable(Drawable):
    _path = "org.telegram.ui.Components.CombinedDrawable"

    def __init__(self, background=None, icon=None, left=0, top=0):
        self.background = background if isinstance(background, Drawable) else None
        self.icon = icon if isinstance(icon, Drawable) else None
        self.left, self.top = int(left), int(top)
        self.icon_size = None
        self.back_size = None
        self.shift = (0, 0)
        self.full = False
        self.center = False
        self.scale = 1.0
        for item in (self.background, self.icon):
            if item is not None:
                item.setCallback(self)

    def invalidateDrawable(self, *args):
        self.invalidateSelf()

    def setIconSize(self, width, height):
        self.icon_size = (int(width), int(height))

    def setCustomSize(self, width, height):
        self.back_size = (int(width), int(height))

    def setIconOffset(self, x, y):
        self.shift = (int(x), int(y))

    def setFullsize(self, value):
        self.full = bool(value)

    def setCenter(self, value):
        self.center = bool(value)

    def getIcon(self):
        return self.icon

    def getBackground(self):
        return self.background

    def setColorFilter(self, value=None, mode=None):
        if self.icon is not None:
            self.icon.setColorFilter(value, mode)

    def getIntrinsicWidth(self):
        return self.back_size[0] if self.back_size else self.background.getIntrinsicWidth() if self.background is not None else -1

    def getIntrinsicHeight(self):
        return self.back_size[1] if self.back_size else self.background.getIntrinsicHeight() if self.background is not None else -1

    def isStateful(self):
        return self.icon is not None and self.icon.isStateful()

    def draw(self, canvas):
        box = self.bounds
        if self.background is not None:
            self.background.setAlpha(self._alpha)
            self.background.setBounds(box)
            self.background.draw(canvas)
        if self.icon is None:
            return
        self.icon.setAlpha(self._alpha)
        if self.full:
            self.icon.setBounds(box.left + self.left, box.top + self.top, box.right - self.left, box.bottom - self.top) if self.left else self.icon.setBounds(box)
        else:
            width, height = self.icon_size or (self.icon.getIntrinsicWidth(), self.icon.getIntrinsicHeight())
            width, height = width if width > 0 else box.width(), height if height > 0 else box.height()
            x, y = box.centerX() - width // 2 + self.left + self.shift[0], box.centerY() - height // 2 + self.top + self.shift[1]
            self.icon.setBounds(x, y, x + width, y + height)
        self.icon.draw(canvas)


def described(value):
    if not isinstance(value, Drawable) or overridden(value, "draw") or overridden(value, "describe"):
        return None
    return value.describe()


def natural(value, fallback=None):
    width, height = value.getIntrinsicWidth(), value.getIntrinsicHeight()
    spare = fallback or (int(24 * DENSITY), int(24 * DENSITY))
    return max(1, min(8192, width if width > 0 else spare[0])), max(1, min(8192, height if height > 0 else spare[1]))


def sketch(value, size=None):
    width, height = size or natural(value)
    canvas = Recorder(width, height)
    before = Rect(value.getBounds())
    value.setBounds(0, 0, width, height)
    _ayu.guard(value.draw, canvas)
    if not before.isEmpty():
        value.setBounds(before)
    return {"commands": canvas.parts()[0], "w": width, "h": height}, canvas.held


def rendered(value, size=None):
    if value is None:
        return None
    if isinstance(value, BitmapDrawable) and type(value) is BitmapDrawable and size is None:
        return value.bitmap
    width, height = size or natural(value)
    bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
    canvas = Canvas(bitmap)
    before = Rect(value.getBounds())
    value.setBounds(0, 0, width, height)
    value.draw(canvas)
    canvas.flush()
    if not before.isEmpty():
        value.setBounds(before)
    return bitmap


class DrawableKt(JavaObject):
    _path = "androidx.core.graphics.drawable.DrawableKt"

    @staticmethod
    def toBitmap(value, width=None, height=None, *args):
        return rendered(value, (int(width), int(height)) if width and height else None)


for _class in (StateSet, ColorStateList, Drawable, ColorDrawable, GradientDrawable, BitmapDrawable, RoundedBitmapDrawable, RoundedBitmapDrawableFactory, DrawableWrapper, InsetDrawable, ClipDrawable, ScaleDrawable, RotateDrawable, LayerDrawable, TransitionDrawable, RippleDrawable, StateListDrawable, AnimationDrawable, ResourceDrawable, DrawableCompat, Shape, RectShape, OvalShape, RoundRectShape, ArcShape, PathShape, ShapeDrawable, PaintDrawable, PictureDrawable, CombinedDrawable, DrawableKt):
    register({_class._path: _class})

register({
    "android.graphics.drawable.AnimatedVectorDrawable": ResourceDrawable,
    "androidx.vectordrawable.graphics.drawable.VectorDrawableCompat": ResourceDrawable,
    "androidx.vectordrawable.graphics.drawable.AnimatedVectorDrawableCompat": ResourceDrawable,
    "androidx.appcompat.graphics.drawable.DrawableWrapper": DrawableWrapper,
    "android.graphics.drawable.AdaptiveIconDrawable": LayerDrawable
})
