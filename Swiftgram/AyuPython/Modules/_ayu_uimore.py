import datetime
import re
import time
import _ayu
import _ayu_drawables as kit
import _ayu_graphics as art
import _ayu_ui as ui
from _ayu_java import ArrayList, HashMap, implements, is_phantom, java_enum, notify, phantom, run_callable
from _ayu_ui import Bulletin, Dialog, LayoutHelper, Theme, ThemeKey


def controllers():
    import _ayu_tg
    return _ayu_tg


def extends(target):
    def apply(source):
        for name, value in vars(source).items():
            if not name.startswith("__"):
                setattr(target, name, value)
        return target
    return apply


def said(name):
    return phantom("org.telegram.messenger.LocaleController").getString(name)


def spoken(english, russian, ukrainian):
    return {"ru": russian, "be": russian, "uk": ukrainian}.get(str(_ayu.state["language"])[:2], english)


def texts_in(args):
    return [item for item in args if isinstance(item, str) or implements(item, "describe")]


def actions_in(args):
    return [item for item in args if item is not None and not is_phantom(item) and (implements(item, "run") or callable(item) and type(item).__name__ in ("function", "method", "builtin_function_or_method", "partial"))]


def named(value):
    tools = controllers()
    if isinstance(value, int):
        return tools.DialogObject.getName(value)
    return str(getattr(value, "first_name", "") or getattr(value, "title", "") or "")


FileType = java_enum("org.telegram.ui.Components.BulletinFactory.FileType", ("PHOTO", "PHOTOS", "VIDEO", "VIDEOS", "MEDIA", "PHOTO_TO_DOWNLOADS", "VIDEO_TO_DOWNLOADS", "GIF", "GIF_TO_DOWNLOADS", "AUDIO", "AUDIOS", "UNKNOWN", "UNKNOWNS", "STICKER"))


@extends(ui.BulletinFactory)
class BulletinFactory:
    FileType = FileType

    def createSimpleLargeBulletin(self, icon, title, subtitle="", *args):
        return Bulletin(title, subtitle, icon)

    def createImageBulletin(self, icon, text="", *args):
        return Bulletin(text, "", icon if isinstance(icon, int) else None)

    def createStaticEmojiBulletin(self, document, text="", *args):
        return self.createEmojiBulletin(document, text, *args)

    def createEmojiBulletin(self, emoji, *args):
        texts, actions = texts_in(args), actions_in(args)
        text = texts[0] if texts else ""
        if isinstance(emoji, str) and texts:
            text = phantom("android.text.SpannableStringBuilder")(emoji + " ").append(text)
        elif isinstance(emoji, str):
            text = emoji
        return Bulletin(text, "", None, texts[-1] if actions and len(texts) > 1 else None, actions[-1] if actions else None)

    def createUsersBulletin(self, users, *args):
        texts = texts_in(args)
        return Bulletin(texts[0] if texts else ", ".join(filter(None, map(named, users or ()))), texts[1] if len(texts) > 1 else "", "contact_check")

    createChatsBulletin = createUsersBulletin

    def createUsersAddedBulletin(self, users, chat=None, *args):
        names = ", ".join(filter(None, map(named, users or ())))
        return Bulletin(spoken("%s added to %s", "%s теперь в чате «%s»", "%s тепер у чаті «%s»") % (names, named(chat)), "", "contact_check")

    def createDownloadBulletin(self, kind=None, *args):
        name = str(getattr(kind, "name", lambda: "")() or "")
        text = said("PhotoSavedHint" if name.startswith("PHOTO") else "VideoSavedHint" if name.startswith(("VIDEO", "GIF")) else "FileSavedHint")
        return Bulletin(text, "", "ic_download")

    def createReportSent(self, *args):
        return Bulletin(spoken("Report sent", "Жалоба отправлена", "Скаргу надіслано"), "", "chats_infotip")

    createAdReportedBulletin = createReportSent

    def createMessagesTaggedBulletin(self, count=1, *args):
        actions = actions_in(args)
        return Bulletin(spoken("Message tagged", "Метка добавлена", "Мітку додано"), "", None, said("View") if actions else None, actions[-1] if actions else None)

    @staticmethod
    def createSaveToGalleryBulletin(place=None, *args):
        flags = [item for item in args if isinstance(item, bool)]
        return Bulletin(said("VideoSavedHint" if flags and flags[0] else "PhotoSavedHint"), "", "ic_save_to_gallery")

    @staticmethod
    def createMuteBulletin(fragment=None, *args):
        flags = [item for item in args if isinstance(item, bool)]
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        muted = flags[0] if flags else not numbers or numbers[0] != 4
        return Bulletin(said("NotificationsMuted" if muted else "NotificationsUnmuted"), "", "ic_mute" if muted else "ic_unmute")

    @staticmethod
    def createPinMessageBulletin(*args):
        return Bulletin(spoken("Message pinned", "Сообщение закреплено", "Повідомлення закріплено"), "", "ic_pin")

    @staticmethod
    def createUnpinMessageBulletin(*args):
        return Bulletin(spoken("Message unpinned", "Сообщение откреплено", "Повідомлення відкріплено"), "", "ic_unpin")

    @staticmethod
    def makeForError(error):
        text = str(getattr(error, "text", None) or error or "")
        return Bulletin(said("FloodWait") if text.startswith("FLOOD_WAIT") else text or said("ErrorOccurred"), "", "error")

    @staticmethod
    def showError(error):
        return ui.BulletinFactory.makeForError(error).show()


def _choice(title, options, picked):
    dialog = Dialog(None)
    if title:
        dialog.setTitle(title)
    dialog.set_items(list(options), lambda owner, index: picked(index))
    dialog.setNegativeButton(said("Cancel"), None)
    return dialog


def _dates(title, start, done):
    dialog = phantom("android.app.DatePickerDialog")(None, lambda view, year, month, day: done(year, month, day), start.year, start.month - 1, start.day)
    if title:
        dialog.setTitle(title)
    return dialog


def _start(value):
    return datetime.datetime.fromtimestamp(value if value and value > 0 else time.time())


@extends(ui.AlertsCreator)
class AlertsCreator:
    @staticmethod
    def createSingleChoiceDialog(activity, options, title="", selected=-1, listener=None, *args):
        labels = [("\u2713 " if index == selected else "") + str(item) for index, item in enumerate(options or ())]
        dialog = _choice(title, labels, lambda index: notify(listener, "onClick", dialog, index))
        return dialog

    @staticmethod
    def createMuteAlert(fragment, dialog_id=0, *args):
        settings = (0, 1, 2, 3, 4)
        topic = next((item for item in args if isinstance(item, int) and not isinstance(item, bool)), 0)
        names = [said("MuteFor1h"), said("MuteFor8h"), said("MuteFor2d"), said("MuteForever"), said("ChatsUnmute")]
        return _choice(said("Notifications"), names, lambda index: controllers().NotificationsController.getInstance().setDialogNotificationsSettings(dialog_id, topic, settings[index]))

    @staticmethod
    def createDeleteMessagesAlert(fragment, *args):
        tools = controllers()
        messages = []
        for item in args:
            if isinstance(item, tools.MessageObject):
                messages.append(item)
            elif implements(item, "getPosition") or type(item).__name__ == "GroupedMessages":
                messages.extend(getattr(item, "messages", None) or ())
            elif isinstance(item, (list, tuple)):
                for part in item:
                    messages.extend(value for value in (part.values() if isinstance(part, dict) else [part]) if isinstance(value, tools.MessageObject))
        found = {item.getId(): item for item in messages}
        if not found:
            return None
        dialog_id = next(iter(found.values())).getDialogId()
        actions = actions_in(args)
        channel = tools.ChatObject.isChannel(-dialog_id) if dialog_id < 0 else False

        def remove(everyone):
            tools.MessagesController.getInstance().deleteMessages(ArrayList(found), None, None, dialog_id, everyone)
            if actions:
                run_callable(actions[0])
        dialog = Dialog(None)
        dialog.setTitle(said("DeleteSingleMessagesTitle"))
        dialog.setMessage(said("AreYouSureDeleteSingleMessage") if len(found) == 1 else spoken("Delete %d messages?", "Удалить сообщения (%d)?", "Видалити повідомлення (%d)?") % len(found))
        dialog.setPositiveButton(said("Delete"), lambda *values: remove(channel))
        if not channel and dialog_id != _ayu.state["me"]:
            dialog.setNeutralButton(spoken("Delete for everyone", "Удалить у всех", "Видалити в усіх"), lambda *values: remove(True))
        dialog.setNegativeButton(said("Cancel"), None)
        dialog.makeButtonRed(-1)
        dialog.show()
        return dialog

    @staticmethod
    def createClearOrDeleteDialogAlert(fragment, clear=False, *args):
        callback = next(iter(reversed(actions_in(args))), None)
        dialog = Dialog(None)
        dialog.setTitle(said("ClearHistory" if clear else "DeleteChatUser"))
        dialog.setMessage(said("AreYouSure"))
        dialog.setPositiveButton(said("ClearHistory" if clear else "DeleteChatUser"), lambda *values: notify(callback, "run", False))
        dialog.setNegativeButton(said("Cancel"), None)
        dialog.makeButtonRed(-1)
        dialog.show()
        return dialog

    @staticmethod
    def createScheduleDatePickerDialog(context, *args):
        delegate = next((item for item in args if implements(item, "didSelectDate") or type(item).__name__ in ("function", "method")), None)
        given = next((item for item in args if isinstance(item, int) and not isinstance(item, bool) and 1000000000 < item < 4102444800), 0)
        start = _start(given or time.time() + 3600)

        def dated(year, month, day):
            def timed(view, hour, minute):
                notify(delegate, "didSelectDate", True, int(datetime.datetime(year, month + 1, day, hour, minute).timestamp()), 0)
            phantom("android.app.TimePickerDialog")(None, timed, start.hour, start.minute, True).show()
        dialog = _dates(said("ScheduleMessage"), start, dated)
        dialog.show()
        return dialog

    @staticmethod
    def createDatePickerDialog(context, *args):
        texts = texts_in(args)
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        delegate = next((item for item in reversed(args) if implements(item, "didSelectDate") or type(item).__name__ in ("function", "method")), None)
        if len(numbers) < 6:
            return AlertsCreator.createScheduleDatePickerDialog(context, *args)
        day, month, year = numbers[3:6]
        now = datetime.datetime.now()
        start = now if day < 0 or month < 0 else now.replace(day=1, year=year if year > 0 else now.year, month=month + 1)
        dialog = _dates(texts[0] if texts else "", start, lambda *values: notify(delegate, "didSelectDate", *values))
        if day > 0 and month >= 0:
            dialog.updateDate(start.year, month, day)
        return dialog

    @staticmethod
    def createCalendarPickerDialog(context, minimum=0, callback=None, *args):
        dialog = _dates("", _start(max(time.time(), float(minimum) / 1000 if minimum else 0)), lambda year, month, day: notify(callback, "run", int(datetime.datetime(year, month + 1, day).timestamp())))
        dialog.show()
        return dialog

    @staticmethod
    def showFloodWaitAlert(error, fragment=None, *args):
        text = str(getattr(error, "text", error) or "")
        found = re.search(r"FLOOD_WAIT_(\d+)", text)
        if found is None:
            return None
        delay = phantom("org.telegram.messenger.LocaleController").formatTTLString(int(found.group(1)))
        return ui.AlertsCreator.createSimpleAlert(None, "AyuGram", spoken("Please try again in %s.", "Попробуй снова через: %s.", "Спробуй знову через: %s.") % delay).show()

    @staticmethod
    def createAccountSelectDialog(*args):
        return None


@extends(ui.LaunchActivity)
class LaunchActivity:
    isActive = True
    isResumed = True

    @staticmethod
    def makeRipple(*args):
        pass

    @staticmethod
    def whenResumed(action):
        run_callable(action)


@extends(LayoutHelper)
class Layouts:
    getSize = staticmethod(LayoutHelper._size)

    @staticmethod
    def createFrameMarginPx(width, height, gravity=0, *margins):
        params = LayoutHelper._build(width, height, 0.0, gravity)
        params.setMargins(*[int(item) for item in margins[:4]])
        return params


def _tint(color):
    return art.PorterDuffColorFilter(color, art.PorterDuff.Mode.MULTIPLY)


def _hsv(color):
    values = [0.0, 0.0, 0.0]
    art.Color.colorToHSV(color, values)
    return values


def _bounded(value):
    return max(0.0, min(1.0, value))


@extends(Theme)
class Colors:
    AUTO_NIGHT_TYPE_SCHEDULED = 1
    AUTO_NIGHT_TYPE_AUTOMATIC = 2
    AUTO_NIGHT_TYPE_SYSTEM = 3
    RIPPLE_MASK_CIRCLE_TO_BOUND_EDGE = 3
    RIPPLE_MASK_CIRCLE_TO_BOUND_CORNER = 4
    RIPPLE_MASK_CIRCLE_AUTO = 5
    RIPPLE_MASK_ROUNDRECT_6DP = 7
    selectedAutoNightType = 0
    themes = ArrayList([Theme.ThemeInfo()])
    themesDict = HashMap()
    getDefaultColor = Theme.getColor
    getNonAnimatedColor = Theme.getColor
    createCommonChatResources = Theme.createChatResources
    saveCurrentTheme = Theme.createChatResources
    reloadAllResources = Theme.createChatResources

    @staticmethod
    def isCurrentThemeDay():
        return not Theme.isCurrentThemeDark()

    @staticmethod
    def getTheme(name=None):
        return Theme.getActiveTheme()

    @staticmethod
    def adaptHSV(color, saturation, value):
        found = _hsv(color)
        return art.Color.HSVToColor(art.Color.alpha(color), [found[0], _bounded(found[1] + saturation), _bounded(found[2] + value)])

    @staticmethod
    def adaptHue(color, source):
        return art.Color.HSVToColor(art.Color.alpha(color), [_hsv(source)[0]] + _hsv(color)[1:])

    @staticmethod
    def setDrawableColor(drawable, color):
        if isinstance(drawable, kit.ShapeDrawable):
            drawable.getPaint().setColor(color)
            drawable.invalidateSelf()
        elif isinstance(drawable, kit.Drawable):
            drawable.setColorFilter(_tint(color))

    @staticmethod
    def setDrawableColorByKey(drawable, key):
        Theme.setDrawableColor(drawable, Theme.getColor(key))

    @staticmethod
    def setSelectorDrawableColor(drawable, color, selected=False):
        if not isinstance(drawable, kit.RippleDrawable):
            return
        if selected:
            drawable.setColor(phantom("android.content.res.ColorStateList").valueOf(color))
            return
        inner = drawable.getDrawable(0) if drawable.getNumberOfLayers() else None
        if implements(inner, "setColor"):
            inner.setColor(color)
        else:
            Theme.setDrawableColor(inner, color)

    @staticmethod
    def setCombinedDrawableColor(drawable, color, icon=False):
        if isinstance(drawable, kit.CombinedDrawable):
            found = drawable.getIcon() if icon else drawable.getBackground()
            if isinstance(found, kit.GradientDrawable):
                found.setColor(color)
            else:
                Theme.setDrawableColor(found, color)

    @staticmethod
    def getThemedDrawable(context, resource=None, key=0, *args):
        if not isinstance(resource, int):
            return None
        drawable = phantom("androidx.core.content.ContextCompat").getDrawable(context, resource)
        if drawable is not None:
            drawable = drawable.mutate()
            drawable.setColorFilter(_tint(Theme.getColor(key) if isinstance(key, ThemeKey) else key))
        return drawable

    getThemedDrawableByKey = getThemedDrawable
    createEmojiIconSelectorDrawable = getThemedDrawable

    @staticmethod
    def createCircleDrawableWithIcon(size, icon, *args):
        return Colors._iconic(Theme.createCircleDrawable(size, 0xffffffff), icon, size)

    @staticmethod
    def createRoundRectDrawableWithIcon(radius, icon, *args):
        return Colors._iconic(Theme.createRoundRectDrawable(radius, 0xffffffff), icon)

    @staticmethod
    def _iconic(back, icon, size=0):
        drawable = icon if isinstance(icon, kit.Drawable) else phantom("androidx.core.content.ContextCompat").getDrawable(None, icon)
        out = kit.CombinedDrawable(back, drawable)
        if size:
            out.setCustomSize(size, size)
        return out

    @staticmethod
    def createEditTextDrawable(context, *args):
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        return kit.InsetDrawable(Theme._shape(numbers[0] if numbers else Theme.getColor("windowBackgroundWhiteInputField")), 0, int(ui.DENSITY * 30), 0, 0)

    @staticmethod
    def createSelectorWithBackgroundDrawable(color, *args):
        return Theme._shape(color, 0, True)

    @staticmethod
    def getRoundRectSelectorDrawable(*args):
        return Theme._shape(0, args[0] if len(args) > 1 else 0, True)

    @staticmethod
    def getRoundRectSelectorWithBackgroundDrawable(radius, color=0, *args):
        return Theme._shape(color, radius, True)

    @staticmethod
    def createInsetRoundRectDrawable(color, radius, inset=0, *args):
        return kit.InsetDrawable(Theme._shape(color, radius), int(inset))

    @staticmethod
    def createServiceDrawable(radius, *args):
        return Theme._shape(Theme.getColor("chat_serviceBackground"), radius)
