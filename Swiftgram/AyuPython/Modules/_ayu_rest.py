import colorsys
import math
import os
import time

import _ayu
import _ayu_android as droid
import _ayu_drawables as kit
import _ayu_fs
import _ayu_graphics as art
import _ayu_jlang
import _ayu_system as system
import _ayu_tg as tg
import _ayu_ui as ui
from _ayu_java import ArrayList, JavaObject, implements, is_phantom, java_enum, notify, phantom, provide, real, register, run_callable
from _ayu_jlang import IOException
from _ayu_system import Bean

DENSITY = ui.DENSITY
ATTRIBUTES = dict(kit.STATES, **{
    "state_active": 16842914, "state_long_pressable": 16843324, "colorPrimaryDark": 16843828, "colorControlNormal": 16843817,
    "colorControlActivated": 16843818, "colorButtonNormal": 16843819, "colorControlHighlight": 16843820, "colorBackground": 16842801,
    "colorForeground": 16842800, "textColorSecondary": 16842808, "textColorHint": 16842906, "textColorLink": 16842907, "textColor": 16842904,
    "actionBarSize": 16843499, "listDivider": 16843284, "divider": 16843049, "listPreferredItemHeight": 16842829, "progressBarStyle": 16842871,
    "progressBarStyleHorizontal": 16842872, "progressBarStyleSmall": 16842873, "progressBarStyleLarge": 16842874, "borderlessButtonStyle": 16843563,
    "buttonStyle": 16842824, "buttonStyleSmall": 16842825, "editTextStyle": 16842862, "textAppearance": 16842804, "textSize": 16842901, "text": 16843087,
    "id": 16842960, "enabled": 16842766, "layout_width": 16842996, "layout_height": 16842997, "gravity": 16842927, "background": 16842964,
    "src": 16843033, "textAppearanceMedium": 16842817, "textAppearanceLarge": 16842816, "textAppearanceSmall": 16842818, "colorError": 16844099,
    "navigationBarColor": 16843858, "statusBarColor": 16843857
})
IDS = {
    "background": 16908288, "checkbox": 16908289, "content": 16908290, "edit": 16908291, "empty": 16908292, "hint": 16908293, "icon": 16908294,
    "icon1": 16908295, "icon2": 16908296, "input": 16908297, "list": 16908298, "message": 16908299, "primary": 16908300, "progress": 16908301,
    "selectedIcon": 16908302, "secondaryProgress": 16908303, "summary": 16908304, "tabcontent": 16908305, "tabhost": 16908306, "tabs": 16908307,
    "text1": 16908308, "text2": 16908309, "title": 16908310, "toggle": 16908311, "widget_frame": 16908312, "button1": 16908313, "button2": 16908314,
    "button3": 16908315, "extractArea": 16908316, "candidatesArea": 16908317, "inputArea": 16908318, "selectAll": 16908319, "cut": 16908320,
    "copy": 16908321, "paste": 16908322, "copyUrl": 16908323, "home": 16908332, "statusBarBackground": 16908335, "navigationBarBackground": 16908336,
    "undo": 16908338, "redo": 16908339, "replaceText": 16908340, "shareText": 16908341, "pasteAsPlainText": 16908337
}
WORDS = {"ok": "OK", "yes": "OK", "cancel": "Cancel", "no": "Cancel", "copy": "Copy", "cut": "Cut", "paste": "Paste", "selectAll": "SelectAll", "search_go": "Search", "unknownName": "Unknown", "untitled": "Untitled"}
COLORS = {
    "white": 0xffffffff, "black": 0xff000000, "transparent": 0, "darker_gray": 0xffaaaaaa, "background_light": 0xffffffff, "background_dark": 0xff000000,
    "holo_blue_light": 0xff33b5e5, "holo_blue_dark": 0xff0099cc, "holo_blue_bright": 0xff00ddff, "holo_green_light": 0xff99cc00, "holo_green_dark": 0xff669900,
    "holo_red_light": 0xffff4444, "holo_red_dark": 0xffcc0000, "holo_orange_light": 0xffffbb33, "holo_orange_dark": 0xffff8800, "holo_purple": 0xffaa66cc,
    "primary_text_light": 0xde000000, "primary_text_dark": 0xffffffff, "secondary_text_light": 0x8a000000, "secondary_text_dark": 0xb3ffffff, "tertiary_text_dark": 0xff808080,
    "tertiary_text_light": 0xff808080, "tab_indicator_text": 0xff808080, "widget_edittext_dark": 0xff000000
}
PICTURES = {
    "ic_menu_delete": "msg_delete", "ic_delete": "msg_delete", "ic_menu_edit": "msg_edit", "ic_menu_share": "msg_share", "ic_menu_add": "msg_add", "ic_input_add": "msg_add",
    "ic_menu_search": "msg_search", "ic_search_category_default": "msg_search", "ic_menu_close_clear_cancel": "msg_close", "ic_menu_save": "msg_download",
    "ic_menu_send": "msg_send", "ic_menu_camera": "msg_camera", "ic_menu_gallery": "msg_photos", "ic_menu_info_details": "msg_info", "ic_dialog_info": "msg_info",
    "ic_dialog_alert": "msg_report", "stat_sys_warning": "msg_report", "stat_notify_error": "msg_report", "ic_menu_help": "msg_help", "ic_menu_preferences": "msg_settings",
    "ic_menu_manage": "msg_settings", "ic_menu_agenda": "msg_list", "ic_menu_sort_by_size": "msg_list", "ic_menu_view": "msg_view_file", "ic_menu_upload": "msg_upload",
    "ic_menu_rotate": "msg_retry", "ic_popup_sync": "msg_retry", "stat_notify_sync": "msg_retry", "ic_menu_revert": "msg_undo", "ic_menu_call": "msg_calls", "sym_action_call": "msg_calls",
    "stat_sys_phone_call": "msg_calls", "ic_menu_mylocation": "msg_location", "ic_menu_mapmode": "msg_location", "ic_menu_compass": "msg_location", "ic_menu_myplaces": "msg_contacts",
    "ic_menu_month": "msg_calendar", "ic_menu_today": "msg_calendar", "ic_menu_day": "msg_calendar", "ic_menu_my_calendar": "msg_calendar", "ic_menu_recent_history": "msg_recent",
    "ic_media_play": "msg_play", "ic_media_pause": "msg_pause", "ic_media_next": "msg_next", "ic_media_previous": "msg_previous", "ic_lock_lock": "msg_secret",
    "ic_secure": "msg_secret", "ic_partial_secure": "msg_secret", "ic_lock_idle_lock": "msg_secret", "ic_lock_idle_alarm": "msg_timer", "ic_lock_power_off": "msg_leave",
    "ic_lock_silent_mode": "msg_mute", "ic_lock_silent_mode_off": "msg_unmute", "stat_sys_download": "msg_download", "stat_sys_download_done": "msg_download",
    "stat_sys_upload": "msg_upload", "stat_sys_upload_done": "msg_upload", "stat_notify_chat": "msg_message", "sym_action_chat": "msg_message", "sym_action_email": "msg_message",
    "ic_dialog_email": "msg_message", "ic_dialog_map": "msg_location", "ic_dialog_dialer": "msg_calls", "star_on": "msg_fave", "star_off": "msg_unfave", "btn_star": "msg_fave",
    "btn_star_big_on": "msg_fave", "btn_star_big_off": "msg_unfave", "star_big_on": "msg_fave", "star_big_off": "msg_unfave", "ic_menu_set_as": "msg_photos", "ic_menu_slideshow": "msg_play",
    "ic_menu_zoom": "msg_search", "ic_menu_crop": "msg_edit", "ic_menu_always_landscape_portrait": "msg_retry", "ic_btn_speak_now": "msg_voice", "presence_audio_online": "msg_voice",
    "arrow_down_float": "arrow_more", "arrow_up_float": "arrow_more", "ic_menu_more": "arrow_more", "checkbox_on_background": "msg_select", "sym_def_app_icon": "msg_info", "ic_menu_attach": "msg_link"
}
NUMBERS = {"config_shortAnimTime": 200, "config_mediumAnimTime": 400, "config_longAnimTime": 500, "status_bar_notification_info_maxnum": 999}


def _code(kind, name):
    value = {"attr": ATTRIBUTES, "id": IDS}.get(kind, {}).get(name)
    out = tg.Resource(kind, name) if value is None else int.__new__(tg.Resource, value)
    out.kind, out.name, out.android = kind, name, True
    return out


class _Framework(JavaObject):
    def __init__(self, kind):
        self._kind = kind

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if self._kind == "string":
            value = tg.Resource("string", WORDS.get(name, name))
        elif self._kind == "drawable":
            value = _code("drawable", PICTURES.get(name, name))
        else:
            value = _code(self._kind, name)
        setattr(self, name, value)
        return value


class AndroidR(JavaObject):
    _path = "android.R"


for _name in ("attr", "id", "string", "color", "drawable", "layout", "style", "dimen", "anim", "animator", "integer", "interpolator", "bool", "array", "menu", "mipmap", "raw", "xml", "plurals", "transition"):
    setattr(AndroidR, _name, _Framework(_name))
    register({"android.R." + _name: getattr(AndroidR, _name)})
_BY_CODE = {value: name for name, value in reversed(ATTRIBUTES.items())}


def _tone(color, tone):
    color = int(color) & 0xffffffff
    red, green, blue = ((color >> shift & 255) / 255 for shift in (16, 8, 0))
    hue, light, rich = colorsys.rgb_to_hls(red, green, blue)
    red, green, blue = colorsys.hls_to_rgb(hue, max(0.0, min(1.0, tone)), rich)
    return 0xff000000 | round(red * 255) << 16 | round(green * 255) << 8 | round(blue * 255)


def color_of(value, default=0):
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    if not isinstance(value, tg.Resource):
        return int(value)
    if value.kind == "attr":
        return _attribute_color(value.name, default)
    found = COLORS.get(value.name)
    if found is not None:
        return art.signed(found)
    head, _, step = value.name.rpartition("_")
    if head.startswith("system_") and step.isdigit():
        accent = _ayu.theme().get("accent") or 0xff007aff
        if head == "system_accent2":
            accent = _pale(accent, 0.35)
        elif head == "system_accent3":
            accent = _turn(accent, 0.17)
        elif head.startswith("system_neutral"):
            accent = _pale(accent, 0.08 if head.endswith("1") else 0.14)
        return art.signed(_tone(accent, 1 - int(step) / 1000))
    return ui.Theme.getColor(value.name) if value.name.startswith(("key_", "chat", "window", "dialog", "avatar")) else default


def _shifted(color, change):
    color = int(color) & 0xffffffff
    hue, light, rich = colorsys.rgb_to_hls(*((color >> shift & 255) / 255 for shift in (16, 8, 0)))
    red, green, blue = colorsys.hls_to_rgb(*change(hue, light, rich))
    return 0xff000000 | round(red * 255) << 16 | round(green * 255) << 8 | round(blue * 255)


def _pale(color, part):
    return _shifted(color, lambda hue, light, rich: (hue, light, rich * part))


def _turn(color, angle):
    return _shifted(color, lambda hue, light, rich: ((hue + angle) % 1.0, light, rich))


_SHADES = {
    "colorAccent": "accent", "colorPrimary": "accent", "colorPrimaryDark": "accent", "colorControlActivated": "accent", "textColorLink": "accent", "navigationBarColor": "background",
    "statusBarColor": "bar", "colorControlNormal": "icon", "colorButtonNormal": "grouped", "colorControlHighlight": "selection", "colorBackground": "background", "windowBackground": "background",
    "colorForeground": "text", "textColorPrimary": "text", "textColor": "text", "textColorSecondary": "secondary", "textColorHint": "placeholder", "colorError": "destructive"
}


def _attribute_color(name, default=0):
    kind = _SHADES.get(name)
    if kind is None:
        return default
    return art.signed(_ayu.theme().get(kind) or ui._FALLBACK.get(kind, 0xff000000))


def attribute(value):
    name = getattr(value, "name", None)
    return str(name) if name else _BY_CODE.get(int(value)) if isinstance(value, int) else None


def touch_drawable(name):
    if name == "selectableItemBackgroundBorderless":
        return ui.Theme.createSelectorDrawable(0, 1)
    return ui.Theme.createSelectorDrawable(0)


def picture(value):
    if isinstance(value, bool) or value is None or is_phantom(value):
        return None
    if isinstance(value, kit.Drawable):
        return value
    name = attribute(value)
    if name in ("selectableItemBackground", "selectableItemBackgroundBorderless", "list_selector_background"):
        return touch_drawable(name)
    if name in _SHADES:
        return kit.ColorDrawable(_attribute_color(name))
    if name in ("listDivider", "divider", "divider_horizontal_bright", "divider_horizontal_dark"):
        line = kit.GradientDrawable()
        line.setColor(ui.Theme.getColor("divider"))
        line.setSize(1, 1)
        return line
    if isinstance(value, tg.Resource) and value.kind == "color":
        return kit.ColorDrawable(color_of(value))
    return _resource(value)


_resource = kit.resource_drawable
kit.resource_drawable = picture
droid.resource_drawable = picture


SIZES = {"design_bottom_navigation_height": 56, "app_icon_size": 48, "notification_large_icon_width": 64, "notification_large_icon_height": 64, "abc_action_bar_default_height_material": 56, "thumbnail_width": 192, "thumbnail_height": 192}


def edges():
    found = _ayu.host().get("insets") or ()
    top, left, bottom, right = [float(item) for item in found] if len(found) == 4 else (47.0, 0.0, 34.0, 0.0)
    return top or 20.0, left, bottom, right


def size_of(value, default=0.0):
    name = str(getattr(value, "name", "") or "")
    if name.startswith("status_bar_height"):
        return round(edges()[0] * DENSITY)
    if name.startswith("navigation_bar_height") or name == "navigation_bar_frame_height":
        return round(edges()[2] * DENSITY)
    if name == "actionBarSize":
        return 56 * DENSITY
    if name == "listPreferredItemHeight":
        return 64 * DENSITY
    if name in SIZES:
        return SIZES[name] * DENSITY
    return default


class Missing(phantom("java.lang.RuntimeException")):
    _path = "android.content.res.Resources.NotFoundException"


class Assets(JavaObject):
    _path = "android.content.res.AssetManager"
    ACCESS_UNKNOWN = 0
    ACCESS_RANDOM = 1
    ACCESS_STREAMING = 2
    ACCESS_BUFFER = 3

    def open(self, name, *args):
        raise phantom("java.io.FileNotFoundException")(str(name))

    openFd = open
    openNonAssetFd = open

    def list(self, *args):
        return ArrayList()

    def getLocales(self):
        return ArrayList([_ayu.state["language"]])

    def close(self):
        pass


class SystemTheme(JavaObject):
    _path = "android.content.res.Resources.Theme"

    def resolveAttribute(self, value, out=None, *args):
        name = attribute(value)
        if out is None or name is None:
            return False
        out.string, out.resourceId, out.data, out.type = None, 0, 0, 1
        if name == "actionBarSize":
            out.type, out.data = 5, 56 << 8 | 1
        elif name in _SHADES:
            out.type, out.data = 28, _attribute_color(name)
        elif name.startswith("selectable") or name in ("listDivider",):
            out.resourceId = int(value)
        else:
            return False
        return True

    def obtainStyledAttributes(self, *args):
        found = next((item for item in args if not isinstance(item, (int, str)) and item is not None and hasattr(item, "__iter__") and not is_phantom(item)), ())
        return Typed(list(found))

    def applyStyle(self, *args):
        pass

    setTo = applyStyle
    rebase = applyStyle

    def getResources(self):
        return droid.Resources()

    def getDrawable(self, value):
        return picture(value)


class Typed(JavaObject):
    _path = "android.content.res.TypedArray"

    def __init__(self, names=()):
        self._names = list(names)

    def _name(self, index):
        index = int(index)
        return attribute(self._names[index]) if 0 <= index < len(self._names) else None

    def length(self):
        return len(self._names)

    getIndexCount = length

    def getIndex(self, index):
        return int(index)

    def hasValue(self, index):
        name = self._name(index)
        return name in _SHADES or name in ("selectableItemBackground", "selectableItemBackgroundBorderless", "actionBarSize", "listDivider")

    def getDrawable(self, index):
        name = self._name(index)
        return picture(_code("attr", name)) if self.hasValue(index) else None

    def getColor(self, index, default=0):
        return _attribute_color(self._name(index), default)

    def getColorStateList(self, index):
        name = self._name(index)
        return kit.ColorStateList.valueOf(_attribute_color(name)) if name in _SHADES else None

    def getDimension(self, index, default=0.0):
        return float(size_of(_code("attr", self._name(index) or ""), default))

    def getDimensionPixelSize(self, index, default=0):
        return int(size_of(_code("attr", self._name(index) or ""), default))

    getDimensionPixelOffset = getDimensionPixelSize
    getLayoutDimension = getDimensionPixelSize

    def getResourceId(self, index, default=0):
        return int(_code("attr", self._name(index))) if self.hasValue(index) else default

    def getInt(self, index, default=0):
        return default

    getInteger = getInt
    getFloat = getInt
    getBoolean = getInt

    def getString(self, index):
        return None

    getText = getString
    getNonResourceString = getString
    getFont = getString

    def getValue(self, index, out):
        return SystemTheme().resolveAttribute(_code("attr", self._name(index) or ""), out)

    def recycle(self):
        pass

    close = recycle


class Resources(droid.Resources):
    _path = "android.content.res.Resources"
    ID_NULL = 0
    NotFoundException = Missing
    Theme = SystemTheme

    @staticmethod
    def getSystem():
        return droid.Resources()

    def getColor(self, value, *args):
        return color_of(value)

    def getColorStateList(self, value, *args):
        return kit.ColorStateList.valueOf(color_of(value))

    def getDrawable(self, value, *args):
        return picture(value)

    def getDrawableForDensity(self, value, *args):
        return picture(value)

    def getDimension(self, value):
        return float(size_of(value))

    def getDimensionPixelSize(self, value):
        return int(size_of(value))

    getDimensionPixelOffset = getDimensionPixelSize

    def getInteger(self, value):
        return NUMBERS.get(str(getattr(value, "name", "")), 0)

    def getBoolean(self, value):
        return False

    def getFraction(self, *args):
        return 0.0

    def getStringArray(self, value):
        return ArrayList()

    getIntArray = getStringArray
    getTextArray = getStringArray

    def getText(self, value, *args):
        return self.getString(value)

    def getQuantityString(self, value, count, *args):
        return tg.LocaleController.formatPluralString(str(getattr(value, "name", value)), count)

    getQuantityText = getQuantityString

    def getIdentifier(self, name, kind=None, package=None):
        name = str(name)
        if ":" in name:
            package, name = name.split(":", 1)
        if "/" in name:
            kind, name = name.split("/", 1)
        kind = str(kind or "drawable")
        if str(package or "") == "android":
            return getattr(phantom("android.R." + kind), name) if kind in ("attr", "id", "string", "color", "drawable") else _code(kind, name)
        return tg.Resource(kind, name)

    def getResourceEntryName(self, value):
        return str(getattr(value, "name", None) or attribute(value) or value)

    def getResourceTypeName(self, value):
        return str(getattr(value, "kind", "id"))

    def getResourcePackageName(self, value):
        return "android" if getattr(value, "android", False) else droid.Context().getPackageName()

    def getResourceName(self, value):
        return self.getResourcePackageName(value) + ":" + self.getResourceTypeName(value) + "/" + self.getResourceEntryName(value)

    def openRawResource(self, value, *args):
        raise Missing("Resource " + self.getResourceName(value) + " is not available on iOS")

    openRawResourceFd = openRawResource
    getXml = openRawResource
    getLayout = openRawResource
    getAnimation = openRawResource
    getMovie = openRawResource

    def getFont(self, value):
        return tg.AndroidUtilities.getTypeface(str(getattr(value, "name", "")))

    def getAssets(self):
        return Assets()

    def getValue(self, value, out, *args):
        SystemTheme().resolveAttribute(value, out)

    def newTheme(self):
        return SystemTheme()

    def obtainAttributes(self, *args):
        return SystemTheme().obtainStyledAttributes(*args)

    def updateConfiguration(self, *args):
        pass

    def flushLayoutCache(self):
        pass


for _name, _value in list(Resources.__dict__.items()):
    if not _name.startswith("_"):
        setattr(droid.Resources, _name, _value)


def _themed(self):
    return SystemTheme()


def _styled(self, *args):
    return SystemTheme().obtainStyledAttributes(*args)


Context = droid.Context
Context.getTheme = _themed
Context.obtainStyledAttributes = _styled
Context.getColor = lambda self, value: color_of(value)
Context.getColorStateList = lambda self, value: kit.ColorStateList.valueOf(color_of(value))
Context.getDrawable = lambda self, value: picture(value)
Context.getText = lambda self, value: droid.Resources().getString(value)
Context.setTheme = lambda self, *args: None
Context.getClassLoader = lambda self: phantom("java.lang.ClassLoader")()
droid.ContextCompat.getColor = staticmethod(lambda context, value: color_of(value))
droid.ContextCompat.getColorStateList = staticmethod(lambda context, value: kit.ColorStateList.valueOf(color_of(value)))
droid.ContextCompat.getDrawable = staticmethod(lambda context, value: picture(value))


class ResourcesCompat(JavaObject):
    _path = "androidx.core.content.res.ResourcesCompat"
    ID_NULL = 0

    @staticmethod
    def getColor(resources, value, *args):
        return color_of(value)

    @staticmethod
    def getColorStateList(resources, value, *args):
        return kit.ColorStateList.valueOf(color_of(value))

    @staticmethod
    def getDrawable(resources, value, *args):
        return picture(value)

    getDrawableForDensity = getDrawable

    @staticmethod
    def getFont(context, value, *args):
        return droid.Resources().getFont(value)

    @staticmethod
    def getFloat(*args):
        return 0.0


class AppCompatResources(JavaObject):
    _path = "androidx.appcompat.content.res.AppCompatResources"

    @staticmethod
    def getDrawable(context, value):
        return picture(value)

    @staticmethod
    def getColorStateList(context, value):
        return kit.ColorStateList.valueOf(color_of(value))


def _surface(name):
    if "selector" in name:
        return touch_drawable(name)
    if name.startswith(("popup", "boxshadow", "sheet_shadow", "bubble", "blockpanel")):
        out = kit.GradientDrawable()
        out.setColor(ui.Theme.getColor("dialogBackground"))
        out.setCornerRadius(12 * DENSITY)
        return out
    return None


def _look(self, value):
    value = real(value)
    if not value and not isinstance(value, kit.Drawable):
        self.setBackground(None)
        return
    name = str(getattr(value, "name", "") or "") if isinstance(value, tg.Resource) and value.kind == "drawable" else ""
    if name and ("selector" in name or "shadow" in name or name.startswith(("popup", "bubble", "blockpanel", "greydivider"))):
        self.setBackground(_surface(name))
    else:
        self.setBackground(picture(value))


ui.View.setBackgroundResource = _look


class LocaleList(JavaObject):
    _path = "android.os.LocaleList"

    def __init__(self, *args):
        self._items = [item for item in args if item is not None] or [phantom("java.util.Locale").getDefault()]

    @staticmethod
    def getDefault():
        return LocaleList()

    getAdjustedDefault = getDefault

    @staticmethod
    def forLanguageTags(text):
        return LocaleList(*[phantom("java.util.Locale").forLanguageTag(item) for item in str(text).split(",") if item])

    def get(self, index=0):
        return self._items[int(index)] if 0 <= int(index) < len(self._items) else None

    def size(self):
        return len(self._items)

    def isEmpty(self):
        return False

    def toLanguageTags(self):
        return ",".join(item.toLanguageTag() for item in self._items)


class Configuration(droid.Configuration):
    _path = "android.content.res.Configuration"
    ORIENTATION_UNDEFINED = 0
    SCREENLAYOUT_SIZE_MASK = 15
    SCREENLAYOUT_SIZE_SMALL = 1
    SCREENLAYOUT_SIZE_NORMAL = 2
    SCREENLAYOUT_SIZE_LARGE = 3
    SCREENLAYOUT_SIZE_XLARGE = 4
    KEYBOARD_NOKEYS = 1
    KEYBOARDHIDDEN_NO = 1
    UI_MODE_TYPE_MASK = 15
    UI_MODE_TYPE_NORMAL = 1

    def __init__(self, other=None, *args):
        super().__init__()
        size = _ayu.host().get("screen") or [390, 844]
        self.screenWidthDp, self.screenHeightDp = int(size[0]), int(size[1])
        self.smallestScreenWidthDp = min(self.screenWidthDp, self.screenHeightDp)
        self.orientation = 1 if size[0] <= size[1] else 2
        self.densityDpi = 480
        self.fontScale = 1.0
        self.screenLayout = 4 if _ayu.host().get("tablet") else 2
        self.keyboard = 1
        self.keyboardHidden = 1
        self.hardKeyboardHidden = 2
        self.navigation = 1
        self.touchscreen = 3
        self.mcc = self.mnc = 0
        if isinstance(other, JavaObject):
            self.setTo(other)

    def setTo(self, other):
        self.__dict__.update(other.__dict__)

    def isNightModeActive(self):
        return self.uiMode & 48 == 32

    def getLocales(self):
        return LocaleList(self.locale)

    def setLocale(self, value):
        self.locale = value

    def setLocales(self, value):
        self.locale = value.get(0)

    def getLayoutDirection(self):
        return 0

    def setLayoutDirection(self, *args):
        pass

    def isLayoutSizeAtLeast(self, size):
        return self.screenLayout >= int(size)

    def isScreenRound(self):
        return False


droid.Resources.getConfiguration = lambda self: Configuration()


class TypedValue(droid.TypedValue):
    _path = "android.util.TypedValue"
    COMPLEX_UNIT_IN = 4
    COMPLEX_UNIT_MM = 5
    TYPE_NULL = 0
    TYPE_REFERENCE = 1
    TYPE_ATTRIBUTE = 2
    TYPE_STRING = 3
    TYPE_FLOAT = 4
    TYPE_DIMENSION = 5
    TYPE_FRACTION = 6
    TYPE_FIRST_INT = 16
    TYPE_INT_DEC = 16
    TYPE_INT_HEX = 17
    TYPE_INT_BOOLEAN = 18
    TYPE_FIRST_COLOR_INT = 28
    TYPE_INT_COLOR_ARGB8 = 28
    TYPE_INT_COLOR_RGB4 = 31
    TYPE_LAST_COLOR_INT = 31
    TYPE_LAST_INT = 31

    def __init__(self, *args):
        self.type = 0
        self.data = 0
        self.resourceId = 0
        self.string = None
        self.density = 0
        self.assetCookie = 0

    _UNITS = {0: 1.0, 1: DENSITY, 2: DENSITY, 3: 160 * DENSITY / 72, 4: 160 * DENSITY, 5: 160 * DENSITY / 25.4}

    @staticmethod
    def applyDimension(unit, value, metrics=None):
        return float(value) * TypedValue._UNITS.get(int(unit), 1.0)

    @staticmethod
    def deriveDimension(unit, value, metrics=None):
        return float(value) / TypedValue._UNITS.get(int(unit), 1.0)

    @staticmethod
    def complexToFloat(value):
        value = int(value)
        mantissa = value & 0xffffff00
        if mantissa & 0x80000000:
            mantissa -= 0x100000000
        return mantissa * (1 / 256, 1 / 32768, 1 / 8388608, 1 / 2147483648)[value >> 4 & 3]

    @staticmethod
    def complexToDimension(value, metrics=None):
        return TypedValue.applyDimension(int(value) & 15, TypedValue.complexToFloat(value), metrics)

    @staticmethod
    def complexToDimensionPixelSize(value, metrics=None):
        return int(math.floor(TypedValue.complexToDimension(value, metrics) + 0.5))

    @staticmethod
    def complexToDimensionPixelOffset(value, metrics=None):
        return int(TypedValue.complexToDimension(value, metrics))

    def getDimension(self, metrics=None):
        return TypedValue.complexToDimension(self.data, metrics)

    def getFloat(self):
        return float(self.data)

    def isColorType(self):
        return 28 <= self.type <= 31

    def coerceToString(self):
        return None if self.string is None else str(self.string)


class Selection(JavaObject):
    _path = "android.text.Selection"

    @staticmethod
    def _owner(text):
        return getattr(text, "__dict__", {}).get("_view")

    @staticmethod
    def setSelection(text, start, stop=None):
        start = int(start)
        stop = start if stop is None else int(stop)
        view = Selection._owner(text)
        if view is not None:
            view.setSelection(start, stop)
        elif isinstance(text, JavaObject):
            text._chosen = (start, stop)

    @staticmethod
    def selectAll(text):
        Selection.setSelection(text, 0, len(text))

    @staticmethod
    def removeSelection(text):
        if isinstance(text, JavaObject):
            text._chosen = (-1, -1)

    @staticmethod
    def extendSelection(text, stop):
        Selection.setSelection(text, max(0, Selection.getSelectionStart(text)), stop)

    @staticmethod
    def getSelectionStart(text):
        view = Selection._owner(text)
        return view.getSelectionStart() if view is not None else getattr(text, "__dict__", {}).get("_chosen", (-1, -1))[0]

    @staticmethod
    def getSelectionEnd(text):
        view = Selection._owner(text)
        return view.getSelectionEnd() if view is not None else getattr(text, "__dict__", {}).get("_chosen", (-1, -1))[1]


class Transformation(JavaObject):
    _path = "android.text.method.TransformationMethod"
    _secret = False

    @classmethod
    def getInstance(cls, *args):
        return cls()

    def getTransformation(self, text, view=None):
        return "\u2022" * len(str(text or "")) if self._secret else text


class HideReturns(Transformation):
    _path = "android.text.method.HideReturnsTransformationMethod"


class SingleLine(Transformation):
    _path = "android.text.method.SingleLineTransformationMethod"


class Password(Transformation):
    _path = "android.text.method.PasswordTransformationMethod"
    _secret = True


class AllCaps(Transformation):
    _path = "android.text.method.AllCapsTransformationMethod"

    def getTransformation(self, text, view=None):
        return str(text or "").upper()


class Movement(JavaObject):
    _path = "android.text.method.ScrollingMovementMethod"

    @classmethod
    def getInstance(cls, *args):
        return cls()


class Arrows(Movement):
    _path = "android.text.method.ArrowKeyMovementMethod"


class Digits(JavaObject):
    _path = "android.text.method.DigitsKeyListener"

    def __init__(self, *args):
        self.accepted = next((str(item) for item in args if isinstance(item, str)), "0123456789")

    @staticmethod
    def getInstance(*args):
        return Digits(*args)

    def getInputType(self):
        return 2 if set(self.accepted) <= set("0123456789+-.,") else 1

    def filter(self, source, start, end, *args):
        part = str(source)[int(start):int(end)]
        kept = "".join(char for char in part if char in self.accepted)
        return None if kept == part else kept


class Bidi(JavaObject):
    _path = "android.text.BidiFormatter"

    @staticmethod
    def getInstance(*args):
        return Bidi()

    def unicodeWrap(self, text, *args):
        return text

    def isRtl(self, text):
        import unicodedata
        found = next((unicodedata.bidirectional(char) for char in str(text) if unicodedata.bidirectional(char) in ("L", "R", "AL")), "L")
        return found != "L"

    def isRtlContext(self):
        return False


class Annotation(JavaObject):
    _path = "android.text.Annotation"

    def __init__(self, key="", value=""):
        self.key, self.value = str(key), str(value)

    def getKey(self):
        return self.key

    def getValue(self):
        return self.value


class Strict(JavaObject):
    _path = "android.os.StrictMode"

    @staticmethod
    def setThreadPolicy(*args):
        pass

    setVmPolicy = setThreadPolicy
    enableDefaults = setThreadPolicy
    noteSlowCall = setThreadPolicy

    @staticmethod
    def getThreadPolicy():
        return Policy()

    getVmPolicy = getThreadPolicy
    allowThreadDiskReads = getThreadPolicy
    allowThreadDiskWrites = getThreadPolicy


class Policy(Bean):
    _path = "android.os.StrictMode.ThreadPolicy"
    LAX = None

    def __getattr__(self, name):
        if name.startswith(("permit", "detect", "penalty")):
            return lambda *args: self
        return super().__getattr__(name)


Policy.LAX = Policy()
Policy.Builder = Policy
Strict.ThreadPolicy = Policy
Strict.VmPolicy = Policy


class Debug(JavaObject):
    _path = "android.os.Debug"

    @staticmethod
    def isDebuggerConnected():
        return False

    waitingForDebugger = isDebuggerConnected

    @staticmethod
    def getNativeHeapAllocatedSize():
        values = system.device().get("memory") or (0, 0)
        return max(0, int(values[0] - values[1]))

    getNativeHeapSize = getNativeHeapAllocatedSize
    getPss = getNativeHeapAllocatedSize

    @staticmethod
    def getNativeHeapFreeSize():
        return int((system.device().get("memory") or (0, 0))[1])

    @staticmethod
    def threadCpuTimeNanos():
        return time.thread_time_ns()

    @staticmethod
    def startMethodTracing(*args):
        pass

    stopMethodTracing = startMethodTracing
    getMemoryInfo = startMethodTracing
    waitForDebugger = startMethodTracing


class Trace(JavaObject):
    _path = "android.os.Trace"

    @staticmethod
    def beginSection(*args):
        pass

    endSection = beginSection
    beginAsyncSection = beginSection
    endAsyncSection = beginSection
    setCounter = beginSection

    @staticmethod
    def isEnabled():
        return False


class UserHandle(JavaObject):
    _path = "android.os.UserHandle"

    @staticmethod
    def myUserId():
        return 0

    @staticmethod
    def getUserHandleForUid(*args):
        return UserHandle()

    def getIdentifier(self):
        return 0

    def equals(self, other):
        return isinstance(other, UserHandle)

    __eq__ = equals

    def __hash__(self):
        return 0


class UserManager(JavaObject):
    _path = "android.os.UserManager"

    def isUserUnlocked(self, *args):
        return True

    isSystemUser = isUserUnlocked
    isUserRunning = isUserUnlocked

    def isManagedProfile(self, *args):
        return False

    isDemoUser = isManagedProfile
    isUserAGoat = isManagedProfile
    hasUserRestriction = isManagedProfile
    isGuestUser = isManagedProfile

    def getUserCount(self):
        return 1

    def getUserProfiles(self):
        return ArrayList([UserHandle()])


class Post(JavaObject):
    _path = "android.os.Messenger"

    def __init__(self, target=None):
        self.target = target

    def send(self, message):
        target = self.target
        if implements(target, "sendMessage"):
            target.sendMessage(message)

    def getBinder(self):
        return self


class Binder(JavaObject):
    _path = "android.os.Binder"

    @staticmethod
    def getCallingUid():
        return 10000

    @staticmethod
    def getCallingPid():
        return os.getpid()

    @staticmethod
    def clearCallingIdentity():
        return 0

    @staticmethod
    def restoreCallingIdentity(*args):
        pass

    def isBinderAlive(self):
        return True

    pingBinder = isBinderAlive


class FileWatch(JavaObject):
    _path = "android.os.FileObserver"
    ACCESS = 1
    MODIFY = 2
    ATTRIB = 4
    CLOSE_WRITE = 8
    CLOSE_NOWRITE = 16
    OPEN = 32
    MOVED_FROM = 64
    MOVED_TO = 128
    CREATE = 256
    DELETE = 512
    DELETE_SELF = 1024
    MOVE_SELF = 2048
    ALL_EVENTS = 4095

    def __init__(self, target="", mask=4095, *args):
        self._target = str(getattr(target, "path", None) or target)
        self._mask = int(mask)
        self._seen = None
        self._entry = None

    def _look(self):
        root = _ayu_fs.real(self._target)
        out = {}
        try:
            if os.path.isdir(root):
                for name in os.listdir(root):
                    found = os.stat(os.path.join(root, name))
                    out[name] = found.st_mtime_ns, found.st_size
            else:
                found = os.stat(root)
                out[None] = found.st_mtime_ns, found.st_size
        except OSError:
            pass
        return out

    def startWatching(self):
        if self._entry is None:
            self._seen = self._look()
            self._entry = _ayu.later(self._turn, 1000)

    def stopWatching(self):
        if self._entry is not None:
            _ayu.cancel(self._entry)
            self._entry = None

    def _tell(self, event, name):
        if self._mask & event:
            _ayu.guard(self.onEvent, event, name)

    def _turn(self):
        if self._entry is None:
            return
        old, self._seen = self._seen, self._look()
        for name, stamp in self._seen.items():
            if name not in old:
                self._tell(256, name)
                self._tell(8, name)
            elif old[name] != stamp:
                self._tell(2, name)
                self._tell(8, name)
        for name in old:
            if name not in self._seen:
                self._tell(1024 if name is None else 512, name)
        if self._entry is not None:
            self._entry = _ayu.later(self._turn, 1000)

    def onEvent(self, event, path):
        pass


class Descriptor(JavaObject):
    _path = "android.os.ParcelFileDescriptor"
    MODE_READ_ONLY = 268435456
    MODE_WRITE_ONLY = 536870912
    MODE_READ_WRITE = 805306368
    MODE_CREATE = 134217728
    MODE_TRUNCATE = 67108864
    MODE_APPEND = 33554432

    def __init__(self, target=""):
        self._origin = str(getattr(target, "_origin", None) or getattr(target, "path", None) or target)
        self.mFd = self

    @staticmethod
    def open(file, *args):
        target = Descriptor(file)
        if not _ayu_fs.exists(target._origin):
            if any(isinstance(item, int) and item & 134217728 for item in args):
                _ayu_fs.write_bytes(target._origin, b"")
            else:
                raise phantom("java.io.FileNotFoundException")(target._origin)
        return target

    @staticmethod
    def parseMode(mode):
        mode = str(mode)
        return 268435456 if mode == "r" else 536870912 | 134217728 | 67108864 if mode in ("w", "wt") else 805306368 | 134217728

    def getFileDescriptor(self):
        return _ayu_jlang.FileDescriptor(self._origin)

    def getParcelFileDescriptor(self):
        return self

    def getStatSize(self):
        try:
            return os.path.getsize(_ayu_fs.real(self._origin))
        except OSError:
            return -1

    getLength = getStatSize
    getDeclaredLength = getStatSize

    def getStartOffset(self):
        return 0

    def createInputStream(self):
        return _ayu_jlang.InputStream(self.getFileDescriptor())

    def createOutputStream(self):
        return _ayu_jlang.FileOutputStream(self._origin)

    def getFd(self):
        return -1

    detachFd = getFd

    def close(self):
        pass


def _opened(self, uri, mode="r", *args):
    return Descriptor.open(_ayu_jlang.File(_ayu_fs.plain(uri)), Descriptor.parseMode(mode))


droid.ContentResolver.openFileDescriptor = _opened
droid.ContentResolver.openAssetFileDescriptor = _opened
droid.ContentResolver.openTypedAssetFileDescriptor = _opened


class ApplicationInfo(Bean):
    _path = "android.content.pm.ApplicationInfo"
    FLAG_SYSTEM = 1
    FLAG_DEBUGGABLE = 2
    FLAG_HAS_CODE = 4
    FLAG_ALLOW_BACKUP = 32768
    FLAG_EXTERNAL_STORAGE = 262144
    FLAG_LARGE_HEAP = 1048576

    def __init__(self, *args):
        super().__init__()
        self.packageName = str(_ayu.host().get("bundle") or "")
        self.processName = self.packageName
        self.sourceDir = self.publicSourceDir = "/"
        self.dataDir = str(droid.Context().getFilesDir())
        self.nativeLibraryDir = "/"
        self.flags = 4
        self.uid = 10000
        self.enabled = True
        self.targetSdkVersion = 35
        self.minSdkVersion = 21
        self.metaData = None
        self.className = None

    def loadLabel(self, *args):
        return "AyuGram"

    def loadIcon(self, *args):
        return picture(tg.Resource("drawable", "msg_info"))


for _name in ("ActivityInfo", "ResolveInfo", "ServiceInfo", "ProviderInfo", "PermissionInfo", "Signature", "ShortcutInfo", "ShortcutInfo.Builder", "SigningInfo"):
    provide("android.content.pm." + _name, Bean)
droid.PackageManager.getApplicationInfo = lambda self, *args: ApplicationInfo()
droid.PackageManager.getApplicationLabel = lambda self, *args: "AyuGram"
droid.PackageManager.getApplicationIcon = lambda self, *args: ApplicationInfo().loadIcon()
droid.PackageManager.hasSystemFeature = lambda self, name, *args: str(name) in ("android.hardware.camera", "android.hardware.camera.any", "android.hardware.camera.flash", "android.hardware.touchscreen", "android.hardware.wifi", "android.hardware.microphone", "android.software.webview", "android.hardware.fingerprint")
droid.PackageManager.resolveActivity = lambda self, *args: None
droid.PackageManager.getPackagesForUid = lambda self, *args: ArrayList([droid.Context().getPackageName()])
droid.PackageManager.isPermissionRevokedByPolicy = lambda self, *args: False
droid.PackageManager.canRequestPackageInstalls = lambda self: False
Context.getApplicationInfo = lambda self: ApplicationInfo()


class Shortcuts(JavaObject):
    _path = "android.content.pm.ShortcutManager"

    def getDynamicShortcuts(self, *args):
        return ArrayList()

    getPinnedShortcuts = getDynamicShortcuts
    getManifestShortcuts = getDynamicShortcuts
    getShortcuts = getDynamicShortcuts

    def setDynamicShortcuts(self, *args):
        _ayu.unsupported("android.content.pm.ShortcutManager")
        return False

    addDynamicShortcuts = setDynamicShortcuts
    updateShortcuts = setDynamicShortcuts
    requestPinShortcut = setDynamicShortcuts
    pushDynamicShortcut = setDynamicShortcuts

    def isRequestPinShortcutSupported(self, *args):
        return False

    isRateLimitingActive = isRequestPinShortcutSupported

    def removeAllDynamicShortcuts(self, *args):
        pass

    removeDynamicShortcuts = removeAllDynamicShortcuts
    reportShortcutUsed = removeAllDynamicShortcuts

    def getMaxShortcutCountPerActivity(self, *args):
        return 0


class ShortcutsCompat(JavaObject):
    _path = "androidx.core.content.pm.ShortcutManagerCompat"

    @staticmethod
    def isRequestPinShortcutSupported(*args):
        return False

    @staticmethod
    def requestPinShortcut(*args):
        return Shortcuts().requestPinShortcut()

    addDynamicShortcuts = requestPinShortcut
    setDynamicShortcuts = requestPinShortcut
    updateShortcuts = requestPinShortcut
    pushDynamicShortcut = requestPinShortcut

    @staticmethod
    def getDynamicShortcuts(*args):
        return ArrayList()

    @staticmethod
    def removeAllDynamicShortcuts(*args):
        pass

    removeDynamicShortcuts = removeAllDynamicShortcuts


for _name in ("androidx.core.content.pm.ShortcutInfoCompat", "androidx.core.content.pm.ShortcutInfoCompat.Builder", "androidx.core.app.RemoteInput", "androidx.core.app.RemoteInput.Builder", "android.app.RemoteInput", "android.app.RemoteInput.Builder", "androidx.core.app.Person", "androidx.core.app.Person.Builder", "android.app.Person", "android.app.Person.Builder", "android.net.NetworkRequest", "android.net.NetworkRequest.Builder", "android.net.LinkProperties", "android.app.PictureInPictureParams", "android.app.PictureInPictureParams.Builder", "android.app.job.JobInfo", "android.app.job.JobInfo.Builder", "android.location.Criteria", "android.location.Address", "android.media.MediaMetadata.Builder", "android.media.session.PlaybackState", "android.media.session.PlaybackState.Builder", "android.support.v4.media.MediaMetadataCompat.Builder"):
    provide(_name, Bean)


class Watcher(JavaObject):
    _path = "android.database.ContentObserver"

    def __init__(self, *args):
        pass

    def deliverSelfNotifications(self):
        return False

    def dispatchChange(self, *args):
        notify(self, "onChange", *args)


class SetWatcher(JavaObject):
    _path = "android.database.DataSetObserver"

    def onChanged(self):
        pass

    def onInvalidated(self):
        pass


droid.ContentResolver.registerContentObserver = lambda self, *args: None
droid.ContentResolver.unregisterContentObserver = lambda self, *args: None
droid.ContentResolver.notifyChange = lambda self, *args: None


class Sensor(JavaObject):
    _path = "android.hardware.Sensor"
    TYPE_ALL = -1
    TYPE_ACCELEROMETER = 1
    TYPE_MAGNETIC_FIELD = 2
    TYPE_ORIENTATION = 3
    TYPE_GYROSCOPE = 4
    TYPE_LIGHT = 5
    TYPE_PRESSURE = 6
    TYPE_PROXIMITY = 8
    TYPE_GRAVITY = 9
    TYPE_LINEAR_ACCELERATION = 10
    TYPE_ROTATION_VECTOR = 11
    TYPE_GAME_ROTATION_VECTOR = 15
    TYPE_STEP_DETECTOR = 18
    TYPE_STEP_COUNTER = 19
    _names = {1: "accelerometer", 4: "gyroscope", 9: "gravity", 10: "linear"}
    _ranges = {1: 78.4532, 4: 34.906586, 9: 9.80665, 10: 78.4532}

    def __init__(self, kind=1):
        self.kind = int(kind)

    def getType(self):
        return self.kind

    def getName(self):
        return Sensor._names.get(self.kind, "")

    getStringType = getName

    def getVendor(self):
        return "Apple"

    def getVersion(self):
        return 1

    def getMaximumRange(self):
        return Sensor._ranges.get(self.kind, 0.0)

    def getMinDelay(self):
        return 10000

    def getResolution(self):
        return 0.0001

    def getPower(self):
        return 0.1

    def equals(self, other):
        return isinstance(other, Sensor) and other.kind == self.kind

    __eq__ = equals

    def __hash__(self):
        return self.kind


class SensorEvent(JavaObject):
    _path = "android.hardware.SensorEvent"

    def __init__(self, sensor, values, stamp):
        self.sensor = sensor
        self.values = ArrayList(values)
        self.timestamp = stamp
        self.accuracy = 3


class SensorManager(JavaObject):
    _path = "android.hardware.SensorManager"
    SENSOR_DELAY_FASTEST = 0
    SENSOR_DELAY_GAME = 1
    SENSOR_DELAY_UI = 2
    SENSOR_DELAY_NORMAL = 3
    SENSOR_STATUS_ACCURACY_LOW = 1
    SENSOR_STATUS_ACCURACY_MEDIUM = 2
    SENSOR_STATUS_ACCURACY_HIGH = 3
    GRAVITY_EARTH = 9.80665
    STANDARD_GRAVITY = 9.80665
    AXIS_X = 1
    AXIS_Y = 2
    AXIS_Z = 3
    _delays = {0: 0.01, 1: 0.02, 2: 0.06, 3: 0.2}

    def getDefaultSensor(self, kind, *args):
        return Sensor(kind) if int(kind) in Sensor._names else None

    def getSensorList(self, kind=-1):
        return ArrayList([Sensor(item) for item in Sensor._names if int(kind) in (-1, item)])

    def registerListener(self, listener, sensor=None, delay=3, *args):
        listener = real(listener)
        if listener is None or not isinstance(sensor, Sensor):
            return False
        delay = int(delay)
        pause = SensorManager._delays.get(delay, max(0.01, delay / 1000000.0))
        space = _ayu.current()
        entries = space.state.setdefault("sensors", [])
        entries[:] = [item for item in entries if item[0] is not listener or item[1] != sensor]
        entries.append((listener, sensor, pause))
        _follow(space)
        return True

    def unregisterListener(self, listener=None, sensor=None, *args):
        space = _ayu.current()
        entries = space.state.setdefault("sensors", [])
        entries[:] = [item for item in entries if item[0] is not listener or sensor is not None and item[1] != sensor]
        _follow(space)

    def flush(self, *args):
        return False


def _follow(space):
    entries = space.state.get("sensors") or []
    wanted = {}
    for listener, sensor, pause in entries:
        name = Sensor._names[sensor.kind]
        wanted[name] = min(pause, wanted.get(name, 10.0))
    if wanted == space.state.get("motion"):
        return
    space.state["motion"] = wanted
    _ayu.call_quiet("device.motion", wanted)


def moved(space, name, values):
    kind = next((key for key, value in Sensor._names.items() if value == name), None)
    for listener, sensor, pause in list(space.state.get("sensors") or ()):
        if sensor.kind == kind:
            notify(listener, "onSensorChanged", SensorEvent(sensor, [float(item) for item in values], time.monotonic_ns()))


class Sight(JavaObject):
    _path = "android.hardware.camera2.CameraCharacteristics"
    LENS_FACING_FRONT = 0
    LENS_FACING_BACK = 1
    LENS_FACING = "lens"
    FLASH_INFO_AVAILABLE = "flash"
    SENSOR_ORIENTATION = "turn"
    FLASH_INFO_STRENGTH_MAXIMUM_LEVEL = "strength"

    def __init__(self, key="0"):
        self._key = str(key)

    def get(self, key):
        return {"lens": 1 if self._key == "0" else 0, "flash": self._key == "0", "turn": 90, "strength": 100}.get(key)

    def getKeys(self):
        return ArrayList(["lens", "flash", "turn"])


class Cameras(JavaObject):
    _path = "android.hardware.camera2.CameraManager"

    def getCameraIdList(self):
        return ArrayList(["0", "1"])

    def getCameraCharacteristics(self, key):
        return Sight(key)

    def setTorchMode(self, key, value):
        self._light(1.0 if value else 0.0)

    def turnOnTorchWithStrengthLevel(self, key, level):
        self._light(max(0.01, min(1.0, float(level) / 100)))

    def _light(self, level):
        if not _ayu.call_quiet("device.torch", level):
            raise phantom("android.hardware.camera2.CameraAccessException")("the flashlight is not available")

    def openCamera(self, *args):
        _ayu.unsupported("android.hardware.camera2.CameraManager.openCamera")
        raise phantom("android.hardware.camera2.CameraAccessException")("a plugin cannot use the camera on iOS")

    def registerTorchCallback(self, *args):
        pass

    unregisterTorchCallback = registerTorchCallback
    registerAvailabilityCallback = registerTorchCallback
    unregisterAvailabilityCallback = registerTorchCallback


class Prints(JavaObject):
    _path = "android.hardware.fingerprint.FingerprintManager"

    def isHardwareDetected(self):
        return True

    def hasEnrolledFingerprints(self):
        return bool(_ayu.call_quiet("device.secured"))


class Biometrics(JavaObject):
    _path = "androidx.biometric.BiometricManager"
    BIOMETRIC_SUCCESS = 0
    BIOMETRIC_ERROR_HW_UNAVAILABLE = 1
    BIOMETRIC_ERROR_NONE_ENROLLED = 11
    BIOMETRIC_ERROR_NO_HARDWARE = 12

    @staticmethod
    def from_(*args):
        return Biometrics()

    def canAuthenticate(self, *args):
        return 0 if _ayu.call_quiet("device.secured") else 11


setattr(Biometrics, "from", staticmethod(lambda *args: Biometrics()))
Biometrics.Authenticators = provide("androidx.biometric.BiometricManager.Authenticators", BIOMETRIC_STRONG=15, BIOMETRIC_WEAK=255, DEVICE_CREDENTIAL=32768)


class PromptInfo(Bean):
    _path = "androidx.biometric.BiometricPrompt.PromptInfo"


PromptInfo.Builder = PromptInfo


class PromptResult(JavaObject):
    _path = "androidx.biometric.BiometricPrompt.AuthenticationResult"

    def getAuthenticationType(self):
        return 2

    def getCryptoObject(self):
        return None


class Prompt(JavaObject):
    _path = "androidx.biometric.BiometricPrompt"
    ERROR_USER_CANCELED = 10
    ERROR_NEGATIVE_BUTTON = 13
    ERROR_NO_BIOMETRICS = 11
    ERROR_HW_UNAVAILABLE = 1
    PromptInfo = PromptInfo
    AuthenticationResult = PromptResult

    def __init__(self, *args):
        self._listener = next((item for item in reversed(args) if implements(item, "onAuthenticationSucceeded") or isinstance(item, PromptCallback)), None)
        self._info = next((item for item in args if isinstance(item, Bean)), None)

    def authenticate(self, *args):
        info = next((item for item in args if isinstance(item, PromptInfo)), None) or self._info
        listener = next((item for item in args if implements(item, "onAuthenticationSucceeded")), None) or self._listener
        words = [str(info._values.get(key) or "") for key in ("title", "subtitle", "description")] if info is not None else []

        def done(value, error=None):
            if value is True:
                notify(listener, "onAuthenticationSucceeded", PromptResult())
            else:
                notify(listener, "onAuthenticationError", 11 if error else 10, str(error or "Authentication was cancelled"))
        _ayu.call_async("device.unlock", [". ".join(word for word in words if word)], done)

    def cancelAuthentication(self):
        pass


class PromptCallback(JavaObject):
    _path = "androidx.biometric.BiometricPrompt.AuthenticationCallback"


Prompt.AuthenticationCallback = PromptCallback
Prompt.Builder = provide("android.hardware.biometrics.BiometricPrompt.Builder", Bean, build=lambda self: Prompt(self))


class Displays(JavaObject):
    _path = "android.hardware.display.DisplayManager"

    def getDisplay(self, *args):
        return phantom("android.view.Display")()

    def getDisplays(self, *args):
        return ArrayList([self.getDisplay()])

    def registerDisplayListener(self, *args):
        pass

    unregisterDisplayListener = registerDisplayListener


class Phones(JavaObject):
    _path = "android.telephony.PhoneNumberUtils"
    _letters = {char: str(2 + index) for index, group in enumerate(("abc", "def", "ghi", "jkl", "mno", "pqrs", "tuv", "wxyz")) for char in group}

    @staticmethod
    def normalizeNumber(text):
        out = ""
        for char in str(text or ""):
            if char.isdigit():
                out += str(int(char))
            elif char == "+" and not out:
                out = "+"
            elif char.lower() in Phones._letters:
                out += Phones._letters[char.lower()]
        return out

    @staticmethod
    def stripSeparators(text):
        return "".join(char for char in str(text or "") if char.isdigit() or char in "+*#,;")

    @staticmethod
    def isGlobalPhoneNumber(text):
        text = str(text or "").lstrip("+")
        return bool(text) and all(char.isdigit() or char in "-.() " for char in text)

    @staticmethod
    def formatNumber(text, *args):
        return phantom("org.telegram.PhoneFormat.PhoneFormat").getInstance().format(str(text or "")) or str(text or "")

    @staticmethod
    def compare(first, second, *args):
        if not isinstance(first, str) and args:
            first, second = second, args[0]
        first, second = Phones.normalizeNumber(first)[-7:], Phones.normalizeNumber(second)[-7:]
        return bool(first) and first == second

    @staticmethod
    def isEmergencyNumber(text, *args):
        return str(text) in ("112", "911")


class Location(JavaObject):
    _path = "android.location.Location"

    def __init__(self, other=""):
        self._values = {"provider": "", "latitude": 0.0, "longitude": 0.0, "altitude": 0.0, "speed": 0.0, "bearing": 0.0, "accuracy": 0.0, "time": 0}
        self._given = set()
        if isinstance(other, Location):
            self._values.update(other._values)
            self._given |= other._given
        else:
            self._values["provider"] = str(other)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        for start in ("get", "set", "has"):
            key = name[3:4].lower() + name[4:]
            if name.startswith(start) and key in self._values:
                if start == "get":
                    return lambda: self._values[key]
                if start == "has":
                    return lambda: key in self._given

                def change(value):
                    self._given.add(key)
                    self._values[key] = str(value) if key == "provider" else int(value) if key == "time" else float(value)
                return change
        return super().__getattr__(name)

    @staticmethod
    def _between(first, second):
        a, b = 6378137.0, 6356752.3142
        f = (a - b) / a
        one, two = math.atan((1 - f) * math.tan(math.radians(first[0]))), math.atan((1 - f) * math.tan(math.radians(second[0])))
        gap = math.radians(second[1] - first[1])
        turn = gap
        for _ in range(100):
            sine, cosine = math.sin(turn), math.cos(turn)
            sigma_sine = math.hypot(math.cos(two) * sine, math.cos(one) * math.sin(two) - math.sin(one) * math.cos(two) * cosine)
            if not sigma_sine:
                return 0.0, 0.0
            sigma_cosine = math.sin(one) * math.sin(two) + math.cos(one) * math.cos(two) * cosine
            sigma = math.atan2(sigma_sine, sigma_cosine)
            alpha = math.cos(one) * math.cos(two) * sine / sigma_sine
            square = 1 - alpha * alpha
            middle = sigma_cosine - 2 * math.sin(one) * math.sin(two) / square if square else 0.0
            c = f / 16 * square * (4 + f * (4 - 3 * square))
            before, turn = turn, gap + (1 - c) * f * alpha * (sigma + c * sigma_sine * (middle + c * sigma_cosine * (2 * middle * middle - 1)))
            if abs(turn - before) < 1e-12:
                break
        u = square * (a * a - b * b) / (b * b)
        big = 1 + u / 16384 * (4096 + u * (u * (320 - 175 * u) - 768))
        small = u / 1024 * (256 + u * (u * (74 - 47 * u) - 128))
        delta = small * sigma_sine * (middle + small / 4 * (sigma_cosine * (2 * middle * middle - 1) - small / 6 * middle * (4 * sigma_sine * sigma_sine - 3) * (4 * middle * middle - 3)))
        course = math.degrees(math.atan2(math.cos(two) * math.sin(turn), math.cos(one) * math.sin(two) - math.sin(one) * math.cos(two) * math.cos(turn)))
        return b * big * (sigma - delta), course

    @staticmethod
    def distanceBetween(a_lat, a_long, b_lat, b_long, results):
        found = Location._between((float(a_lat), float(a_long)), (float(b_lat), float(b_long)))
        for index, value in enumerate(found[:len(results)]):
            results[index] = value

    def _point(self):
        return self._values["latitude"], self._values["longitude"]

    def distanceTo(self, other):
        return Location._between(self._point(), other._point())[0]

    def bearingTo(self, other):
        return Location._between(self._point(), other._point())[1]

    def set(self, other):
        self._values.update(other._values)

    def getElapsedRealtimeNanos(self):
        return time.monotonic_ns()

    def isFromMockProvider(self):
        return False

    isMock = isFromMockProvider


class Locations(JavaObject):
    _path = "android.location.LocationManager"
    GPS_PROVIDER = "gps"
    NETWORK_PROVIDER = "network"
    PASSIVE_PROVIDER = "passive"
    FUSED_PROVIDER = "fused"

    def isProviderEnabled(self, *args):
        return False

    isLocationEnabled = isProviderEnabled

    def getProviders(self, *args):
        return ArrayList()

    getAllProviders = getProviders

    def getBestProvider(self, *args):
        return None

    def getLastKnownLocation(self, *args):
        _ayu.unsupported("android.location.LocationManager")
        return None

    requestLocationUpdates = getLastKnownLocation
    requestSingleUpdate = getLastKnownLocation

    def getCurrentLocation(self, *args):
        _ayu.unsupported("android.location.LocationManager")
        if args:
            _ayu.later(run_callable, 0, args[-1], None)

    def removeUpdates(self, *args):
        pass


class Geocoder(JavaObject):
    _path = "android.location.Geocoder"

    def __init__(self, *args):
        pass

    @staticmethod
    def isPresent():
        return False

    def getFromLocation(self, *args):
        return ArrayList()

    getFromLocationName = getFromLocation


class Rational(JavaObject):
    _path = "android.util.Rational"

    def __init__(self, top=0, bottom=1):
        top, bottom = int(top), int(bottom)
        if bottom < 0:
            top, bottom = -top, -bottom
        common = math.gcd(top, bottom) or 1
        self.top, self.bottom = top // common, bottom // common

    def getNumerator(self):
        return self.top

    def getDenominator(self):
        return self.bottom

    def floatValue(self):
        return self.top / self.bottom if self.bottom else math.inf if self.top > 0 else math.nan

    doubleValue = floatValue
    __float__ = floatValue

    def intValue(self):
        return int(self.floatValue())

    def equals(self, other):
        return isinstance(other, Rational) and (self.top, self.bottom) == (other.top, other.bottom)

    __eq__ = equals

    def __hash__(self):
        return hash((self.top, self.bottom))

    def __str__(self):
        return str(self.top) + "/" + str(self.bottom)

    toString = __str__


class Timing(JavaObject):
    _path = "android.util.TimingLogger"

    def __init__(self, tag="", label=""):
        self.tag, self.label = str(tag), str(label)
        self.reset()

    def reset(self, *args):
        self.splits = [(time.monotonic(), "")]

    def addSplit(self, label):
        self.splits.append((time.monotonic(), str(label)))

    def dumpToLog(self):
        lines = [self.label + ": begin"]
        lines.extend(self.label + ":      " + str(round((stop[0] - start[0]) * 1000)) + " ms, " + stop[1] for start, stop in zip(self.splits, self.splits[1:]))
        lines.append(self.label + ": end, " + str(round((self.splits[-1][0] - self.splits[0][0]) * 1000)) + " ms")
        for line in lines:
            _ayu.log("info", self.tag + ": " + line)


class PaintFilter(JavaObject):
    _path = "android.graphics.PaintFlagsDrawFilter"

    def __init__(self, *args):
        pass


class ColorSpace(JavaObject):
    _path = "android.graphics.ColorSpace"
    Named = java_enum("android.graphics.ColorSpace.Named", ("SRGB", "LINEAR_SRGB", "EXTENDED_SRGB", "LINEAR_EXTENDED_SRGB", "BT709", "BT2020", "DCI_P3", "DISPLAY_P3", "NTSC_1953", "SMPTE_C", "ADOBE_RGB", "PRO_PHOTO_RGB", "ACES", "ACESCG", "CIE_XYZ", "CIE_LAB"))

    def __init__(self, name=None):
        self.name = name

    @staticmethod
    def get(name):
        return ColorSpace(name)

    def getName(self):
        return str(self.name)

    def isSrgb(self):
        return str(self.name) == "SRGB"

    def isWideGamut(self):
        return str(self.name) in ("DISPLAY_P3", "BT2020", "PRO_PHOTO_RGB")


class Permission(JavaObject):
    _path = "androidx.core.content.PermissionChecker"
    PERMISSION_GRANTED = 0
    PERMISSION_DENIED = -1

    @staticmethod
    def checkSelfPermission(*args):
        return 0

    checkPermission = checkSelfPermission


class ShareIntent(JavaObject):
    _path = "androidx.core.app.ShareCompat.IntentBuilder"

    def __init__(self, *args):
        self.intent = droid.Intent(droid.Intent.ACTION_SEND)
        self._title = None

    @staticmethod
    def from_(*args):
        return ShareIntent()

    def setType(self, value):
        self.intent.setType(value)
        return self

    def setText(self, value):
        self.intent.putExtra(droid.Intent.EXTRA_TEXT, str(value))
        return self

    setHtmlText = setText

    def setSubject(self, value):
        self.intent.putExtra("android.intent.extra.SUBJECT", str(value))
        return self

    def setStream(self, value):
        self.intent.putExtra(droid.Intent.EXTRA_STREAM, value)
        return self

    def addStream(self, value):
        return self.setStream(value)

    def setChooserTitle(self, value):
        self._title = value
        return self

    def getIntent(self):
        return self.intent

    def createChooserIntent(self):
        return droid.Intent.createChooser(self.intent, self._title)

    def startChooser(self):
        droid.start_intent(self.createChooserIntent())


setattr(ShareIntent, "from", staticmethod(lambda *args: ShareIntent()))
provide("androidx.core.app.ShareCompat", IntentBuilder=ShareIntent)


class WindowCompat(JavaObject):
    _path = "androidx.core.view.WindowCompat"

    @staticmethod
    def setDecorFitsSystemWindows(*args):
        pass

    @staticmethod
    def getInsetsController(*args):
        return phantom("android.view.WindowInsetsController")()

    @staticmethod
    def requireViewById(window, key):
        return window.findViewById(key)


def _spot(name):
    def change(params, value):
        setattr(params, name, int(value))
    return change


class Margins(JavaObject):
    _path = "androidx.core.view.MarginLayoutParamsCompat"
    getMarginStart = staticmethod(lambda params: params.leftMargin)
    getMarginEnd = staticmethod(lambda params: params.rightMargin)
    setMarginStart = staticmethod(_spot("leftMargin"))
    setMarginEnd = staticmethod(_spot("rightMargin"))
    isMarginRelative = staticmethod(lambda params: False)


class IconCompat(JavaObject):
    _path = "androidx.core.graphics.drawable.IconCompat"

    def __init__(self, drawable=None):
        self._drawable = drawable
        self._tint = None

    @staticmethod
    def createWithResource(context, value, *args):
        return IconCompat(picture(value))

    @staticmethod
    def createWithBitmap(value):
        return IconCompat(kit.BitmapDrawable(value))

    createWithAdaptiveBitmap = createWithBitmap

    @staticmethod
    def createWithContentUri(value):
        return IconCompat(kit.BitmapDrawable(art.BitmapFactory.decodeFile(_ayu_fs.plain(value))))

    createWithFilePath = createWithContentUri

    @staticmethod
    def createWithData(data, start, size):
        return IconCompat(kit.BitmapDrawable(art.BitmapFactory.decodeByteArray(data, start, size)))

    def loadDrawable(self, *args):
        if self._drawable is not None and self._tint is not None:
            self._drawable.setTint(self._tint)
        return self._drawable

    def setTint(self, value):
        self._tint = value
        return self

    def toIcon(self, *args):
        return self


class Typefaces(JavaObject):
    _path = "androidx.core.graphics.TypefaceCompat"

    @staticmethod
    def create(context, family, *args):
        return phantom("android.graphics.Typeface").create(family, *args)


class ItemAnimator(JavaObject):
    _path = "androidx.recyclerview.widget.RecyclerView.ItemAnimator"
    _times = None

    def __init__(self, *args):
        self._times = {}

    def __getattr__(self, name):
        if name.startswith(("set", "get")) and name.endswith("Duration"):
            if name.startswith("set"):
                return lambda value: self.__dict__.setdefault("_kept", {}).__setitem__(name[3:], int(value))
            return lambda: self.__dict__.get("_kept", {}).get(name[3:], {"AddDuration": 120, "RemoveDuration": 120, "MoveDuration": 250, "ChangeDuration": 250}.get(name[3:], 0))
        return super().__getattr__(name)

    def setSupportsChangeAnimations(self, *args):
        pass

    setDelayAnimations = setSupportsChangeAnimations
    setDelayIncrement = setSupportsChangeAnimations
    setInterpolator = setSupportsChangeAnimations
    setTranslationInterpolator = setSupportsChangeAnimations
    setDurations = setSupportsChangeAnimations
    endAnimations = setSupportsChangeAnimations
    endAnimation = setSupportsChangeAnimations
    runPendingAnimations = setSupportsChangeAnimations

    def getSupportsChangeAnimations(self):
        return False

    isRunning = getSupportsChangeAnimations


class Divider(ui.ItemDecoration):
    _path = "androidx.recyclerview.widget.DividerItemDecoration"
    HORIZONTAL = 0
    VERTICAL = 1

    def __init__(self, context=None, orientation=1):
        self._turn = int(orientation)
        self._line = picture(_code("attr", "listDivider"))

    def setDrawable(self, value):
        self._line = value

    def getDrawable(self):
        return self._line

    def setOrientation(self, value):
        self._turn = int(value)

    def getItemOffsets(self, room, view, parent, state=None):
        if self._line is None:
            room.set(0, 0, 0, 0)
        elif self._turn == 1:
            room.set(0, 0, 0, max(1, self._line.getIntrinsicHeight()))
        else:
            room.set(0, 0, max(1, self._line.getIntrinsicWidth()), 0)

    def onDraw(self, canvas, parent, state=None):
        if self._line is None:
            return
        for index in range(parent.getChildCount()):
            child = parent.getChildAt(index)
            if self._turn == 1:
                top = child.getBottom()
                self._line.setBounds(parent.getPaddingLeft(), top, parent.getWidth() - parent.getPaddingRight(), top + max(1, self._line.getIntrinsicHeight()))
            else:
                left = child.getRight()
                self._line.setBounds(left, parent.getPaddingTop(), left + max(1, self._line.getIntrinsicWidth()), parent.getHeight() - parent.getPaddingBottom())
            self._line.draw(canvas)


class Snap(JavaObject):
    _path = "androidx.recyclerview.widget.LinearSnapHelper"

    def __init__(self, *args):
        self._list = None

    def attachToRecyclerView(self, value):
        self._list = value

    def findSnapView(self, manager):
        return manager.getChildAt(0) if manager is not None and manager.getChildCount() else None

    def calculateDistanceToFinalSnap(self, *args):
        return ArrayList([0, 0])


class Differ(JavaObject):
    _path = "androidx.recyclerview.widget.AsyncListDiffer"

    def __init__(self, adapter=None, callback=None, *args):
        self._adapter = adapter
        self._items = ArrayList()

    def getCurrentList(self):
        return self._items

    def submitList(self, items, done=None):
        self._items = ArrayList(items or ())
        self._adapter.notifyDataSetChanged()
        if done is not None:
            _ayu.later(run_callable, 0, done)


class DiffAdapter(ui.Adapter):
    _path = "androidx.recyclerview.widget.ListAdapter"

    def __init__(self, *args):
        super().__init__()
        self._differ = Differ(self)

    def submitList(self, items, done=None):
        self._differ.submitList(items, done)

    def getCurrentList(self):
        return self._differ.getCurrentList()

    def getItem(self, position):
        return self._differ.getCurrentList()[int(position)]

    def getItemCount(self):
        return len(self._differ.getCurrentList())


class Joined(ui.Adapter):
    _path = "androidx.recyclerview.widget.ConcatAdapter"

    def __init__(self, *args):
        super().__init__()
        self._parts = []
        self._kinds = []
        for item in args:
            for part in item if isinstance(item, (list, tuple)) else [item]:
                if isinstance(part, ui.Adapter):
                    self.addAdapter(part)

    def addAdapter(self, *args):
        index = int(args[0]) if len(args) > 1 else len(self._parts)
        self._parts.insert(index, args[-1])
        args[-1]._list = self
        self.notifyDataSetChanged()
        return True

    def removeAdapter(self, value):
        if value in self._parts:
            self._parts.remove(value)
            self.notifyDataSetChanged()
            return True
        return False

    def getAdapters(self):
        return ArrayList(self._parts)

    def rebuild(self, *args):
        self.notifyDataSetChanged()

    def _find(self, position):
        for part in self._parts:
            count = int(part.getItemCount())
            if position < count:
                return part, position
            position -= count
        raise phantom("java.lang.IndexOutOfBoundsException")(str(position))

    def getItemCount(self):
        return sum(int(part.getItemCount()) for part in self._parts)

    def getItemViewType(self, position):
        part, inner = self._find(int(position))
        key = id(part), int(part.getItemViewType(inner))
        if key not in self._kinds:
            self._kinds.append(key)
        return self._kinds.index(key)

    def getItemId(self, position):
        part, inner = self._find(int(position))
        return part.getItemId(inner)

    def onCreateViewHolder(self, parent, kind):
        owner, inner = self._kinds[int(kind)]
        return next(part for part in self._parts if id(part) == owner).onCreateViewHolder(parent, inner)

    def onBindViewHolder(self, holder, position, *args):
        part, inner = self._find(int(position))
        part.onBindViewHolder(holder, inner)


for _name, _class in {
    "androidx.recyclerview.widget.DefaultItemAnimator": ItemAnimator, "androidx.recyclerview.widget.SimpleItemAnimator": ItemAnimator, "androidx.recyclerview.widget.ChatListItemAnimator": ItemAnimator,
    "androidx.recyclerview.widget.PagerSnapHelper": Snap, "androidx.recyclerview.widget.SnapHelper": Snap, "androidx.recyclerview.widget.LinearSnapHelper": Snap
}.items():
    provide(_name, _class)
provide("androidx.recyclerview.widget.OrientationHelper", HORIZONTAL=0, VERTICAL=1)


class Transformers(JavaObject):
    _path = "androidx.viewpager2.widget.CompositePageTransformer"

    def __init__(self, *args):
        self._items = []

    def addTransformer(self, value):
        self._items.append(value)

    def removeTransformer(self, value):
        if value in self._items:
            self._items.remove(value)

    def transformPage(self, page, position):
        for item in self._items:
            notify(item, "transformPage", page, position)


class MarginTransformer(JavaObject):
    _path = "androidx.viewpager2.widget.MarginPageTransformer"

    def __init__(self, margin=0):
        self._margin = int(margin)

    def transformPage(self, page, position):
        page.setTranslationX(self._margin * float(position))


class Live(JavaObject):
    _path = "androidx.lifecycle.LiveData"

    def __init__(self, *args):
        self._watchers = []
        self._set = bool(args)
        self._value = args[0] if args else None

    def getValue(self):
        return self._value

    def isInitialized(self):
        return self._set

    def setValue(self, value):
        self._value, self._set = value, True
        for watcher in list(self._watchers):
            notify(watcher, "onChanged", value)

    def postValue(self, value):
        _ayu.later(self.setValue, 0, value)

    def observeForever(self, watcher):
        self._watchers.append(watcher)
        if self._set:
            notify(watcher, "onChanged", self._value)

    def observe(self, owner, watcher):
        self.observeForever(watcher)

    def removeObserver(self, watcher):
        self._watchers = [item for item in self._watchers if item is not watcher]

    def removeObservers(self, *args):
        self._watchers = []

    def hasObservers(self):
        return bool(self._watchers)

    hasActiveObservers = hasObservers


class ViewModel(JavaObject):
    _path = "androidx.lifecycle.ViewModel"

    def __init__(self, *args):
        pass

    def onCleared(self):
        pass


Lifecycle = provide("androidx.lifecycle.Lifecycle")
Lifecycle.State = java_enum("androidx.lifecycle.Lifecycle.State", ("DESTROYED", "INITIALIZED", "CREATED", "STARTED", "RESUMED"))
Lifecycle.Event = java_enum("androidx.lifecycle.Lifecycle.Event", ("ON_CREATE", "ON_START", "ON_RESUME", "ON_PAUSE", "ON_STOP", "ON_DESTROY", "ON_ANY"))


class Swatch(JavaObject):
    _path = "androidx.palette.graphics.Palette.Swatch"

    def __init__(self, color, count):
        self.color, self.count = int(color) & 0xffffff | 0xff000000, int(count)

    def getRgb(self):
        return art.signed(self.color)

    def getPopulation(self):
        return self.count

    def getHsl(self):
        hue, light, rich = colorsys.rgb_to_hls(*((self.color >> shift & 255) / 255 for shift in (16, 8, 0)))
        return ArrayList([hue * 360, rich, light])

    def _ink(self, alpha):
        red, green, blue = (self.color >> 16 & 255, self.color >> 8 & 255, self.color & 255)
        bright = 0.299 * red + 0.587 * green + 0.114 * blue > 150
        return art.signed(alpha << 24 | (0 if bright else 0xffffff))

    def getTitleTextColor(self):
        return self._ink(0xb3)

    def getBodyTextColor(self):
        return self._ink(0xde)


class Palette(JavaObject):
    _path = "androidx.palette.graphics.Palette"
    _targets = {"LightVibrant": ((0.55, 0.74, 1.0), (0.35, 1.0, 1.0)), "Vibrant": ((0.3, 0.5, 0.7), (0.35, 1.0, 1.0)), "DarkVibrant": ((0.0, 0.26, 0.45), (0.35, 1.0, 1.0)), "LightMuted": ((0.55, 0.74, 1.0), (0.0, 0.3, 0.4)), "Muted": ((0.3, 0.5, 0.7), (0.0, 0.3, 0.4)), "DarkMuted": ((0.0, 0.26, 0.45), (0.0, 0.3, 0.4))}

    def __init__(self, swatches=()):
        self._swatches = list(swatches)
        most = max((item.count for item in self._swatches), default=1)
        self._chosen, taken = {}, set()
        for name, (light, rich) in Palette._targets.items():
            best, score = None, 0.0
            for item in self._swatches:
                _, saturation, lightness = item.getHsl()
                if id(item) in taken or not (light[0] <= lightness <= light[2] and rich[0] <= saturation <= rich[2]):
                    continue
                value = 0.24 * (1 - abs(saturation - rich[1])) + 0.52 * (1 - abs(lightness - light[1])) + 0.24 * item.count / most
                if value > score:
                    best, score = item, value
            if best is not None:
                taken.add(id(best))
            self._chosen[name] = best

    @staticmethod
    def from_(*args):
        return PaletteBuilder(args[0] if args else None)

    @staticmethod
    def generate(bitmap, *args):
        return PaletteBuilder(bitmap).generate()

    def getSwatches(self):
        return ArrayList(self._swatches)

    def getDominantSwatch(self):
        return max(self._swatches, key=lambda item: item.count, default=None)

    def getDominantColor(self, default=0):
        found = self.getDominantSwatch()
        return found.getRgb() if found is not None else default


def _kinds(name):
    def swatch(self):
        return self._chosen.get(name)

    def color(self, default=0):
        found = self._chosen.get(name)
        return found.getRgb() if found is not None else default
    setattr(Palette, "get" + name + "Swatch", swatch)
    setattr(Palette, "get" + name + "Color", color)


for _name in Palette._targets:
    _kinds(_name)


class PaletteBuilder(JavaObject):
    _path = "androidx.palette.graphics.Palette.Builder"

    def __init__(self, source=None):
        self._source = source
        self._limit = 16

    def maximumColorCount(self, value):
        self._limit = max(1, int(value))
        return self

    def _same(self, *args):
        return self

    resizeBitmapArea = resizeBitmapSize = addFilter = clearFilters = addTarget = clearTargets = clearRegion = _same

    def setRegion(self, left, top, right, bottom):
        self._source = art.Bitmap.createBitmap(self._source, left, top, right - left, bottom - top)
        return self

    def generate(self, listener=None):
        if listener is not None:
            _ayu.spawn(lambda: _ayu.later(notify, 0, listener, "onGenerated", self.generate()), name="palette")
            return None
        return Palette([Swatch(color, count) for color, count in dominant(self._source, self._limit)])


setattr(Palette, "from", staticmethod(Palette.from_))
Palette.Swatch = Swatch
Palette.Builder = PaletteBuilder


def dominant(bitmap, limit=16):
    if bitmap is None:
        return []
    side = 48
    small = art.Bitmap.createScaledBitmap(bitmap, max(1, min(side, bitmap.getWidth())), max(1, min(side, bitmap.getHeight())), True)
    wide, tall = small.getWidth(), small.getHeight()
    pixels = [0] * (wide * tall)
    small.getPixels(pixels, 0, wide, 0, 0, wide, tall)
    boxes = [[((item >> 16) & 255, (item >> 8) & 255, item & 255) for item in pixels if item >> 24 & 255 > 40]]
    if not boxes[0]:
        return []
    while len(boxes) < limit:
        spans = [max(max(pixel[axis] for pixel in box) - min(pixel[axis] for pixel in box) for axis in range(3)) * len(box) ** 0.5 if len(box) > 1 else 0 for box in boxes]
        index = max(range(len(boxes)), key=spans.__getitem__)
        if spans[index] <= 8:
            break
        box = boxes.pop(index)
        axis = max(range(3), key=lambda item: max(pixel[item] for pixel in box) - min(pixel[item] for pixel in box))
        middle = (max(pixel[axis] for pixel in box) + min(pixel[axis] for pixel in box)) / 2
        low, high = [pixel for pixel in box if pixel[axis] <= middle], [pixel for pixel in box if pixel[axis] > middle]
        boxes.extend((low, high))
    out = []
    for box in boxes:
        red, green, blue = (round(sum(pixel[axis] for pixel in box) / len(box)) for axis in range(3))
        out.append((red << 16 | green << 8 | blue, len(box)))
    return sorted(out, key=lambda item: -item[1])


class Pdf(JavaObject):
    _path = "android.graphics.pdf.PdfDocument"

    def __init__(self, *args):
        self._pages = []
        self._open = None

    def startPage(self, info):
        self._open = PdfPage(info)
        return self._open

    def finishPage(self, page):
        self._pages.append(page)
        self._open = None

    def getPages(self):
        return ArrayList([page.info for page in self._pages])

    def writeTo(self, stream):
        stream.write(self._data())

    def _data(self):
        out = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
        places = {}
        size = len(out[0])

        def put(key, body):
            nonlocal size
            data = str(key).encode() + b" 0 obj\n" + body + b"\nendobj\n"
            places[key] = size
            out.append(data)
            size += len(data)
        count = len(self._pages)
        put(1, b"<< /Type /Catalog /Pages 2 0 R >>")
        put(2, b"<< /Type /Pages /Count " + str(count).encode() + b" /Kids [" + b" ".join(str(3 + index * 3).encode() + b" 0 R" for index in range(count)) + b"] >>")
        for index, page in enumerate(self._pages):
            key = 3 + index * 3
            wide, tall = page.info.getPageWidth(), page.info.getPageHeight()
            picture_data, across, down = page._image()
            put(key, ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Resources << /XObject << /I %d 0 R >> >> /Contents %d 0 R >>" % (wide, tall, key + 1, key + 2)).encode())
            put(key + 1, ("<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n" % (across, down, len(picture_data))).encode() + picture_data + b"\nendstream")
            words = ("q %d 0 0 %d 0 0 cm /I Do Q" % (wide, tall)).encode()
            put(key + 2, b"<< /Length " + str(len(words)).encode() + b" >>\nstream\n" + words + b"\nendstream")
        start = size
        total = max(places) + 1
        out.append(b"xref\n0 " + str(total).encode() + b"\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % places[key] for key in range(1, total)))
        out.append(b"trailer\n<< /Size " + str(total).encode() + b" /Root 1 0 R >>\nstartxref\n" + str(start).encode() + b"\n%%EOF\n")
        return b"".join(out)

    def close(self):
        self._pages = []


class PdfInfo(JavaObject):
    _path = "android.graphics.pdf.PdfDocument.PageInfo"

    def __init__(self, width=595, height=842, number=1):
        self._size = (max(1, int(width)), max(1, int(height)))
        self._number = int(number)
        self._room = None

    def setContentRect(self, value):
        self._room = value
        return self

    def create(self):
        return self

    def getPageWidth(self):
        return self._size[0]

    def getPageHeight(self):
        return self._size[1]

    def getPageNumber(self):
        return self._number

    def getContentRect(self):
        return self._room or art.Rect(0, 0, *self._size)


class PdfPage(JavaObject):
    _path = "android.graphics.pdf.PdfDocument.Page"

    def __init__(self, info):
        self.info = info
        self._scale = max(1.0, min(3.0, 2400 / max(info._size)))
        self._bitmap = art.Bitmap.createBitmap(round(info._size[0] * self._scale), round(info._size[1] * self._scale), art.Bitmap.Config.ARGB_8888)
        self._canvas = art.Canvas(self._bitmap)
        self._canvas.drawColor(-1)
        self._canvas.scale(self._scale, self._scale)

    def getCanvas(self):
        return self._canvas

    def getInfo(self):
        return self.info

    def _image(self):
        stream = _ayu_jlang.OutputStream()
        self._bitmap.compress(art.Bitmap.CompressFormat.JPEG, 90, stream)
        return bytes(stream.toByteArray()), self._bitmap.getWidth(), self._bitmap.getHeight()


PdfInfo.Builder = PdfInfo
Pdf.PageInfo = PdfInfo
Pdf.Page = PdfPage


class Access(JavaObject):
    _path = "android.view.accessibility.AccessibilityManager"

    def isEnabled(self):
        return False

    isTouchExplorationEnabled = isEnabled

    def sendAccessibilityEvent(self, *args):
        pass

    addAccessibilityStateChangeListener = sendAccessibilityEvent
    removeAccessibilityStateChangeListener = sendAccessibilityEvent
    interrupt = sendAccessibilityEvent

    def getEnabledAccessibilityServiceList(self, *args):
        return ArrayList()

    getInstalledAccessibilityServiceList = getEnabledAccessibilityServiceList


class Turns(JavaObject):
    _path = "android.view.OrientationEventListener"
    ORIENTATION_UNKNOWN = -1

    def __init__(self, *args):
        pass

    def enable(self):
        pass

    def disable(self):
        pass

    def canDetectOrientation(self):
        return False


class PixelCopy(JavaObject):
    _path = "android.view.PixelCopy"
    SUCCESS = 0
    ERROR_UNKNOWN = 1
    ERROR_TIMEOUT = 2
    ERROR_SOURCE_NO_DATA = 3
    ERROR_SOURCE_INVALID = 4
    ERROR_DESTINATION_INVALID = 5

    @staticmethod
    def request(*args):
        _ayu.unsupported("android.view.PixelCopy")
        listener = next((item for item in args if implements(item, "onPixelCopyFinished") or callable(item) and not isinstance(item, JavaObject)), None)
        if listener is not None:
            _ayu.later(notify, 0, listener, "onPixelCopyFinished", 4)


provide("android.view.InputDevice", SOURCE_KEYBOARD=257, SOURCE_DPAD=513, SOURCE_GAMEPAD=1025, SOURCE_TOUCHSCREEN=4098, SOURCE_MOUSE=8194, SOURCE_STYLUS=16386, SOURCE_TRACKBALL=65540, SOURCE_CLASS_POINTER=2, SOURCE_ANY=-256)
provide("android.view.ViewParent")
provide("android.view.ViewManager")
register({"android.view.ViewTreeObserver": ui._TreeObserver})
for _name in ("OnGlobalLayoutListener", "OnPreDrawListener", "OnDrawListener", "OnScrollChangedListener", "OnWindowFocusChangeListener", "OnWindowAttachListener", "OnGlobalFocusChangeListener"):
    setattr(ui._TreeObserver, _name, provide("android.view.ViewTreeObserver." + _name))


class Jobs(JavaObject):
    _path = "android.app.job.JobScheduler"
    RESULT_FAILURE = 0
    RESULT_SUCCESS = 1

    def schedule(self, *args):
        _ayu.unsupported("android.app.job.JobScheduler")
        return 0

    enqueue = schedule

    def cancel(self, *args):
        pass

    cancelAll = cancel

    def getAllPendingJobs(self):
        return ArrayList()


class Wallpaper(JavaObject):
    _path = "android.app.WallpaperManager"
    FLAG_SYSTEM = 1
    FLAG_LOCK = 2

    @staticmethod
    def getInstance(*args):
        return Wallpaper()

    def setBitmap(self, *args):
        _ayu.unsupported("android.app.WallpaperManager")
        raise IOException("an app cannot change the wallpaper on iOS")

    setResource = setBitmap
    setStream = setBitmap

    def getDesiredMinimumWidth(self):
        return droid.DisplayMetrics().widthPixels

    def getDesiredMinimumHeight(self):
        return droid.DisplayMetrics().heightPixels

    def isWallpaperSupported(self):
        return False

    isSetWallpaperAllowed = isWallpaperSupported

    def getDrawable(self, *args):
        return None

    getFastDrawable = getDrawable
    getWallpaperColors = getDrawable
    getWallpaperInfo = getDrawable


class Speech(JavaObject):
    _path = "android.speech.SpeechRecognizer"
    ERROR_INSUFFICIENT_PERMISSIONS = 9
    ERROR_CLIENT = 5
    ERROR_NO_MATCH = 7

    def __init__(self, *args):
        self._listener = None

    @staticmethod
    def isRecognitionAvailable(*args):
        return False

    isOnDeviceRecognitionAvailable = isRecognitionAvailable

    @staticmethod
    def createSpeechRecognizer(*args):
        return Speech()

    def setRecognitionListener(self, listener):
        self._listener = listener

    def startListening(self, *args):
        _ayu.unsupported("android.speech.SpeechRecognizer")
        if self._listener is not None:
            _ayu.later(notify, 0, self._listener, "onError", 9)

    def stopListening(self):
        pass

    cancel = stopListening
    destroy = stopListening


provide("android.speech.RecognitionListener")
provide("android.speech.RecognizerIntent", ACTION_RECOGNIZE_SPEECH="android.speech.action.RECOGNIZE_SPEECH", EXTRA_LANGUAGE_MODEL="android.speech.extra.LANGUAGE_MODEL", LANGUAGE_MODEL_FREE_FORM="free_form", EXTRA_LANGUAGE="android.speech.extra.LANGUAGE", EXTRA_PROMPT="android.speech.extra.PROMPT", EXTRA_MAX_RESULTS="android.speech.extra.MAX_RESULTS", EXTRA_PARTIAL_RESULTS="android.speech.extra.PARTIAL_RESULTS")


class Sessions(JavaObject):
    _path = "android.media.session.MediaSessionManager"

    def getActiveSessions(self, *args):
        _ayu.unsupported("android.media.session.MediaSessionManager")
        return ArrayList()

    def addOnActiveSessionsChangedListener(self, *args):
        pass

    removeOnActiveSessionsChangedListener = addOnActiveSessionsChangedListener


class Session(Bean):
    _path = "android.media.session.MediaSession"
    FLAG_HANDLES_MEDIA_BUTTONS = 1
    FLAG_HANDLES_TRANSPORT_CONTROLS = 2

    def release(self):
        self._values.clear()

    def getSessionToken(self):
        return self

    def getController(self):
        return self


provide("android.media.session.MediaSession.Callback")


class Quiet(Bean):
    _path = "android.media.audiofx.AudioEffect"
    SUCCESS = 0

    def release(self):
        pass

    def getNumberOfBands(self):
        return 5

    def getNumberOfPresets(self):
        return 0

    def getBandLevelRange(self):
        return ArrayList([-1500, 1500])

    def getCenterFreq(self, band):
        return [60000, 230000, 910000, 3600000, 14000000][int(band) % 5]

    def getCaptureSize(self):
        return 1024

    @staticmethod
    def getCaptureSizeRange():
        return ArrayList([128, 1024])

    @staticmethod
    def getMaxCaptureRate():
        return 20000


for _name in ("Equalizer", "BassBoost", "Virtualizer", "PresetReverb", "EnvironmentalReverb", "LoudnessEnhancer", "Visualizer", "AcousticEchoCanceler", "NoiseSuppressor", "AutomaticGainControl", "DynamicsProcessing"):
    provide("android.media.audiofx." + _name, Quiet)


def _refused(self, *args):
    _ayu.unsupported(type(self)._path)
    raise IOException(type(self)._path + " is not available on iOS")


class Extractor(JavaObject):
    _path = "android.media.MediaExtractor"

    def __init__(self, *args):
        pass

    setDataSource = _refused

    def getTrackCount(self):
        return 0

    def release(self):
        pass


class Codec(JavaObject):
    _path = "android.media.MediaCodec"
    BUFFER_FLAG_KEY_FRAME = 1
    BUFFER_FLAG_END_OF_STREAM = 4
    CONFIGURE_FLAG_ENCODE = 1
    INFO_TRY_AGAIN_LATER = -1
    INFO_OUTPUT_FORMAT_CHANGED = -2

    @staticmethod
    def createDecoderByType(*args):
        return _refused(Codec())

    createEncoderByType = createDecoderByType
    createByCodecName = createDecoderByType


class Muxer(JavaObject):
    _path = "android.media.MediaMuxer"

    def __init__(self, *args):
        _refused(self)


class Format(JavaObject):
    _path = "android.media.MediaFormat"
    KEY_MIME = "mime"
    KEY_WIDTH = "width"
    KEY_HEIGHT = "height"
    KEY_DURATION = "durationUs"
    KEY_BIT_RATE = "bitrate"
    KEY_SAMPLE_RATE = "sample-rate"
    KEY_CHANNEL_COUNT = "channel-count"
    KEY_FRAME_RATE = "frame-rate"
    KEY_I_FRAME_INTERVAL = "i-frame-interval"
    KEY_COLOR_FORMAT = "color-format"
    KEY_MAX_INPUT_SIZE = "max-input-size"
    KEY_ROTATION = "rotation-degrees"
    KEY_AAC_PROFILE = "aac-profile"
    KEY_LANGUAGE = "language"
    MIMETYPE_AUDIO_AAC = "audio/mp4a-latm"
    MIMETYPE_AUDIO_MPEG = "audio/mpeg"
    MIMETYPE_AUDIO_OPUS = "audio/opus"
    MIMETYPE_AUDIO_VORBIS = "audio/vorbis"
    MIMETYPE_AUDIO_FLAC = "audio/flac"
    MIMETYPE_AUDIO_RAW = "audio/raw"
    MIMETYPE_VIDEO_AVC = "video/avc"
    MIMETYPE_VIDEO_HEVC = "video/hevc"
    MIMETYPE_VIDEO_VP8 = "video/x-vnd.on2.vp8"
    MIMETYPE_VIDEO_VP9 = "video/x-vnd.on2.vp9"

    def __init__(self, *args):
        self._values = {}

    @staticmethod
    def createAudioFormat(mime, rate, channels):
        out = Format()
        out._values.update({"mime": str(mime), "sample-rate": int(rate), "channel-count": int(channels)})
        return out

    @staticmethod
    def createVideoFormat(mime, width, height):
        out = Format()
        out._values.update({"mime": str(mime), "width": int(width), "height": int(height)})
        return out

    def containsKey(self, name):
        return str(name) in self._values

    def _read(self, name, default=None):
        return self._values.get(str(name), default)

    getString = getInteger = getLong = getFloat = getByteBuffer = getNumber = _read

    def _write(self, name, value):
        self._values[str(name)] = value

    setString = setInteger = setLong = setFloat = setByteBuffer = _write


for _name, _value in {
    "sensor": SensorManager, "location": Locations, "accessibility": Access, "camera": Cameras, "fingerprint": Prints, "biometric": Biometrics, "display": Displays, "user": UserManager,
    "jobscheduler": Jobs, "wallpaper": Wallpaper, "media_session": Sessions, "shortcut": Shortcuts
}.items():
    system._SERVICES[_name] = _value
for _name, _value in {"SENSOR_SERVICE": "sensor", "LOCATION_SERVICE": "location", "ACCESSIBILITY_SERVICE": "accessibility", "CAMERA_SERVICE": "camera", "FINGERPRINT_SERVICE": "fingerprint", "BIOMETRIC_SERVICE": "biometric", "DISPLAY_SERVICE": "display", "USER_SERVICE": "user", "JOB_SCHEDULER_SERVICE": "jobscheduler", "WALLPAPER_SERVICE": "wallpaper", "MEDIA_SESSION_SERVICE": "media_session", "SHORTCUT_SERVICE": "shortcut"}.items():
    setattr(Context, _name, _value)

for _name in ("NonNull", "Nullable", "Keep", "RequiresApi", "StringRes", "ColorInt", "DrawableRes", "UiThread", "MainThread", "WorkerThread", "CallSuper", "IntDef", "OptIn", "VisibleForTesting"):
    provide("androidx.annotation." + _name, __call__=lambda self, value=None, *args: value)
provide("android.hardware.SensorEventListener")
provide("android.location.LocationListener")
provide("android.graphics.Interpolator")
provide("android.graphics.drawable.Animatable")
provide("android.graphics.drawable.Animatable2")
provide("android.text.style.AlignmentSpan")
provide("android.text.style.LineHeightSpan")
provide("android.text.style.LineBackgroundSpan")
provide("android.text.style.ParagraphStyle")
provide("android.text.style.UpdateAppearance")
provide("android.util.AttributeSet")
register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
register({
    "android.content.res.Resources": droid.Resources,
    "android.os.IBinder": Binder,
    "android.os.PersistableBundle": droid.Bundle,
    "android.content.res.AssetFileDescriptor": Descriptor,
    "android.hardware.biometrics.BiometricManager": Biometrics,
    "android.hardware.biometrics.BiometricPrompt": Prompt,
    "android.hardware.biometrics.BiometricPrompt.AuthenticationCallback": PromptCallback,
    "androidx.core.text.BidiFormatter": Bidi,
    "android.support.v4.media.session.MediaSessionCompat": Session,
    "android.os.StrictMode.VmPolicy": Policy,
    "android.os.StrictMode.VmPolicy.Builder": Policy,
    "android.os.StrictMode.ThreadPolicy.Builder": Policy,
    "androidx.lifecycle.MutableLiveData": Live,
    "androidx.lifecycle.MediatorLiveData": Live,
    "androidx.vectordrawable.graphics.drawable.VectorDrawableCompat": kit.ResourceDrawable
})
