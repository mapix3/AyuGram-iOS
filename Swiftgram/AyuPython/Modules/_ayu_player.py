import threading
import time
import _ayu
import _ayu_fs
import _ayu_tg as tg
import _ayu_tl
from _ayu_java import ArrayList, JavaObject, is_phantom, phantom, register
from _ayu_locale import Live
from _ayu_tg import MessageObject, NotificationCenter, document_kind, make, number, peer_tl
from _ayu_tgmore import Field, extends

TICK = 250
PATIENCE = 4.0
LOOPS = (0, 2, 1)


def post(name, *args):
    NotificationCenter.getInstance()._tell(getattr(NotificationCenter, name), *args)


def key_of(state):
    return (number(state["dialogId"]), number(state["messageId"])) if state else None


def empty(value):
    return value is None or is_phantom(value)


class Deck:
    def __init__(self):
        self.guard = threading.RLock()
        self.state, self.stamp = {}, 0.0
        self.message = self.items = self.wanted = None
        self.limit = 0.0
        self.followed = self.ticking = self.sought = False
        self.speeds = {True: 1.0, False: 1.0}

    @property
    def key(self):
        return key_of(self.state)

    @property
    def duration(self):
        return float(self.state.get("duration") or 0)

    def keep(self, state):
        self.state, self.stamp = dict(state), time.monotonic()
        if state:
            self.speeds[state.get("kind") != "voice"] = float(state.get("speed") or 1)

    def follow(self):
        if not self.followed:
            self.followed = True
            found = _ayu.call_quiet("player.state") or {}
            with self.guard:
                if not self.state:
                    self.keep(found)
        return self

    def moving(self):
        return bool(self.state) and not self.state.get("paused") and not self.state.get("loading")

    def position(self):
        spot = float(self.state.get("position") or 0)
        if self.moving():
            spot += (time.monotonic() - self.stamp) * float(self.state.get("speed") or 1)
        return max(0.0, min(spot, self.duration) if self.duration else spot)

    def progress(self):
        return self.position() / self.duration if self.duration else 0.0

    def same(self, message):
        return not empty(message) and self.state and self.key == (message.getDialogId(), message.getId())

    def playing(self):
        key = self.key
        if key is None:
            return None
        if self.message is None or not self.same(self.message):
            self.message = self.find(key)
        return self.message

    def find(self, key):
        owner = _ayu_tl.native_object("tg.message", str(key[0]), key[1])
        if owner is None:
            attribute = make("documentAttributeAudio", voice=self.state.get("kind") == "voice", duration=int(self.duration), title=self.state.get("title") or None, performer=self.state.get("performer") or None)
            document = make("document", id=0, mime_type="audio/mpeg", size=0, attributes=ArrayList([attribute]))
            owner = make("message", id=key[1], date=0, message="", peer_id=peer_tl(key[0]), media=make("messageMediaDocument", document=document))
        return MessageObject(0, owner, False, False)

    def change(self, **values):
        with self.guard:
            if self.state:
                spot = self.position()
                self.state = dict(self.state, position=spot)
                self.state.update(values)
                self.stamp = time.monotonic()

    def act(self, name, value=0, **values):
        if not _ayu.call_quiet("player.act", name, float(value)):
            return False
        if values:
            self.change(**values)
        return True

    def seek(self, spot):
        spot = max(0.0, min(float(spot), self.duration) if self.duration else float(spot))
        self.sought = True
        if not self.act("seek", spot, position=spot):
            self.sought = False
            return False
        post("messagePlayingDidSeek", self.key[1], self.progress())
        return True

    def open(self, message, items=None):
        before, old = self.key, self.message
        key = (message.getDialogId(), message.getId())
        kind = "voice" if message.isVoice() or message.isRoundVideo() else "music"
        with self.guard:
            self.wanted, self.limit = key, time.monotonic() + PATIENCE
            self.items, self.message = items, message
            self.keep({"dialogId": key[0], "messageId": key[1], "kind": kind, "round": message.isRoundVideo(), "position": 0, "duration": number(message.getDuration()), "paused": False, "loading": True, "speed": self.speeds[kind != "voice"]})

        def done(value, error=None):
            if error or not value:
                self.wanted = None
                self.take(_ayu.call_quiet("player.state") or {})
        options = {"dialogId": str(key[0]), "messageId": key[1]}
        if items:
            options["items"] = [[str(item.getDialogId()), item.getId()] for item in items]
        _ayu.call_async("player.open", [options], done)
        if before is not None:
            post("messagePlayingDidReset", before[1], False)
        post("messagePlayingDidStart", message, old if before is not None else None)
        return True

    def take(self, after):
        key = key_of(after)
        with self.guard:
            if self.wanted is not None:
                if key != self.wanted and time.monotonic() < self.limit:
                    return
                self.wanted = None
            before, earlier, old = self.state, self.key, self.message
            sought, self.sought = self.sought, False
            self.keep(after)
        if earlier != key:
            if earlier is not None:
                post("messagePlayingDidReset", earlier[1], key is None)
            if key is not None:
                post("messagePlayingDidStart", self.playing(), old if earlier is not None else None)
        elif key is not None:
            if bool(before.get("paused")) != bool(after.get("paused")):
                post("messagePlayingPlayStateChanged", key[1])
            if before.get("speed") != after.get("speed"):
                post("messagePlayingSpeedChanged")
            if not sought and None not in (before.get("seek"), after.get("seek")) and before["seek"] != after["seek"]:
                post("messagePlayingDidSeek", key[1], self.progress())
        self.pulse()

    def pulse(self):
        if not self.ticking and self.moving() and NotificationCenter.getInstance().hasObservers(NotificationCenter.messagePlayingProgressDidChanged):
            self.ticking = True
            _ayu.later(self.tick, TICK)

    def tick(self):
        self.ticking = False
        if self.moving():
            post("messagePlayingProgressDidChanged", self.key[1], self.progress())
        self.pulse()


def deck():
    found = _ayu.state["player"]
    if found is None:
        found = _ayu.state["player"] = Deck()
    return found


def handle(payload):
    deck().take(payload)


def observed():
    deck().follow().pulse()


for _name in ("messagePlayingDidStart", "messagePlayingDidReset", "messagePlayingPlayStateChanged", "messagePlayingProgressDidChanged", "messagePlayingDidSeek", "messagePlayingSpeedChanged"):
    NotificationCenter._starters[int(getattr(NotificationCenter, _name))] = observed


def playable(message):
    document = message.getDocument()
    return document is not None and (document_kind(document) in ("voice", "round", "music") or str(getattr(document, "mime_type", "") or "").startswith("audio/"))


def order(kind):
    return number(deck().state.get("order")) == kind


@extends(tg.MediaController)
class MediaController:
    VOLUME_DUCK = 0.2
    VOLUME_NORMAL = 1.0

    def getPlayingMessageObject(self):
        return deck().follow().playing()

    def isPlayingMessage(self, message=None, *args):
        return bool(deck().follow().same(message))

    isPlayingMessageAndReadyToDraw = isPlayingMessage

    def isMessagePaused(self):
        desk = deck().follow()
        return bool(desk.state) and not desk.moving()

    def isDownloadingCurrentMessage(self):
        return bool(deck().follow().state.get("loading"))

    isBuffering = isDownloadingCurrentMessage

    def playMessage(self, message, *args):
        if empty(message):
            return False
        desk = deck().follow()
        if desk.same(message):
            if desk.state.get("paused") and desk.act("play", paused=False):
                post("messagePlayingPlayStateChanged", message.getId())
                desk.pulse()
            return True
        if playable(message):
            return desk.open(message)
        _ayu.call_quiet("chat.openMessage", str(message.getDialogId()), message.getId())
        return True

    def pauseMessage(self, message=None, *args):
        desk = deck().follow()
        if not desk.same(message):
            return False
        if not desk.state.get("paused") and desk.act("pause", paused=True):
            post("messagePlayingPlayStateChanged", message.getId())
        return True

    def seekToProgress(self, message, progress):
        desk = deck().follow()
        return bool(desk.same(message)) and desk.seek(max(0.0, min(1.0, float(progress))) * desk.duration)

    def seekToProgressMs(self, message, moment):
        desk = deck().follow()
        return bool(desk.same(message)) and desk.seek(float(moment) / 1000)

    def getProgressMs(self, message):
        desk = deck().follow()
        return int(desk.position() * 1000) if desk.same(message) else 0

    def getDuration(self):
        return int(deck().follow().duration * 1000)

    getAudioDuration = getDuration

    def setPlaylist(self, messages, current=None, *args):
        items = [item for item in messages or () if not empty(item)]
        if empty(current):
            return False
        desk = deck().follow()
        if desk.same(current):
            desk.items = items
            return self.playMessage(current)
        return desk.open(current, items)

    def setVoiceMessagesPlaylist(self, messages, unread=False):
        deck().items = None if messages is None else list(messages)

    def getPlaylist(self):
        desk = deck().follow()
        current = desk.playing()
        return ArrayList(desk.items or ([] if current is None else [current]))

    def getPlayingMessageObjectNum(self):
        desk = deck().follow()
        return next((place for place, item in enumerate(desk.items or ()) if desk.same(item)), 0)

    def clearPlaylist(self):
        deck().items = None

    def playNextMessage(self):
        deck().follow().act("next")

    def playPreviousMessage(self):
        deck().follow().act("previous")

    def playMessageAtIndex(self, index):
        items = deck().items or ()
        if 0 <= number(index) < len(items):
            deck().follow().open(items[number(index)], list(items))

    def getPlaybackSpeed(self, is_music=False):
        return deck().follow().speeds[bool(is_music)]

    def getFastPlaybackSpeed(self, is_music=False):
        return 1.8

    def setPlaybackSpeed(self, is_music, speed):
        desk = deck().follow()
        speed = float(speed)
        desk.speeds[bool(is_music)] = speed
        if desk.state and (desk.state.get("kind") != "voice") == bool(is_music):
            desk.act("speed", speed, speed=speed)
        post("messagePlayingSpeedChanged")

    def cleanupPlayer(self, notify=True, stop=True, *args):
        desk = deck().follow()
        key = desk.key
        if key is not None and desk.act("stop"):
            desk.keep({})
            if notify:
                post("messagePlayingDidReset", key[1], bool(stop))

    def toggleShuffleMusic(self, kind=2):
        tg.SharedConfig.toggleShuffleMusic(kind)

    def getAudioInfo(self):
        desk = deck().follow()
        return AudioInfo(desk) if desk.state.get("kind") in ("music", "file") else None

    def isRecordingAudio(self):
        return False

    isRecordingOrListeningByProximity = isRecordingAudio
    isRoundVideoDrawingReady = isRecordingAudio
    isStreamingCurrentAudio = isRecordingAudio
    currentPlaylistIsGlobalSearch = isRecordingAudio


@extends(tg.SharedConfig)
class SharedConfig:
    shuffleMusic = Live(lambda: order(2))
    playOrderReversed = Live(lambda: order(1))
    repeatMode = Live(lambda: LOOPS[number(deck().state.get("looping")) % 3])

    @staticmethod
    def toggleShuffleMusic(kind=2):
        kind = 2 if number(kind) == 2 else 1
        desk = deck().follow()
        tg.SharedConfig.setPlaybackOrderType(0 if number(desk.state.get("order")) == kind else kind)

    @staticmethod
    def setPlaybackOrderType(kind):
        kind = {2: 2, 1: 1}.get(number(kind), 0)
        deck().follow().act("order", kind, order=kind)

    @staticmethod
    def setRepeatMode(mode):
        found = LOOPS[max(0, min(2, number(mode)))]
        deck().follow().act("looping", found, looping=found)

    @staticmethod
    def toggleRepeatMode():
        deck().follow()
        tg.SharedConfig.setRepeatMode((tg.SharedConfig.repeatMode + 1) % 3)


def _own(read, default):
    def found(message):
        desk = _ayu.state["player"]
        return read(desk) if desk is not None and desk.same(message) else default
    return Field(found)


@extends(MessageObject)
class MessageProgress:
    audioProgress = _own(Deck.progress, 0.0)
    audioProgressSec = _own(lambda desk: int(desk.position()), 0)
    audioProgressMs = _own(lambda desk: int(desk.position() * 1000), 0)
    audioPlayerDuration = _own(lambda desk: int(desk.duration), 0)


class AudioInfo(JavaObject):
    _path = "org.telegram.messenger.audioinfo.AudioInfo"

    def __init__(self, desk=None):
        super().__init__()
        self._facts = dict(desk.state) if desk is not None else {}
        self._source = desk.playing() if desk is not None else None

    def getTitle(self):
        return self._facts.get("title") or None

    def getArtist(self):
        return self._facts.get("performer") or None

    getAlbumArtist = getArtist

    def getAlbum(self):
        return None

    getGenre = getAlbum
    getLyrics = getAlbum
    getComment = getAlbum

    def getYear(self):
        return 0

    getTrack = getYear

    def getDuration(self):
        return int(float(self._facts.get("duration") or 0) * 1000)

    def getCover(self):
        if "cover" not in self._facts:
            path = _ayu.call_quiet("media.path", tg.media_reference(self._source)) if self._source is not None else None
            found = None
            if path:
                reader = phantom("android.media.MediaMetadataRetriever")()
                reader.setDataSource(_ayu_fs.plain(path))
                data = reader.getEmbeddedPicture()
                found = phantom("android.graphics.BitmapFactory").decodeByteArray(data, 0, len(data)) if data else None
            self._facts["cover"] = found
        return self._facts["cover"]

    getSmallCover = getCover


register({AudioInfo.__dict__["_path"]: AudioInfo})
