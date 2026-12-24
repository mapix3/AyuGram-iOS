import collections
import json

import _ayu
import _ayu_drawables as kit
import _ayu_fs
import _ayu_graphics as art
import _ayu_media as sound
import _ayu_tg as tg
import _ayu_ui as ui
from _ayu_java import JavaObject, implements, notify, phantom, provide, real, register, run_callable
from _ayu_media import number

KEPT = 32


def _name(source):
    return json.dumps(source, sort_keys=True)


def _decoded(path):
    if not path:
        return None
    bitmap = art.BitmapFactory.decodeFile(path)
    return bitmap if bitmap is not None else sound.frame(_ayu_fs.real(path))


def _download(url):
    with phantom("java.net.URL")(url).openStream() as stream:
        return art.BitmapFactory.decodeByteArray(stream.readAllBytes())


def source_of(value):
    value = real(value)
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, tg.ImageLocation):
        return value.reference
    if isinstance(value, WebFile):
        return {"url": value.url}
    if isinstance(value, str) or getattr(type(value), "_path", "") in ("java.io.File", "android.net.Uri"):
        text = str(value)
        if text.startswith(("http://", "https://")):
            return {"url": text}
        return {"path": _ayu_fs.plain(text)} if text else None
    return tg.media_reference(value)


def portrait(value):
    if value is None:
        return None
    dialog = tg.dialog_id_of(value)
    photo = real(getattr(value, "photo", None))
    return {"avatar": str(dialog)} if dialog and not str(getattr(type(photo), "_name", "")).endswith("Empty") else None


def ready(source):
    return _ayu.current().state.setdefault("pictures", collections.OrderedDict()).get(_name(source))


def load(source, done):
    space = _ayu.current()
    kept = space.state.setdefault("pictures", collections.OrderedDict())
    waiting = space.state.setdefault("pictures_waiting", {})
    key = _name(source)
    if key in kept:
        kept.move_to_end(key)
        done(kept[key])
        return
    if key in waiting:
        waiting[key].append(done)
        return
    waiting[key] = [done]

    def finish(bitmap):
        if bitmap is not None:
            kept[key] = bitmap
            while len(kept) > KEPT:
                kept.popitem(last=False)
        for item in waiting.pop(key, ()):
            _ayu.guard(item, bitmap)

    if "url" in source:
        def work():
            try:
                found = _download(source["url"])
            except Exception as error:
                _ayu.log("warn", "the picture " + source["url"] + " was not loaded: " + str(error))
                found = None
            _ayu.later(finish, 0, found)
        _ayu.spawn(work, name="picture")
    elif "path" in source:
        _ayu.spawn(lambda: _ayu.later(finish, 0, _decoded(source["path"])), name="picture")
    else:
        _ayu.call_async("media.fetch", [dict(source, preview=True)], lambda path, error=None: finish(_decoded(path)))


class ImageReceiver(JavaObject):
    _path = "org.telegram.messenger.ImageReceiver"
    TYPE_IMAGE = 0
    TYPE_THUMB = 1
    TYPE_CROSSFDADE = 2
    TYPE_MEDIA = 3
    DEFAULT_CROSSFADE_DURATION = 150

    def __init__(self, parent=None, *args):
        self._parent = real(parent)
        self._box = [0.0, 0.0, 0.0, 0.0]
        self._round = [0, 0, 0, 0]
        self._main = None
        self._thumb = None
        self._source = None
        self._turn = 0
        self._order = 0
        self._opacity = 1.0
        self._visible = True
        self._fits = False
        self._mirror = False
        self._delegate = None
        self._filter = None
        self._tag = 0
        self._owner = None
        self._listens = True

    def _drawable(self, value):
        value = real(value)
        if isinstance(value, art.Bitmap):
            return kit.BitmapDrawable(value)
        if isinstance(value, ImageReceiver.BitmapHolder):
            return kit.BitmapDrawable(value.bitmap) if value.bitmap is not None else None
        if isinstance(value, kit.Drawable):
            return value
        return None

    def _changed(self):
        if self._parent is not None and implements(self._parent, "invalidate"):
            self._parent.invalidate()

    def _told(self, thumb, kept):
        listener = self._delegate
        if listener is not None:
            notify(listener, "didSetImage", self, self._main is not None, thumb, kept)

    def setImage(self, *args):
        values = [real(item) for item in args]
        source = source_of(values[0]) if values else None
        rest = values[1:]
        places = [item for item in rest if isinstance(item, tg.ImageLocation)]
        cover = next((self._drawable(item) for item in rest if isinstance(item, (art.Bitmap, kit.Drawable))), None)
        self._owner = next((item for item in reversed(rest) if isinstance(item, JavaObject) and not isinstance(item, (tg.ImageLocation, kit.Drawable, art.Bitmap))), None)
        self._begin(source or (places[0].reference if places else None), cover)

    def setImageForStories(self, *args):
        self.setImage(*args)

    def _begin(self, source, cover=None):
        self._order += 1
        order = self._order
        if source is None:
            self._source = None
            self._main = None
            self._thumb = cover
            self._changed()
            self._told(True, False)
            return
        if source == self._source and self._main is not None:
            return
        self._source = source
        self._main = None
        self._thumb = cover
        kept = ready(source) is not None

        def done(bitmap):
            if order != self._order:
                return
            if bitmap is not None:
                self._main = kit.BitmapDrawable(bitmap)
                if self._filter is not None:
                    self._main.setColorFilter(self._filter)
            self._changed()
            self._told(bitmap is None, kept)
        load(source, done)
        if not kept:
            self._changed()

    def setForUserOrChat(self, value, avatar=None, *args):
        value = real(value)
        source = portrait(value)
        cover = self._drawable(avatar)
        if cover is None and value is not None:
            cover = phantom("org.telegram.ui.Components.AvatarDrawable")(value)
        self._begin(source, cover)

    def setImageBitmap(self, value):
        self._order += 1
        self._source = None
        self._main = self._drawable(value)
        self._thumb = None
        if self._main is not None:
            self._main.setCallback(self)
            if self._filter is not None:
                self._main.setColorFilter(self._filter)
        self._changed()
        self._told(False, True)

    setImageDrawable = setImageBitmap

    def setThumb(self, value, *args):
        self._thumb = self._drawable(value)
        self._changed()

    def setStrippedLocation(self, *args):
        pass

    setCurrentAccount = setStrippedLocation
    setParentMessageObject = setStrippedLocation
    setNeedsQualityThumb = setStrippedLocation
    setShouldGenerateQualityThumb = setStrippedLocation
    setQualityThumbDocument = setStrippedLocation
    setCrossfadeWithOldImage = setStrippedLocation
    setCrossfadeDuration = setStrippedLocation
    setCrossfadeByScale = setStrippedLocation
    setCrossfadeAlpha = setStrippedLocation
    setForceCrossfade = setStrippedLocation
    setForcePreview = setStrippedLocation
    setForceLoading = setStrippedLocation
    setManualAlphaAnimator = setStrippedLocation
    setInvalidateAll = setStrippedLocation
    setAllowStartAnimation = setStrippedLocation
    setAllowStartLottieAnimation = setStrippedLocation
    setAllowDecodeSingleFrame = setStrippedLocation
    setAllowLoadingOnAttachedOnly = setStrippedLocation
    setAutoRepeat = setStrippedLocation
    setAutoRepeatCount = setStrippedLocation
    setAutoRepeatTimeout = setStrippedLocation
    setUseSharedAnimationQueue = setStrippedLocation
    setSkipUpdateFrame = setStrippedLocation
    setPreserveOrder = setStrippedLocation
    setParam = setStrippedLocation
    setLayerNum = setStrippedLocation
    setFileLoadingPriority = setStrippedLocation
    setBlendMode = setStrippedLocation
    setGradientBitmap = setStrippedLocation
    setGradientShaderIntensity = setStrippedLocation
    setVideoThumbIsSame = setStrippedLocation
    setDecodeSingleFrame = setStrippedLocation
    setSideClip = setStrippedLocation
    setBlurredText = setStrippedLocation
    skipDraw = setStrippedLocation
    startAnimation = setStrippedLocation
    stopAnimation = setStrippedLocation
    startLottie = setStrippedLocation
    stopLottie = setStrippedLocation
    startCrossfadeFromStaticThumb = setStrippedLocation
    setColor = setStrippedLocation
    setMark = setStrippedLocation

    def getMark(self):
        return 0

    def setAlpha(self, value):
        self._opacity = max(0.0, min(1.0, float(value)))

    def getAlpha(self):
        return self._opacity

    setOverrideAlpha = setAlpha

    def getCurrentAlpha(self):
        return self._opacity

    def setVisible(self, value, invalidate=False):
        if self._visible != bool(value):
            self._visible = bool(value)
            if invalidate:
                self._changed()
        return True

    def getVisible(self):
        return self._visible

    def setAspectFit(self, value):
        self._fits = bool(value)

    def isAspectFit(self):
        return self._fits

    def setOrientation(self, value, *args):
        self._turn = int(value) % 360

    def getOrientation(self):
        return self._turn

    getAnimatedOrientation = getOrientation

    def setInvert(self, *args):
        self._mirror = bool(args and args[0])

    def setColorFilter(self, value):
        self._filter = real(value)
        if self._main is not None:
            self._main.setColorFilter(self._filter)

    def setRoundRadius(self, *args):
        values = real(args[0]) if args else 0
        if isinstance(values, (list, tuple)):
            corners = [int(item) for item in values[:4]]
        elif len(args) >= 4:
            corners = [int(item) for item in args[:4]]
        else:
            corners = [int(values or 0)] * 4
        if corners != self._round:
            self._round = corners
            self._changed()

    def getRoundRadius(self, *args):
        return phantom("java.util.ArrayList")(self._round)

    def setRoundRadiusEnabled(self, value):
        if not value:
            self.setRoundRadius(0)

    def setImageCoords(self, x, y=None, width=None, height=None):
        if y is None:
            x = real(x)
            self._box = [float(x.left), float(x.top), float(x.width()), float(x.height())]
        else:
            self._box = [float(x), float(y), float(width), float(height)]

    def setImageX(self, value):
        self._box[0] = float(value)

    def setImageY(self, value):
        self._box[1] = float(value)

    def setImageWidth(self, value):
        self._box[2] = float(value)

    def getImageX(self):
        return self._box[0]

    def getImageY(self):
        return self._box[1]

    def getImageWidth(self):
        return self._box[2]

    def getImageHeight(self):
        return self._box[3]

    def getImageX2(self):
        return self._box[0] + self._box[2]

    def getImageY2(self):
        return self._box[1] + self._box[3]

    def getCenterX(self):
        return self._box[0] + self._box[2] / 2

    def getCenterY(self):
        return self._box[1] + self._box[3] / 2

    def getImageAspectRatio(self):
        return self._box[2] / self._box[3] if self._box[3] else 1.0

    def isInsideImage(self, x, y):
        return self._box[0] <= x <= self.getImageX2() and self._box[1] <= y <= self.getImageY2()

    def getDrawRegion(self):
        return art.RectF(self._box[0], self._box[1], self.getImageX2(), self.getImageY2())

    def _shown(self):
        return self._main if self._main is not None else self._thumb

    def getDrawable(self):
        return self._shown()

    def getImageDrawable(self):
        return self._main

    def getStaticThumb(self):
        return self._thumb

    getThumb = getStaticThumb

    def getBitmap(self):
        found = self._shown()
        return found.getBitmap() if isinstance(found, kit.BitmapDrawable) else None

    def getThumbBitmap(self):
        return self._thumb.getBitmap() if isinstance(self._thumb, kit.BitmapDrawable) else None

    def getBitmapSafe(self):
        found = self.getBitmap()
        return ImageReceiver.BitmapHolder(found, None, 0) if found is not None else None

    getThumbBitmapSafe = getBitmapSafe

    def getBitmapWidth(self):
        found = self._shown()
        size = (found.getIntrinsicWidth(), found.getIntrinsicHeight()) if found is not None else (1, 1)
        return max(1, size[1] if self._turn % 180 else size[0])

    def getBitmapHeight(self):
        found = self._shown()
        size = (found.getIntrinsicWidth(), found.getIntrinsicHeight()) if found is not None else (1, 1)
        return max(1, size[0] if self._turn % 180 else size[1])

    def hasImageSet(self):
        return self._source is not None or self._main is not None or self._thumb is not None

    def hasBitmapImage(self):
        return self._main is not None or self._thumb is not None

    hasImageLoaded = hasBitmapImage

    def hasNotThumb(self):
        return self._main is not None

    hasNotThumbOrOnlyStaticThumb = hasNotThumb

    def hasStaticThumb(self):
        return self._thumb is not None

    def isAllowStartAnimation(self):
        return False

    isAnimationRunning = isAllowStartAnimation
    isCrossfadingWithOldImage = isAllowStartAnimation

    def getAnimation(self):
        return None

    getLottieAnimation = getAnimation
    getMediaLocation = getAnimation

    def getImageLocation(self):
        return tg.ImageLocation(self._source) if self._source is not None else None

    def getImageKey(self):
        return _name(self._source) if self._source is not None else None

    def getImageFilter(self):
        return None

    getExt = getImageFilter
    getThumbLocation = getImageFilter

    def getParentObject(self):
        return self._owner

    def setParentView(self, value):
        self._parent = real(value)

    def setTag(self, value, *args):
        self._tag = value

    def getTag(self, *args):
        return self._tag

    def getParam(self):
        return 0

    getCacheType = getParam
    getSize = getParam

    def setDelegate(self, value):
        self._delegate = real(value)

    def clearImage(self):
        self._order += 1
        self._source = self._main = self._thumb = None
        self._changed()

    def cancelLoadImage(self):
        self._order += 1

    def clearDecorators(self):
        pass

    def onAttachedToWindow(self):
        return True

    def onDetachedFromWindow(self):
        pass

    def invalidate(self):
        self._changed()

    def invalidateDrawable(self, *args):
        self._changed()

    def scheduleDrawable(self, drawable, action, moment=0):
        _ayu.later(run_callable, 0, action)

    def unscheduleDrawable(self, *args):
        pass

    def draw(self, canvas, *args):
        found = self._shown()
        x, y, width, height = self._box
        if found is None or not self._visible or self._opacity <= 0 or width <= 0 or height <= 0:
            return False
        wide, tall = found.getIntrinsicWidth(), found.getIntrinsicHeight()
        if wide <= 0 or tall <= 0:
            wide, tall = int(width), int(height)
        turned = self._turn % 180 != 0
        across, down = (tall, wide) if turned else (wide, tall)
        scale = (min if self._fits else max)(width / across, height / down)
        canvas.save()
        if any(self._round):
            rim = art.Path()
            area = art.RectF(x, y, x + width, y + height)
            rim.addRoundRect(area, [float(item) for item in self._round for _ in range(2)], art.Path.Direction.CW)
            canvas.clipPath(rim)
        elif not self._fits:
            canvas.clipRect(x, y, x + width, y + height)
        canvas.translate(x + width / 2, y + height / 2)
        if self._turn:
            canvas.rotate(self._turn)
        if self._mirror:
            canvas.scale(-1.0, 1.0)
        half = wide * scale / 2, tall * scale / 2
        before = found.getAlpha()
        if self._opacity < 1.0:
            found.setCallback(None)
            found.setAlpha(int(255 * self._opacity))
        found.setBounds(int(round(-half[0])), int(round(-half[1])), int(round(half[0])), int(round(half[1])))
        found.draw(canvas)
        if self._opacity < 1.0:
            found.setAlpha(before)
        canvas.restore()
        return True


class BitmapHolder(JavaObject):
    _path = "org.telegram.messenger.ImageReceiver.BitmapHolder"

    def __init__(self, bitmap=None, key=None, orientation=0, *args):
        bitmap = real(bitmap)
        self.bitmap = bitmap if isinstance(bitmap, art.Bitmap) else bitmap.getBitmap() if isinstance(bitmap, kit.BitmapDrawable) else None
        self.key = key
        self.orientation = int(orientation) if isinstance(orientation, int) else 0
        self.drawable = kit.BitmapDrawable(self.bitmap) if self.bitmap is not None else None

    def getWidth(self):
        return self.bitmap.getWidth() if self.bitmap is not None else 0

    def getHeight(self):
        return self.bitmap.getHeight() if self.bitmap is not None else 0

    def isRecycled(self):
        return self.bitmap is None or self.bitmap.isRecycled()

    def release(self):
        self.bitmap = None

    def getSafe(self):
        return self


ImageReceiver.BitmapHolder = BitmapHolder
ImageReceiver.ImageReceiverDelegate = provide("org.telegram.messenger.ImageReceiver.ImageReceiverDelegate")


class WebFile(JavaObject):
    _path = "org.telegram.messenger.WebFile"

    def __init__(self, url=""):
        self.url = str(url)

    @staticmethod
    def createWithWebDocument(value):
        value = real(value)
        return WebFile(value.url) if value is not None and getattr(value, "url", None) else None


class ViewReceiver(ImageReceiver):
    _path = "org.telegram.messenger.ImageReceiver.Held"

    def _changed(self):
        self._parent._apply(self)

    def _begin(self, source, cover=None):
        self._order += 1
        order = self._order
        self._source, self._main, self._thumb = source, None, cover
        self._changed()
        if source is None or self._delegate is None:
            return

        def done(bitmap):
            if order == self._order:
                self._main = kit.BitmapDrawable(bitmap) if bitmap is not None else None
                self._told(bitmap is None, False)
        load(source, done)

    def setDelegate(self, value):
        super().setDelegate(value)
        if self._delegate is not None and self._source is not None:
            self._begin(self._source, self._thumb)

    def getBitmap(self):
        found = super().getBitmap()
        if found is None and self._source is not None:
            load(self._source, self._take)
        return found

    def _take(self, bitmap):
        if bitmap is not None:
            self._main = kit.BitmapDrawable(bitmap)

    def setAlpha(self, value):
        super().setAlpha(value)
        self._parent.setImageAlpha(int(255 * self._opacity))

    def setVisible(self, value, invalidate=False):
        self._visible = bool(value)
        self._parent.setImageAlpha(int(255 * self._opacity) if value else 0)
        return True

    def getImageWidth(self):
        return float(self._parent.getWidth())

    def getImageHeight(self):
        return float(self._parent.getHeight())


class BackupImageView(ui.ImageView):
    _path = "org.telegram.ui.Components.BackupImageView"

    def __init__(self, *args):
        super().__init__(*args)
        self._props.setdefault("scaleType", "CENTER_CROP")

    @property
    def _receiving(self):
        found = self.__dict__.get("_receives")
        if found is None:
            found = self.__dict__["_receives"] = ViewReceiver(self)
        return found

    @property
    def imageReceiver(self):
        return self._receiving

    @property
    def avatarDrawable(self):
        return self._receiving._thumb

    def _apply(self, held):
        source, cover = held._source, held._thumb
        self._set("radius", ui.points(max(held._round)))
        self._set("scaleType", "FIT_CENTER" if held._fits else "CENTER_CROP")
        shown = (source, held._main, cover, held._filter)
        before = self.__dict__.get("_applied")
        if before is not None and before[0] == source and all(first is second for first, second in zip(before[1:], shown[1:])):
            return
        self._applied = shown
        if held._main is not None:
            self._show(held._main)
        elif source is None:
            self._show(cover)
        elif "url" in source or "path" in source:
            self._show(source.get("url") or source["path"])
        else:
            self._show({"media": source})
        if held._filter is not None:
            super().setColorFilter(held._filter)
        self._set("cover", ui.image_out(cover) if source is not None and held._main is None and cover is not None else None)

    def getImageReceiver(self):
        return self._receiving

    def setImage(self, *args):
        self._receiving.setImage(*args)

    def setForUserOrChat(self, *args):
        self._receiving.setForUserOrChat(*args)

    def setImageBitmap(self, value):
        self._receiving.setImageBitmap(value)

    setImageDrawable = setImageBitmap

    def setImageResource(self, value, *args):
        if args:
            self._receiving._filter = art.PorterDuffColorFilter(int(args[0]), art.PorterDuff.Mode.SRC_IN)
        self._receiving.setImageBitmap(kit.resource_drawable(real(value)))

    def setColorFilter(self, value=None, mode=None):
        value = real(value)
        if value is not None and not isinstance(value, art.ColorFilter):
            value = art.PorterDuffColorFilter(kit.single(value), mode if mode is not None else art.PorterDuff.Mode.SRC_ATOP)
        self._receiving._filter = value
        super().setColorFilter(value)

    def setRoundRadius(self, *args):
        self._receiving.setRoundRadius(*args)

    def getRoundRadius(self):
        return self._receiving.getRoundRadius()

    def setAspectFit(self, value):
        self._receiving.setAspectFit(value)
        self._apply(self._receiving)

    def setOrientation(self, *args):
        self._receiving.setOrientation(*args)

    def clearImage(self):
        self._receiving.clearImage()

    def setSize(self, width, height=None):
        pass


class AnimatedFileDrawable(kit.BitmapDrawable):
    _path = "org.telegram.ui.Components.AnimatedFileDrawable"
    PARAM_NUM_SUPPORTED_VIDEO_CODEC = 0
    PARAM_NUM_WIDTH = 1
    PARAM_NUM_HEIGHT = 2
    PARAM_NUM_BITRATE = 3
    PARAM_NUM_DURATION = 4
    PARAM_NUM_AUDIO_FRAME_SIZE = 5
    PARAM_NUM_VIDEO_FRAME_SIZE = 6
    PARAM_NUM_FRAMERATE = 7
    PARAM_NUM_ROTATION = 8
    PARAM_NUM_SUPPORTED_AUDIO_CODEC = 9
    PARAM_NUM_HAS_AUDIO = 10
    PARAM_NUM_COUNT = 11

    def __init__(self, file=None, *args):
        super().__init__()
        self._target = _ayu_fs.real(str(file or "")) if file is not None else ""
        self._info = sound._details(self._target) if self._target else {}
        self._runs = False
        self.bitmap = sound.frame(self._target, 0.0, 1280) if self._info.get("width") else None

    @staticmethod
    def getVideoInfo(path, out):
        info = sound._details(_ayu_fs.real(str(path)))
        found = {
            0: 1 if info.get("width") else 0, 1: info.get("width"), 2: info.get("height"), 3: info.get("bitrate"), 4: info.get("duration"),
            7: round(float(info.get("frames") or 0)), 8: info.get("rotation"), 9: 1 if info.get("audio") else 0, 10: 1 if info.get("audio") else 0
        }
        for index in range(len(out)):
            out[index] = int(found.get(index) or 0)

    def getDurationMs(self):
        return int(self._info.get("duration") or 0)

    def getDuration(self):
        return self.getDurationMs()

    def getFps(self):
        return int(float(self._info.get("frames") or 0))

    def getOrientation(self):
        return int(self._info.get("rotation") or 0)

    def getAnimatedBitmap(self):
        return self.bitmap

    getRenderingBitmap = getAnimatedBitmap
    getNextFrame = getAnimatedBitmap

    def hasBitmap(self):
        return self.bitmap is not None

    canLoadFrames = hasBitmap

    def getFrameAtTime(self, moment, *args):
        return sound.frame(self._target, max(0.0, number(moment) / 1000.0), 1280) if self._target else None

    def seekTo(self, moment, *args):
        found = self.getFrameAtTime(moment)
        if found is not None:
            self.setBitmap(found)

    def seekToSync(self, moment):
        self.seekTo(moment)

    def getCurrentProgress(self):
        return 0.0

    getCurrentProgressMs = getCurrentProgress
    getProgressMs = getCurrentProgress

    def start(self):
        self._runs = True

    def stop(self):
        self._runs = False

    def isRunning(self):
        return self._runs

    def _ignore(self, *args):
        pass

    setAllowDecodeSingleFrame = _ignore
    setParentView = _ignore
    addParent = _ignore
    removeParent = _ignore
    addSecondParentView = _ignore
    removeSecondParentView = _ignore
    setActualDrawRect = _ignore
    setRoundRadius = _ignore
    setInvalidateParentViewWithSecond = _ignore
    setUseSharedQueue = _ignore
    setIsWebmSticker = _ignore
    setLimitFps = _ignore
    setStartEndTime = _ignore
    recycle = _ignore
    resetStream = _ignore
    checkRepeat = _ignore


def thumbnail(path, *args):
    return sound.frame(_ayu_fs.real(str(path)), 0.0, 1280)


def thumbnail_at(path, moment=0, *args):
    return sound.frame(_ayu_fs.real(str(path)), max(0.0, number(moment) / 1000000.0), 1280)


tg.SendMessagesHelper.createVideoThumbnail = staticmethod(thumbnail)
tg.SendMessagesHelper.createVideoThumbnailAtTime = staticmethod(thumbnail_at)


class Bitmaps(JavaObject):
    _path = "org.telegram.messenger.Bitmaps"
    createBitmap = staticmethod(lambda *args: art.Bitmap.createBitmap(*args))
    createScaledBitmap = staticmethod(lambda *args: art.Bitmap.createScaledBitmap(*args))


def _from_descriptor(descriptor, padding=None, options=None):
    descriptor = real(descriptor)
    if descriptor is None:
        return None
    path = getattr(descriptor, "_origin", None)
    if path:
        return art.BitmapFactory.decodeFile(path, options if isinstance(options, art.BitmapOptions) else padding if isinstance(padding, art.BitmapOptions) else None)
    return art.BitmapFactory._decode(descriptor.readAllBytes(), options) if implements(descriptor, "readAllBytes") else None


art.BitmapFactory.decodeFileDescriptor = staticmethod(_from_descriptor)
register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
