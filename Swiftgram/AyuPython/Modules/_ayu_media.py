import array
import base64
import io
import math
import os
import re
import struct
import sys
import threading
import time
import wave

import _ayu
import _ayu_fs
import _ayu_graphics as art
import _ayu_jlang
import _ayu_ui as ui
from _ayu_android import Context, MediaMetadataRetriever, Uri
from _ayu_java import ArrayList, HashSet, JavaObject, implements, notify, phantom, provide, real, register
from _ayu_system import Bean, _file_of


def wrong(text=""):
    return phantom("java.lang.IllegalStateException")(text)


def broken(text=""):
    return phantom("java.io.IOException")(text)


def number(value, default=0):
    value = real(value)
    return default if value is None or isinstance(value, str) else value


def origin(*args):
    headers, found = {}, None
    for item in args:
        item = real(item)
        if item is None or isinstance(item, (bool, int, float, Context)):
            continue
        if isinstance(item, dict):
            headers.update({str(key): str(value) for key, value in item.items()})
        elif found is None:
            found = item
    if found is None:
        return None
    text = str(getattr(found, "_origin", "") or found)
    if text[:7].lower() == "http://" or text[:8].lower() == "https://":
        return {"url": text, **({"headers": headers} if headers else {})}
    if not text or text.startswith(("android.resource:", "content://settings/")):
        return None
    return {"path": _ayu_fs.real(_file_of(text) if ":" in text[:12] else text)}


def _table():
    return _ayu.current().state.setdefault("sounds", {})


def _forget(path):
    try:
        os.remove(path)
    except OSError:
        pass


class Sound:
    def __init__(self, heard):
        self.id = ui._next()
        self.heard = heard
        self.place = None
        self.made = None
        self.ready = False
        self.playing = False
        self.duration = 0.0
        self.size = (0, 0)
        self.rate = 1.0
        self.point = 0.0
        self.stamp = time.monotonic()
        self.changes = {}
        self.gone = False
        table = _table()
        table[self.id] = self
        if len(table) > 200:
            for old in [item for item in table.values() if isinstance(item, Sound) and not item.playing][:50]:
                if old is not self:
                    old.close()

    def open(self, place, done, short=False):
        self.place = place
        options = {"id": self.id, **place, **({"short": True} if short else {})}

        def first(value, error=None):
            path = options.get("path")
            if error and path and self.made is None and not self.gone and os.path.isfile(path) and os.path.splitext(path)[1].lower() not in (".mp3", ".m4a", ".wav", ".caf", ".aac"):
                _ayu.call_async("audio.convert", [path], lambda made, failure=None: second(made, failure, error))
            else:
                last(value, error)

        def second(made, failure, error):
            if failure or not made:
                last(None, error)
                return
            self.made = made
            options["path"] = made
            _ayu.call_async("audio.open", [options], last)

        def last(value, error=None):
            if self.gone:
                done("the player was released")
                return
            if error or not isinstance(value, dict):
                done(str(error or "the sound cannot be opened"))
                return
            self.ready = True
            self.duration = float(value.get("duration") or 0.0)
            self.size = (int(value.get("width") or 0), int(value.get("height") or 0))
            for name, setting in self.changes.items():
                self.act(name, setting)
            done("")

        _ayu.call_async("audio.open", [options], first)

    def act(self, name, value=0.0):
        _ayu.call_quiet("audio.act", self.id, name, float(value))

    def change(self, name, value):
        self.changes[name] = value
        if self.ready:
            self.act(name, value)

    def position(self):
        if not self.playing:
            return self.point
        now = self.point + (time.monotonic() - self.stamp) * self.rate
        return min(now, self.duration) if self.duration > 0 else now

    def pin(self, point, playing):
        self.point, self.stamp, self.playing = max(0.0, point), time.monotonic(), playing

    def play(self):
        if self.duration > 0 and self.position() >= self.duration - 0.02:
            self.point = 0.0
        self.pin(self.position(), True)
        self.act("play")

    def pause(self):
        self.pin(self.position(), False)
        self.act("pause")

    def seek(self, seconds):
        self.pin(min(float(seconds), self.duration) if self.duration > 0 else float(seconds), self.playing)
        self.act("seek", self.point)

    def speed(self, value):
        self.pin(self.position(), self.playing)
        self.rate = max(0.1, min(4.0, float(value)))
        self.change("rate", self.rate)

    def event(self, name, data):
        if name in ("playing", "paused", "ended", "seeked", "waiting", "looped"):
            point = float(data.get("position") or 0.0)
            if float(data.get("duration") or 0.0) > 0:
                self.duration = float(data["duration"])
            if name == "ended":
                self.pin(self.duration or point, False)
            elif name == "seeked":
                self.pin(point, self.playing)
            else:
                self.pin(point, name in ("playing", "looped"))
        elif name == "failed":
            self.playing = False
        self.heard(name, data)

    def close(self):
        if self.gone:
            return
        self.gone, self.playing, self.ready = True, False, False
        _table().pop(self.id, None)
        self.act("close")
        if self.made:
            _forget(self.made)


def handle(space, payload):
    item = space.state.get("sounds", {}).get(int(payload.get("id") or 0))
    if item is not None:
        item.event(str(payload.get("name") or ""), payload.get("data") or {})


def waited(start, timeout=45.0):
    done, out = threading.Event(), []

    def finish(*values):
        out.append(values)
        done.set()
    start(finish)
    if not done.wait(timeout):
        return None
    return out[0]


def attributes(name, **values):
    class Builder(Bean):
        def __init__(self, source=None, *args):
            super().__init__()
            if isinstance(source, Bean):
                self._values.update(source._values)

        def build(self):
            made = target()
            made._values.update(self._values)
            return made

    class target(Bean):
        pass
    target.__name__ = name.rsplit(".", 1)[-1]
    target._path = name
    Builder._path = name + ".Builder"
    target.Builder = Builder
    for key, value in values.items():
        setattr(target, key, value)
    register({name: target, name + ".Builder": Builder})
    return target


AudioAttributes = attributes("android.media.AudioAttributes", CONTENT_TYPE_UNKNOWN=0, CONTENT_TYPE_SPEECH=1, CONTENT_TYPE_MUSIC=2, CONTENT_TYPE_MOVIE=3, CONTENT_TYPE_SONIFICATION=4, USAGE_UNKNOWN=0, USAGE_MEDIA=1, USAGE_VOICE_COMMUNICATION=2, USAGE_VOICE_COMMUNICATION_SIGNALLING=3, USAGE_ALARM=4, USAGE_NOTIFICATION=5, USAGE_NOTIFICATION_RINGTONE=6, USAGE_NOTIFICATION_COMMUNICATION_REQUEST=7, USAGE_NOTIFICATION_COMMUNICATION_INSTANT=8, USAGE_NOTIFICATION_COMMUNICATION_DELAYED=9, USAGE_NOTIFICATION_EVENT=10, USAGE_ASSISTANCE_ACCESSIBILITY=11, USAGE_ASSISTANCE_NAVIGATION_GUIDANCE=12, USAGE_ASSISTANCE_SONIFICATION=13, USAGE_GAME=14, USAGE_ASSISTANT=16, FLAG_AUDIBILITY_ENFORCED=1, FLAG_HW_AV_SYNC=16, FLAG_LOW_LATENCY=256)
AudioFormat = attributes("android.media.AudioFormat", CHANNEL_OUT_MONO=4, CHANNEL_OUT_STEREO=12, CHANNEL_IN_MONO=16, CHANNEL_IN_STEREO=12, CHANNEL_IN_DEFAULT=1, CHANNEL_OUT_DEFAULT=1, ENCODING_DEFAULT=1, ENCODING_PCM_16BIT=2, ENCODING_PCM_8BIT=3, ENCODING_PCM_FLOAT=4)
AudioFocusRequest = attributes("android.media.AudioFocusRequest")


class PlaybackParams(Bean):
    _path = "android.media.PlaybackParams"
    AUDIO_FALLBACK_MODE_DEFAULT = 0

    def getSpeed(self):
        return float(self._values.get("speed", 1.0))

    def getPitch(self):
        return float(self._values.get("pitch", 1.0))

    def allowDefaults(self):
        return self


class AudioManager(JavaObject):
    _path = "android.media.AudioManager"
    STREAM_VOICE_CALL = 0
    STREAM_SYSTEM = 1
    STREAM_RING = 2
    STREAM_MUSIC = 3
    STREAM_ALARM = 4
    STREAM_NOTIFICATION = 5
    STREAM_DTMF = 8
    STREAM_ACCESSIBILITY = 10
    USE_DEFAULT_STREAM_TYPE = -2147483648
    ADJUST_LOWER = -1
    ADJUST_SAME = 0
    ADJUST_RAISE = 1
    ADJUST_MUTE = -100
    ADJUST_UNMUTE = 100
    ADJUST_TOGGLE_MUTE = 101
    FLAG_SHOW_UI = 1
    FLAG_ALLOW_RINGER_MODES = 2
    FLAG_PLAY_SOUND = 4
    FLAG_REMOVE_SOUND_AND_VIBRATE = 8
    FLAG_VIBRATE = 16
    RINGER_MODE_SILENT = 0
    RINGER_MODE_VIBRATE = 1
    RINGER_MODE_NORMAL = 2
    MODE_NORMAL = 0
    MODE_RINGTONE = 1
    MODE_IN_CALL = 2
    MODE_IN_COMMUNICATION = 3
    AUDIOFOCUS_NONE = 0
    AUDIOFOCUS_GAIN = 1
    AUDIOFOCUS_GAIN_TRANSIENT = 2
    AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK = 3
    AUDIOFOCUS_GAIN_TRANSIENT_EXCLUSIVE = 4
    AUDIOFOCUS_LOSS = -1
    AUDIOFOCUS_LOSS_TRANSIENT = -2
    AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK = -3
    AUDIOFOCUS_REQUEST_FAILED = 0
    AUDIOFOCUS_REQUEST_GRANTED = 1
    AUDIOFOCUS_REQUEST_DELAYED = 2
    FX_KEY_CLICK = 0
    FX_KEYPRESS_STANDARD = 5
    FX_KEYPRESS_SPACEBAR = 6
    FX_KEYPRESS_DELETE = 7
    FX_KEYPRESS_RETURN = 8
    GET_DEVICES_INPUTS = 1
    GET_DEVICES_OUTPUTS = 2
    GET_DEVICES_ALL = 3
    ACTION_AUDIO_BECOMING_NOISY = "android.media.AUDIO_BECOMING_NOISY"
    RINGER_MODE_CHANGED_ACTION = "android.media.RINGER_MODE_CHANGED"
    PROPERTY_OUTPUT_SAMPLE_RATE = "android.media.property.OUTPUT_SAMPLE_RATE"
    PROPERTY_OUTPUT_FRAMES_PER_BUFFER = "android.media.property.OUTPUT_FRAMES_PER_BUFFER"

    def _state_of(self, name, default=None):
        from _ayu_system import device
        value = device().get(name)
        return default if value is None else value

    def getStreamMaxVolume(self, stream):
        return {0: 5, 1: 7, 2: 7, 4: 7, 5: 7}.get(number(stream), 15)

    def getStreamMinVolume(self, stream):
        return 0

    def getStreamVolume(self, stream):
        return round(float(self._state_of("volume", 0.5)) * self.getStreamMaxVolume(stream))

    def isStreamMute(self, stream):
        return self.getStreamVolume(stream) == 0

    def setStreamVolume(self, *args):
        _ayu.unsupported("AudioManager.setStreamVolume")

    adjustStreamVolume = setStreamVolume
    adjustVolume = setStreamVolume
    adjustSuggestedStreamVolume = setStreamVolume
    setStreamMute = setStreamVolume

    def isVolumeFixed(self):
        return True

    def getRingerMode(self):
        return self.RINGER_MODE_NORMAL

    def setRingerMode(self, value):
        _ayu.unsupported("AudioManager.setRingerMode")

    def isMusicActive(self):
        return bool(self._state_of("music", False)) or any(isinstance(item, Sound) and item.playing for item in _table().values())

    def getMode(self):
        return self.MODE_NORMAL

    def setMode(self, value):
        pass

    def isSpeakerphoneOn(self):
        return str(self._state_of("output", "")) == "Speaker"

    def setSpeakerphoneOn(self, value):
        pass

    def isWiredHeadsetOn(self):
        return str(self._state_of("output", "")) in ("Headphones", "HeadsetInOut", "USBAudio")

    def isBluetoothA2dpOn(self):
        return str(self._state_of("output", "")).startswith("Bluetooth")

    isBluetoothScoOn = isBluetoothA2dpOn

    def isMicrophoneMute(self):
        return False

    def setMicrophoneMute(self, value):
        pass

    def getDevices(self, *args):
        return ArrayList()

    def generateAudioSessionId(self):
        return ui._next()

    def getProperty(self, name):
        return {self.PROPERTY_OUTPUT_SAMPLE_RATE: "48000", self.PROPERTY_OUTPUT_FRAMES_PER_BUFFER: "256"}.get(str(name))

    def getParameters(self, *args):
        return ""

    def setParameters(self, *args):
        pass

    def playSoundEffect(self, effect, *args):
        _ayu.call_quiet("audio.system", {7: 1155, 5: 1104, 6: 1156, 8: 1156}.get(number(effect), 1104))

    def loadSoundEffects(self):
        pass

    unloadSoundEffects = loadSoundEffects

    def dispatchMediaKeyEvent(self, *args):
        _ayu.unsupported("AudioManager.dispatchMediaKeyEvent")

    def requestAudioFocus(self, listener, *args):
        gain = args[1] if len(args) > 1 else 1
        if isinstance(listener, Bean):
            gain = listener._values.get("focusGain", 1)
        _ayu.call_quiet("audio.focus", number(gain, 1) in (1, 2, 4))
        return self.AUDIOFOCUS_REQUEST_GRANTED

    def abandonAudioFocus(self, *args):
        _ayu.call_quiet("audio.focus", False)
        return self.AUDIOFOCUS_REQUEST_GRANTED

    abandonAudioFocusRequest = abandonAudioFocus

    def registerMediaButtonEventReceiver(self, *args):
        pass

    unregisterMediaButtonEventReceiver = registerMediaButtonEventReceiver
    registerAudioDeviceCallback = registerMediaButtonEventReceiver
    unregisterAudioDeviceCallback = registerMediaButtonEventReceiver


provide("android.media.AudioManager.OnAudioFocusChangeListener")
AudioManager.OnAudioFocusChangeListener = phantom("android.media.AudioManager.OnAudioFocusChangeListener")


class MediaPlayer(JavaObject):
    _path = "android.media.MediaPlayer"
    MEDIA_ERROR_UNKNOWN = 1
    MEDIA_ERROR_SERVER_DIED = 100
    MEDIA_ERROR_IO = -1004
    MEDIA_ERROR_MALFORMED = -1007
    MEDIA_ERROR_UNSUPPORTED = -1010
    MEDIA_ERROR_TIMED_OUT = -110
    MEDIA_INFO_UNKNOWN = 1
    MEDIA_INFO_VIDEO_RENDERING_START = 3
    MEDIA_INFO_BUFFERING_START = 701
    MEDIA_INFO_BUFFERING_END = 702
    VIDEO_SCALING_MODE_SCALE_TO_FIT = 1
    VIDEO_SCALING_MODE_SCALE_TO_FIT_WITH_CROPPING = 2
    SEEK_PREVIOUS_SYNC = 0
    SEEK_NEXT_SYNC = 1
    SEEK_CLOSEST_SYNC = 2
    SEEK_CLOSEST = 3

    def __init__(self, *args):
        self._blank()
        self._on = {}
        self._kept = {}
        self._loop = False
        self._next_player = None
        self._screen = None
        self._session = ui._next()

    def _blank(self):
        self._sound = None
        self._place = None
        self._stage = "idle"
        self._eager = False
        self._waits = False
        self._shown = False
        self._params = PlaybackParams()

    @staticmethod
    def create(context, source, *args):
        player = MediaPlayer()
        try:
            player.setDataSource(context, source)
            player.prepare()
        except Exception as error:
            _ayu.log("warn", "MediaPlayer.create: " + str(error))
            player.release()
            return None
        return player

    def _need(self, *stages):
        if self._stage not in stages:
            raise wrong("MediaPlayer is " + self._stage)

    def setDataSource(self, *args):
        self._need("idle")
        place = origin(*args)
        if place is None:
            raise broken("setDataSource failed: this source is not available on iOS")
        if "path" in place and not os.path.isfile(place["path"]):
            raise broken("setDataSource failed: no such file " + _ayu_fs.plain(place["path"]))
        self._place = place
        self._stage = "initialized"

    def _load(self, done):
        self._need("initialized", "stopped")
        self._stage = "preparing"
        sound = Sound(self._heard)
        old, self._sound = self._sound, sound
        sound.changes = dict(self._kept)
        sound.rate = self._kept.get("rate", 1.0)
        if old is not None:
            old.close()

        def opened(failure):
            if self._sound is not sound:
                return
            if failure:
                self._stage = "error"
            else:
                self._stage = "prepared"
                if self._screen is not None:
                    self._screen._show(sound)
            done(failure)
        sound.open(self._place, opened)

    def prepare(self):
        result = waited(self._load)
        if result is None or result[0]:
            self._stage = "error"
            raise broken("Prepare failed.: " + (result[0] if result else "it took too long"))
        self._announce()

    def prepareAsync(self):
        def done(failure):
            _ayu.later(self._prepared, 0, failure)
        self._load(done)

    def _announce(self):
        width, height = self._sound.size
        if width and height:
            self._tell("size", "onVideoSizeChanged", width, height)

    def _prepared(self, failure):
        if self._stage not in ("prepared", "error"):
            return
        if failure:
            self._fail(failure)
            return
        self._announce()
        self._tell("prepared", "onPrepared")
        if self._eager and self._stage == "prepared":
            self.start()

    def _tell(self, key, method, *args):
        listener = self._on.get(key)
        return notify(listener, method, self, *args) if listener is not None else None

    def _fail(self, text):
        self._stage = "error"
        _ayu.log("warn", "MediaPlayer: " + str(text))
        if not self._tell("error", "onError", self.MEDIA_ERROR_UNKNOWN, self.MEDIA_ERROR_UNSUPPORTED):
            self._tell("completion", "onCompletion")

    def _heard(self, name, data):
        if name == "ended":
            self._stage = "completed"
            self._tell("completion", "onCompletion")
            following = self._next_player
            if following is not None and following._stage == "prepared":
                following.start()
        elif name == "waiting":
            self._waits = True
            self._tell("info", "onInfo", self.MEDIA_INFO_BUFFERING_START, 0)
        elif name == "playing":
            if self._waits:
                self._waits = False
                self._tell("info", "onInfo", self.MEDIA_INFO_BUFFERING_END, 0)
            if not self._shown and self._sound.size[0]:
                self._shown = True
                self._tell("info", "onInfo", self.MEDIA_INFO_VIDEO_RENDERING_START, 0)
        elif name == "paused" and self._stage == "started":
            self._stage = "paused"
        elif name == "seeked":
            self._tell("seek", "onSeekComplete")
        elif name == "failed":
            self._fail(data.get("text") or "the sound stopped")

    def start(self):
        if self._stage == "preparing":
            self._eager = True
            return
        self._need("prepared", "started", "paused", "completed")
        if self._stage != "started":
            self._stage = "started"
            self._sound.play()

    def pause(self):
        self._eager = False
        if self._stage == "preparing":
            return
        self._need("started", "paused", "completed", "prepared")
        if self._stage == "started":
            self._stage = "paused"
            self._sound.pause()

    def stop(self):
        self._need("prepared", "started", "paused", "completed", "stopped", "preparing")
        self._eager = False
        self._stage = "stopped"
        if self._sound is not None:
            self._sound.pause()

    def reset(self):
        if self._stage == "end":
            raise wrong("MediaPlayer is released")
        sound = self._sound
        if self._screen is not None:
            self._screen._show(None)
        self._blank()
        self._loop = False
        self._kept = {key: value for key, value in self._kept.items() if key == "volume"}
        if sound is not None:
            sound.close()

    def release(self):
        if self._stage != "end":
            self.reset()
        self._on.clear()
        self._screen = None
        self._stage = "end"

    def seekTo(self, moment, mode=0):
        self._need("prepared", "started", "paused", "completed")
        if self._stage == "completed":
            self._stage = "paused"
        self._sound.seek(float(moment) / 1000.0)

    def getCurrentPosition(self):
        return int(self._sound.position() * 1000) if self._sound is not None else 0

    def getDuration(self):
        return int(self._sound.duration * 1000) if self._sound is not None and self._sound.duration > 0 else -1

    def isPlaying(self):
        return self._stage == "started"

    def setLooping(self, value):
        self._loop = bool(value)
        self._change("loop", -1.0 if value else 0.0)

    def isLooping(self):
        return self._loop

    def _change(self, name, value):
        self._kept[name] = value
        if self._sound is not None:
            self._sound.change(name, value)

    def setVolume(self, left, right=None):
        right = left if right is None else right
        self._change("volume", max(float(left), float(right)))

    def setPlaybackParams(self, params):
        self._params = params
        speed = params.getSpeed()
        pitch = params.getPitch()
        self._change("pitch", 1.0 if abs(speed - pitch) < 0.01 and abs(pitch - 1.0) > 0.01 else 0.0)
        self._kept["rate"] = max(0.1, min(4.0, speed))
        if self._sound is not None:
            self._sound.speed(speed)
        if speed > 0 and self._stage in ("prepared", "paused"):
            self.start()

    def getPlaybackParams(self):
        return self._params

    def setDisplay(self, holder):
        holder = real(holder)
        self._attach(getattr(holder, "_view", None))

    def setSurface(self, surface):
        self.setDisplay(surface)

    def _attach(self, view):
        if self._screen is not None and self._screen is not view:
            self._screen._show(None)
        self._screen = view
        if view is not None and self._sound is not None and self._sound.ready:
            view._show(self._sound)

    def setVideoScalingMode(self, mode):
        if self._screen is not None:
            self._screen._set("fit", "cover" if number(mode) == 2 else "contain")

    def getVideoWidth(self):
        return self._sound.size[0] if self._sound is not None else 0

    def getVideoHeight(self):
        return self._sound.size[1] if self._sound is not None else 0

    def setNextMediaPlayer(self, player):
        self._next_player = real(player)

    def getAudioSessionId(self):
        return self._session

    def setAudioSessionId(self, value):
        self._session = value

    def getTrackInfo(self):
        return ArrayList()

    def _ignore(self, *args):
        pass

    setAudioStreamType = _ignore
    setAudioAttributes = _ignore
    setWakeMode = _ignore
    setScreenOnWhilePlaying = _ignore
    setAuxEffectSendLevel = _ignore
    attachAuxEffect = _ignore
    selectTrack = _ignore
    setPreferredDevice = _ignore


def _listen(key):
    def setter(self, listener):
        listener = real(listener)
        if listener is None:
            self._on.pop(key, None)
        else:
            self._on[key] = listener
    return setter


for _name, _key in {"Prepared": "prepared", "Completion": "completion", "Error": "error", "Info": "info", "SeekComplete": "seek", "VideoSizeChanged": "size", "BufferingUpdate": "buffering", "TimedText": "text"}.items():
    setattr(MediaPlayer, "setOn" + _name + "Listener", _listen(_key))
    provide("android.media.MediaPlayer.On" + _name + "Listener")
    setattr(MediaPlayer, "On" + _name + "Listener", phantom("android.media.MediaPlayer.On" + _name + "Listener"))


class SoundPool(JavaObject):
    _path = "android.media.SoundPool"

    def __init__(self, streams=1, *args):
        self._limit = max(1, number(streams, 1))
        self._samples = {}
        self._streams = {}
        self._count = 0
        self._loaded = None

    def load(self, *args):
        args = [real(item) for item in args]
        self._count += 1
        key = self._count
        place = origin(*args)
        good = place is not None and os.path.isfile(place.get("path") or "")
        if good:
            offset, length = next(((args[index], args[index + 1]) for index in range(len(args) - 1) if isinstance(args[index], int) and isinstance(args[index + 1], int) and len(args) >= 4), (0, 0))
            self._samples[key] = self._cut(place["path"], offset, length)
        else:
            _ayu.log("warn", "SoundPool.load: the sound is not available")
        _ayu.later(self._report, 0, key, 0 if good else 1)
        return key

    @staticmethod
    def _cut(path, offset, length):
        size = os.path.getsize(path)
        if length <= 0 or offset < 0 or (offset == 0 and length >= size) or offset >= size:
            return path
        made = os.path.join(_ayu_fs.real("/tmp"), "sample-" + str(ui._next()) + os.path.splitext(path)[1])
        with open(path, "rb") as source, open(made, "wb") as target:
            source.seek(offset)
            target.write(source.read(length))
        return made

    def _report(self, key, status):
        if self._loaded is not None:
            notify(self._loaded, "onLoadComplete", self, key, status)

    def setOnLoadCompleteListener(self, listener):
        self._loaded = real(listener)

    def play(self, sample, left=1.0, right=1.0, priority=0, loop=0, rate=1.0):
        path = self._samples.get(number(sample))
        if path is None:
            return 0
        while len(self._streams) >= self._limit:
            weakest = min(self._streams.values(), key=lambda item: (item[1], item[0].id))
            if weakest[1] > number(priority):
                return 0
            self.stop(weakest[0].id)
        stream = Sound(lambda name, data: self._streams.pop(stream.id, None) and stream.close() if name in ("ended", "failed") else None)
        self._streams[stream.id] = [stream, number(priority), False]
        self._mix(stream, left, right)
        stream.changes["loop"] = float(number(loop))
        stream.changes["rate"] = float(rate)

        def ready(failure):
            if failure:
                if not stream.gone:
                    _ayu.log("warn", "SoundPool: " + failure)
                self._streams.pop(stream.id, None)
                stream.close()
            elif stream.id in self._streams and not self._streams[stream.id][2]:
                stream.play()
        stream.open({"path": path}, ready, short=True)
        return stream.id

    @staticmethod
    def _mix(stream, left, right):
        left, right = float(left), float(right)
        top = max(left, right)
        stream.change("volume", top)
        stream.change("pan", (right - left) / top if top > 0 else 0.0)

    def _each(self, stream, action):
        found = self._streams.get(number(stream))
        if found is not None:
            action(found)

    def pause(self, stream):
        def action(item):
            item[2] = True
            if item[0].ready:
                item[0].pause()
        self._each(stream, action)

    def resume(self, stream):
        def action(item):
            if item[2]:
                item[2] = False
                if item[0].ready:
                    item[0].play()
        self._each(stream, action)

    def stop(self, stream):
        found = self._streams.pop(number(stream), None)
        if found is not None:
            found[0].close()

    def autoPause(self):
        for key in list(self._streams):
            self.pause(key)

    def autoResume(self):
        for key in list(self._streams):
            self.resume(key)

    def setVolume(self, stream, left, right=None):
        self._each(stream, lambda item: self._mix(item[0], left, left if right is None else right))

    def setRate(self, stream, rate):
        self._each(stream, lambda item: item[0].change("rate", float(rate)))

    def setLoop(self, stream, loop):
        self._each(stream, lambda item: item[0].change("loop", float(number(loop))))

    def setPriority(self, stream, priority):
        self._each(stream, lambda item: item.__setitem__(1, number(priority)))

    def unload(self, sample):
        return self._samples.pop(number(sample), None) is not None

    def release(self):
        for key in list(self._streams):
            self.stop(key)
        self._samples.clear()


class SoundPoolBuilder(JavaObject):
    _path = "android.media.SoundPool.Builder"

    def __init__(self):
        self._streams = 1

    def setMaxStreams(self, count):
        self._streams = count
        return self

    def setAudioAttributes(self, *args):
        return self

    setContext = setAudioAttributes
    setAudioSessionId = setAudioAttributes

    def build(self):
        return SoundPool(self._streams)


SoundPool.Builder = SoundPoolBuilder
provide("android.media.SoundPool.OnLoadCompleteListener")
SoundPool.OnLoadCompleteListener = phantom("android.media.SoundPool.OnLoadCompleteListener")


class Ringtone(JavaObject):
    _path = "android.media.Ringtone"

    def __init__(self, uri=None):
        self._uri = uri
        self._player = None
        self._loop = False
        self._loudness = 1.0

    def play(self):
        text = str(self._uri or "")
        if text.startswith("content://settings/"):
            _ayu.call_quiet("audio.system", {"ringtone": 1151, "alarm_alert": 1005}.get(text.rsplit("/", 1)[-1], 1007))
            return
        self.stop()
        try:
            self._player = MediaPlayer()
            self._player.setDataSource(self._uri)
            self._player.setLooping(self._loop)
            self._player.setVolume(self._loudness)
            self._player.prepareAsync()
            self._player.start()
        except Exception as error:
            _ayu.log("warn", "Ringtone: " + str(error))

    def stop(self):
        player, self._player = self._player, None
        if player is not None:
            player.release()

    def isPlaying(self):
        return self._player is not None and self._player.isPlaying()

    def getTitle(self, *args):
        return os.path.splitext(os.path.basename(str(self._uri or "")))[0]

    def setLooping(self, value):
        self._loop = bool(value)

    def setVolume(self, value):
        self._loudness = float(value)

    def setStreamType(self, *args):
        pass

    setAudioAttributes = setStreamType


class RingtoneManager(JavaObject):
    _path = "android.media.RingtoneManager"
    TYPE_RINGTONE = 1
    TYPE_NOTIFICATION = 2
    TYPE_ALARM = 4
    TYPE_ALL = 7
    ACTION_RINGTONE_PICKER = "android.intent.action.RINGTONE_PICKER"
    EXTRA_RINGTONE_TYPE = "android.intent.extra.ringtone.TYPE"
    EXTRA_RINGTONE_TITLE = "android.intent.extra.ringtone.TITLE"
    EXTRA_RINGTONE_EXISTING_URI = "android.intent.extra.ringtone.EXISTING_URI"
    EXTRA_RINGTONE_PICKED_URI = "android.intent.extra.ringtone.PICKED_URI"
    EXTRA_RINGTONE_SHOW_DEFAULT = "android.intent.extra.ringtone.SHOW_DEFAULT"
    EXTRA_RINGTONE_SHOW_SILENT = "android.intent.extra.ringtone.SHOW_SILENT"

    def __init__(self, *args):
        self._kind = self.TYPE_NOTIFICATION

    def setType(self, kind):
        self._kind = number(kind, 2)

    @staticmethod
    def getDefaultUri(kind=2):
        return Uri.parse("content://settings/system/" + {1: "ringtone", 4: "alarm_alert"}.get(number(kind, 2), "notification_sound"))

    @staticmethod
    def getActualDefaultRingtoneUri(context, kind=2):
        return RingtoneManager.getDefaultUri(kind)

    @staticmethod
    def getRingtone(context, uri=None, *args):
        return Ringtone(RingtoneManager.getDefaultUri(2) if real(uri) is None else uri)

    @staticmethod
    def setActualDefaultRingtoneUri(*args):
        _ayu.unsupported("RingtoneManager.setActualDefaultRingtoneUri")

    @staticmethod
    def isDefault(uri):
        return str(uri).startswith("content://settings/")


def _wav(samples, rate, channels=1, width=2):
    out = io.BytesIO()
    with wave.open(out, "wb") as target:
        target.setnchannels(channels)
        target.setsampwidth(width)
        target.setframerate(int(rate))
        target.writeframes(samples)
    return out.getvalue()


_ROWS, _COLUMNS = (697, 770, 852, 941), (1209, 1336, 1477, 1633)
_TONES = {}
for _index, _key in enumerate("123A456B789C*0#D"):
    _TONES["0123456789*#ABCD".index(_key)] = [((_ROWS[_index // 4], _COLUMNS[_index % 4]), 0.0)]
_TONES.update({
    16: [((425,), 0.0)],
    17: [((425,), 0.5), ((), 0.5)],
    18: [((425,), 0.2), ((), 0.2)],
    19: [((425,), 0.2), None],
    20: [((425,), 0.2), ((), 0.2), ((425,), 0.2), ((), 0.2), ((425,), 0.2), None],
    21: [((950,), 0.33), ((1400,), 0.33), ((1800,), 0.33), ((), 1.0)],
    22: [((425,), 0.2), ((), 0.6), ((425,), 0.2), ((), 3.0)],
    23: [((425,), 1.0), ((), 4.0)],
    24: [((400, 1200), 0.035), None],
    25: [((1200,), 0.1), ((), 0.1), ((1200,), 0.1), None],
    26: [((300, 400, 500), 0.4), None],
    27: [((400, 1200), 0.2), None],
    28: [((400, 1200), 0.035), ((), 0.2), ((400, 1200), 0.035), None]
})


class ToneGenerator(JavaObject):
    _path = "android.media.ToneGenerator"
    MAX_VOLUME = 100
    MIN_VOLUME = 0
    TONE_SUP_DIAL = 16
    TONE_SUP_BUSY = 17
    TONE_SUP_CONGESTION = 18
    TONE_SUP_RADIO_ACK = 19
    TONE_SUP_RADIO_NOTAVAIL = 20
    TONE_SUP_ERROR = 21
    TONE_SUP_CALL_WAITING = 22
    TONE_SUP_RINGTONE = 23
    TONE_PROP_BEEP = 24
    TONE_PROP_ACK = 25
    TONE_PROP_NACK = 26
    TONE_PROP_PROMPT = 27
    TONE_PROP_BEEP2 = 28
    TONE_CDMA_CONFIRM = 41
    TONE_CDMA_ANSWER = 42
    TONE_CDMA_PIP = 44
    TONE_CDMA_SOFT_ERROR_LITE = 87
    TONE_CDMA_ONE_MIN_BEEP = 88
    TONE_CDMA_ALERT_CALL_GUARD = 93
    TONE_CDMA_ABBR_ALERT = 97

    def __init__(self, stream=3, volume=100):
        self._volume = max(0.0, min(1.0, number(volume, 100) / 100.0))
        self._player = None

    @staticmethod
    def _render(kind, length):
        pattern = _TONES.get(kind) or [((1000,), 0.15), None]
        rate, out = 22050, array.array("h")
        total = int(rate * length)
        while len(out) < total:
            for step in pattern:
                if step is None:
                    total = min(total, len(out))
                    break
                notes, seconds = step
                count = min(total - len(out), int(rate * seconds) if seconds else total - len(out))
                edge = max(1, min(110, count // 4))
                for index in range(count):
                    level = min(1.0, (index + 1) / edge, (count - index) / edge) * 24000 / max(1, len(notes))
                    out.append(int(sum(math.sin(2 * math.pi * note * index / rate) for note in notes) * level))
                if len(out) >= total:
                    break
        if sys.byteorder == "big":
            out.byteswap()
        return _wav(out.tobytes(), rate)

    def startTone(self, kind, duration=-1):
        self.stopTone()
        kind = number(kind)
        length = min(20.0, number(duration, -1) / 1000.0) if number(duration, -1) > 0 else (1.0 if None in (_TONES.get(kind) or [None]) else 6.0)
        path = os.path.join(_ayu_fs.real("/tmp"), "tone-" + str(ui._next()) + ".wav")
        with open(path, "wb") as target:
            target.write(self._render(kind, length))

        def heard(name, data):
            if name in ("ended", "failed"):
                self.stopTone()
        sound = self._player = Sound(heard)
        sound.made = path
        sound.changes["volume"] = self._volume
        sound.open({"path": path}, lambda failure: sound.play() if not failure and not sound.gone else None, short=True)
        return True

    def stopTone(self):
        sound, self._player = self._player, None
        if sound is not None:
            sound.close()

    release = stopTone

    def getAudioSessionId(self):
        return 0


for _index in range(10):
    setattr(ToneGenerator, "TONE_DTMF_" + str(_index), _index)
for _index, _key in enumerate("SPABCD"):
    setattr(ToneGenerator, "TONE_DTMF_" + _key, 10 + _index)


class MediaActionSound(JavaObject):
    _path = "android.media.MediaActionSound"
    SHUTTER_CLICK = 0
    FOCUS_COMPLETE = 1
    START_VIDEO_RECORDING = 2
    STOP_VIDEO_RECORDING = 3

    def load(self, *args):
        pass

    release = load

    def play(self, name):
        _ayu.call_quiet("audio.system", {0: 1108, 1: 1103, 2: 1117, 3: 1118}.get(number(name), 1108))


class AudioTrack(JavaObject):
    _path = "android.media.AudioTrack"
    MODE_STATIC = 0
    MODE_STREAM = 1
    PLAYSTATE_STOPPED = 1
    PLAYSTATE_PAUSED = 2
    PLAYSTATE_PLAYING = 3
    STATE_UNINITIALIZED = 0
    STATE_INITIALIZED = 1
    STATE_NO_STATIC_DATA = 2
    ERROR = -1
    ERROR_BAD_VALUE = -2
    ERROR_INVALID_OPERATION = -3
    SUCCESS = 0
    WRITE_BLOCKING = 0
    WRITE_NON_BLOCKING = 1

    def __init__(self, first=3, rate=44100, channels=4, encoding=2, size=0, mode=1, *args):
        if isinstance(first, Bean):
            shape, size, mode = rate, channels, encoding
            values = shape._values if isinstance(shape, Bean) else {}
            rate, channels, encoding = values.get("sampleRate", 44100), values.get("channelMask", 4), values.get("encoding", 2)
        self._rate = number(rate, 44100)
        self._channels = max(1, bin(number(channels, 4) & ~1).count("1"))
        self._encoding = number(encoding, 2)
        self._mode = number(mode, 1)
        self._lock = threading.Condition()
        self._data = bytearray()
        self._queue = []
        self._stage = 1
        self._level = 1.0
        self._loop = 0
        self._written = 0
        self._played = 0
        self._planned = False
        self._pitch = self._rate

    @staticmethod
    def getMinBufferSize(rate, channels=4, encoding=2):
        width = {3: 1, 4: 4}.get(number(encoding), 2)
        return max(1024, int(number(rate, 44100) * 0.05) * width * max(1, bin(number(channels, 4) & ~1).count("1")))

    @staticmethod
    def getNativeOutputSampleRate(*args):
        return 48000

    @staticmethod
    def getMaxVolume():
        return 1.0

    @staticmethod
    def getMinVolume():
        return 0.0

    def _pcm(self, data, offset, size):
        data = real(data)
        if self._encoding == 4 and not isinstance(data, (bytes, bytearray)) and not hasattr(data, "readAllBytes"):
            chunk = list(data)[offset:offset + size] if size is not None else list(data)[offset:]
            return array.array("h", [int(max(-1.0, min(1.0, float(value))) * 32767) for value in chunk]).tobytes(), len(chunk)
        if isinstance(data, (bytes, bytearray)):
            chunk = bytes(data)[offset:] if size is None else bytes(data)[offset:offset + size]
            count = len(chunk)
        elif hasattr(data, "remaining") and implements(data, "remaining"):
            count = data.remaining() if size is None else min(size, data.remaining())
            chunk = bytes([data.get() & 255 for _ in range(count)])
        else:
            values = [int(value) for value in (list(data)[offset:] if size is None else list(data)[offset:offset + size])]
            count = len(values)
            if self._encoding == 2 and getattr(data, "kind", "") != "byte" and (any(value > 255 or value < -128 for value in values) or getattr(data, "kind", "") == "short"):
                return array.array("h", [max(-32768, min(32767, value)) for value in values]).tobytes(), count
            chunk = bytes([value & 255 for value in values])
        if self._encoding == 3:
            chunk = array.array("h", [(value - 128) << 8 for value in chunk]).tobytes()
        elif self._encoding == 4:
            usable = len(chunk) // 4
            chunk = array.array("h", [int(max(-1.0, min(1.0, value)) * 32767) for value in struct.unpack("<" + str(usable) + "f", chunk[:usable * 4])]).tobytes()
        return chunk, count

    def write(self, data, offset=0, size=None, *args):
        if isinstance(real(data), JavaObject) and hasattr(data, "remaining") and size is None:
            offset, size = 0, number(offset) or None
        chunk, count = self._pcm(data, number(offset), None if size is None else number(size))
        with self._lock:
            deadline = time.monotonic() + 10.0
            limit = self._rate * self._channels * 2 * 3
            while self._mode == 1 and self._stage == 3 and len(self._data) + sum(len(item) for item in self._queue) > limit and time.monotonic() < deadline:
                self._lock.wait(0.2)
            self._data += chunk
            self._written += len(chunk) // (2 * self._channels)
        if self._mode == 1 and self._stage == 3:
            self._plan()
        return count

    def _plan(self):
        with self._lock:
            if self._planned or self._queue:
                return
            self._planned = True
        _ayu.later(self._send, 90)

    def _send(self):
        with self._lock:
            self._planned = False
            if self._stage != 3 or self._queue or not self._data:
                return
            chunk = bytes(self._data)
            if self._mode == 1:
                self._data.clear()
            self._queue.append(chunk)
        path = os.path.join(_ayu_fs.real("/tmp"), "track-" + str(ui._next()) + ".wav")
        with open(path, "wb") as target:
            target.write(_wav(chunk, self._rate, self._channels))
        frames = len(chunk) // (2 * self._channels)

        def heard(name, data):
            if name in ("ended", "failed"):
                sound.close()
                with self._lock:
                    if self._player is sound:
                        self._player = None
                    self._played += frames
                    self._queue.clear()
                    self._lock.notify_all()
                    more = bool(self._data) and self._mode == 1
                    if not more and self._stage == 3 and (self._mode == 0 or self._closing):
                        self._stage = 1
                if more:
                    self._send()
        sound = self._player = Sound(heard)
        sound.made = path
        sound.changes.update(volume=self._level, loop=float(self._loop), rate=max(0.5, min(2.0, self._pitch / self._rate)))
        sound.open({"path": path}, lambda failure: sound.play() if not failure and not sound.gone and self._stage == 3 else None, short=True)

    _player = None
    _closing = False

    def play(self):
        self._closing = False
        paused = self._stage == 2
        self._stage = 3
        if paused and self._player is not None:
            self._player.play()
        else:
            self._send()

    def pause(self):
        if self._stage == 3:
            self._stage = 2
            if self._player is not None:
                self._player.pause()

    def stop(self):
        if self._mode == 1 and self._stage == 3 and (self._data or self._queue):
            self._closing = True
            self._plan()
            return
        self._stage = 1
        self._cut()

    def _cut(self):
        sound, self._player = self._player, None
        with self._lock:
            self._queue.clear()
            self._lock.notify_all()
        if sound is not None:
            sound.close()

    def flush(self):
        with self._lock:
            if self._mode == 1:
                self._data.clear()
        self._cut()

    def release(self):
        self._stage = 1
        self.flush()

    def getPlayState(self):
        return self._stage

    def getState(self):
        return self.STATE_NO_STATIC_DATA if self._mode == 0 and not self._data else self.STATE_INITIALIZED

    def getSampleRate(self):
        return self._rate

    def getChannelCount(self):
        return self._channels

    def getAudioFormat(self):
        return self._encoding

    def getPlaybackHeadPosition(self):
        now = self._player.position() * self._rate if self._player is not None else 0
        return int(self._played + now)

    def setPlaybackHeadPosition(self, frame):
        if self._player is not None:
            self._player.seek(number(frame) / self._rate)
        return 0

    def reloadStaticData(self):
        self._cut()
        return 0

    def setVolume(self, value, right=None):
        self._level = max(0.0, min(1.0, max(float(value), float(right or 0.0))))
        if self._player is not None:
            self._player.change("volume", self._level)
        return 0

    setStereoVolume = setVolume

    def setLoopPoints(self, start, end, count):
        self._loop = number(count)
        if self._player is not None:
            self._player.change("loop", float(self._loop))
        return 0

    def setPlaybackRate(self, rate):
        self._pitch = number(rate, self._rate)
        if self._player is not None:
            self._player.change("rate", max(0.5, min(2.0, self._pitch / self._rate)))
        return 0

    def getPlaybackRate(self):
        return self._pitch

    def getAudioSessionId(self):
        return 0

    def _ignore(self, *args):
        return 0

    setNotificationMarkerPosition = _ignore
    setPositionNotificationPeriod = _ignore
    setPlaybackPositionUpdateListener = _ignore


class AudioTrackBuilder(Bean):
    _path = "android.media.AudioTrack.Builder"

    def build(self):
        return AudioTrack(self._values.get("audioAttributes") or AudioAttributes(), self._values.get("audioFormat"), self._values.get("bufferSizeInBytes", 0), self._values.get("transferMode", 1))


AudioTrack.Builder = AudioTrackBuilder


class _Recorder(JavaObject):
    STATE_UNINITIALIZED = 0
    STATE_INITIALIZED = 1
    RECORDSTATE_STOPPED = 1
    RECORDSTATE_RECORDING = 3
    ERROR = -1
    ERROR_INVALID_OPERATION = -3

    def _refuse(self, *args):
        _ayu.unsupported(type(self).__name__ + ": a plugin cannot record sound on iOS")
        raise phantom("java.lang.RuntimeException")("start failed: recording is not available to plugins on iOS")

    def _ignore(self, *args):
        pass

    def getState(self):
        return 0

    def getRecordingState(self):
        return 1

    def read(self, *args):
        return self.ERROR_INVALID_OPERATION

    @staticmethod
    def getMinBufferSize(*args):
        return 2048

    startRecording = _refuse
    start = _refuse
    prepare = _refuse
    stop = _ignore
    reset = _ignore
    release = _ignore


class AudioRecord(_Recorder):
    _path = "android.media.AudioRecord"


class MediaRecorder(_Recorder):
    _path = "android.media.MediaRecorder"
    AudioSource = phantom("android.media.MediaRecorder.AudioSource")
    OutputFormat = phantom("android.media.MediaRecorder.OutputFormat")
    AudioEncoder = phantom("android.media.MediaRecorder.AudioEncoder")


provide("android.media.MediaRecorder.AudioSource", None, DEFAULT=0, MIC=1, VOICE_RECOGNITION=6, VOICE_COMMUNICATION=7, UNPROCESSED=9)
provide("android.media.MediaRecorder.OutputFormat", None, DEFAULT=0, THREE_GPP=1, MPEG_4=2, AAC_ADTS=6, OGG=11)
provide("android.media.MediaRecorder.AudioEncoder", None, DEFAULT=0, AMR_NB=1, AAC=3, HE_AAC=4, VORBIS=6, OPUS=7)


class MediaScannerConnection(JavaObject):
    _path = "android.media.MediaScannerConnection"

    def __init__(self, context=None, client=None):
        self._client = client

    @staticmethod
    def scanFile(context, paths=None, types=None, listener=None):
        for path in real(paths) or ():
            if real(listener) is not None:
                _ayu.later(lambda path=path: notify(listener, "onScanCompleted", str(path), Uri.fromFile(str(path))), 0)

    def connect(self):
        if self._client is not None:
            _ayu.later(lambda: notify(self._client, "onMediaScannerConnected"), 0)

    def disconnect(self):
        pass

    def isConnected(self):
        return True


def _ogg(path):
    with open(path, "rb") as source:
        head = source.read(65536)
        size = os.path.getsize(path)
        source.seek(max(0, size - 65536))
        tail = source.read()
    if head[:4] != b"OggS":
        return {}
    out = {"mime": "audio/ogg", "audio": True}
    opus, vorbis = head.find(b"OpusHead"), head.find(b"\x01vorbis")
    rate = 48000 if opus >= 0 else struct.unpack_from("<I", head, vorbis + 12)[0] if vorbis >= 0 else 0
    skip = struct.unpack_from("<H", head, opus + 10)[0] if opus >= 0 else 0
    last = tail.rfind(b"OggS")
    if rate and last >= 0 and last + 14 <= len(tail):
        granule = struct.unpack_from("<q", tail, last + 6)[0]
        if granule > skip:
            out["duration"] = round((granule - skip) * 1000 / rate)
            out["bitrate"] = round(size * 8000 / max(1, out["duration"]))
    if rate:
        out["rate"] = rate
    mark = b"OpusTags" if opus >= 0 else b"\x03vorbis"
    at = head.find(mark)
    if at >= 0:
        try:
            at += len(mark)
            at += 4 + struct.unpack_from("<I", head, at)[0]
            count = struct.unpack_from("<I", head, at)[0]
            at += 4
            for _ in range(min(count, 64)):
                length = struct.unpack_from("<I", head, at)[0]
                name, _, value = head[at + 4:at + 4 + length].partition(b"=")
                at += 4 + length
                key = {"title": "title", "artist": "artist", "album": "album", "genre": "genre", "date": "date", "albumartist": "band", "composer": "composer", "tracknumber": "track"}.get(name.decode("ascii", "replace").lower())
                if key and value:
                    out[key] = value.decode("utf-8", "replace")
        except struct.error:
            pass
    return out


_KEYS = {0: "track", 1: "album", 2: "artist", 3: "author", 4: "composer", 5: "date", 6: "genre", 7: "title", 8: "date", 9: "duration", 12: "mime", 13: "band", 18: "width", 19: "height", 20: "bitrate", 24: "rotation", 25: "frames", 38: "rate"}


def _details(path):
    if path.lower().endswith((".ogg", ".oga", ".opus")):
        try:
            found = _ogg(path)
            if found:
                return found
        except (OSError, struct.error):
            pass
    found = _ayu.call_quiet("media.info", path)
    return found if isinstance(found, dict) else {}


def _set_source(self, *args):
    place = origin(*args)
    path = place.get("path") if place else None
    if path is None or not os.path.isfile(path):
        raise phantom("java.lang.IllegalArgumentException" if place is None or path else "java.lang.RuntimeException")("setDataSource failed: this source cannot be read")
    self._file = path
    self.info = _details(path)
    if not self.info:
        raise phantom("java.lang.RuntimeException")("setDataSource failed: status = 0xFFFFFFEA")


def _extract(self, key):
    key = number(key, -1)
    if key == 16:
        return "yes" if self.info.get("audio") else None
    if key == 17:
        return "yes" if self.info.get("width") and self.info.get("duration") else None
    if key in (18, 19, 24) and not self.info.get("duration"):
        return None
    if key == 32:
        frames = float(self.info.get("frames") or 0) * float(self.info.get("duration") or 0) / 1000.0
        return str(round(frames)) if frames else None
    value = self.info.get(_KEYS.get(key, ""))
    if value is None or value == "":
        return None
    if key == 8:
        found = re.search(r"\d{4}", str(value))
        return found.group() if found else None
    return str(value)


def frame(path, seconds=0.0, side=4096):
    from PIL import Image
    try:
        info = _ayu.call("pil.frame", path, float(seconds), int(side))
    except Exception as error:
        _ayu.log("warn", "the video frame cannot be read: " + str(error))
        return None
    if not isinstance(info, dict):
        return None
    return art.Bitmap(Image._wrap(info).convert("RGBA"))


def _frame_at(self, moment=-1, option=2, *args):
    if not self._file or not self.info.get("width"):
        return None
    wide, tall = (number(args[0]), number(args[1])) if len(args) >= 2 and isinstance(real(args[0]), int) else (0, 0)
    found = frame(self._file, max(0.0, number(moment, -1) / 1000000.0), max(wide, tall) or 4096)
    if found is not None and wide > 0 and tall > 0:
        scale = min(wide / found.getWidth(), tall / found.getHeight())
        if scale < 1:
            found = art.Bitmap.createScaledBitmap(found, max(1, round(found.getWidth() * scale)), max(1, round(found.getHeight() * scale)), True)
    return found


def _frame_index(self, index, *args):
    return _frame_at(self, number(index) / max(1.0, float(self.info.get("frames") or 30.0)) * 1000000.0)


def _picture(self):
    if not self._file:
        return None
    found = _ayu.call_quiet("media.cover", self._file)
    return base64.b64decode(found) if isinstance(found, str) and found else None


MediaMetadataRetriever._file = ""
MediaMetadataRetriever.setDataSource = _set_source
MediaMetadataRetriever.extractMetadata = _extract
MediaMetadataRetriever.getFrameAtTime = _frame_at
MediaMetadataRetriever.getScaledFrameAtTime = _frame_at
MediaMetadataRetriever.getFrameAtIndex = _frame_index
MediaMetadataRetriever.getImageAtIndex = _frame_index
MediaMetadataRetriever.getPrimaryImage = lambda self: _frame_index(self, 0)
MediaMetadataRetriever.getEmbeddedPicture = _picture
for _name, _value in {"CD_TRACK_NUMBER": 0, "AUTHOR": 3, "COMPOSER": 4, "DATE": 5, "GENRE": 6, "YEAR": 8, "NUM_TRACKS": 10, "WRITER": 11, "ALBUMARTIST": 13, "DISC_NUMBER": 14, "COMPILATION": 15, "HAS_AUDIO": 16, "HAS_VIDEO": 17, "LOCATION": 23, "CAPTURE_FRAMERATE": 25, "HAS_IMAGE": 26, "IMAGE_COUNT": 27, "VIDEO_FRAME_COUNT": 32, "SAMPLERATE": 38}.items():
    setattr(MediaMetadataRetriever, "METADATA_KEY_" + _name, _value)
for _name, _value in {"OPTION_PREVIOUS_SYNC": 0, "OPTION_NEXT_SYNC": 1, "OPTION_CLOSEST_SYNC": 2, "OPTION_CLOSEST": 3}.items():
    setattr(MediaMetadataRetriever, _name, _value)


class ThumbnailUtils(JavaObject):
    _path = "android.media.ThumbnailUtils"
    OPTIONS_RECYCLE_INPUT = 2
    TARGET_SIZE_MICRO_THUMBNAIL = 96

    @staticmethod
    def _sides(size):
        if real(size) is not None and implements(size, "getWidth"):
            return size.getWidth(), size.getHeight()
        return {3: (96, 96), 1: (512, 384)}.get(number(size, 1), (512, 384))

    @staticmethod
    def createVideoThumbnail(path, size=1, *args):
        found = frame(_ayu_fs.real(str(path)), 0.0, max(ThumbnailUtils._sides(size)))
        return ThumbnailUtils.extractThumbnail(found, 96, 96) if found is not None and number(size, 1) == 3 and isinstance(size, int) else found

    @staticmethod
    def createImageThumbnail(path, size=1, *args):
        found = art.BitmapFactory.decodeFile(str(path))
        if found is None:
            return None
        side = max(ThumbnailUtils._sides(size))
        scale = side / max(found.getWidth(), found.getHeight())
        return found if scale >= 1 else art.Bitmap.createScaledBitmap(found, max(1, round(found.getWidth() * scale)), max(1, round(found.getHeight() * scale)), True)

    @staticmethod
    def createAudioThumbnail(path, size=1, *args):
        reader = MediaMetadataRetriever()
        reader.setDataSource(str(path))
        data = reader.getEmbeddedPicture()
        return art.BitmapFactory.decodeByteArray(data, 0, len(data)) if data else None

    @staticmethod
    def extractThumbnail(source, width, height, options=0):
        if real(source) is None:
            return None
        width, height = number(width), number(height)
        scale = max(width / source.getWidth(), height / source.getHeight())
        across, down = max(width, round(source.getWidth() * scale)), max(height, round(source.getHeight() * scale))
        scaled = art.Bitmap.createScaledBitmap(source, across, down, True)
        return art.Bitmap.createBitmap(scaled, (across - width) // 2, (down - height) // 2, width, height)


class Voice(JavaObject):
    _path = "android.speech.tts.Voice"
    QUALITY_VERY_LOW = 100
    QUALITY_LOW = 200
    QUALITY_NORMAL = 300
    QUALITY_HIGH = 400
    QUALITY_VERY_HIGH = 500
    LATENCY_NORMAL = 300

    def __init__(self, name="", locale=None, quality=300, latency=300, network=False, features=None):
        self._name, self._locale, self._quality, self._network = str(name), locale, quality, bool(network)

    def getName(self):
        return self._name

    def getLocale(self):
        return self._locale

    def getQuality(self):
        return self._quality

    def getLatency(self):
        return 300

    def getFeatures(self):
        return HashSet()

    def isNetworkConnectionRequired(self):
        return self._network

    def toString(self):
        return "Voice[Name: " + self._name + ", locale: " + str(self._locale) + ", quality: " + str(self._quality) + "]"

    __str__ = toString


def _tag(locale):
    locale = real(locale)
    if locale is None:
        return str(_ayu.host().get("language") or "en")
    text = locale.toLanguageTag() if implements(locale, "toLanguageTag") else str(locale)
    return text.replace("_", "-")


class TextToSpeech(JavaObject):
    _path = "android.speech.tts.TextToSpeech"
    SUCCESS = 0
    ERROR = -1
    STOPPED = -2
    ERROR_SYNTHESIS = -3
    ERROR_SERVICE = -4
    ERROR_OUTPUT = -5
    ERROR_NETWORK = -6
    ERROR_INVALID_REQUEST = -8
    ERROR_NOT_INSTALLED_YET = -9
    QUEUE_FLUSH = 0
    QUEUE_ADD = 1
    LANG_AVAILABLE = 0
    LANG_COUNTRY_AVAILABLE = 1
    LANG_COUNTRY_VAR_AVAILABLE = 2
    LANG_MISSING_DATA = -1
    LANG_NOT_SUPPORTED = -2
    ACTION_TTS_QUEUE_PROCESSING_COMPLETED = "android.speech.tts.TTS_QUEUE_PROCESSING_COMPLETED"

    def __init__(self, context=None, listener=None, engine=None):
        self._listener = real(listener)
        self._progress = None
        self._finished = None
        self._language = None
        self._voice = None
        self._speed = 1.0
        self._tone = 1.0
        self._waiting = {}
        self._open = True
        self._queue = []
        self._now = None
        self._words = {}
        if self._listener is not None:
            _ayu.later(lambda: notify(self._listener, "onInit", self.SUCCESS), 0)

    @staticmethod
    def _known():
        state = _ayu.system.state
        found = state.get("speech_voices")
        if not found:
            found = _ayu.call_quiet("speech.voices")
            found = state["speech_voices"] = found if isinstance(found, list) else []
        return found

    @staticmethod
    def getMaxSpeechInputLength():
        return 4000

    def isLanguageAvailable(self, locale):
        tag = _tag(locale).lower()
        known = [str(item.get("language") or "").lower() for item in self._known()]
        if not known:
            return self.LANG_AVAILABLE
        if tag in known and "-" in tag:
            return self.LANG_COUNTRY_AVAILABLE
        return self.LANG_AVAILABLE if any(item.split("-")[0] == tag.split("-")[0] for item in known) else self.LANG_NOT_SUPPORTED

    def setLanguage(self, locale):
        result = self.isLanguageAvailable(locale)
        if result >= 0:
            self._language, self._voice = locale, None
        return result

    def getLanguage(self):
        return self._language or _ayu_jlang.Locale.getDefault()

    getDefaultLanguage = getLanguage

    @staticmethod
    def _made(item):
        locale = _ayu_jlang.Locale.forLanguageTag(str(item.get("language") or "en"))
        voice = Voice(str(item.get("id") or ""), locale, {2: 400, 3: 500}.get(number(item.get("quality"), 1), 300))
        voice._title = str(item.get("name") or "")
        return voice

    def getVoices(self):
        return HashSet([self._made(item) for item in self._known()])

    def getAvailableLanguages(self):
        return HashSet([_ayu_jlang.Locale.forLanguageTag(tag) for tag in sorted({str(item.get("language") or "") for item in self._known()} - {""})])

    def setVoice(self, voice):
        voice = real(voice)
        if voice is None:
            return self.ERROR
        self._voice = voice
        self._language = voice.getLocale()
        return self.SUCCESS

    def getVoice(self):
        return self._voice or self.getDefaultVoice()

    def getDefaultVoice(self):
        tag = _tag(self._language).lower()
        known = self._known()
        found = next((item for item in known if str(item.get("language") or "").lower() == tag), None) or next((item for item in known if str(item.get("language") or "").lower().split("-")[0] == tag.split("-")[0]), None)
        return self._made(found) if found is not None else None

    def setSpeechRate(self, value):
        if float(value) <= 0:
            return self.ERROR
        self._speed = float(value)
        return self.SUCCESS

    def setPitch(self, value):
        if float(value) <= 0:
            return self.ERROR
        self._tone = float(value)
        return self.SUCCESS

    def setAudioAttributes(self, *args):
        return self.SUCCESS

    def setOnUtteranceProgressListener(self, listener):
        self._progress = real(listener)
        return self.SUCCESS

    def setOnUtteranceCompletedListener(self, listener):
        self._finished = real(listener)
        return self.SUCCESS

    def getEngines(self):
        return ArrayList()

    def getDefaultEngine(self):
        return "com.apple.speech"

    def getFeatures(self, *args):
        return HashSet()

    def _options(self, text, params):
        params = real(params)
        volume = None
        if params is not None:
            read = (lambda key: params.get(key)) if isinstance(params, dict) else (lambda key: params.get(key) if implements(params, "get") else None)
            volume = real(read("volume"))
        speed = 0.5 * self._speed if self._speed <= 1 else 0.5 + min(0.5, (self._speed - 1.0) * 0.12)
        options = {"text": text, "rate": round(max(0.0, min(1.0, speed)), 3), "pitch": round(max(0.5, min(2.0, self._tone)), 3)}
        if self._voice is not None and self._voice.getName():
            options["voice"] = self._voice.getName()
        options["language"] = _tag(self._language)
        if volume is not None:
            options["volume"] = max(0.0, min(1.0, float(volume)))
        return options

    @staticmethod
    def _key(params, given):
        given = real(given)
        if given is None and isinstance(real(params), dict):
            given = params.get("utteranceId")
        return None if given is None else str(given)

    def speak(self, text, mode=0, params=None, key=None):
        if not self._open:
            return self.ERROR
        text = str(real(text) if real(text) is not None else "")
        if len(text) > self.getMaxSpeechInputLength():
            return self.ERROR
        for word, path in self._words.items():
            if text == word:
                return self._recording(path, self._key(params, key))
        if number(mode) == 0:
            self.stop()
        name = ui._next()
        entry = _Utterance(self, name, self._key(params, key))
        self._waiting[name] = entry
        _table()[name] = entry
        _ayu.call_quiet("speech.speak", {"id": name, **self._options(text, params)})
        return self.SUCCESS

    def _recording(self, path, key):
        player = MediaPlayer()

        def ended(*args):
            player.release()
            self._report("onDone", key)
        player._on["completion"] = ended
        try:
            player.setDataSource(path)
        except Exception:
            return self.ERROR
        player.prepareAsync()
        player.start()
        self._report("onStart", key)
        return self.SUCCESS

    def _report(self, method, key, *args):
        if key is None:
            return
        listener = self._progress
        if listener is not None and (method in ("onStart", "onDone", "onError") or implements(listener, method)):
            notify(listener, method, key, *args)
        if method in ("onDone", "onError", "onStop") and self._finished is not None:
            notify(self._finished, "onUtteranceCompleted", key)

    def playSilentUtterance(self, length, mode=0, key=None):
        if number(mode) == 0:
            self.stop()

        def done():
            self._report("onDone", None if real(key) is None else str(key))
        self._report("onStart", None if real(key) is None else str(key))
        _ayu.later(done, number(length))
        return self.SUCCESS

    def playSilence(self, length, mode=0, params=None):
        return self.playSilentUtterance(length, mode, self._key(params, None))

    def addSpeech(self, text, source, *args):
        self._words[str(text)] = args[0] if args else source
        return self.SUCCESS

    addEarcon = addSpeech

    def playEarcon(self, name, mode=0, params=None, key=None):
        path = self._words.get(str(name))
        return self._recording(path, self._key(params, key)) if path is not None else self.ERROR

    def synthesizeToFile(self, text, second, third=None, key=None):
        params = second
        path = _ayu_fs.real(str(third))
        name = self._key(params, key)
        os.makedirs(os.path.dirname(path) or "/", exist_ok=True)
        made = path if path.lower().endswith(".wav") else os.path.join(_ayu_fs.real("/tmp"), "speech-" + str(ui._next()) + ".wav")
        self._report("onStart", name)

        def done(value, error=None):
            if error:
                _ayu.log("warn", "synthesizeToFile: " + str(error))
                _ayu.later(lambda: self._report("onError", name, *([self.ERROR_SYNTHESIS] if _counts(self._progress, "onError") > 1 else [])), 0)
                return
            if made != path:
                import shutil
                shutil.move(made, path)
            _ayu.later(lambda: self._report("onDone", name), 0)
        _ayu.call_async("speech.write", [{"id": ui._next(), "path": made, **self._options(str(text), params)}], done)
        return self.SUCCESS

    def isSpeaking(self):
        return bool(self._waiting)

    def stop(self):
        if self._waiting:
            _ayu.call_quiet("speech.stop")
        return self.SUCCESS

    def shutdown(self):
        self.stop()
        self._open = False


def _counts(owner, name):
    from _ayu_web import arity
    return arity(owner, name) if owner is not None else 0


class _Utterance:
    playing = False

    def __init__(self, owner, name, key):
        self.owner, self.name, self.key = owner, name, key

    def event(self, name, data):
        owner = self.owner
        if name == "speaking":
            owner._report("onStart", self.key)
        elif name == "word":
            owner._report("onRangeStart", self.key, int(data.get("start") or 0), int(data.get("end") or 0), 0)
        elif name in ("spoken", "hushed"):
            owner._waiting.pop(self.name, None)
            _table().pop(self.name, None)
            if name == "spoken":
                owner._report("onDone", self.key)
            elif implements(owner._progress, "onStop"):
                owner._report("onStop", self.key, True)


class Engine(JavaObject):
    _path = "android.speech.tts.TextToSpeech.Engine"
    KEY_PARAM_UTTERANCE_ID = "utteranceId"
    KEY_PARAM_STREAM = "streamType"
    KEY_PARAM_VOLUME = "volume"
    KEY_PARAM_PAN = "pan"
    ACTION_CHECK_TTS_DATA = "android.speech.tts.engine.CHECK_TTS_DATA"
    ACTION_INSTALL_TTS_DATA = "android.speech.tts.engine.INSTALL_TTS_DATA"
    CHECK_VOICE_DATA_PASS = 1
    DEFAULT_STREAM = 3


TextToSpeech.Engine = Engine
for _name in ("OnInitListener", "OnUtteranceCompletedListener"):
    provide("android.speech.tts.TextToSpeech." + _name)
    setattr(TextToSpeech, _name, phantom("android.speech.tts.TextToSpeech." + _name))
provide("android.speech.tts.UtteranceProgressListener")


class SurfaceTexture(JavaObject):
    _path = "android.graphics.SurfaceTexture"

    def __init__(self, view=None, *args):
        self._view = view if isinstance(view, ui.View) else None

    def setDefaultBufferSize(self, *args):
        pass

    release = setDefaultBufferSize
    updateTexImage = setDefaultBufferSize
    setOnFrameAvailableListener = setDefaultBufferSize


class Surface(JavaObject):
    _path = "android.view.Surface"
    ROTATION_0 = 0
    ROTATION_90 = 1
    ROTATION_180 = 2
    ROTATION_270 = 3

    def __init__(self, texture=None):
        self._view = getattr(real(texture), "_view", None)

    def isValid(self):
        return self._view is not None and self._view._frame is not None

    def lockCanvas(self, *args):
        return self._view.lockCanvas() if self._view is not None else None

    lockHardwareCanvas = lockCanvas

    def unlockCanvasAndPost(self, canvas):
        if self._view is not None:
            self._view.unlockCanvasAndPost(canvas)

    def release(self):
        pass


class SurfaceHolder(JavaObject):
    _path = "android.view.SurfaceHolder"
    SURFACE_TYPE_PUSH_BUFFERS = 3

    def __init__(self, view=None):
        self._view = view
        self._callbacks = []

    def addCallback(self, callback):
        callback = real(callback)
        if callback is not None and callback not in self._callbacks:
            self._callbacks.append(callback)
            if self._view._live:
                _ayu.later(self._begin, 0, callback)

    def removeCallback(self, callback):
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def _begin(self, callback):
        notify(callback, "surfaceCreated", self)
        notify(callback, "surfaceChanged", self, 1, self._view.getWidth(), self._view.getHeight())

    def getSurface(self):
        made = Surface()
        made._view = self._view
        return made

    def getSurfaceFrame(self):
        return art.Rect(0, 0, self._view.getWidth(), self._view.getHeight())

    def lockCanvas(self, *args):
        return self._view.lockCanvas()

    lockHardwareCanvas = lockCanvas

    def unlockCanvasAndPost(self, canvas):
        self._view.unlockCanvasAndPost(canvas)

    def isCreating(self):
        return False

    def _ignore(self, *args):
        pass

    setFixedSize = _ignore
    setSizeFromLayout = _ignore
    setFormat = _ignore
    setType = _ignore
    setKeepScreenOn = _ignore


provide("android.view.SurfaceHolder.Callback")
provide("android.view.SurfaceHolder.Callback2")
SurfaceHolder.Callback = phantom("android.view.SurfaceHolder.Callback")
SurfaceHolder.Callback2 = phantom("android.view.SurfaceHolder.Callback2")


class Screen(ui.View):
    _path = "android.view.SurfaceView"
    _kind = "video"
    _live = False
    _fit = "fill"

    def __init__(self, *args):
        super().__init__(*args)
        self._set("fit", self._fit)
        self._holder = SurfaceHolder(self)
        self._shown_at = 0.0
        self._pane = threading.Lock()

    def _show(self, sound):
        self._set("player", None if sound is None else sound.id)

    def _sized(self, size, previous):
        if size[0] <= 0 or size[1] <= 0:
            return
        first, self._live = not self._live, True
        for callback in list(self._holder._callbacks):
            if first:
                self._holder._begin(callback)
            else:
                notify(callback, "surfaceChanged", self._holder, 1, *size)

    def _left(self):
        if self._live:
            self._live = False
            for callback in list(self._holder._callbacks):
                notify(callback, "surfaceDestroyed", self._holder)

    def getHolder(self):
        return self._holder

    def lockCanvas(self, *args):
        if self._frame is None:
            return None
        pause = self._shown_at + 0.016 - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        return art.Recorder(self.getWidth(), self.getHeight(), self)

    def unlockCanvasAndPost(self, canvas):
        if real(canvas) is None:
            return
        under, over = canvas.parts()
        self._held = canvas.held
        self._shown_at = time.monotonic()
        with self._pane:
            self._props["drawing"] = {"under": under, "over": over, "stamp": ui._next()} if under or over else None
            self._changed()

    def setZOrderOnTop(self, *args):
        pass

    setZOrderMediaOverlay = setZOrderOnTop
    setSecure = setZOrderOnTop


class TextureView(Screen):
    _path = "android.view.TextureView"

    def __init__(self, *args):
        super().__init__(*args)
        self._texture = SurfaceTexture(self)
        self._watcher = None

    def setSurfaceTextureListener(self, listener):
        self._watcher = real(listener)
        if self._live and self._watcher is not None:
            _ayu.later(lambda: notify(self._watcher, "onSurfaceTextureAvailable", self._texture, self.getWidth(), self.getHeight()), 0)

    def getSurfaceTextureListener(self):
        return self._watcher

    def _sized(self, size, previous):
        if size[0] <= 0 or size[1] <= 0:
            return
        first, self._live = not self._live, True
        if self._watcher is not None:
            notify(self._watcher, "onSurfaceTextureAvailable" if first else "onSurfaceTextureSizeChanged", self._texture, *size)

    def _left(self):
        if self._live:
            self._live = False
            if self._watcher is not None:
                notify(self._watcher, "onSurfaceTextureDestroyed", self._texture)

    def isAvailable(self):
        return self._live

    def getSurfaceTexture(self):
        return self._texture if self._live else None

    def setSurfaceTexture(self, value):
        pass

    def setOpaque(self, value):
        pass

    def setTransform(self, matrix):
        pass

    def getTransform(self, matrix=None):
        return matrix or art.Matrix()

    def getBitmap(self, *args):
        player = _table().get(self._props.get("player") or 0)
        if player is None or not player.place or not player.place.get("path"):
            return None
        return frame(player.made or player.place["path"], player.position())


class VideoView(Screen):
    _path = "android.widget.VideoView"
    _fit = "contain"

    def __init__(self, *args):
        super().__init__(*args)
        self._player = None
        self._listeners = {}
        self._wanted = False
        self._from = 0
        self._panel = None

    def setVideoPath(self, path):
        self.setVideoURI(str(path))

    def setVideoURI(self, uri, headers=None):
        self.stopPlayback()
        if real(uri) is None:
            return
        player = self._player = MediaPlayer()
        for key, method in {"prepared": "onPrepared", "completion": "onCompletion", "error": "onError", "info": "onInfo"}.items():
            player._on[key] = _Relay(self, key, method)
        player._screen = self
        try:
            player.setDataSource(uri, headers)
            player.prepareAsync()
        except Exception as error:
            _ayu.log("warn", "VideoView: " + str(error))
            _ayu.later(self._relayed, 0, "error", "onError", (player, 1, 0))

    def _relayed(self, key, method, args):
        if key == "prepared" and self._player is not None:
            width, height = self._player.getVideoWidth(), self._player.getVideoHeight()
            if width and height:
                self._set("ratio", round(width / height, 4))
                self._changed(True)
        listener = self._listeners.get(key)
        result = notify(listener, method, *args) if listener is not None else None
        if key == "prepared" and self._player is not None:
            if self._from:
                self._player.seekTo(self._from)
                self._from = 0
            if self._wanted:
                self._player.start()
        return result

    def _ready(self):
        return self._player is not None and self._player._stage in ("prepared", "started", "paused", "completed")

    def start(self):
        self._wanted = True
        if self._ready():
            self._player.start()

    def pause(self):
        self._wanted = False
        if self._ready():
            self._player.pause()

    suspend = pause

    def resume(self):
        pass

    def stopPlayback(self):
        self._wanted = False
        player, self._player = self._player, None
        if player is not None:
            player.release()

    def seekTo(self, moment):
        if self._ready():
            self._player.seekTo(moment)
        else:
            self._from = number(moment)

    def getDuration(self):
        return self._player.getDuration() if self._ready() else -1

    def getCurrentPosition(self):
        return self._player.getCurrentPosition() if self._ready() else 0

    def isPlaying(self):
        return self._ready() and self._player.isPlaying()

    def getBufferPercentage(self):
        return 100 if self._ready() else 0

    def canPause(self):
        return True

    canSeekForward = canPause
    canSeekBackward = canPause

    def setMediaController(self, panel):
        self._panel = real(panel)
        if self._panel is not None:
            self._panel._player = self
            self.setOnClickListener(lambda *args: self.pause() if self.isPlaying() else self.start())

    def _left(self):
        super()._left()
        self.stopPlayback()

    def setAudioFocusRequest(self, *args):
        pass

    setAudioAttributes = setAudioFocusRequest


class _Relay(JavaObject):
    def __init__(self, view, key, method):
        self._view, self._key = view, key
        self.__dict__[method] = lambda *args: view._relayed(key, method, args)

    def __call__(self, *args):
        return next(value for name, value in self.__dict__.items() if name.startswith("on"))(*args)


for _name, _key in {"Prepared": "prepared", "Completion": "completion", "Error": "error", "Info": "info"}.items():
    def _setter(self, listener, _key=_key):
        self._listeners[_key] = real(listener)
    setattr(VideoView, "setOn" + _name + "Listener", _setter)


class Panel(JavaObject):
    _path = "android.widget.MediaController"
    _player = None

    def __init__(self, *args):
        pass

    def setMediaPlayer(self, player):
        self._player = player

    def _ignore(self, *args):
        pass

    setAnchorView = _ignore
    show = _ignore
    hide = _ignore
    setEnabled = _ignore
    setPrevNextListeners = _ignore

    def isShowing(self):
        return False


class PlaybackFailure(JavaObject):
    _path = "com.google.android.exoplayer2.PlaybackException"
    ERROR_CODE_UNSPECIFIED = 1000

    def __init__(self, text=""):
        self.message, self.errorCode = str(text), 1000

    def getMessage(self):
        return self.message

    def getErrorCodeName(self):
        return "ERROR_CODE_UNSPECIFIED"

    toString = getMessage


class MediaItem(JavaObject):
    _path = "com.google.android.exoplayer2.MediaItem"

    def __init__(self, uri=None, key=""):
        self._origin = str(uri or "")
        self.mediaId = key or self._origin

    @staticmethod
    def fromUri(uri):
        return MediaItem(uri)

    def __str__(self):
        return self._origin


class MediaItemBuilder(Bean):
    _path = "com.google.android.exoplayer2.MediaItem.Builder"

    def build(self):
        return MediaItem(self._values.get("uri"), str(self._values.get("mediaId") or ""))


MediaItem.Builder = MediaItemBuilder


class PlaybackParameters(JavaObject):
    _path = "com.google.android.exoplayer2.PlaybackParameters"

    def __init__(self, speed=1.0, pitch=1.0):
        self.speed, self.pitch = float(speed), float(pitch)


class VideoSize(JavaObject):
    _path = "com.google.android.exoplayer2.video.VideoSize"

    def __init__(self, width=0, height=0):
        self.width, self.height, self.pixelWidthHeightRatio, self.unappliedRotationDegrees = width, height, 1.0, 0


class ExoPlayer(JavaObject):
    _path = "com.google.android.exoplayer2.ExoPlayer"
    STATE_IDLE = 1
    STATE_BUFFERING = 2
    STATE_READY = 3
    STATE_ENDED = 4
    REPEAT_MODE_OFF = 0
    REPEAT_MODE_ONE = 1
    REPEAT_MODE_ALL = 2

    def __init__(self, *args):
        self._listeners = []
        self._items = ArrayList()
        self._at = 0
        self._sound = None
        self._stage = 1
        self._wants = False
        self._repeat = 0
        self._loudness = 1.0
        self._speed = PlaybackParameters()
        self._screen = None
        self._moment = 0.0
        self._error = None

    def addListener(self, listener):
        if real(listener) is not None:
            self._listeners.append(listener)

    def removeListener(self, listener):
        if listener in self._listeners:
            self._listeners.remove(listener)

    addAnalyticsListener = addListener
    addVideoListener = addListener

    def _tell(self, method, *args):
        for listener in list(self._listeners):
            if implements(listener, method):
                notify(listener, method, *args)

    def _move(self, stage):
        if stage != self._stage:
            self._stage = stage
            self._tell("onPlaybackStateChanged", stage)
            self._tell("onPlayerStateChanged", self._wants, stage)

    def setMediaItem(self, item, *args):
        self.setMediaItems([item])
        if args and not isinstance(args[0], bool):
            self._moment = number(args[0]) / 1000.0

    def setMediaItems(self, items, *args):
        self._close()
        self._items = ArrayList(items)
        self._at, self._moment = 0, 0.0
        self._move(1)

    setMediaSource = setMediaItem

    def addMediaItem(self, item, *args):
        self._items.append(item)

    def clearMediaItems(self):
        self.setMediaItems([])

    def getMediaItemCount(self):
        return len(self._items)

    def getCurrentMediaItem(self):
        return self._items[self._at] if self._at < len(self._items) else None

    def getCurrentMediaItemIndex(self):
        return self._at

    getCurrentWindowIndex = getCurrentMediaItemIndex

    def _close(self):
        sound, self._sound = self._sound, None
        if sound is not None:
            sound.close()

    def prepare(self, *args):
        if args and real(args[0]) is not None:
            self.setMediaItem(args[0])
        self._close()
        item = self.getCurrentMediaItem()
        place = origin(item) if item is not None else None
        if place is None:
            self._move(4)
            return
        self._error = None
        self._move(2)
        sound = self._sound = Sound(self._heard)
        sound.changes.update(volume=self._loudness, loop=-1.0 if self._repeat == 1 or self._repeat == 2 and len(self._items) == 1 else 0.0)
        sound.rate = max(0.1, min(4.0, self._speed.speed))
        sound.changes["rate"] = sound.rate

        def opened(failure):
            _ayu.later(self._opened, 0, sound, failure)
        sound.open(place, opened)

    def _opened(self, sound, failure):
        if self._sound is not sound:
            return
        if failure:
            self._fail(failure)
            return
        if self._screen is not None:
            self._screen._show(sound)
        if self._moment:
            sound.seek(self._moment)
            self._moment = 0.0
        if sound.size[0]:
            self._tell("onVideoSizeChanged", VideoSize(*sound.size))
        self._move(3)
        if self._wants:
            sound.play()

    def _fail(self, text):
        self._error = PlaybackFailure(text)
        self._move(1)
        self._tell("onPlayerError", self._error)

    def _heard(self, name, data):
        if name == "playing":
            self._move(3)
            self._tell("onIsPlayingChanged", True)
            if self._sound is not None and self._sound.size[0]:
                self._tell("onRenderedFirstFrame")
        elif name == "waiting":
            self._move(2)
        elif name == "paused":
            self._tell("onIsPlayingChanged", False)
        elif name == "ended":
            if self._at + 1 < len(self._items) or self._repeat == 2:
                self.seekToNext()
            else:
                self._tell("onIsPlayingChanged", False)
                self._move(4)
        elif name == "failed":
            self._fail(data.get("text") or "the sound stopped")

    def seekToNext(self):
        if self._items:
            self._at = (self._at + 1) % len(self._items)
            self._tell("onMediaItemTransition", self.getCurrentMediaItem(), 1)
            self.prepare()

    seekToNextMediaItem = seekToNext

    def seekToPrevious(self):
        if self._items:
            self._at = max(0, self._at - 1)
            self.prepare()

    seekToPreviousMediaItem = seekToPrevious

    def setPlayWhenReady(self, value):
        value = bool(value)
        if value == self._wants and self._stage != 4:
            return
        self._wants = value
        if self._sound is not None and self._sound.ready:
            if value:
                self._move(3)
                self._sound.play()
            else:
                self._sound.pause()
        self._tell("onPlayWhenReadyChanged", value, 1)
        self._tell("onPlayerStateChanged", value, self._stage)

    def getPlayWhenReady(self):
        return self._wants

    def play(self):
        self.setPlayWhenReady(True)

    def pause(self):
        self.setPlayWhenReady(False)

    def stop(self, *args):
        self._wants = False
        self._close()
        self._move(1)

    def release(self):
        if self._screen is not None:
            self._screen._show(None)
        self._close()
        self._listeners.clear()
        self._stage = 1

    def seekTo(self, first, second=None):
        moment = number(first if second is None else second) / 1000.0
        if second is not None and number(first) != self._at and number(first) < len(self._items):
            self._at = number(first)
            self._moment = moment
            self.prepare()
        elif self._sound is not None and self._sound.ready:
            self._sound.seek(moment)
            if self._stage == 4:
                self._move(3)
                if self._wants:
                    self._sound.play()
        else:
            self._moment = moment

    def getCurrentPosition(self):
        return int(self._sound.position() * 1000) if self._sound is not None else int(self._moment * 1000)

    getContentPosition = getCurrentPosition

    def getDuration(self):
        return int(self._sound.duration * 1000) if self._sound is not None and self._sound.duration > 0 else -9223372036854775807

    getContentDuration = getDuration

    def getBufferedPosition(self):
        return max(self.getCurrentPosition(), self.getDuration())

    def getBufferedPercentage(self):
        return 100 if self._stage in (3, 4) else 0

    def isPlaying(self):
        return self._stage == 3 and self._wants

    def isLoading(self):
        return self._stage == 2

    def getPlaybackState(self):
        return self._stage

    def getPlayerError(self):
        return self._error

    getPlaybackError = getPlayerError

    def setRepeatMode(self, mode):
        self._repeat = number(mode)
        if self._sound is not None:
            self._sound.change("loop", -1.0 if self._repeat == 1 or self._repeat == 2 and len(self._items) == 1 else 0.0)

    def getRepeatMode(self):
        return self._repeat

    def setVolume(self, value):
        self._loudness = max(0.0, min(1.0, float(value)))
        if self._sound is not None:
            self._sound.change("volume", self._loudness)

    def getVolume(self):
        return self._loudness

    def setPlaybackParameters(self, params):
        self._speed = real(params) or PlaybackParameters()
        if self._sound is not None:
            self._sound.speed(self._speed.speed)

    def getPlaybackParameters(self):
        return self._speed

    def setPlaybackSpeed(self, value):
        self.setPlaybackParameters(PlaybackParameters(value))

    def getVideoSize(self):
        return VideoSize(*(self._sound.size if self._sound is not None else (0, 0)))

    def _place(self, view):
        view = real(view)
        view = view if isinstance(view, Screen) else getattr(view, "_view", None)
        if self._screen is not None and self._screen is not view:
            self._screen._show(None)
        self._screen = view
        if view is not None and self._sound is not None and self._sound.ready:
            view._show(self._sound)

    setVideoTextureView = _place
    setVideoSurfaceView = _place
    setVideoSurfaceHolder = _place
    setVideoSurface = _place

    def clearVideoSurface(self, *args):
        self._place(None)

    clearVideoTextureView = clearVideoSurface
    clearVideoSurfaceView = clearVideoSurface

    def getAudioSessionId(self):
        return 0

    def getApplicationLooper(self):
        return phantom("android.os.Looper").getMainLooper()

    def _ignore(self, *args):
        pass

    setAudioAttributes = _ignore
    setHandleAudioBecomingNoisy = _ignore
    setWakeMode = _ignore
    setVideoScalingMode = _ignore
    setSeekParameters = _ignore
    setShuffleModeEnabled = _ignore


class ExoPlayerBuilder(Bean):
    _path = "com.google.android.exoplayer2.ExoPlayer.Builder"

    def build(self):
        return ExoPlayer()


ExoPlayer.Builder = ExoPlayerBuilder


class PlayerView(Screen):
    _path = "com.google.android.exoplayer2.ui.PlayerView"
    _fit = "contain"
    _player = None

    def setPlayer(self, player):
        old, self._player = self._player, real(player)
        if old is not None and old is not self._player:
            old._place(None)
        if self._player is not None:
            self._player._place(self)

    def getPlayer(self):
        return self._player

    def setUseController(self, value):
        if value:
            self.setOnClickListener(lambda *args: self._player.setPlayWhenReady(not self._player.getPlayWhenReady()) if self._player is not None else None)

    def setResizeMode(self, mode):
        self._set("fit", {3: "fill", 4: "cover"}.get(number(mode), "contain"))

    def getVideoSurfaceView(self):
        return self

    def _ignore(self, *args):
        pass

    showController = _ignore
    hideController = _ignore
    setControllerAutoShow = _ignore
    setShutterBackgroundColor = _ignore
    setKeepContentOnPlayerReset = _ignore


class VideoPlayer(ExoPlayer):
    _path = "org.telegram.ui.Components.VideoPlayer"

    def __init__(self, *args):
        super().__init__()
        self._delegate = None
        self._muted = False
        self._address = None

    def setDelegate(self, delegate):
        self._delegate = real(delegate)

    def _tell(self, method, *args):
        super()._tell(method, *args)
        delegate = self._delegate
        if delegate is None:
            return
        if method == "onPlayerStateChanged" and implements(delegate, "onStateChanged"):
            notify(delegate, "onStateChanged", *args)
        elif method == "onPlayerError" and implements(delegate, "onError"):
            notify(delegate, "onError", self, args[0])
        elif method == "onVideoSizeChanged" and implements(delegate, "onVideoSizeChanged"):
            notify(delegate, "onVideoSizeChanged", args[0].width, args[0].height, 0, 1.0)
        elif method == "onRenderedFirstFrame" and implements(delegate, "onRenderedFirstFrame"):
            notify(delegate, "onRenderedFirstFrame")

    def _move(self, stage):
        if stage != self._stage:
            super()._move(stage)

    def preparePlayer(self, uri, kind="other", *args):
        self._address = uri
        self.setMediaItem(uri)
        self.prepare()

    def preparePlayerLoop(self, video, *args):
        self.setLooping(True)
        self.preparePlayer(video)

    def releasePlayer(self, *args):
        self.release()

    def restart(self):
        self.seekTo(0)

    def setLooping(self, value):
        self.setRepeatMode(1 if value else 0)

    def isLooping(self):
        return self._repeat == 1

    def setMute(self, value):
        self._muted = bool(value)
        if self._sound is not None:
            self._sound.change("volume", 0.0 if value else self._loudness)
        elif value:
            self._kept, self._loudness = self._loudness, 0.0
        elif self._loudness == 0.0:
            self._loudness = self.__dict__.get("_kept", 1.0)

    def isMuted(self):
        return self._muted

    def isPlayerPrepared(self):
        return self._sound is not None and self._sound.ready

    def isBuffering(self):
        return self._stage == 2

    def isStreaming(self):
        return str(self._address or "").startswith("http")

    def getCurrentUri(self):
        return self._address

    def getDuration(self):
        return max(0, super().getDuration())

    def setTextureView(self, view):
        self._place(view)

    setSurfaceView = setTextureView
    setSurface = setTextureView

    def setSpeed(self, value):
        self.setPlaybackSpeed(value)

    setStreamType = ExoPlayer._ignore
    handleAudioFocus = ExoPlayer._ignore


VideoPlayer.VideoPlayerDelegate = provide("org.telegram.ui.Components.VideoPlayer.VideoPlayerDelegate") or phantom("org.telegram.ui.Components.VideoPlayer.VideoPlayerDelegate")


class ExifInterface(JavaObject):
    _path = "androidx.exifinterface.media.ExifInterface"
    ORIENTATION_UNDEFINED = 0
    ORIENTATION_NORMAL = 1
    ORIENTATION_FLIP_HORIZONTAL = 2
    ORIENTATION_ROTATE_180 = 3
    ORIENTATION_FLIP_VERTICAL = 4
    ORIENTATION_TRANSPOSE = 5
    ORIENTATION_ROTATE_90 = 6
    ORIENTATION_TRANSVERSE = 7
    ORIENTATION_ROTATE_270 = 8
    _MAIN = {0x010E: ("ImageDescription", 2), 0x010F: ("Make", 2), 0x0110: ("Model", 2), 0x0100: ("ImageWidth", 4), 0x0101: ("ImageLength", 4), 0x0112: ("Orientation", 3), 0x011A: ("XResolution", 5), 0x011B: ("YResolution", 5), 0x0128: ("ResolutionUnit", 3), 0x0131: ("Software", 2), 0x0132: ("DateTime", 2), 0x013B: ("Artist", 2), 0x0213: ("YCbCrPositioning", 3), 0x8298: ("Copyright", 2)}
    _PHOTO = {0x829A: ("ExposureTime", 5), 0x829D: ("FNumber", 5), 0x8822: ("ExposureProgram", 3), 0x8827: ("PhotographicSensitivity", 3), 0x9000: ("ExifVersion", 7), 0x9003: ("DateTimeOriginal", 2), 0x9004: ("DateTimeDigitized", 2), 0x9010: ("OffsetTime", 2), 0x9011: ("OffsetTimeOriginal", 2), 0x9012: ("OffsetTimeDigitized", 2), 0x9101: ("ComponentsConfiguration", 7), 0x9201: ("ShutterSpeedValue", 10), 0x9202: ("ApertureValue", 5), 0x9203: ("BrightnessValue", 10), 0x9204: ("ExposureBiasValue", 10), 0x9205: ("MaxApertureValue", 5), 0x9206: ("SubjectDistance", 5), 0x9207: ("MeteringMode", 3), 0x9208: ("LightSource", 3), 0x9209: ("Flash", 3), 0x920A: ("FocalLength", 5), 0x9214: ("SubjectArea", 3), 0x927C: ("MakerNote", 7), 0x9286: ("UserComment", 7), 0x9290: ("SubSecTime", 2), 0x9291: ("SubSecTimeOriginal", 2), 0x9292: ("SubSecTimeDigitized", 2), 0xA000: ("FlashpixVersion", 7), 0xA001: ("ColorSpace", 3), 0xA002: ("PixelXDimension", 4), 0xA003: ("PixelYDimension", 4), 0xA217: ("SensingMethod", 3), 0xA300: ("FileSource", 7), 0xA301: ("SceneType", 7), 0xA401: ("CustomRendered", 3), 0xA402: ("ExposureMode", 3), 0xA403: ("WhiteBalance", 3), 0xA404: ("DigitalZoomRatio", 5), 0xA405: ("FocalLengthIn35mmFilm", 3), 0xA406: ("SceneCaptureType", 3), 0xA420: ("ImageUniqueID", 2), 0xA430: ("CameraOwnerName", 2), 0xA431: ("BodySerialNumber", 2), 0xA432: ("LensSpecification", 5), 0xA433: ("LensMake", 2), 0xA434: ("LensModel", 2), 0xA435: ("LensSerialNumber", 2)}
    _PLACE = {0: ("GPSVersionID", 1), 1: ("GPSLatitudeRef", 2), 2: ("GPSLatitude", 5), 3: ("GPSLongitudeRef", 2), 4: ("GPSLongitude", 5), 5: ("GPSAltitudeRef", 1), 6: ("GPSAltitude", 5), 7: ("GPSTimeStamp", 5), 12: ("GPSSpeedRef", 2), 13: ("GPSSpeed", 5), 16: ("GPSImgDirectionRef", 2), 17: ("GPSImgDirection", 5), 23: ("GPSDestBearingRef", 2), 24: ("GPSDestBearing", 5), 27: ("GPSProcessingMethod", 7), 29: ("GPSDateStamp", 2), 31: ("GPSHPositioningError", 5)}
    _WIDTHS = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}

    def __init__(self, source, *args):
        self._file = None
        source = real(source)
        if isinstance(source, _ayu_jlang.InputStream):
            data = source.readAllBytes()
        else:
            place = origin(source)
            if place is None or not os.path.isfile(place.get("path") or ""):
                raise broken("the picture cannot be read: " + str(source))
            self._file = place["path"]
            with open(self._file, "rb") as opened:
                data = opened.read()
        self._data = data
        self._tags = {}
        self._parse()

    def _parse(self):
        block = self._block()
        if block is None or len(block) < 8:
            return
        order = {b"II": "<", b"MM": ">"}.get(block[:2])
        if order is None:
            return
        try:
            main = self._table(block, order, struct.unpack_from(order + "I", block, 4)[0], self._MAIN)
            for pointer, names in ((0x8769, self._PHOTO), (0x8825, self._PLACE)):
                if pointer in main:
                    self._table(block, order, main[pointer], names)
        except struct.error:
            pass

    def _block(self):
        data = self._data
        if data[:2] == b"\xff\xd8":
            for mark, start, end in self._parts(data):
                if mark == 0xE1 and data[start + 4:start + 10] == b"Exif\0\0":
                    return data[start + 10:end]
        elif data[:8] == b"\x89PNG\r\n\x1a\n":
            at = 8
            while at + 8 <= len(data):
                size = struct.unpack_from(">I", data, at)[0]
                if data[at + 4:at + 8] == b"eXIf":
                    return data[at + 8:at + 8 + size]
                at += size + 12
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            at = 12
            while at + 8 <= len(data):
                size = struct.unpack_from("<I", data, at + 4)[0]
                if data[at:at + 4] == b"EXIF":
                    chunk = data[at + 8:at + 8 + size]
                    return chunk[6:] if chunk[:6] == b"Exif\0\0" else chunk
                at += 8 + size + (size & 1)
        elif data[:4] in (b"II*\0", b"MM\0*"):
            return data
        else:
            at = data.find(b"Exif\0\0II*\0")
            at = data.find(b"Exif\0\0MM\0*") if at < 0 else at
            if at >= 0:
                return data[at + 6:at + 6 + 65536]
        return None

    @staticmethod
    def _parts(data):
        at = 2
        while at + 4 <= len(data) and data[at] == 0xFF:
            mark = data[at + 1]
            if mark == 0xFF:
                at += 1
                continue
            if mark in (0xDA, 0xD9):
                return
            end = at + 2 + struct.unpack_from(">H", data, at + 2)[0]
            yield mark, at, end
            at = end

    def _table(self, block, order, at, names):
        pointers = {}
        for index in range(min(512, struct.unpack_from(order + "H", block, at)[0])):
            tag, kind, count = struct.unpack_from(order + "HHI", block, at + 2 + index * 12)
            width = self._WIDTHS.get(kind)
            if width is None or count > 65536:
                continue
            place = at + 10 + index * 12
            if width * count > 4:
                place = struct.unpack_from(order + "I", block, place)[0]
            raw = block[place:place + width * count]
            if len(raw) < width * count:
                continue
            if tag in (0x8769, 0x8825) and names is self._MAIN:
                pointers[tag] = struct.unpack(order + "I", raw)[0]
                continue
            if tag in names:
                self._tags[names[tag][0]] = (kind, self._text(raw, order, kind, count))
        return pointers

    @staticmethod
    def _text(raw, order, kind, count):
        if kind == 2:
            return raw.split(b"\0")[0].decode("utf-8", "replace")
        if kind == 7:
            return raw.decode("latin-1") if any(value > 126 or value < 32 for value in raw) else raw.decode("ascii")
        if kind in (5, 10):
            values = struct.unpack(order + ("II" if kind == 5 else "ii") * count, raw)
            return ",".join(str(values[index]) + "/" + str(values[index + 1]) for index in range(0, len(values), 2))
        return ",".join(str(value) for value in struct.unpack(order + {1: "B", 3: "H", 4: "I", 6: "b", 8: "h", 9: "i", 11: "f", 12: "d"}[kind] * count, raw))

    def getAttribute(self, tag):
        tag = {"ISOSpeedRatings": "PhotographicSensitivity"}.get(str(tag), str(tag))
        found = self._tags.get(tag)
        if found is None:
            return None
        kind, text = found
        if kind == 5 and tag == "GPSTimeStamp":
            parts = [self._ratio(item) for item in text.split(",")]
            return ":".join("%02d" % int(value) for value in (parts + [0, 0, 0])[:3])
        if kind in (5, 10) and "," not in text and tag not in ("GPSLatitude", "GPSLongitude", "GPSAltitude"):
            return repr(self._ratio(text))
        return text

    @staticmethod
    def _ratio(text):
        above, _, below = str(text).partition("/")
        return float(above) / float(below or 1) if float(below or 1) else 0.0

    def hasAttribute(self, tag):
        return self.getAttribute(tag) is not None

    def getAttributeInt(self, tag, default=0):
        try:
            return int(float(str(self.getAttribute(tag)).split(",")[0]))
        except ValueError:
            return default

    def getAttributeDouble(self, tag, default=0.0):
        value = self.getAttribute(tag)
        try:
            return default if value is None else self._ratio(value) if "/" in value else float(value)
        except ValueError:
            return default

    def getRotationDegrees(self):
        return {3: 180, 4: 180, 6: 90, 7: 90, 5: 270, 8: 270}.get(self.getAttributeInt("Orientation", 1), 0)

    def isFlipped(self):
        return self.getAttributeInt("Orientation", 1) in (2, 4, 5, 7)

    def getLatLong(self, target=None):
        def place(name, minus):
            parts = [self._ratio(item) for item in (self.getAttribute(name) or "").split(",") if item]
            if len(parts) < 3:
                return None
            value = parts[0] + parts[1] / 60 + parts[2] / 3600
            return -value if (self.getAttribute(name + "Ref") or "").upper() == minus else value
        found = [place("GPSLatitude", "S"), place("GPSLongitude", "W")]
        if None in found:
            return False if target is not None else None
        if target is not None:
            target[0], target[1] = found
            return True
        return ArrayList(found)

    def getAltitude(self, default=0.0):
        value = self.getAttributeDouble("GPSAltitude", None)
        return default if value is None else -value if self.getAttributeInt("GPSAltitudeRef", 0) == 1 else value

    def getDateTime(self):
        text = self.getAttribute("DateTime")
        try:
            return int(time.mktime(time.strptime(text, "%Y:%m:%d %H:%M:%S")) * 1000)
        except (TypeError, ValueError):
            return None

    def hasThumbnail(self):
        return False

    def getThumbnail(self):
        return None

    getThumbnailBitmap = getThumbnail

    def _kind_of(self, tag):
        for names in (self._MAIN, self._PHOTO, self._PLACE):
            for name, kind in names.values():
                if name == tag:
                    return kind
        return None

    def setAttribute(self, tag, value):
        tag = {"ISOSpeedRatings": "PhotographicSensitivity"}.get(str(tag), str(tag))
        value = real(value)
        if value is None:
            self._tags.pop(tag, None)
            return
        kind = self._kind_of(tag)
        if kind is None:
            return
        text = str(value)
        if kind in (5, 10) and "/" not in text:
            text = ",".join(str(round(float(item) * 10000)) + "/10000" for item in (text.split(":") if tag == "GPSTimeStamp" else text.split(",")))
        self._tags[tag] = (kind, text)

    def setLatLong(self, latitude, longitude):
        for name, value, marks in (("GPSLatitude", float(latitude), "NS"), ("GPSLongitude", float(longitude), "EW")):
            left = abs(value)
            degrees = int(left)
            minutes = int((left - degrees) * 60)
            seconds = (left - degrees - minutes / 60) * 3600
            self._tags[name] = (5, str(degrees) + "/1," + str(minutes) + "/1," + str(round(seconds * 10000)) + "/10000")
            self._tags[name + "Ref"] = (2, marks[0] if value >= 0 else marks[1])

    def resetOrientation(self):
        self._tags["Orientation"] = (3, "1")

    def rotate(self, degrees):
        ring = [1, 6, 3, 8]
        now = self.getAttributeInt("Orientation", 1)
        if now in ring:
            self._tags["Orientation"] = (3, str(ring[(ring.index(now) + int(degrees) // 90) % 4]))

    @staticmethod
    def _pack(kind, text):
        if kind == 2:
            data = text.encode("utf-8") + b"\0"
            return data, len(data)
        if kind == 7:
            data = text.encode("latin-1", "replace")
            return data, len(data)
        parts = [item.strip() for item in text.split(",") if item.strip()]
        if kind in (5, 10):
            data = b"".join(struct.pack(">II" if kind == 5 else ">ii", *(int(float(item)) for item in (part.split("/") + ["1"])[:2])) for part in parts)
        else:
            data = struct.pack(">" + {1: "B", 3: "H", 4: "I", 6: "b", 8: "h", 9: "i", 11: "f", 12: "d"}[kind] * len(parts), *(float(item) if kind in (11, 12) else int(float(item)) for item in parts))
        return data, len(parts)

    def _build(self):
        groups = []
        for names in (self._MAIN, self._PHOTO, self._PLACE):
            rows = []
            for tag, (name, kind) in names.items():
                if name in self._tags:
                    kept, text = self._tags[name]
                    try:
                        data, count = self._pack(kept, text)
                    except (ValueError, struct.error):
                        continue
                    rows.append([tag, kept, count, data])
            groups.append(rows)
        if not any(groups):
            return b""
        main, photo, place = groups
        for pointer, rows in ((0x8769, photo), (0x8825, place)):
            if rows:
                main.append([pointer, 4, 1, b"\0\0\0\0"])

        def size(rows):
            return 6 + 12 * len(rows) + sum((len(row[3]) + 1) & ~1 for row in rows if len(row[3]) > 4)
        starts, at = [], 8
        for rows in groups:
            starts.append(at)
            at += size(rows) if rows else 0
        for row in main:
            if row[0] in (0x8769, 0x8825):
                row[3] = struct.pack(">I", starts[1 if row[0] == 0x8769 else 2])
        out = bytearray(b"MM\0*" + struct.pack(">I", 8))
        for rows, start in zip(groups, starts):
            if not rows:
                continue
            rows.sort(key=lambda row: row[0])
            tail, extra = start + 6 + 12 * len(rows), bytearray()
            out += struct.pack(">H", len(rows))
            for tag, kind, count, data in rows:
                out += struct.pack(">HHI", tag, kind, count)
                if len(data) <= 4:
                    out += data.ljust(4, b"\0")
                else:
                    out += struct.pack(">I", tail + len(extra))
                    extra += data + (b"\0" if len(data) & 1 else b"")
            out += b"\0\0\0\0" + extra
        return bytes(out)

    def saveAttributes(self):
        if self._file is None:
            raise broken("ExifInterface does not support saving attributes for the current input.")
        data, block = self._data, self._build()
        if data[:2] == b"\xff\xd8":
            out = bytearray(b"\xff\xd8")
            if block:
                body = b"Exif\0\0" + block
                if len(body) > 65533:
                    raise broken("the EXIF data is too large")
                out += b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body
            at = 2
            for mark, start, end in self._parts(data):
                if not (mark == 0xE1 and data[start + 4:start + 10] == b"Exif\0\0"):
                    out += data[start:end]
                at = end
            out += data[at:]
        elif data[:8] == b"\x89PNG\r\n\x1a\n":
            import zlib
            out, at = bytearray(data[:8]), 8
            while at + 8 <= len(data):
                size = struct.unpack_from(">I", data, at)[0]
                if data[at + 4:at + 8] != b"eXIf":
                    out += data[at:at + size + 12]
                if data[at + 4:at + 8] == b"IHDR" and block:
                    out += struct.pack(">I", len(block)) + b"eXIf" + block + struct.pack(">I", zlib.crc32(b"eXIf" + block))
                at += size + 12
        else:
            raise broken("ExifInterface only supports saving attributes for JPEG and PNG formats.")
        with open(self._file, "wb") as target:
            target.write(out)
        self._data = bytes(out)


for _group in (ExifInterface._MAIN, ExifInterface._PHOTO, ExifInterface._PLACE):
    for _value, _kind in _group.values():
        _name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", _value).upper()
        setattr(ExifInterface, "TAG_" + _name, _value)
for _name, _value in {"GPS_LATITUDE": "GPSLatitude", "GPS_LATITUDE_REF": "GPSLatitudeRef", "GPS_LONGITUDE": "GPSLongitude", "GPS_LONGITUDE_REF": "GPSLongitudeRef", "GPS_ALTITUDE": "GPSAltitude", "GPS_ALTITUDE_REF": "GPSAltitudeRef", "GPS_DATESTAMP": "GPSDateStamp", "GPS_TIMESTAMP": "GPSTimeStamp", "GPS_PROCESSING_METHOD": "GPSProcessingMethod", "GPS_SPEED": "GPSSpeed", "GPS_SPEED_REF": "GPSSpeedRef", "GPS_VERSION_ID": "GPSVersionID", "GPS_IMG_DIRECTION": "GPSImgDirection", "GPS_IMG_DIRECTION_REF": "GPSImgDirectionRef", "GPS_DEST_BEARING": "GPSDestBearing", "GPS_DEST_BEARING_REF": "GPSDestBearingRef", "GPS_H_POSITIONING_ERROR": "GPSHPositioningError", "DATETIME": "DateTime", "DATETIME_ORIGINAL": "DateTimeOriginal", "DATETIME_DIGITIZED": "DateTimeDigitized", "SUBSEC_TIME": "SubSecTime", "SUBSEC_TIME_ORIGINAL": "SubSecTimeOriginal", "SUBSEC_TIME_DIGITIZED": "SubSecTimeDigitized", "F_NUMBER": "FNumber", "ISO_SPEED_RATINGS": "PhotographicSensitivity", "PHOTOGRAPHIC_SENSITIVITY": "PhotographicSensitivity", "PIXEL_X_DIMENSION": "PixelXDimension", "PIXEL_Y_DIMENSION": "PixelYDimension", "X_RESOLUTION": "XResolution", "Y_RESOLUTION": "YResolution", "Y_CB_CR_POSITIONING": "YCbCrPositioning", "IMAGE_UNIQUE_ID": "ImageUniqueID", "CAMERA_OWNER_NAME": "CameraOwnerName", "FOCAL_LENGTH_IN_35MM_FILM": "FocalLengthIn35mmFilm"}.items():
    setattr(ExifInterface, "TAG_" + _name, _value)


register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
register({"android.media.ExifInterface": ExifInterface, "com.google.android.exoplayer2.SimpleExoPlayer": ExoPlayer, "com.google.android.exoplayer2.SimpleExoPlayer.Builder": ExoPlayerBuilder, "com.google.android.exoplayer2.Player": ExoPlayer, "com.google.android.exoplayer2.ExoPlaybackException": PlaybackFailure, "com.google.android.exoplayer2.ui.StyledPlayerView": PlayerView})
register({"androidx.media3.exoplayer.ExoPlayer": ExoPlayer, "androidx.media3.exoplayer.ExoPlayer.Builder": ExoPlayerBuilder, "androidx.media3.common.Player": ExoPlayer, "androidx.media3.common.MediaItem": MediaItem, "androidx.media3.common.MediaItem.Builder": MediaItemBuilder, "androidx.media3.common.PlaybackException": PlaybackFailure, "androidx.media3.common.PlaybackParameters": PlaybackParameters, "androidx.media3.common.VideoSize": VideoSize, "androidx.media3.ui.PlayerView": PlayerView})
for _name in ("com.google.android.exoplayer2.Player.Listener", "com.google.android.exoplayer2.Player.EventListener", "androidx.media3.common.Player.Listener"):
    provide(_name)
ExoPlayer.Listener = phantom("com.google.android.exoplayer2.Player.Listener")
ExoPlayer.EventListener = phantom("com.google.android.exoplayer2.Player.EventListener")
