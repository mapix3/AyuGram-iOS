import datetime
import time
import _ayu
import _ayu_tg as tg
from _ayu_java import JavaObject, is_phantom, phantom, register
from _ayu_tg import number

WORDS = """
AppName|AyuGram|AyuGram|AyuGram
OK|OK|ОК|ОК
Cancel|Cancel|Отмена|Скасувати
Copy|Copy|Копировать|Копіювати
Delete|Delete|Удалить|Видалити
Save|Save|Сохранить|Зберегти
Close|Close|Закрыть|Закрити
Done|Done|Готово|Готово
Edit|Edit|Изменить|Змінити
Reply|Reply|Ответить|Відповісти
Forward|Forward|Переслать|Переслати
Send|Send|Отправить|Надіслати
Settings|Settings|Настройки|Налаштування
Yes|Yes|Да|Так
No|No|Нет|Ні
Open|Open|Открыть|Відкрити
View|View|Посмотреть|Переглянути
Share|Share|Поделиться|Поділитися
ShareFile|Share|Поделиться|Поділитися
Loading|Loading...|Загрузка...|Завантаження...
Error|Error|Ошибка|Помилка
ErrorOccurred|An error occurred.|Произошла ошибка.|Сталася помилка.
UnknownError|Unknown error|Неизвестная ошибка|Невідома помилка
TextCopied|Text copied to clipboard|Текст скопирован|Текст скопійовано
MessageCopied|Message copied to clipboard|Сообщение скопировано|Повідомлення скопійовано
LinkCopied|Link copied to clipboard|Ссылка скопирована|Посилання скопійовано
CopyLink|Copy Link|Копировать ссылку|Копіювати посилання
Search|Search|Поиск|Пошук
Reset|Reset|Сбросить|Скинути
Add|Add|Добавить|Додати
Remove|Remove|Убрать|Прибрати
Clear|Clear|Очистить|Очистити
Next|Next|Далее|Далі
Back|Back|Назад|Назад
Retry|Retry|Повторить|Повторити
Continue|Continue|Продолжить|Продовжити
Apply|Apply|Применить|Застосувати
Create|Create|Создать|Створити
Rename|Rename|Переименовать|Перейменувати
Download|Download|Скачать|Завантажити
Update|Update|Обновить|Оновити
Undo|Undo|Отменить|Скасувати
Hide|Hide|Скрыть|Приховати
Show|Show|Показать|Показати
Stop|Stop|Остановить|Зупинити
Info|Info|Информация|Інформація
Warning|Warning|Предупреждение|Попередження
Attention|Attention|Внимание|Увага
AreYouSure|Are you sure?|Точно?|Точно?
AreYouSureDeleteSingleMessage|Are you sure you want to delete this message?|Удалить это сообщение?|Видалити це повідомлення?
DeleteSingleMessagesTitle|Delete message|Удалить сообщение|Видалити повідомлення
Enable|Enable|Включить|Увімкнути
Disable|Disable|Выключить|Вимкнути
Enabled|Enabled|Включено|Увімкнено
Disabled|Disabled|Выключено|Вимкнено
PasswordOn|On|Вкл.|Увімк.
PasswordOff|Off|Выкл.|Вимк.
Default|Default|По умолчанию|За замовчуванням
NoResult|No results|Ничего не найдено|Нічого не знайдено
Online|online|в сети|у мережі
Bot|bot|бот|бот
SavedMessages|Saved Messages|Избранное|Збережене
HiddenName|Deleted Account|Удалённый аккаунт|Видалений акаунт
ArchivedChats|Archived Chats|Архив|Архів
Archive|Archive|В архив|В архів
Unarchive|Unarchive|Вернуть из архива|Повернути з архіву
MarkAsRead|Mark as read|Отметить прочитанным|Позначити прочитаним
MarkAsUnread|Mark as unread|Отметить непрочитанным|Позначити непрочитаним
PinMessage|Pin|Закрепить|Закріпити
UnpinMessage|Unpin|Открепить|Відкріпити
SelectAll|Select all|Выбрать все|Вибрати все
ClearHistory|Clear history|Очистить историю|Очистити історію
DeleteChatUser|Delete chat|Удалить чат|Видалити чат
LeaveChannelMenu|Leave channel|Покинуть канал|Залишити канал
LeaveMegaMenu|Leave group|Покинуть группу|Залишити групу
ChannelJoin|Join|Вступить|Приєднатися
BlockUser|Block user|Заблокировать|Заблокувати
Unblock|Unblock|Разблокировать|Розблокувати
Notifications|Notifications|Уведомления|Сповіщення
ChatsMute|Mute|Выключить звук|Вимкнути звук
ChatsUnmute|Unmute|Включить звук|Увімкнути звук
NotificationsMuted|Notifications muted|Уведомления выключены|Сповіщення вимкнено
NotificationsUnmuted|Notifications unmuted|Уведомления включены|Сповіщення увімкнено
MuteForever|Forever|Навсегда|Назавжди
MuteFor1h|For 1 hour|На 1 час|На 1 годину
MuteFor8h|For 8 hours|На 8 часов|На 8 годин
MuteFor2d|For 2 days|На 2 дня|На 2 дні
Username|Username|Имя пользователя|Ім'я користувача
UserBio|Bio|О себе|Про себе
DescriptionPlaceholder|Description|Описание|Опис
Language|Language|Язык|Мова
Theme|Theme|Тема|Тема
General|General|Основные|Основні
Other|Other|Другое|Інше
TelegramPremium|Telegram Premium|Telegram Premium|Telegram Premium
Translate|Translate|Перевести|Перекласти
TranslateMessage|Translate|Перевести|Перекласти
AttachPhoto|Photo|Фотография|Фото
AttachVideo|Video|Видео|Відео
AttachGif|GIF|GIF|GIF
AttachDocument|File|Файл|Файл
AttachAudio|Voice message|Голосовое сообщение|Голосове повідомлення
AttachRound|Video message|Видеосообщение|Відеоповідомлення
AttachMusic|Music|Музыка|Музика
AttachSticker|Sticker|Стикер|Стікер
AttachLocation|Location|Геопозиция|Геопозиція
AttachContact|Contact|Контакт|Контакт
Poll|Poll|Опрос|Опитування
SaveToGallery|Save to Gallery|Сохранить в галерею|Зберегти в галерею
SaveToDownloads|Save to downloads|Сохранить в загрузки|Зберегти в завантаження
SaveToMusic|Save to music|Сохранить в музыку|Зберегти в музику
PhotoSavedHint|Photo saved to gallery.|Фото сохранено.|Фото збережено.
VideoSavedHint|Video saved to gallery.|Видео сохранено.|Відео збережено.
FileSavedHint|File saved.|Файл сохранён.|Файл збережено.
EditedMessage|edited|изменено|змінено
ForwardedMessage|Forwarded message|Пересланное сообщение|Переслане повідомлення
ScheduleMessage|Schedule message|Отправить позже|Надіслати пізніше
SendWithoutSound|Send without sound|Отправить без звука|Надіслати без звуку
FloodWait|Too many attempts, please try again later.|Слишком много попыток, попробуй позже.|Забагато спроб, спробуй пізніше.
CheckConnection|Please check your internet connection.|Проверь подключение к интернету.|Перевір підключення до інтернету.
Today|Today|Сегодня|Сьогодні
Yesterday|Yesterday|Вчера|Вчора
formatDateAtTime|%1$s at %2$s|%1$s в %2$s|%1$s о %2$s
TodayAtFormatted|today at %1$s|сегодня в %1$s|сьогодні о %1$s
TodayAtFormattedWithToday|today at %1$s|сегодня в %1$s|сьогодні о %1$s
YesterdayAtFormatted|yesterday at %1$s|вчера в %1$s|вчора о %1$s
LastSeenFormatted|last seen %1$s|был(а) %1$s|був(ла) %1$s
LastSeenDateFormatted|last seen %1$s|был(а) %1$s|був(ла) %1$s
LastSeenNow|last seen just now|был(а) только что|щойно був(ла)
Lately|last seen recently|был(а) недавно|нещодавно був(ла)
WithinAWeek|last seen within a week|был(а) на этой неделе|був(ла) цього тижня
WithinAMonth|last seen within a month|был(а) в этом месяце|був(ла) цього місяця
ALongTimeAgo|last seen a long time ago|был(а) давно|був(ла) давно
JoinedFormatted|joined %1$s|вступил(а) %1$s|приєднався(лась) %1$s
BannedUntil|until %1$s|до %1$s|до %1$s
UpdatedJustNow|updated just now|обновлено только что|щойно оновлено
UpdatedFormatted|updated %1$s|обновлено %1$s|оновлено %1$s
AwayTo|%1$s away|в %1$s от тебя|за %1$s від тебе
FromYouTo|%1$s from you|в %1$s от тебя|за %1$s від тебе
MetersShort|%1$s m|%1$s м|%1$s м
KMetersShort|%1$s km|%1$s км|%1$s км
FootsShort|%1$s ft|%1$s фт|%1$s фт
MilesShort|%1$s mi|%1$s ми|%1$s ми
"""
COUNTED = """
Members|member members|участник участника участников|учасник учасники учасників
Subscribers|subscriber subscribers|подписчик подписчика подписчиков|підписник підписники підписників
OnlineCount|online|в_сети|у_мережі
messages|message messages|сообщение сообщения сообщений|повідомлення повідомлення повідомлень
Messages|message messages|сообщение сообщения сообщений|повідомлення повідомлення повідомлень
NewMessages|new_message new_messages|новое_сообщение новых_сообщения новых_сообщений|нове_повідомлення нових_повідомлення нових_повідомлень
Photos|photo photos|фотография фотографии фотографий|фото
Videos|video videos|видео|відео
Files|file files|файл файла файлов|файл файли файлів
Links|link links|ссылка ссылки ссылок|посилання посилання посилань
GIFs|GIF GIFs|GIF|GIF
Stickers|sticker stickers|стикер стикера стикеров|стікер стікери стікерів
EmojiCount|emoji emoji|эмодзи|емодзі
Media|media media|медиафайл медиафайла медиафайлов|медіафайл медіафайли медіафайлів
MusicFiles|track tracks|трек трека треков|трек треки треків
Seconds|second seconds|секунда секунды секунд|секунда секунди секунд
Minutes|minute minutes|минута минуты минут|хвилина хвилини хвилин
Hours|hour hours|час часа часов|година години годин
Days|day days|день дня дней|день дні днів
Weeks|week weeks|неделя недели недель|тиждень тижні тижнів
Months|month months|месяц месяца месяцев|місяць місяці місяців
Years|year years|год года лет|рік роки років
SecondsAgo|second_ago seconds_ago|секунду_назад секунды_назад секунд_назад|секунду_тому секунди_тому секунд_тому
MinutesAgo|minute_ago minutes_ago|минуту_назад минуты_назад минут_назад|хвилину_тому хвилини_тому хвилин_тому
HoursAgo|hour_ago hours_ago|час_назад часа_назад часов_назад|годину_тому години_тому годин_тому
Users|user users|пользователь пользователя пользователей|користувач користувачі користувачів
Chats|chat chats|чат чата чатов|чат чати чатів
Channels|channel channels|канал канала каналов|канал канали каналів
Groups|group groups|группа группы групп|група групи груп
Contacts|contact contacts|контакт контакта контактов|контакт контакти контактів
Views|view views|просмотр просмотра просмотров|перегляд перегляди переглядів
Comments|comment comments|комментарий комментария комментариев|коментар коментарі коментарів
Replies|reply replies|ответ ответа ответов|відповідь відповіді відповідей
Reactions|reaction reactions|реакция реакции реакций|реакція реакції реакцій
Vote|vote votes|голос голоса голосов|голос голоси голосів
Topics|topic topics|тема темы тем|тема теми тем
Accounts|account accounts|аккаунт аккаунта аккаунтов|акаунт акаунти акаунтів
Participants|participant participants|участник участника участников|учасник учасники учасників
Items|item items|элемент элемента элементов|елемент елементи елементів
Times|time times|раз раза раз|раз рази разів
"""
SYMBOLS = {"USD": "$", "EUR": "€", "RUB": "₽", "UAH": "₴", "GBP": "£", "KZT": "₸", "BYN": "Br", "JPY": "¥", "CNY": "CN¥", "INR": "₹", "TRY": "₺", "PLN": "zł", "KRW": "₩", "ILS": "₪", "BRL": "R$", "GEL": "₾", "AMD": "֏", "AZN": "₼", "VND": "₫", "CZK": "Kč", "CAD": "CA$", "AUD": "A$"}
BEHIND = ("EUR", "RUB", "UAH", "KZT", "BYN", "PLN", "CZK", "VND", "GEL", "AMD", "AZN")
DIVIDERS = {1000: ("BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"), 1: ("BIF", "BYR", "CLP", "CVE", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "MGA", "PYG", "RWF", "UGX", "UYI", "VND", "VUV", "XAF", "XOF", "XPF", "XTR"), 10000: ("CLF",), 10: ("MRO",)}
LATIN = dict(zip("абвгдезийклмнопрстуфыэіїєґ", "a b v g d e z i y k l m n o p r s t u f y e i yi ye g".split()))
LATIN.update({"ё": "yo", "ж": "zh", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ь": "", "ю": "yu", "я": "ya", "ў": "u", "қ": "k", "ғ": "g", "ү": "u", "ұ": "u", "ө": "o", "ә": "a", "ң": "n", "һ": "h"})
YEAR = 31536000


def _table(text):
    return {name: values for name, *values in (line.split("|") for line in text.strip().split("\n"))}


STRINGS = _table(WORDS)
PLURALS = _table(COUNTED)


def language():
    return str(_ayu.state["language"]).replace("_", "-").split("-")[0].lower()


def column():
    return {"ru": 1, "uk": 2, "be": 1}.get(language(), 0)


def word(name, fallback=None):
    found = STRINGS.get(name)
    if found is not None and (column() or language() == "en"):
        return found[column()]
    return _ayu.call_quiet("ui.string", name) or (found[0] if found is not None else None) or fallback or name


def filled(name, *values):
    import _ayu_jlang
    return _ayu_jlang.java_format(word(name), list(values))


def quantity(value):
    value = abs(number(value))
    if not column():
        return "one" if value == 1 else "other"
    if value % 10 == 1 and value % 100 != 11:
        return "one"
    return "few" if value % 10 in (2, 3, 4) and value % 100 not in (12, 13, 14) else "many"


def noun(name, value):
    found = PLURALS.get(name)
    if found is None:
        return str(name).lower()
    forms = found[column()].split()
    return forms[min({"one": 0, "few": 1}.get(quantity(value), len(forms) - 1), len(forms) - 1)].replace("_", " ")


def counted(name, value, separator=""):
    amount = tg.LocaleController.formatNumber(value, separator) if separator else str(number(value))
    return amount + " " + noun(name, value)


def stamp(pattern, value):
    import _ayu_jlang
    return _ayu_jlang.date_text(pattern, datetime.datetime.fromtimestamp(number(value)), None, True)


def clock():
    return "HH:mm" if phantom("android.text.format.DateFormat").is24HourFormat() else "h:mm a"


def day_month():
    return "d MMM" if column() else "MMM dd"


def days_ago(value):
    return (datetime.date.today() - datetime.date.fromtimestamp(number(value))).days


def recent(value):
    return abs(time.time() - number(value)) < YEAR


def at_time(value):
    return filled("formatDateAtTime", stamp(day_month() if recent(value) else "dd.MM.yy", value), stamp(clock(), value))


def dated(value):
    days = days_ago(value)
    if days in (0, 1):
        return filled("TodayAtFormatted" if days == 0 else "YesterdayAtFormatted", stamp(clock(), value))
    return at_time(value)


def pattern_of(pattern):
    return phantom("java.text.SimpleDateFormat")(pattern)


class Live:
    def __init__(self, read):
        self.read = read

    def __get__(self, instance, owner=None):
        return self.read()


class LocaleController(JavaObject):
    _path = "org.telegram.messenger.LocaleController"
    nameDisplayOrder = 1
    is24HourFormat = Live(lambda: clock() == "HH:mm")
    isRTL = Live(lambda: language() in ("ar", "fa", "he", "ur"))
    _single = None

    @staticmethod
    def getInstance(*args):
        if LocaleController._single is None:
            LocaleController._single = LocaleController()
        return LocaleController._single

    def getCurrentLocaleInfo(self):
        return tg.LocaleInfo()

    def getCurrentLocale(self):
        return phantom("java.util.Locale").getDefault()

    getSystemDefaultLocale = getCurrentLocale

    def getLanguageOverride(self):
        return None

    @staticmethod
    def _find(args):
        name = next((item for item in args if isinstance(item, tg.Resource)), None)
        if name is not None:
            return name.name, None
        name = next((item for item in args if isinstance(item, str)), "")
        return name, name

    @staticmethod
    def addNbsp(text):
        return str(text).replace(" ", "\u00a0")

    @staticmethod
    def formatString(*args):
        import _ayu_jlang
        template = LocaleController.getString(*args[:2])
        position = 2 if isinstance(args[0], str) and len(args) > 1 and isinstance(args[1], int) else 1
        try:
            return _ayu_jlang.java_format(template, list(args[position:]))
        except Exception:
            return template

    @staticmethod
    def getString(*args):
        name, fallback = LocaleController._find(args)
        if name not in STRINGS and len(args) > 1 and isinstance(args[0], str) and args[0] in STRINGS:
            name = args[0]
        return word(name, fallback)

    @staticmethod
    def formatStringSimple(template, *args):
        import _ayu_jlang
        return _ayu_jlang.java_format(str(template), list(args))

    @staticmethod
    def formatPluralString(name, count, *args):
        return counted(str(getattr(name, "name", name)), count)

    @staticmethod
    def formatPluralStringComma(name, count, *args):
        return counted(str(getattr(name, "name", name)), count, " " if column() else ",")

    formatPluralStringSpaced = formatPluralStringComma

    @staticmethod
    def getPluralString(name, count):
        return "%1$d " + noun(str(name), count)

    @staticmethod
    def getStringParamForNumber(count):
        return quantity(count)

    @staticmethod
    def getServerString(name):
        found = word(name, "")
        return None if found == name else found

    @staticmethod
    def getCurrentLanguageName():
        return {"en": "English", "ru": "Русский", "uk": "Українська"}.get(language(), language())

    @staticmethod
    def getLocaleStringIso639():
        return language()

    getSystemLocaleStringIso639 = getLocaleStringIso639
    getCurrentLanguageShortName = getLocaleStringIso639

    @staticmethod
    def getLocaleAlias(code):
        return {"in": "id", "iw": "he", "jw": "jv", "no": "nb", "tl": "fil", "ji": "yi", "id": "in", "he": "iw", "jv": "jw", "nb": "no", "fil": "tl", "yi": "ji"}.get(str(code))

    @staticmethod
    def formatNumber(value, separator=" "):
        return "{:,}".format(number(value)).replace(",", str(separator))

    @staticmethod
    def formatShortNumber(value, rounded=None):
        value = number(value)
        sign, value = "-" if value < 0 else "", abs(value)
        level = tail = 0
        while value >= 1000:
            value, tail = value // 1000, value % 1000 // 100
            level += 1
        if isinstance(rounded, list) and rounded:
            rounded[0] = int((value + tail / 10) * 1000 ** level)
        return sign + str(value) + ("." + str(tail) if tail and level else "") + ("M" if level == 2 else "K" * level)

    @staticmethod
    def formatDate(value):
        days = days_ago(value)
        if days == 0:
            return stamp(clock(), value)
        if days == 1:
            return word("Yesterday")
        return stamp(day_month() if recent(value) else "dd.MM.yy", value)

    @staticmethod
    def formatDateAudio(value, short=False):
        return stamp(clock(), value) if short and days_ago(value) == 0 else dated(value)

    @staticmethod
    def formatDateTime(value, *args):
        return stamp(clock(), value) if days_ago(value) == 0 and any(item is False for item in args) else dated(value)

    @staticmethod
    def formatDateCallLog(value):
        return stamp(clock(), value) if days_ago(value) == 0 else dated(value)

    formatStoryDate = formatDateCallLog

    @staticmethod
    def formatDateChat(value, check_year=False):
        same = datetime.date.fromtimestamp(number(value)).year == datetime.date.today().year if check_year else recent(value)
        return stamp(("d MMMM" if column() else "MMMM d") if same else ("d MMMM yyyy" if column() else "MMMM d, yyyy"), value)

    formatSectionDate = formatDateChat

    @staticmethod
    def formatSmallDateChat(value, full=False):
        return stamp("d MMM" if datetime.date.fromtimestamp(number(value)).year == datetime.date.today().year and not full else "d MMM yyyy", value)

    @staticmethod
    def formatYearMont(value, always=False):
        return stamp("LLLL yyyy" if always or not recent(value) else "LLLL", value)

    @staticmethod
    def formatYearMonthDay(value, always=False):
        return stamp("d MMMM yyyy" if always or not recent(value) else "d MMMM", value)

    @staticmethod
    def formatDateOnline(value, shorter=None):
        text = dated(value)
        if isinstance(shorter, list) and shorter and days_ago(value) != 0:
            shorter[0] = True
            return text
        return filled("LastSeenFormatted", text)

    formatSeenDate = staticmethod(dated)
    formatImportedDate = staticmethod(lambda value: stamp("dd.MM.yy", value) + ", " + stamp(clock(), value))
    formatDateFull = staticmethod(lambda value: stamp("d MMMM yyyy, " + clock(), value))
    formatDateForBan = staticmethod(lambda value: stamp("dd MMM yyyy, " + clock(), value))
    formatJoined = staticmethod(lambda value: filled("JoinedFormatted", dated(value)))
    formatShortDateTime = staticmethod(lambda value: stamp(day_month() + ", " + clock(), value))

    @staticmethod
    def stringForMessageListDate(value):
        days = days_ago(value)
        if 0 < days < 7:
            return stamp("EEE", value)
        return stamp(clock() if days == 0 else day_month() if recent(value) else "dd.MM.yy", value)

    @staticmethod
    def formatLocationUpdateDate(value):
        minutes = int(time.time() - number(value)) // 60
        if minutes < 1:
            return word("UpdatedJustNow")
        return filled("UpdatedFormatted", counted("MinutesAgo", minutes) if minutes < 60 else dated(value))

    @staticmethod
    def formatDistance(distance, kind=0, imperial=None):
        distance = float(distance)
        if imperial:
            feet = distance * 3.28084
            name, value, short = ("FootsShort", feet, True) if feet < 1000 else ("MilesShort", feet / 5280, False)
        else:
            name, value, short = ("MetersShort", distance, True) if distance < 1000 else ("KMetersShort", distance / 1000, False)
        text = filled(name, str(max(1, int(value))) if short else "%d" % value if value == int(value) else "%.2f" % value)
        return filled({0: "AwayTo", 1: "FromYouTo"}[number(kind)], text) if number(kind) in (0, 1) else text

    @staticmethod
    def formatTTLString(value):
        value = number(value)
        for name, size, limit in (("Seconds", 1, 60), ("Minutes", 60, 3600), ("Hours", 3600, 86400), ("Days", 86400, 604800)):
            if value < limit:
                return counted(name, value // size)
        if 2592000 <= value <= 2678400:
            return counted("Months", value // 2592000)
        days = value // 86400
        return counted("Weeks", days // 7) + (" " + counted("Days", days % 7) if days % 7 else "")

    @staticmethod
    def formatCallDuration(value):
        value = number(value)
        if value > 3600:
            minutes = value % 3600 // 60
            return counted("Hours", value // 3600) + (", " + counted("Minutes", minutes) if minutes else "")
        return counted("Minutes", value // 60) if value > 60 else counted("Seconds", value)

    @staticmethod
    def formatUserStatus(account, user, online=None, shorter=None):
        if user is None or is_phantom(user) or getattr(user, "deleted", False):
            return word("ALongTimeAgo")
        if getattr(user, "bot", False):
            return word("Bot")
        expires = number(getattr(getattr(user, "status", None), "expires", 0) or 0)
        if expires > _ayu.now():
            if isinstance(online, list) and online:
                online[0] = True
            return word("Online")
        if expires <= 0:
            return word({-100: "Lately", -101: "WithinAWeek", -102: "WithinAMonth"}.get(expires, "ALongTimeAgo"))
        return LocaleController.formatDateOnline(expires, shorter)

    @staticmethod
    def getTranslitString(text, only_english=False, *args):
        out = []
        for letter in str(text if text is not None else ""):
            found = LATIN.get(letter.lower())
            out.append(letter if found is None else found.capitalize() if letter.isupper() else found)
        return "".join(out)

    @staticmethod
    def getCurrencyExpDivider(name):
        return next((divider for divider, names in DIVIDERS.items() if str(name) in names), 100)

    def formatCurrencyDecimalString(self, amount, name, with_type=False):
        divider = LocaleController.getCurrencyExpDivider(name)
        text = "%.*f" % (len(str(divider)) - 1, abs(number(amount)) / divider)
        return ("-" if number(amount) < 0 else "") + text + (" " + str(name) if with_type else "")

    def formatCurrencyString(self, amount, *args):
        name = next((item for item in args if isinstance(item, str)), "USD")
        text = self.formatCurrencyDecimalString(amount, name)
        sign, text = ("-", text[1:]) if text.startswith("-") else ("", text)
        symbol = SYMBOLS.get(name)
        if symbol is None:
            return name + " " + sign + text
        return sign + text.replace(".", ",") + " " + symbol if name in BEHIND else sign + symbol + text

    def applyLanguage(self, *args):
        return 0

    @staticmethod
    def getUseImperialSystemType():
        return False

    getFormatterDay = lambda self: pattern_of(clock())
    getFormatterConstDay = getFormatterDay
    getFormatterDayMonth = lambda self: pattern_of(day_month())
    getFormatterWeek = lambda self: pattern_of("EEE")
    getFormatterWeekLong = lambda self: pattern_of("EEEE")
    getFormatterYear = lambda self: pattern_of("dd.MM.yy")
    getFormatterYearMax = lambda self: pattern_of("dd.MM.yyyy")
    getFormatterStats = lambda self: pattern_of("d MMM yyyy, " + clock())
    getFormatterBannedUntil = lambda self: pattern_of("dd MMM yyyy, " + clock())
    getFormatterBannedUntilThisYear = lambda self: pattern_of("dd MMM, " + clock())
    getFormatterMonthYear = lambda self: pattern_of("LLLL yyyy")
    getFormatterScheduleDay = lambda self: pattern_of("d MMM")
    getFormatterScheduleYear = lambda self: pattern_of("d MMM yyyy")
    getChatDate = lambda self: pattern_of("d MMMM" if column() else "MMMM d")
    getChatFullDate = lambda self: pattern_of("d MMMM yyyy" if column() else "MMMM d, yyyy")


for _name in ("formatterDay", "formatterConstDay", "formatterDayMonth", "formatterWeek", "formatterWeekLong", "formatterYear", "formatterYearMax", "formatterStats", "formatterBannedUntil", "formatterBannedUntilThisYear", "formatterMonthYear", "formatterScheduleDay", "formatterScheduleYear", "chatDate", "chatFullDate"):
    setattr(LocaleController, _name, property(getattr(LocaleController, "get" + _name[:1].upper() + _name[1:])))


class BillingController(JavaObject):
    _path = "org.telegram.messenger.BillingController"
    _single = None

    @staticmethod
    def getInstance():
        if BillingController._single is None:
            BillingController._single = BillingController()
        return BillingController._single

    def formatCurrency(self, amount, name="USD", exp=None, *args):
        if exp is None or isinstance(exp, bool):
            return tg.LocaleController.getInstance().formatCurrencyString(number(amount), str(name))
        return tg.LocaleController.getInstance().formatCurrencyString(int(number(amount) * LocaleController.getCurrencyExpDivider(name) / 10 ** number(exp)), str(name))

    def getCurrencyExp(self, name):
        return len(str(LocaleController.getCurrencyExpDivider(name))) - 1

    def isReady(self):
        return False


register({LocaleController._path: LocaleController, BillingController._path: BillingController})
