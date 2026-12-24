import _ayu
import _ayu_rows
import _ayu_ui as ui
from _ayu_java import JavaObject, ArrayList, JavaMeta, hooked, notify, phantom, promises, provide, real, register
from _ayu_ui import BottomSheet, ChatActivity, _NativeScreen


def go(link):
    _ayu.call_quiet("chat.openURL", link)


def number(value, default=0):
    value = real(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class SettingsScreen(_NativeScreen):
    _path = "org.telegram.ui.SettingsActivity"
    _route = "settings"
    _kinds = ()
    _type = 0

    def __init__(self, *args):
        super().__init__(next((item for item in args if isinstance(item, dict)), None))
        self._type = next((item for item in args if isinstance(item, int) and not isinstance(item, bool)), 0)

    def _link(self):
        kinds = type(self)._kinds
        route = kinds[self._type] if 0 <= self._type < len(kinds) and kinds[self._type] else type(self)._route
        return route if "://" in route else "tg://" + route

    def open(self):
        go(self._link())

    def getType(self):
        return self._type

    @hooked
    def fillItems(self, *args):
        return None

    @hooked
    def onClick(self, *args):
        return None

    @hooked
    def onLongClick(self, *args):
        return False


SettingsScreen.SettingCell = _ayu_rows.SettingCell


def _setting(path):
    return "settings/" + path if path else ""


def screen(name, route, kinds=(), **members):
    cls = JavaMeta(name.rsplit(".", 1)[-1], (SettingsScreen,), dict(members, _path="org.telegram.ui." + name, _route=route, _kinds=tuple(kinds)))
    register({"org.telegram.ui." + name: cls})
    return cls


for _name, _route in {
    "LanguageSelectActivity": "language",
    "PrivacySettingsActivity": "privacy",
    "PrivacyUsersActivity": "privacy/blocked",
    "TwoStepVerificationActivity": "privacy/2sv",
    "TwoStepVerificationSetupActivity": "privacy/2sv",
    "AutoDeleteMessagesActivity": "privacy/auto-delete",
    "PasscodeActivity": "privacy/passcode",
    "NotificationsSettingsActivity": "notifications",
    "NotificationsSoundActivity": "notifications",
    "ReactionsDoubleTapManageActivity": "appearance/stickers-and-emoji/emoji/quick-reaction",
    "DataSettingsActivity": "data",
    "DataUsageActivity": "data/usage",
    "DataUsage2Activity": "data/usage",
    "CacheControlActivity": "data/storage",
    "ProxyListActivity": "data/proxy",
    "ProxySettingsActivity": "data/proxy/add-proxy",
    "LiteModeSettingsActivity": "power-saving",
    "FiltersSetupActivity": "folders",
    "FilterCreateActivity": "folders/create",
    "ArchivedStickersActivity": "appearance/stickers-and-emoji/archived",
    "WallpapersListActivity": "appearance/wallpapers",
    "ThemePreviewActivity": "appearance/wallpapers",
    "PeerColorActivity": "profile-color",
    "UserInfoActivity": "edit",
    "ChangeNameActivity": "edit/first-name",
    "ChangeBioActivity": "edit/bio",
    "ChangeUsernameActivity": "edit/username",
    "LogoutActivity": "edit/log-out",
    "LoginActivity": "edit/add-account",
    "QrActivity": "qr-code",
    "PremiumPreviewFragment": "premium",
    "Stars.StarsIntroActivity": "stars",
    "TON.TONIntroActivity": "ton",
    "Business.QuickRepliesActivity": "business",
    "Business.OpeningHoursActivity": "business",
    "Business.LocationActivity": "business"
}.items():
    screen(_name, _setting(_route))

PasscodeActivity = phantom("org.telegram.ui.PasscodeActivity")
PasscodeActivity.TYPE_MANAGE_CODE_SETTINGS = 0
PasscodeActivity.TYPE_SETUP_CODE = 1
PasscodeActivity.TYPE_ENTER_CODE_TO_MANAGE_SETTINGS = 2
PasscodeActivity.determineOpenFragment = staticmethod(lambda *args: PasscodeActivity(0))
UserInfoActivity = phantom("org.telegram.ui.UserInfoActivity")
QrActivity = phantom("org.telegram.ui.QrActivity")

ThemeActivity = screen("ThemeActivity", _setting("appearance"), [_setting(item) for item in ("appearance", "appearance/night-mode", "appearance", "appearance/themes")], THEME_TYPE_BASIC=0, THEME_TYPE_NIGHT=1, THEME_TYPE_OTHER=2, THEME_TYPE_THEMES_BROWSER=3)
PrivacyControlActivity = screen("PrivacyControlActivity", _setting("privacy"), [_setting(item) for item in ("privacy/last-seen", "privacy/invites", "privacy/calls", "privacy/calls/p2p", "privacy/profile-photos", "privacy/forwards", "privacy/phone-number", "privacy/phone-number", "privacy/voice", "privacy/bio", "privacy/messages", "privacy/birthday", "privacy/gifts", "privacy/messages", "privacy/saved-music")], PRIVACY_RULES_TYPE_LASTSEEN=0, PRIVACY_RULES_TYPE_INVITE=1, PRIVACY_RULES_TYPE_CALLS=2, PRIVACY_RULES_TYPE_P2P=3, PRIVACY_RULES_TYPE_PHOTO=4, PRIVACY_RULES_TYPE_FORWARDS=5, PRIVACY_RULES_TYPE_PHONE=6, PRIVACY_RULES_TYPE_ADDED_BY_PHONE=7, PRIVACY_RULES_TYPE_VOICE_MESSAGES=8, PRIVACY_RULES_TYPE_BIO=9, PRIVACY_RULES_TYPE_MESSAGES=10, PRIVACY_RULES_TYPE_BIRTHDAY=11, PRIVACY_RULES_TYPE_GIFTS=12)
SessionsActivity = screen("SessionsActivity", _setting("devices"), [_setting("devices"), _setting("privacy/active-websites")], TYPE_DEVICES=0, TYPE_WEB_SESSIONS=1)
StickersActivity = screen("StickersActivity", _setting("appearance/stickers-and-emoji"), ["", "", "", "", "", _setting("appearance/stickers-and-emoji/emoji")])
DataAutoDownloadActivity = screen("DataAutoDownloadActivity", _setting("data"), [_setting("data/auto-download/mobile"), _setting("data/auto-download/wifi"), _setting("data/auto-download/mobile")])
NotificationsCustomSettingsActivity = screen("NotificationsCustomSettingsActivity", _setting("notifications"), [_setting(item) for item in ("notifications/groups", "notifications/private-chats", "notifications/channels", "notifications/stories", "notifications/reactions")])
SaveToGallerySettingsActivity = screen("SaveToGallerySettingsActivity", _setting("data"), ["", _setting("data/save-to-photos/chats"), _setting("data/save-to-photos/groups"), "", _setting("data/save-to-photos/channels")])
CallLogActivity = screen("CallLogActivity", _setting("calls/all"))
ChannelCreateActivity = screen("ChannelCreateActivity", "new/channel")
NewContactActivity = screen("NewContactActivity", "new/contact")
InviteContactsActivity = screen("InviteContactsActivity", "contacts/invite")
ActionIntroActivity = screen("ActionIntroActivity", _setting("edit"), ["new/channel", "", "", _setting("edit/change-number"), _setting("privacy/passcode"), _setting("devices/link-desktop"), _setting("privacy/passcode")], ACTION_TYPE_CHANNEL_CREATE=0, ACTION_TYPE_CHANGE_PHONE_NUMBER=3, ACTION_TYPE_QR_LOGIN=5, ACTION_TYPE_SET_PASSCODE=6)
FeaturedStickersActivity = screen("FeaturedStickersActivity", _setting("appearance/stickers-and-emoji/trending"))


class Contacts(_NativeScreen):
    _path = "org.telegram.ui.ContactsActivity"

    def __init__(self, arguments=None, *args):
        super().__init__(real(arguments))
        self._target = None

    def setDelegate(self, delegate):
        self._target = real(delegate)

    def open(self):
        if self._target is None:
            go("tg://contacts")
            return
        import _ayu_tg

        def done(value, error=None):
            if not value:
                return
            user = _ayu_tg.user_of(int(value[0]))
            if user is None:
                return
            notify(self._target, "didSelectContact", user, None, self)
        _ayu.call_async("chat.pickPeer", [{"users": True}], done)


class Group(_NativeScreen):
    _path = "org.telegram.ui.GroupCreateActivity"

    def __init__(self, arguments=None, *args):
        super().__init__(real(arguments))
        self._target = None

    def setDelegate(self, delegate):
        self._target = real(delegate)

    setDelegate2 = setDelegate

    def setSelectedContacts(self, *args):
        pass

    def open(self):
        if self._target is None:
            go("tg://new/group")
            return
        import _ayu_tg

        def done(value, error=None):
            if not value:
                return
            ids = ArrayList([int(item) for item in value])
            if promises(self._target, Group.GroupCreateActivityDelegate):
                notify(self._target, "didSelectUsers", ids)
            else:
                notify(self._target, "didSelectUsers", ArrayList([item for item in map(_ayu_tg.user_of, ids) if item is not None]), 0)
        _ayu.call_async("chat.pickPeer", [{"users": True, "multiple": True}], done)


class Topics(ChatActivity):
    _path = "org.telegram.ui.TopicsFragment"


class Peer(_NativeScreen):
    _path = "org.telegram.ui.ChatEditActivity"

    def __init__(self, *args):
        super().__init__(next((item for item in args if isinstance(item, dict)), None))
        self._chosen = next((item for item in args if isinstance(item, int) and not isinstance(item, bool)), 0)

    def getDialogId(self):
        found = ChatActivity._dialog(self)
        return found or (-abs(self._chosen) if self._chosen else 0)

    def open(self):
        target = self.getDialogId()
        if target:
            _ayu.call_quiet("chat.openPeer", str(target), {"profile": True})
        else:
            _ayu.unsupported(type(self)._path)


for _name in ("ChatUsersActivity", "ChatLinkActivity", "ManageLinksActivity", "StatisticActivity", "ChatRightsEditActivity", "ChatReactionsEditActivity", "ChannelAdminLogActivity", "MemberRequestsActivity", "GroupStickersActivity", "Components.MediaActivity", "PermanentLinkBottomSheet", "ChannelMonetizationLayout"):
    register({"org.telegram.ui." + _name: JavaMeta(_name.rsplit(".", 1)[-1], (Peer,), {"_path": "org.telegram.ui." + _name})})


class NewContact(BottomSheet):
    _path = "org.telegram.ui.NewContactBottomSheet"

    def __init__(self, *args):
        super().__init__(None)

    def show(self, *args):
        go("tg://new/contact")
        return self


class Embed(BottomSheet):
    _path = "org.telegram.ui.Components.EmbedBottomSheet"

    @staticmethod
    def show(fragment=None, message=None, provider=None, title=None, description=None, original=None, link=None, *args):
        target = str(real(original) or real(link) or "")
        if target:
            go(target)


class Story(JavaObject):
    _path = "org.telegram.ui.Stories.recorder.StoryRecorder"
    _shown = []

    @staticmethod
    def getInstance(*args):
        if not Story._shown:
            Story._shown.append(Story())
        return Story._shown[0]

    @staticmethod
    def isVisible():
        return False

    def open(self, *args):
        go("tg://post/photo")

    openEdit = open
    openRepost = open

    def close(self, *args):
        pass


class Scan(JavaObject):
    _path = "org.telegram.ui.CameraScanActivity"
    TYPE_MRZ = 0
    TYPE_QR = 1
    TYPE_QR_LOGIN = 2
    TYPE_QR_WEB_BOT = 3

    def __init__(self, *args):
        pass

    @staticmethod
    def showAsSheet(*args):
        go("tg://settings/qr-code/scan")
        return ArrayList()


Scan.CameraScanActivityDelegate = provide("org.telegram.ui.CameraScanActivity.CameraScanActivityDelegate")
Contacts.ContactsActivityDelegate = provide("org.telegram.ui.ContactsActivity.ContactsActivityDelegate")
Group.GroupCreateActivityDelegate = provide("org.telegram.ui.GroupCreateActivity.GroupCreateActivityDelegate")
Group.ContactsAddActivityDelegate = provide("org.telegram.ui.GroupCreateActivity.ContactsAddActivityDelegate")


class AyuScreen(SettingsScreen):
    _path = "com.radolyn.ayugram.ui.preferences.AyuGramPreferencesActivity"
    _route = "ayugram://settings"


for _name, _route in {
    "com.exteragram.messenger.preferences.MainPreferencesActivity": "settings",
    "com.exteragram.messenger.preferences.GeneralPreferencesActivity": "settings",
    "com.exteragram.messenger.preferences.AppearancePreferencesActivity": "appearancesettings",
    "com.exteragram.messenger.preferences.ChatsPreferencesActivity": "settings",
    "com.exteragram.messenger.preferences.CameraPreferencesActivity": "video",
    "com.exteragram.messenger.preferences.OtherPreferencesActivity": "settings",
    "com.exteragram.messenger.preferences.updater.UpdaterBottomSheet": "checkupdates",
    "com.exteragram.messenger.ai.ui.activities.AiPreferencesActivity": "assistant",
    "com.radolyn.ayugram.ui.preferences.GhostModePreferencesActivity": "ghost",
    "com.radolyn.ayugram.ui.preferences.SpyPreferencesActivity": "savehistory",
    "com.radolyn.ayugram.ui.preferences.AyuCustomizationPreferencesActivity": "appearancesettings",
    "com.radolyn.ayugram.ui.AyuMessageHistory": "history"
}.items():
    register({_name: JavaMeta(_name.rsplit(".", 1)[-1], (SettingsScreen,), {"_path": _name, "_route": "ayugram://" + _route, "_kinds": ()})})

register({"com.radolyn.ayugram.preferences.AyuGramPreferencesActivity": AyuScreen})
register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
