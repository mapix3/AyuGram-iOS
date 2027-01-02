import base64
import concurrent.futures
import hashlib
import http.server
import inspect
import io
import json
import os
import pathlib
import py_compile
import socket
import struct
import subprocess
import sys
import threading
import time
import traceback
import wave
import zipfile

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if os.environ.get("AYU_PYTHON_WHEELS"):
    sys.path.insert(1, os.environ["AYU_PYTHON_WHEELS"])

from bench import MODULES, Bench, Failure, channel, message, peer, user
from paint import Painter

sys.path.append(str(MODULES))

PEER = {"_": "inputPeerUser", "user_id": 555, "access_hash": 9}
TYPING = {"_": "sendMessageTypingAction"}

LIBRARY = '''
__id__ = "tool_lib"
__name__ = "Tool Lib"
from base_plugin import BasePlugin
registered = []
def helper(value):
    return "lib:" + str(value)
def register(callback):
    registered.append(callback)
class Library(BasePlugin):
    instance = None
    def on_plugin_load(self):
        import time
        time.sleep(0.3)
        Library.instance = self
        self.set_setting("who", "library")
    def api(self):
        return self.get_setting("who") + "/" + self.id
'''

CLIENT = '''
__id__ = "client"
__name__ = "Client"
from base_plugin import BasePlugin, MethodHook, HookResult, HookStrategy
import tool_lib
from tool_lib import helper, Library
from org.telegram.messenger import AndroidUtilities
class Client(BasePlugin):
    def on_plugin_load(self):
        self.set_setting("who", "client")
        self.log(helper(5) + " " + Library.instance.api() + " " + self.get_setting("who"))
        tool_lib.register(self.log)
        self.add_hook("TL_messages_setTyping")
        class Hook(MethodHook):
            def after_hooked_method(hook, param):
                param.setResult(param.getResult() + 1)
        self.hook_all_methods(AndroidUtilities, "dp", Hook())
    def pre_request_hook(self, name, account, request):
        return HookResult(strategy=HookStrategy.CANCEL)
    def on_plugin_unload(self):
        self.log("bye")
'''

STUCK = '''
__id__ = "stuck"
__name__ = "Stuck"
from base_plugin import BasePlugin
import asyncio, threading, time
class Stuck(BasePlugin):
    def on_plugin_load(self):
        self.add_hook("TL_messages_setTyping")
        self.add_on_send_message_hook()
        threading.Thread(target=self.spin).start()
        threading.Thread(target=self.nap).start()
        threading.Thread(target=self.serve).start()
    def spin(self):
        while True:
            pass
    def nap(self):
        while True:
            time.sleep(100)
    def serve(self):
        loop = asyncio.new_event_loop()
        async def forever():
            while True:
                await asyncio.sleep(50)
        loop.create_task(forever())
        loop.run_forever()
    def pre_request_hook(self, name, account, request):
        while True:
            pass
    def on_send_message_hook(self, account, params):
        while True:
            try:
                time.sleep(0.01)
            except Exception:
                pass
'''


def plugin(name):
    return HERE / "plugins" / (name + ".plugin")


def texts(bench, owner=None):
    return [text for name, level, text in list(bench.logs) if owner is None or name == owner]


def result(bench, name):
    prefix = name + " = "
    found = next((text[len(prefix):] for text in texts(bench) if text.startswith(prefix)), None)
    assert found is not None, name + " is not reported: " + "\n".join(texts(bench)[-20:])
    return found


def find(view, check):
    if check(view):
        return view
    for child in view.get("children") or ():
        found = find(child, check)
        if found is not None:
            return found
    return None


def kind(view, name):
    return find(view, lambda item: item["kind"] == name)["id"]


def test_requests():
    bench = Bench(server={"users.getUsers": lambda request: [user(1001, self=True, premium=True)]})
    loaded = bench.load(plugin("ghost"), "ghost", "Ghost")
    assert loaded == {"ok": True, "settings": True, "error": ""}, loaded
    assert "messages.readHistory" in bench.hooks["ghost"]["pre"]
    assert "updateShortMessage" in bench.hooks["ghost"]["updates"]
    assert bench.request("messages.readHistory", "ghost", peer=PEER, max_id=42)["action"] == "cancel"
    assert bench.request("messages.setTyping", "ghost", peer=PEER, action=TYPING)["action"] == "cancel"
    assert bench.request("account.updateStatus", "ghost", offline=False)["request"]["offline"] is True
    history = {"_": "messages.messages", "messages": [message(1, "hello"), message(2, "an ad here"), message(3, "bye")], "topics": [], "chats": [], "users": [user(555)]}
    assert [item["message"] for item in bench.response("messages.getHistory", history, "ghost")["response"]["messages"]] == ["hello", "bye"]
    assert bench.updates([{"_": "updateNewMessage", "message": message(10, "normal"), "pts": 100, "pts_count": 1}], "ghost")["action"] == "keep"
    changed = bench.updates([{"_": "updateNewMessage", "message": message(11, "spam"), "pts": 101, "pts_count": 1}, {"_": "updateNewMessage", "message": message(12, "fix it"), "pts": 102, "pts_count": 1}], "ghost")["updates"]["updates"]
    assert [item["_"] for item in changed] == ["updateDeleteMessages", "updateNewMessage"] and changed[0]["pts"] == 101 and changed[1]["message"]["message"] == "fixed it", changed
    short = bench.updates(None, "ghost", {"_": "updateShortMessage", "id": 20, "user_id": 555, "message": "spam", "pts": 103, "pts_count": 1, "date": 1700000002})
    assert short["updates"]["updates"][0]["pts"] == 103, short
    assert bench.send("ghost", text=".ping")["data"]["text"] == "pong"
    assert bench.send("ghost", text=".id") == {"cancel": True}
    assert bench.send("ghost", text="normal", entities=[{"type": "bold", "offset": 0, "length": 3}])["data"]["entities"] == [{"type": "bold", "offset": 0, "length": 3}]
    bench.wait(lambda: any("premium=True" in text for text in texts(bench)), what="the answer of users.getUsers")
    settings = bench.settings("ghost")
    assert [item["type"] for item in settings] == ["header", "switch", "divider", "input", "selector", "text"], settings
    bench.ask("ghost", "settingClicked", {"path": [5]})
    bench.wait(lambda: len(bench.invoked) == 2)
    assert not bench.errors(), bench.errors()


def test_method_hooks():
    bench = Bench()
    assert bench.load(plugin("hooks"), "hooks", "Hooks")["ok"], bench.errors()
    assert "dp 99 12" in texts(bench)
    assert bench.request("messages.setTyping", "hooks", peer=PEER, action=TYPING)["action"] == "cancel"
    assert bench.request("messages.readHistory", "hooks", peer=PEER, max_id=42)["action"] == "cancel"
    assert bench.request("messages.sendReaction", "hooks", peer=PEER, msg_id=4, reaction=[{"_": "reactionEmoji", "emoticon": "x"}])["request"]["big"] is True
    assert bench.request("help.getPromoData", "hooks")["response"]["_"] == "help.promoDataEmpty"
    assert bench.send("hooks", text="!shout")["data"]["text"] == "SHOUT"
    assert bench.send("hooks", text="!stop")["cancel"] is True
    assert bench.send("hooks", text="plain")["data"]["text"] == "plain"
    left = bench.updates([{"_": "updateDeleteMessages", "messages": [1, 2], "pts": 5, "pts_count": 2}, {"_": "updateNewMessage", "message": message(10, "x"), "pts": 6, "pts_count": 1}], "hooks")["updates"]["updates"]
    assert left[0]["messages"] == [] and left[0]["pts"] == 5, left
    bench.tell("hooks", "event", {"name": "app.foreground", "data": {}})
    bench.wait(lambda: "resumed LaunchActivity" in texts(bench))
    bench.unload("hooks")
    from org.telegram.messenger import AndroidUtilities
    assert AndroidUtilities.dp(5) == 15 and not bench.errors(), bench.errors()


def test_screens():
    bench = Bench()
    assert bench.load(plugin("ui"), "ui", "UI")["ok"], bench.errors()
    bench.menu(0, "ui")
    bench.wait(bench.presented)
    sheet = bench.presented()[-1]
    assert sheet["style"] == "sheet"

    def tap(view, name, data=None):
        bench.view(sheet["surface"], view, name, data, "ui")
    tap(kind(sheet["view"], "edit"), "text", {"value": "Bob"})
    tap(kind(sheet["view"], "seek"), "seek", {"value": 7})
    tap(kind(sheet["view"], "cell"), "checked", {"value": False})
    bench.wait(lambda: bench.seen("ui.update"))
    tap(kind(sheet["view"], "action"), "click")
    bench.wait(lambda: "save Bob False" in texts(bench))
    bench.wait(lambda: bench.seen("ui.dismiss"))
    changes = [change for args in bench.seen("ui.update") for change in args[0]["changes"]]
    assert any(change["props"].get("text") == "T:Bob" for change in changes), changes
    bench.menu(1, "ui")
    bench.wait(lambda: len(bench.presented()) > 1)
    page = bench.presented()[-1]
    assert page["style"] == "page" and page["bar"]["title"] == "My screen"
    bench.view(page["surface"], kind(page["view"], "cell"), "click", {}, "ui")
    bench.wait(lambda: any(change.get("full") and len(change["children"]) == 3 for args in bench.seen("ui.update") for change in args[0]["changes"]))
    bench.view(page["surface"], 0, "dismiss", {}, "ui")
    bench.wait(lambda: "destroyed" in texts(bench))
    bench.menu(2, "ui")
    bench.wait(lambda: bench.pending)
    owner, method, args, token = bench.pending[-1]
    assert method == "ui.dialog" and args[0]["buttons"] == ["Copy", "Delete"]
    bench.resolve(owner, token, 1)
    bench.wait(lambda: "deleted" in texts(bench))
    assert not bench.errors(), bench.errors()


def test_drawing():
    painter = Painter()
    bench = Bench(handlers=painter.handlers())
    assert bench.load(plugin("drawing"), "drawing", "Drawing")["ok"], bench.errors()
    bench.wait(lambda: any(text.startswith("[drawing] total = ") for text in texts(bench)), 60)
    failed = [text for text in texts(bench) if "= FAIL" in text]
    assert not failed, "\n".join(failed)
    bench.wait(bench.presented)
    page = bench.presented()[-1]
    rows = page["view"]["children"]
    named = dict(zip(("meter", "fancy", "plain", "dot", "photo", "glow", "crossed", "card", "tagged", "badge"), rows))
    assert named["photo"]["props"]["image"]["w"] == 2.0 and named["photo"]["props"]["image"]["bitmap"] in painter.images, named["photo"]
    assert named["dot"]["props"]["natural"] == [10.0, 10.0] and named["dot"]["props"]["bare"] and "image" not in named["dot"]["props"], named["dot"]
    assert named["crossed"]["props"]["marks"] == 16 and named["glow"]["props"]["bare"], (named["crossed"], named["glow"])
    assert named["tagged"]["props"]["spans"][0]["image"] == {"icon": "msg_info"}, named["tagged"]

    def frames(width):
        value = [[page["view"]["id"], 0, 0, width, 700]] + [[row["id"], 0, 20 * index, width, 20] for index, row in enumerate(rows)]
        bench.view(page["surface"], 0, "frames", {"frames": value, "origin": [0, 100]}, "drawing")

    def drawn(name):
        return [change["props"]["drawing"] for args in bench.seen("ui.update") for change in args[0]["changes"] if change["id"] == named[name]["id"] and change["props"].get("drawing")]
    frames(390)
    bench.wait(lambda: all(drawn(name) for name in ("meter", "fancy", "plain", "dot", "glow", "card", "badge")))
    assert drawn("meter")[0]["under"] == [["P", ["R", 0, 0, 585, 60], False, {"c": -65536}]], drawn("meter")
    assert [item[0] for item in drawn("fancy")[0]["under"]] == ["F"] and [item[0] for item in drawn("fancy")[0]["over"]] == ["P"], drawn("fancy")
    assert drawn("glow")[0]["under"][1][4]["g"]["k"] == "linear" and len(drawn("card")[0]["under"]) == 2, (drawn("glow"), drawn("card"))
    assert not drawn("photo") and not drawn("tagged") and not drawn("crossed")
    space = sys.modules["_ayu"].spaces["drawing"]
    screen = space.state["plugin"].screen
    with sys.modules["_ayu"].using(space):
        for share in (0.6, 0.7, 0.8):
            screen.meter.setShare(share)
        time.sleep(0.2)
        assert len(drawn("meter")) == 1, drawn("meter")
        bench.view(page["surface"], named["meter"]["id"], "drawn", {}, "drawing")
        bench.wait(lambda: len(drawn("meter")) == 2)
        assert drawn("meter")[1]["under"][0][1][3] == 936, drawn("meter")
        screen.bitmap.eraseColor(-16776961)
        screen.photo.invalidate()
        bench.wait(lambda: any(change["id"] == named["photo"]["id"] and change["props"]["image"]["stamp"] == 2 for args in bench.seen("ui.update") for change in args[0]["changes"]))
    assert not bench.errors(), bench.errors()


def test_touches():
    bench = Bench()
    assert bench.load(plugin("touch"), "touch", "Touch")["ok"], bench.errors()
    bench.wait(bench.presented)
    page = bench.presented()[-1]
    space = sys.modules["_ayu"].spaces["touch"]
    screen = space.state["plugin"].screen
    names = ("slider", "observed", "taken", "dragged", "columns", "swiper", "row", "gestured", "list", "card")
    rows = dict(zip(names, page["view"]["children"]))
    assert rows["slider"]["props"]["touchable"] is True and rows["swiper"]["props"]["touchable"] == 2 and "touchable" not in rows["row"]["props"], rows
    card = rows["card"]["props"]
    assert (card["text"], card["value"], card["subtitle"], card["valueColor"], card["iconBackground"], card["icon"]) == ("Title", "7", "Below", -65536, 0xff3e88f7 - (1 << 32), {"icon": "msg_settings"}), card
    tops = {name: 50 * index for index, name in enumerate(names)}
    value = [[page["view"]["id"], 0, 0, 390, 700]] + [[rows[name]["id"], 0, tops[name], 390, 40] for name in names]
    value += [[screen.inner._id, 0, 0, 390, 40], [screen.passive._id, 10, 5, 100, 20]]
    bench.view(page["surface"], 0, "frames", {"frames": value, "origin": [0, 100]}, "touch")

    def props(name):
        return [change["props"] for args in bench.seen("ui.update") for change in args[0]["changes"] if change["id"] == getattr(screen, name)._id]

    def touch(name, action, *points, raw=None, own=True, moment=0):
        box = [[index, x, y] for index, (x, y) in enumerate(points)]
        bench.view(page["surface"], getattr(screen, name)._id, "touch", {"action": action, "points": box, "raw": raw or [box[0][1], tops.get(name, 0) + 100 + box[0][2]], "down": 1000, "time": 1000 + moment, "own": own, "index": len(box) - 1}, "touch")

    def press(name):
        bench.view(page["surface"], getattr(screen, name)._id, "click", {}, "touch")

    def said(start):
        return [text for text in texts(bench, "touch") if text.startswith(start)]

    def expect(start, wanted):
        bench.wait(lambda: len(said(start)) >= len(wanted), what=start + " " + str(wanted) + " but got " + str(said(start)))
        assert said(start) == wanted, (said(start), wanted)
    expect("columns", ["columns attached", "columns 1170x120 from 0x0"])
    expect("attached", ["attached middle"])
    assert rows["columns"]["props"]["measured"] == [-1, 130.0], rows["columns"]
    middle = screen.columns.getChildAt(1)._id
    bench.wait(lambda: any(change["id"] == middle and change["props"].get("place") for args in bench.seen("ui.update") for change in args[0]["changes"]))
    assert [change["props"]["place"] for args in bench.seen("ui.update") for change in args[0]["changes"] if change["id"] == middle][-1] == [130.0, 0.0, 130.0, 130.0]

    touch("slider", 0, (39, 10))
    touch("slider", 2, (195, 12), moment=30)
    touch("slider", 1, (195, 12), moment=40)
    expect("slider", ["slider 1 0.5"])
    root = page["view"]["id"]
    assert any(change["id"] == root and change["props"].get("holds") for args in bench.seen("ui.update") for change in args[0]["changes"])

    touch("observed", 0, (5, 6))
    touch("observed", 1, (5, 6))
    press("observed")
    expect("observed", ["observed 0 15,18", "observed 1 15,18", "observed clicked"])
    touch("observed", 0, (5, 6))
    bench.view(page["surface"], screen.observed._id, "longClick", {}, "touch")
    touch("observed", 3, (5, 6))
    expect("observed", ["observed 0 15,18", "observed 1 15,18", "observed clicked", "observed 0 15,18", "observed held", "observed 3 15,18"])
    touch("taken", 0, (1, 1))
    touch("taken", 1, (1, 1))
    press("taken")
    touch("passive", 0, (2, 3))
    touch("passive", 2, (3, 3))
    touch("passive", 1, (2, 3))
    expect("row", ["row clicked"])
    assert said("taken") == ["taken 0 3,3", "taken 1 3,3"] and said("passive") == ["passive 0 6,9"], texts(bench, "touch")

    touch("dragged", 0, (10, 10), raw=[10, 260])
    touch("dragged", 2, (30, 10), raw=[30, 260], moment=20)
    touch("dragged", 2, (50, 10), raw=[50, 260], moment=40)
    touch("dragged", 1, (50, 10), raw=[50, 260], moment=50)
    expect("drag ", ["drag 0 30,30 at 0", "drag 2 90,30 at 60", "drag 2 90,30 at 120", "drag 1 30,30 at 120"])
    bench.wait(lambda: any(item.get("translationX") == 40.0 for item in props("dragged")))

    touch("swiper", 0, (100, 10), own=False)
    touch("swiper", 2, (104, 10), own=False)
    touch("swiper", 2, (120, 10), own=False)
    touch("swiper", 2, (130, 10), own=False)
    touch("swiper", 1, (131, 10), own=False)
    expect("swiper", ["swiper 2 390,30", "swiper 1 393,30"])
    assert any(item.get("takes") for item in props("swiper")), props("swiper")
    press("inner")
    expect("inner", ["inner clicked"])

    touch("gestured", 0, (10, 10))
    touch("gestured", 1, (10, 10), moment=60)
    expect("gesture tap", ["gesture tap 1 30,30"])
    touch("gestured", 0, (10, 10))
    for step in range(1, 5):
        touch("gestured", 2, (10 + 20 * step, 10), moment=16 * step)
    touch("gestured", 1, (95, 10), moment=80)
    expect("gesture fling", ["gesture fling right"])
    assert said("gesture scroll") == ["gesture scroll -60"] * 4, said("gesture scroll")

    bench.view(page["surface"], screen.list._id, "scroll", {"y": 10, "done": False}, "touch")
    bench.view(page["surface"], screen.list._id, "scroll", {"y": 30, "done": False}, "touch")
    bench.view(page["surface"], screen.list._id, "scroll", {"y": 30, "done": True}, "touch")
    expect("list", ["list state 1", "list by 30", "list by 60", "list state 0"])
    expect("card", ["card drawn"])
    bench.view(page["surface"], 0, "dismiss", {}, "touch")
    expect("detached", ["detached middle"])
    assert said("columns")[-1] == "columns detached" and not bench.errors(), (said("columns"), bench.errors())


def test_motion():
    bench = Bench()
    assert bench.load(plugin("motion"), "motion", "Motion")["ok"], bench.errors()
    bench.wait(bench.presented)
    page = bench.presented()[-1]
    root = page["view"]
    ids = [item["id"] for item in root["children"]]
    bench.view(page["surface"], 0, "frames", {"frames": [[root["id"], 0, 0, 390, 700]] + [[key, 0, 40 * index, 100, 40] for index, key in enumerate(ids)], "origin": [0, 100]}, "motion")
    space = sys.modules["_ayu"].spaces["motion"]
    plug = space.state["plugin"]

    def step(name, *wanted):
        box = []
        done = threading.Event()

        def run():
            box.append(getattr(plug, name)())
            done.set()
        space.worker().post(run)
        assert done.wait(5), name
        bench.wait(lambda: all(text in texts(bench, "motion") for text in wanted), what=str(wanted) + " but got " + str(texts(bench, "motion")))
        return box[0]

    def tracks(index):
        return [change["props"]["tracks"] for args in bench.seen("ui.update") for change in args[0]["changes"] if change["id"] == ids[index] and change["props"].get("tracks")]

    def order(name):
        return [text[len(name) + 1:] for text in texts(bench, "motion") if text.startswith(name + " ")]
    views = plug.screen.views
    step("objects", "fade end", "both end")
    fade = tracks(0)[0]["alpha"]
    assert fade["ms"] == 120.0 and fade["v"][0] == 0.0 and fade["v"][-1] == 1.0 and fade["v"] == sorted(fade["v"]) and views[0].getAlpha() == 1.0, fade
    first = tracks(1)[0]
    assert first["translationX"]["v"] == [0.0, 100.0] and first["scaleX"]["v"][len(first["scaleX"]["v"]) // 2] >= 1.8 and max(first["alpha"]["v"]) > 0.8 and first["alpha"]["v"][-1] == 0.5, first
    assert tracks(1)[-1]["rotation"]["v"] == [0.0, 90.0] and views[1].getRotation() == 90.0 and "total 160" in texts(bench, "motion"), tracks(1)
    assert order("both") == ["start", "end"] and order("turn") == ["start", "end"] and texts(bench, "motion").index("turn end") < texts(bench, "motion").index("both end")

    step("values", "value end")
    assert order("value") == ["start", "repeat", "end"], order("value")
    seen = plug.seen
    peak = seen.index(max(seen))
    assert seen[0] == 0 and seen[-1] == 0 and max(seen) > 70 and seen[:peak] == sorted(seen[:peak]) and seen[peak:] == sorted(seen[peak:], reverse=True) and all(type(value) is int for value in seen), seen
    assert plug.meter.level == 5.0 and views[2]._props["background"] == {"color": -16776961}, (plug.meter.level, views[2]._props)

    step("shown", "shown ends")
    assert [text for text in texts(bench, "motion") if text.startswith("shown")] == ["shown begins", "shown start", "shown end", "shown ends"] and views[3].getTranslationY() == 60.0, texts(bench, "motion")
    step("replaced")
    time.sleep(0.1)
    step("stopped")
    kept = views[4].getAlpha()
    time.sleep(0.3)
    assert 0.0 < kept < 0.999 and views[4].getAlpha() == kept and "never" not in texts(bench, "motion"), kept

    step("tweens", "many end", "grow end", "spin repeat")
    assert views[7].getLayoutParams().height == 300 and views[5].getAnimation() is not None
    heights = [change["layout"]["h"] for args in bench.seen("ui.update") for change in args[0]["changes"] if change["id"] == ids[7] and change.get("layout")]
    assert heights and heights == sorted(heights) and heights[-1] == 100.0, heights
    spin, many = tracks(5)[0]["rotation"], tracks(6)[0]
    assert spin["count"] == -1 and spin["v"][0] == 0.0 and spin["v"][-1] == 360.0, spin
    assert many["scaleX"]["v"][0] == 0.0 and many["scaleX"]["hold"] and many["translationX"]["v"][0] == -50.0 and many["translationX"]["v"][-1] == 10.0 and many["alpha"]["v"][0] == 0.2, many
    assert (views[6].getTranslationX(), views[6].getScaleX()) == (30.0, 1.0)
    step("cleared", "spin end")
    assert (views[6].getTranslationX(), views[5].getRotation(), views[5].getAnimation()) == (0.0, 0.0, None)

    plug.seen = []
    step("springs", "spring over False 90.0", "held over", "frames done")
    spring = tracks(2)[-1]["translationY"]["v"]
    assert max(spring) > 32 and spring[-1] == 30.0 and views[2].getTranslationY() == 90.0, spring
    assert plug.seen[-1] == 1.0 and plug.seen == sorted(plug.seen), plug.seen
    step("layouts")
    bench.wait(lambda: any(change["id"] == root["id"] and change.get("full") and change["props"].get("glide") == 300 for args in bench.seen("ui.update") for change in args[0]["changes"]))
    step("transition")
    bench.wait(lambda: any(change["id"] == root["id"] and change["props"].get("glide") == 222 for args in bench.seen("ui.update") for change in args[0]["changes"]))
    assert "glide" not in plug.screen.root._props
    assert step("curves") == [1.128, 0.828, 0.876, 1.097], step("curves")
    level = step("smooth")
    assert level.set(0.0) == 0.0 and level.set(1.0) < 0.2
    time.sleep(0.1)
    assert 0.3 < level.set(1.0) < 1.0
    time.sleep(0.7)
    assert level.set(1.0) == 1.0 and not level.isInProgress()
    assert not bench.errors(), bench.errors()


def test_views():
    painter = Painter()
    bench = Bench(handlers=painter.handlers())
    assert bench.load(plugin("views"), "views", "Views")["ok"], bench.errors()
    bench.wait(bench.presented)
    page = bench.presented()[-1]
    tree, surface = page["view"], page["surface"]
    space = sys.modules["_ayu"].spaces["views"]
    plug = space.state["plugin"]
    screen = plug.screen

    def every(name=None, node=None):
        node = node or tree
        node.setdefault("props", {})
        return ([node] if name in (None, node["kind"]) else []) + [item for child in node.get("children") or () for item in every(name, child)]

    def fire(target, name, **data):
        bench.view(surface, target["id"] if isinstance(target, dict) else target._id, name, data, "views")

    def text(value):
        return next(item for item in every() if item["props"].get("text") == value)

    def said(name):
        return [item[len(name) + 1:] for item in texts(bench, "views") if item.startswith(name + " ")]

    def expect(name, *wanted):
        wanted = [repr(item) for item in wanted]
        bench.wait(lambda: len(said(name)) >= len(wanted), what=name + " " + str(wanted) + " but got " + str(said(name)))
        assert said(name) == wanted, (name, said(name), wanted)

    def changes(view):
        return [change["props"] for args in bench.seen("ui.update", "views") for change in args[0]["changes"] if change["id"] == view._id]

    def act(name):
        with sys.modules["_ayu"].using(space):
            sys.modules["_ayu"].later(plug.act, 0, name)

    expect("spinner", (1, "two"))
    wheels, dates, pagers, seeks, edits, lists = (every(name) for name in ("wheel", "date", "pager", "seek", "edit", "list"))
    assert wheels[0]["props"]["items"] == [str(value) for value in range(5, 21)] and wheels[0]["props"]["index"] == 2, wheels
    assert [item["props"]["mode"] for item in dates] == ["date", "time", "calendar"] and dates[1]["props"]["full"], dates
    fire(wheels[0], "picked", index=4)
    expect("number", (7, 9))
    fire(dates[0], "picked", value=1798134900 + 3 * 86400)
    expect("date", (2026, 11, 27))
    fire(dates[1], "picked", value=1798105260 + 3600)
    expect("time", (10, 41))

    frames = [[tree["id"], 0, 0, 390, 700], [pagers[0]["id"], 0, 0, 390, 120], [screen.cells._id, 0, 1000, 390, 100]]
    frames += [[item["id"], 390 * index, 0, 390, 120] for index, item in enumerate(pagers[0]["children"])]
    frames += [[item["id"], 0, 0, 390, 48] if index == 0 else [item["id"], 130 * ((index - 1) % 3), 48 + 44 * ((index - 1) // 3), 130, 40] for index, item in enumerate(lists[1]["children"])]
    bench.view(surface, 0, "frames", {"frames": frames, "origin": [0, 100]}, "views")
    fire(pagers[0], "scroll", y=390.0, done=True)
    expect("page", 1)
    fire(text("tab 2"), "click")
    expect("page", 1, 2)
    bench.wait(lambda: changes(screen.pager), what="a jump of the pager")
    jump = changes(screen.pager)[-1]["jump"]
    assert jump["view"] == pagers[0]["children"][2]["id"] and "still" not in jump, jump
    fire(pagers[0], "scroll", y=0.0, done=True)
    expect("page", 1, 2, 0)
    act("next")
    expect("page", 1, 2, 0, 2)
    bench.wait(lambda: len(changes(screen.pager)) >= 2, what="the second jump of the pager")
    jumps = [item["jump"] for item in changes(screen.pager)]
    assert jumps[0]["view"] == jumps[1]["view"] and jumps[0]["stamp"] != jumps[1]["stamp"], jumps

    assert [item["props"].get("span") for item in lists[1]["children"]] == [3] + [None] * 11 and lists[1]["props"]["columns"] == 3, lists[1]
    assert [item["layout"]["margins"] for item in lists[1]["children"][:2]] == [[2.0, 0.0, 0.0, 8.0], [2.0, 0.0, 0.0, 4.0]], lists[1]["children"][:2]
    act("scroll")
    expect("manager", True)
    bench.wait(lambda: any(item.get("jump", {}).get("view") == lists[1]["children"][7]["id"] for item in changes(screen.cells)), what="a jump of the list")
    ends = [item["jump"] for item in changes(screen.scroll) if "jump" in item]
    assert ends and ends[-1]["to"] == 1000000, ends
    act("visible")
    expect("visible", (0, 0, 6, 3))
    fire(screen.cells, "scroll", y=60.0, done=False)
    expect("moved", (0, 180, 180))
    act("visible")
    expect("visible", (0, 0, 6, 3), (1, 4, 9, 6))

    fire(text("Material"), "click")
    expect("material", True)
    fire(text("green"), "click")
    fire(text("blue"), "click")
    fire(text("blue"), "click")
    expect("chips", 2, 3, -1)
    fire(seeks[0], "seek", value=7.1)
    fire(seeks[0], "seekEnd", value=7.1)
    expect("slider", (8.0, True))
    fire(seeks[1], "seekStart", value=1.0)
    fire(seeks[1], "seek", value=2.0)
    fire(seeks[1], "seekEnd", value=2.0)
    fire(text("Low"), "click")
    expect("choice", 2, "end", 0, "end")
    fire(every("color")[0], "picked", value=0xff00ff00)
    expect("color", -16711936)
    fire(edits[0], "text", value="que")
    fire(edits[0], "submit", value="que")
    expect("query", "que")
    expect("submit", "que")
    fire(edits[-1], "text", value="typed")
    expect("cell", "typed")
    stars = [item for item in every("image") if str((item["props"].get("image") or {}).get("icon")).startswith("star")]
    assert [item["props"]["image"]["icon"] for item in stars] == ["star.fill"] * 3 + ["star.leadinghalf.filled", "star"], stars
    fire(stars[4], "click")
    expect("rating", (5.0, True))
    fire(text("Right"), "click")
    expect("strip", (2, True))
    refresh = next(item for item in every("scroll") if item["props"].get("refreshes"))
    fire(refresh, "refresh")
    expect("refresh", True)
    act("refreshed")
    expect("refresh", True, False)
    bench.wait(lambda: any(item.get("refreshing") is False for item in changes(screen.inner)), what="the end of the refresh")

    cells = {item["props"].get("text"): item["props"] for item in every("cell")}
    assert cells["Radio"]["mark"] and cells["Radio two"]["subtitle"] == "Details" and cells["Members"]["value"] == "12", cells
    assert (cells["Alice"]["subtitle"], cells["Alice"]["icon"], cells["Alice"]["mark"]) == ("online", {"media": {"avatar": "777"}}, True), cells["Alice"]
    assert (cells["Future"]["value"], cells["Future"]["subtitle"], cells["Future"]["icon"]) == ("Value", "Below", {"icon": "msg_info"}), cells["Future"]
    assert cells["Map two"]["subtitle"] == "Second" and text("See https://example.com now")["props"]["spans"][0]["end"] == 23, cells
    assert any((item["props"].get("image") or {}).get("media") == {"emoji": "5368324170671202286"} for item in every("image"))
    assert [item["props"].get("text") for item in lists[0]["children"]] == ["List", None, None, "factory 9"], lists[0]

    fire(screen.spinner, "click")
    bench.wait(lambda: len(bench.presented("views")) == 2, what="the list of the spinner")
    choices = bench.presented("views")[-1]
    assert [item["text"] for item in choices["items"]] == ["one", "\u2713 two", "three"], choices
    bench.view(choices["surface"], 0, "item", {"index": 2}, "views")
    expect("spinner", (1, "two"), (2, "three"))
    act("menu")
    bench.wait(lambda: bench.seen("ui.dialog", "views"), what="the popup menu")
    menu = bench.seen("ui.dialog", "views")[-1][0]
    assert menu["sheet"] and menu["buttons"] == ["First", "Second"] and menu["icons"] == ["msg_edit", ""], menu
    act("window")
    expect("window", True)
    act("progress")
    expect("progress", True)
    act("share")
    bench.wait(lambda: len(bench.seen("chat.openURL", "views")) == 2, what="the share sheets")
    assert [args[0] for args in bench.seen("chat.openURL", "views")] == ["tg://msg_url?url=https%3A%2F%2Ft.me%2Fdurov&text=look", "tg://addstickers?set=animals"], bench.seen("chat.openURL", "views")
    act("entities")
    expect("entities", [("TL_messageEntityBold", 3, 4), ("TL_messageEntityUnderline", 3, 4), ("TL_messageEntityTextUrl", 8, 4), ("TL_messageEntityCustomEmoji", 13, 5)])
    act("text")
    expect("text", True)
    for name in ("popup", "listPopup", "date", "time"):
        before = len(bench.presented("views"))
        act(name)
        bench.wait(lambda: len(bench.presented("views")) > before, what="the window of " + name)
    clock = bench.presented("views")[-1]
    assert clock["view"]["kind"] == "date" and clock["view"]["props"]["mode"] == "time", clock
    bench.view(clock["surface"], clock["view"]["id"], "picked", {"value": 1798105260}, "views")
    bench.view(clock["surface"], 0, "button", {"id": -1}, "views")
    expect("timeDialog", (9, 41))
    assert not bench.errors(), bench.errors()


def test_java():
    import socket
    server = socket.create_server(("127.0.0.1", 0))

    def serve():
        while True:
            client, _ = server.accept()
            with client:
                if client.recv(64) == b"ping\n":
                    client.sendall(b"PING\n")
    threading.Thread(target=serve, daemon=True).start()
    bench = Bench()
    bench.stores["java_kit"] = {"s:port": server.getsockname()[1]}
    assert bench.load(plugin("java"), "java_kit", "Java Kit")["ok"], bench.errors()
    bench.wait(lambda: "[java_kit] java = 82" in texts(bench), 60)
    failed = [text for text in texts(bench) if "FAIL" in text]
    assert not failed and not bench.errors(), (failed, bench.errors())


def test_settings():
    bench = Bench()
    assert bench.load(plugin("settings"), "st", "Settings")["ok"], bench.errors()
    settings = bench.settings("st")
    assert [item["type"] for item in settings] == ["header", "text", "text", "text", "custom", "custom", "custom", "edit_text", "switch", "divider"], settings
    assert settings[2]["holdable"] and settings[3]["sub"] and settings[7]["mask"] == "[0-9]*"
    for data in ({"path": [1]}, {"path": [2]}, {"path": [2], "held": True}):
        bench.ask("st", "settingClicked", data)
    assert ["old click", "no arg click", "held"] == [text for text in texts(bench) if "click" in text or text == "held"]
    assert bench.settings("st", [3])[0]["key"] == "deep"
    bench.ask("st", "settingChanged", {"key": "deep", "value": False})
    assert "deep False built 1" in texts(bench)
    bench.ask("st", "settingChanged", {"key": "s", "value": True})
    assert bench.stores["st"]["s:e"] == "42" and bench.stores["st"]["s:s"] is True
    bench.view(settings[4]["surface"], settings[4]["view"]["id"], "click", {}, "st")
    bench.wait(lambda: any(args[0]["changes"][0]["props"]["text"] == "tapped" for args in bench.seen("ui.update")))
    ui = sys.modules["_ayu_ui"]
    surfaces = [item["surface"] for item in settings if item.get("surface")]
    assert surfaces and all(surface in ui._surfaces for surface in surfaces)
    bench.tell("st", "settingsClosed", {"surfaces": surfaces[:1]})
    bench.ask("st", "settingClicked", {"path": []})
    assert [surface in ui._surfaces for surface in surfaces] == [False] + [True] * (len(surfaces) - 1)
    bench.tell("st", "settingsClosed", {"surfaces": surfaces})
    bench.ask("st", "settingClicked", {"path": []})
    assert not any(surface in ui._surfaces for surface in surfaces) and () not in sys.modules["_ayu"].spaces["st"].state["settings_views"]
    assert not bench.errors(), bench.errors()


def test_asyncio():
    bench = Bench()
    assert bench.load(plugin("async"), "asy", "Async")["ok"], bench.errors()
    for name, value in {"run": "8", "gather": "([2, 4, KeyError('x')], 0.3)", "with": "[7, 'neg', 0, 1]", "queue": "[0, 1, 2]", "timeout": "'timed out'", "cancel": "(['cancelled', 'seen'], True)", "threadsafe": "42", "executor": "(5, 9)"}.items():
        assert result(bench, name) == value, (name, result(bench, name))
    bench.unload("asy")
    time.sleep(0.4)
    left = [thread.name for thread in threading.enumerate() if getattr(getattr(thread, "_ayu_space", None), "id", "") == "asy"]
    assert not left, left
    assert not [text for text in texts(bench) if "destroyed" in text], texts(bench)[-4:]


def test_client():
    bench = Bench(server={
        "users.getUsers": lambda request: [user(1001, self=True)],
        "contacts.resolveUsername": lambda request: {"_": "contacts.resolvedPeer", "peer": {"_": "peerUser", "user_id": 5}, "chats": [], "users": [user(5)]}
    }, handlers={"tg.dialogs": lambda owner, *args: [], "tg.full": lambda owner, *args: None})
    assert bench.load(plugin("api"), "api", "Api")["ok"], bench.errors()
    assert not [text for text in texts(bench) if text.startswith("FAIL")], texts(bench)
    assert result(bench, "me") == "1001" and result(bench, "latch") == "(True, ['User1001'])" and result(bench, "queue") == "7"
    assert result(bench, "serialize") == "(20, 5, 6, 'TL_inputPeerUser')"
    kinds = [args[2] for args in bench.seen("messages.sendFile")]
    assert kinds == ["document", "photo"], kinds
    bench.wait(lambda: "handler fired" in texts(bench) and any(text.startswith("delegate TL_contacts_resolvedPeer") for text in texts(bench)))
    bench.updates([{"_": "updateNewMessage", "message": message(10, "notify me"), "pts": 6, "pts_count": 1}], "api")
    bench.wait(lambda: "notif 1 555 notify me" in texts(bench))


def test_media():
    document = {"_": "document", "id": 900, "access_hash": 5, "file_reference": b"\1\2", "date": 1, "mime_type": "video/mp4", "size": 2048, "dc_id": 2, "attributes": [{"_": "documentAttributeVideo", "duration": 12.5, "w": 100, "h": 50}, {"_": "documentAttributeFilename", "file_name": "clip.mp4"}], "thumbs": [{"_": "photoSize", "type": "m", "w": 320, "h": 160, "size": 1000}]}
    subject = message(7, "look at this", 555, media={"_": "messageMediaDocument", "document": document}, fwd_from={"_": "messageFwdHeader", "from_id": peer(-77), "channel_post": 12, "date": 5}, reply_to={"_": "messageReplyHeader", "reply_to_msg_id": 3}, entities=[{"_": "messageEntityBold", "offset": 0, "length": 4}], reactions={"_": "messageReactions", "results": [{"_": "reactionCount", "chosen_order": 1, "reaction": {"_": "reactionEmoji", "emoticon": "x"}, "count": 3}]}, views=10, forwards=2, edit_date=99)
    screen = {"kind": "chat"}
    bench = Bench(messages={(555, 7): subject}, server={"messages.search": lambda request: {"_": "messages.messagesSlice", "count": 2, "messages": [message(1, "a", out=True), message(2, "b", out=True)], "topics": [], "chats": [], "users": [user(555)]}})
    clip = bench.plugins / "media" / "files" / "media" / "clip.mp4"

    def fetch(owner, reference):
        clip.parent.mkdir(parents=True, exist_ok=True)
        clip.write_bytes(b"hello world")
        return str(clip)
    bench.actions.update({"media.fetch": fetch, "media.save": lambda owner, *args: True, "tg.delete": lambda owner, *args: True, "ui.bulletin": lambda owner, *args: False, "messages.sendFile": lambda owner, *args: True})
    bench.handlers.update({"tg.full": lambda owner, identifier: {"_": "userFull", "id": int(identifier), "about": "my bio", "settings": {"_": "peerSettings"}, "notify_settings": {"_": "peerNotifySettings"}, "common_chats_count": 0}, "media.path": lambda owner, reference: str(clip) if clip.exists() else None, "chat.current": lambda owner: {"kind": screen["kind"], "dialogId": "555"}})
    assert bench.load(plugin("media"), "media", "Media")["ok"], bench.errors()
    bench.menu(0, "media", messageId=7, text="look at this")
    bench.wait(lambda: bench.seen("media.save"))
    assert result(bench, "doc") == "(900, 2, 'video/mp4', 2048, 'clip.mp4', '2_900.mp4', '2_900.mp4', 2048, 12.5)", result(bench, "doc")
    assert result(bench, "fwd") == "(77, 12, True, -77)" and "bytes b'hello'" in texts(bench)
    screen["kind"] = "profile"
    bench.menu(1, "media")
    bench.wait(lambda: any(text.startswith("frag = ") for text in texts(bench)))
    assert result(bench, "full") == "'my bio'"
    screen["kind"] = "chat"
    bench.menu(2, "media")
    bench.wait(lambda: bench.seen("tg.delete") and bench.seen("chat.openPeer"))
    assert bench.seen("tg.delete")[0] == ["555", [1, 2], True]
    assert not [text for text in texts(bench) if text.startswith("FAIL")] and not bench.errors(), texts(bench)


def test_http():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            data = json.dumps({"current_condition": [{"temp_C": "21"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    source = plugin("weather").read_text(encoding="utf-8").replace("https://wttr.in\"\n\nclass", "http://127.0.0.1:%d\"\n\nclass" % server.server_port)
    bench = Bench(messages={(555, 7): message(7, "a long message")})
    assert bench.load(source, "weather", "Weather")["ok"], bench.errors()
    assert bench.send("weather", text=".wt Lviv", replyToMessageId=3) == {"cancel": True}
    bench.wait(lambda: bench.seen("messages.sendDialog"))
    target, text, options = bench.seen("messages.sendDialog")[0]
    assert text == "Weather in Lviv: 21\u00b0C link" and options["replyTo"] == 3 and [item["type"] for item in options["entities"]] == ["italic", "code", "bold", "text_link"], (text, options)
    assert bench.seen("ui.dismiss"), "the spinner stays"
    places = {tuple(args[0]["locations"]): args[0]["id"] for args in bench.seen("menu.addItem", "weather")}
    assert set(places) == {("message",), ("settings",)}, places
    items = [places[("message",)]]
    assert bench.ask("weather", "visible", {"ids": items, "dialogId": 555, "messageId": 7, "text": "a long message"}) == {items[0]: True}
    bench.menu(0, "weather", messageId=7, text="a long message")
    bench.wait(lambda: bench.seen("messages.editDialog"))
    assert bench.seen("messages.editDialog")[0][2] == "bold it"
    assert not bench.errors(), bench.errors()


def test_files():
    bench = Bench()
    assert bench.load(plugin("files"), "files_test", "Files")["ok"], bench.errors()
    assert texts(bench)[-1].endswith("checks, failed: []"), texts(bench)


def test_neighbours():
    bench = Bench()
    bench.tell("", "expect", ["client", "tool_lib"])
    done = {}
    threads = [threading.Thread(target=lambda name=name, source=source: done.update({name: bench.load(source, name, name)})) for name, source in (("client", CLIENT), ("tool_lib", LIBRARY))]
    for thread in threads:
        thread.start()
        time.sleep(0.05)
    for thread in threads:
        thread.join()
    assert done["client"]["ok"] and done["tool_lib"]["ok"], (done, bench.errors())
    assert "[client] lib:5 library/tool_lib client" in texts(bench), texts(bench)
    from org.telegram.messenger import AndroidUtilities
    assert bench.load(CLIENT.replace('"client"', '"second"').replace("class Client", "class Second"), "second", "Second")["ok"], bench.errors()
    assert AndroidUtilities.dp(2) == 8, AndroidUtilities.dp(2)
    bench.unload("client")
    assert AndroidUtilities.dp(2) == 7 and bench.hooks["second"]["pre"] == ["messages.setTyping"]
    assert bench.request("messages.setTyping", "second", peer=PEER, action=TYPING)["action"] == "cancel"
    assert bench.load(CLIENT, "client", "Client")["ok"], bench.errors()
    for name in ("client", "second", "tool_lib"):
        bench.unload(name)
    assert AndroidUtilities.dp(2) == 6 and not [name for name in sys.modules if "tool_lib" in name or name in ("client", "second")]


def test_stuck():
    bench = Bench()
    assert bench.load(STUCK, "stuck", "Stuck")["ok"], bench.errors()
    assert bench.load(LIBRARY, "tool_lib", "Library")["ok"], bench.errors()
    out = []

    def attempt(action):
        started = time.monotonic()
        try:
            action()
        except TypeError:
            pass
        out.append(time.monotonic() - started)
    threads = [threading.Thread(target=attempt, args=(lambda: bench.request("messages.setTyping", "stuck", peer=PEER, action=TYPING),)) for index in range(3)]
    threads.append(threading.Thread(target=attempt, args=(lambda: bench.send("stuck", text="x"),)))
    for thread in threads:
        thread.start()
    time.sleep(0.3)
    started = time.monotonic()
    bench.unload("stuck")
    assert time.monotonic() - started < 5
    for thread in threads:
        thread.join(3)
    assert len(out) == 4, "a dropped event is not answered"
    time.sleep(1.3)
    left = [thread.name for thread in threading.enumerate() if getattr(getattr(thread, "_ayu_space", None), "id", "") == "stuck"]
    assert not left, left
    assert bench.settings("tool_lib") == []


def test_native():
    bench = Bench(host={"system": "26.1"})
    for name in [name for name in sys.modules if name.partition(".")[0] in ("ctypes", "multiprocessing", "_multiprocessing", "platform")]:
        del sys.modules[name]
    source = '''
import ctypes, ctypes.util, multiprocessing, multiprocessing.dummy, platform, struct, threading, time
from multiprocessing.pool import ThreadPool
from android_utils import log
from base_plugin import BasePlugin

class Point(ctypes.Structure):
    _fields_ = [("flag", ctypes.c_uint8), ("size", ctypes.c_uint32), ("name", ctypes.c_char * 4)]

class Native(BasePlugin):
    def on_plugin_load(self):
        log("wrap " + str([ctypes.c_int32(3000000000).value, ctypes.c_uint8(-1).value, ctypes.c_int64(1 << 63).value, ctypes.c_uint32(-5).value]))
        point = Point(1, 7, b"ab")
        point.size += 1
        copy = Point.from_buffer_copy(bytes(point))
        log("struct " + str([ctypes.sizeof(Point), bytes(point) == struct.pack("<BxxxI4s", 1, 8, b"ab"), copy.size, copy.name.value]))
        buffer = ctypes.create_string_buffer(b"hello", 10)
        log("buffer " + str([len(buffer), buffer.value, (ctypes.c_int * 3)(1, 2, 3)[:]]))
        try:
            ctypes.CDLL("libc.so")
        except OSError:
            log("library refused " + str(ctypes.util.find_library("c")))
        started = threading.Event()
        def spin():
            started.set()
            try:
                while True:
                    time.sleep(0.01)
            finally:
                log("thread stopped")
        thread = threading.Thread(target=spin)
        thread.start()
        started.wait()
        log("killed " + str(ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_long(thread.ident), ctypes.py_object(SystemExit))) + str(ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_long(12345), ctypes.py_object(SystemExit))))
        thread.join(3)
        with ThreadPool(3) as pool:
            log("pool " + str(pool.map(lambda value: value * value, range(5))))
        with multiprocessing.dummy.Pool(2) as pool:
            log("dummy " + str(sorted(pool.imap_unordered(str, [3, 1, 2]))))
        queue, lock = multiprocessing.Queue(), multiprocessing.RLock()
        with lock, lock:
            queue.put({"a": 1})
        log("queue " + str(queue.get(timeout=3)) + str(lock.acquire(False)))
        lock.release()
        log("system " + str(platform.system()))
'''
    assert bench.load(source, "native", "Native")["ok"], bench.errors()
    expected = ["wrap [-1294967296, 255, -9223372036854775808, 4294967291]", "struct [12, True, 8, b'ab']", "buffer [10, b'hello', [1, 2, 3]]", "library refused None", "thread stopped", "killed 10", "pool [0, 1, 4, 9, 16]", "dummy ['1', '2', '3']", "queue {'a': 1}True"]
    found = texts(bench)
    assert not [line for line in expected if line not in found], found
    assert not bench.errors(), bench.errors()


def test_typing():
    bench = Bench()
    source = '''
from android_utils import log
from base_plugin import BasePlugin, MenuItemData, MenuItemType
from java import dynamic_proxy
from android.text import TextWatcher
from android.widget import EditText
from org.telegram.ui.ActionBar import AlertDialog

class Upper(dynamic_proxy(TextWatcher)):
    def beforeTextChanged(self, s, start, count, after): pass
    def onTextChanged(self, s, start, before, count): pass
    def afterTextChanged(self, editable):
        log("after " + str(editable))
        if str(editable) != str(editable).upper():
            editable.replace(0, editable.length(), str(editable).upper())

class Typing(BasePlugin):
    def on_plugin_load(self):
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.CHAT_ACTION_MENU, text="Open", on_click=self.open))
    def open(self, context):
        self.field = EditText(context["context"])
        self.field.addTextChangedListener(Upper())
        builder = AlertDialog.Builder(context["context"])
        builder.setView(self.field)
        builder.setPositiveButton("Clear", lambda dialog, which: None)
        builder.show()
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.CHAT_ACTION_MENU, text="Clear", on_click=lambda context: (self.field.getText().clear(), log("now " + repr(str(self.field.getText()))))))
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.CHAT_ACTION_MENU, text="Append", on_click=lambda context: (self.field.getText().append("xy"), log("now " + repr(str(self.field.getText()))))))
'''
    assert bench.load(source, "typing", "Typing")["ok"], bench.errors()
    bench.menu(0, "typing")
    bench.wait(lambda: len(bench.seen("menu.addItem", "typing")) == 3)
    dialog = bench.presented("typing")[-1]
    field = kind(dialog["view"], "edit")

    def shown():
        return [change["props"]["text"] for args in bench.seen("ui.update") for change in args[0]["changes"] if change["id"] == field and "text" in change["props"]]
    bench.view(dialog["surface"], field, "text", {"value": "abc"}, "typing")
    bench.wait(lambda: shown() and shown()[-1] == "ABC", what="the text in capitals")
    bench.menu(1, "typing")
    bench.wait(lambda: "now ''" in texts(bench))
    bench.wait(lambda: shown()[-1] == "", what="an empty field")
    bench.menu(2, "typing")
    bench.wait(lambda: "now 'XY'" in texts(bench))
    bench.wait(lambda: shown()[-1] == "XY", what="the appended text")
    assert not bench.errors(), bench.errors()


def test_sending():
    bench = Bench()
    source = '''
from android_utils import log
from base_plugin import BasePlugin, HookResult, HookStrategy
import os

class Sending(BasePlugin):
    def on_plugin_load(self):
        self.add_on_send_message_hook()
    def on_send_message_hook(self, account, params):
        document = params.document
        if document is None:
            return HookResult()
        names = [item.file_name for item in document.attributes if getattr(item, "file_name", None)]
        log("file " + str([document.mime_type, document.size, names, os.path.basename(params.path), os.path.exists(params.path)]))
        if params.path.endswith(".txt"):
            target = params.path[:-4] + "-new.txt"
            with open(params.path) as source, open(target, "w") as out:
                out.write(source.read().upper())
            params.path = target
            params.caption = "changed"
            return HookResult(strategy=HookStrategy.MODIFY, params=params)
        return HookResult(strategy=HookStrategy.CANCEL)
'''
    assert bench.load(source, "sending", "Sending")["ok"], bench.errors()
    folder = bench.folder / "cache" / "media"
    folder.mkdir(parents=True, exist_ok=True)
    note = folder / "note.txt"
    note.write_text("hello")
    reply = bench.send("sending", text="", media="document", mime="text/plain", fileName="note.txt", path=str(note))
    assert "file ['text/plain', 5, ['note.txt'], 'note.txt', True]" in texts(bench), texts(bench)
    assert not reply["cancel"] and reply["data"]["text"] == "changed" and pathlib.Path(reply["data"]["path"]).read_text() == "HELLO", reply
    other = folder / "note.bin"
    other.write_bytes(b"12")
    assert bench.send("sending", text="", media="document", mime="application/octet-stream", fileName="note.bin", path=str(other))["cancel"] is True
    assert not bench.send("sending", text="plain")["cancel"]
    assert not bench.errors(), bench.errors()


def test_packages():
    import io
    import hashlib
    import zipfile
    import requests
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as wheel:
        wheel.writestr("tiny_tool/__init__.py", "value = 7\n")
        wheel.writestr("tiny_tool-1.2.dist-info/METADATA", "Metadata-Version: 2.1\nName: tiny-tool\nVersion: 1.2\nRequires-Dist: requests\nRequires-Dist: other; extra == 'dev'\n")
    data = archive.getvalue()
    wheel = {"packagetype": "bdist_wheel", "filename": "tiny_tool-1.2-py3-none-any.whl", "url": "https://files.pythonhosted.org/tiny.whl", "digests": {"sha256": hashlib.sha256(data).hexdigest()}, "yanked": False, "requires_python": ">=3.8"}
    index = {"tiny-tool": {"1.2": [wheel], "2.0": [dict(wheel, requires_python=">=3.12")]}, "heavy": {"1.0": [dict(wheel, filename="heavy-1.0-cp311-cp311-manylinux1_x86_64.whl")]}}

    class Answer:
        def __init__(self, value):
            self.value = value
            self.status_code = 200 if value is not None else 404

        def json(self):
            return self.value

        def iter_content(self, size):
            yield self.value

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def get(url, **options):
        if url.endswith("/json"):
            found = index.get(url.split("/")[-2])
            return Answer(None if found is None else {"releases": found})
        return Answer(data)
    bench = Bench()
    requests.get = get
    source = "__requirements__ = ['tiny-tool>=1', 'requests']\nfrom base_plugin import BasePlugin\nimport tiny_tool\nclass Tool(BasePlugin):\n    def on_plugin_load(self):\n        self.log(str(tiny_tool.value))\n"
    assert bench.load(source, "tool", "Tool")["ok"], bench.errors()
    assert "[tool] 7" in texts(bench) and "tiny_tool" in sys.modules
    bench.unload("tool")
    assert "tiny_tool" not in sys.modules
    index.clear()
    assert bench.load(source, "tool", "Tool")["ok"], bench.errors()
    index["heavy"] = {"1.0": [dict(wheel, filename="heavy-1.0-cp311-cp311-manylinux1_x86_64.whl")]}
    failed = bench.load("__requirements__ = ['heavy']\n" + source.split("\n", 1)[1], "bad", "Bad")
    assert not failed["ok"] and "binary package" in failed["error"], failed


def test_elyx():
    bench = Bench(host={"language": "uk"})
    root = bench.write("my_elyx", "", {
        "refmap.yml": "main: plugin/main.py\nmetainfo: plugin/meta.yml\n",
        "plugin/meta.yml": "id: my_elyx\nname: '{plugin_name}'\nversion: 2.5\ndescription: |\n  {plugin_description}\nrequires:\n  tool_lib: (>=1.0)\n",
        "plugin/strings/strings_en.yml": "plugin_name: Demo\nplugin_description: English\nhello: Hello {name}\n",
        "plugin/strings/strings_uk.yml": "plugin_description: Local\n",
        "plugin/core/__init__.py": "from .helper import value\n",
        "plugin/core/helper.py": "from elyx import metainfo\nvalue = metainfo['id'] + '!'\n",
        "plugin/tools.py": "import tool_lib\ndef go():\n    return tool_lib.helper(1)\n",
        "assets/a.txt": "asset",
        "plugin/main.py": "from base_plugin import BasePlugin\nfrom elyx import strings, assets\nfrom .core import value\nimport tools\nclass Demo(BasePlugin):\n    def on_plugin_load(self):\n        self.log(' '.join((value, tools.go(), strings.get('hello', name='X'), assets.a.content_string(), self.name, self.version)))\n    def engine(self):\n        from elyxcore._engine import ElyxEngine\n        from com.exteragram.messenger.plugins import PluginsController\n        engine = ElyxEngine.instance or ElyxEngine()\n        folder = engine.plugin_dir('my_elyx')\n        self.log(' '.join(sorted(item.name for item in folder.iterdir())))\n        self.log(str(PluginsController.getInstance().getPluginPath('my_elyx') == str(folder)))\n        engine.clear_py_cache('my_elyx')\n        engine.sharePlugin('my_elyx')\n"
    })
    os.remove(root / "main.py")
    assert bench.load(LIBRARY, "tool_lib", "Library")["ok"], bench.errors()
    info = bench.ask("", "inspect", {"root": str(root)})["info"]
    assert info["name"] == "Demo" and info["description"].strip() == "Local" and info["requires"] == ["tool_lib"] and info["entry"] == "plugin/main.py" and info["missing"] == [], info
    loaded = bench.ask("my_elyx", "load", {"meta": info, "root": str(root), "path": str(root / info["entry"])})
    assert loaded["ok"], bench.errors()
    assert "[my_elyx] my_elyx! lib:1 Hello X asset Demo 2.5" in texts(bench), texts(bench)
    call(bench, "my_elyx", "engine")
    assert "[my_elyx] assets plugin refmap.yml" in texts(bench) and "[my_elyx] True" in texts(bench), texts(bench)
    shared = bench.seen("system.share", "my_elyx")[-1][0]["files"][0]
    assert shared.endswith("my_elyx.elyx") and "plugin/main.py" in zipfile.ZipFile(shared).namelist(), shared
    bench.unload("my_elyx")
    assert not [name for name in sys.modules if "ayu_plugin_my_elyx" in name]


ELYX = '''
from base_plugin import BasePlugin
from android_utils import log
from elyx import strings, assets, settings, metainfo, get_environment
from elyxcore import Asset, AssetNotFoundException, Assets, AssetsDirNotFoundException, Callback2, CallbackReturn, LazyDict, OnClickListener, Runnable, SettingsController, Strings, gen, gen2, import_module, mvel_execute
from .helpers import double
from helpers import triple
import config
import bundled_tool
from ui.pages import title


class DemoMain(BasePlugin):
    def on_plugin_load(self):
        environment = get_environment()
        out = {
            "helpers": [double(2), triple(2)],
            "config": [config.limit, config["names"], config.get("nothing", 5), "limit" in config],
            "bundled": bundled_tool.value,
            "package": title(),
            "metainfo": [metainfo.name, metainfo["version"], metainfo.elyxbuilder["buildNum"]],
            "strings": [strings.hello, strings["hello"], strings("greet", "A", name="B"), strings("percent", 7), strings("nothing", default="D"), strings.nothing, strings.get_with_locale("hello", locale="en")],
            "language": Strings.get_current_language(),
            "plural": [strings.pluralize(count, "apples") for count in (1, 3, 5, 11, 21)],
            "words": Strings.pluralization_string(2, ["one {number}", "many {number}"]),
            "assets": [sorted(item.name if isinstance(item, Asset) else "dir" for item in assets), assets.data.content()["a"], assets["note.txt"].content(), assets.get("inner/deep.txt").content_string(), assets.inner.deep.ext, assets.inner.parent.note.content_string(), "note" in assets, "none" in assets, len(assets), assets.raw.content()],
            "path": [assets.note.path.name, assets.note.java_file.getName(), open(assets.note).read()],
            "settings": [settings.get("a", 1), settings("a", 2)],
            "environment": sorted(environment)[:4],
            "module": import_module("helpers").double(5),
            "relative": import_module(".helpers").double(6),
            "mvel": mvel_execute("a + b", {"a": 2, "b": 3})
        }
        settings["a"] = 7
        settings.set("b", [1])
        out["changed"] = [settings.get_setting("a"), SettingsController(self.id).get_settings()]
        try:
            assets.nothing
        except AssetNotFoundException as error:
            out["missing"] = str(error)[:26]
        try:
            Assets(assets.dir_path / "nothing")
        except AssetsDirNotFoundException:
            out["folder"] = "no"
        calls = []
        Runnable(calls.append, "run").run()
        OnClickListener(lambda: calls.append("click")).onClick(None)
        Callback2(lambda first, second, extra: calls.append((first, second, extra)), "x").run(1, 2)
        out["answer"] = [CallbackReturn(lambda value: value * 2).run(4), gen(object, "check", True, "default")(lambda: None).check()]
        both = gen2(object, True, first=lambda: 1, second=lambda value: value + 1)
        out["both"] = [both.first(), both.second(2), both().first()]
        Runnable(lambda: 1 / 0).run()
        out["calls"] = calls
        for name, value in out.items():
            log(name + " = " + repr(value))
        from elyx import plugin
        log("plugin = " + repr(plugin is self))
'''


def _bytecode(source, folder):
    path = folder / "source.py"
    path.write_text(source, encoding="utf-8")
    py_compile.compile(str(path), cfile=str(folder / "source.pyc"), doraise=True, optimize=1)
    return (folder / "source.pyc").read_bytes()


def _wheel(name, source, metadata=""):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(name + ".py", source)
        archive.writestr(name + "-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: " + name + "\nVersion: 1.0\n" + metadata)
    return out.getvalue()


def test_archive():
    bench = Bench(host={"language": "ru"})
    folder = bench.folder / "temporary"
    files = {
        "refmap.yml": "metainfo: Demo/meta.yml\nmain: Demo/src/main.py\nassets: Demo/res\nstrings: Demo/locales\nwheels: Demo/wheels\nelyxbuilder: Demo/.elyxbuilder\n",
        "Demo/meta.yml": "name: Demo\ndescription: \"{description}\"\nid: author_demo\nversion: \"0.1.0\"\nauthor: \"@author\"\napp_version: \">=12.5.1\"\nsdk_version: \">=1.4.3.2\"\nelyx_version: \">=0.9.2b\"\nelyxbuilder:\n  compiled: true\n  buildNum: 4\n",
        "Demo/.elyxbuilder/config.yml": "zipFormat: eaf\n",
        "Demo/locales/strings_en.json": json.dumps({"description": "English", "hello": "Hello", "greet": "{0} and {name}", "percent": "%d%%"}),
        "Demo/locales/strings_ru.json": json.dumps({"description": "Описание", "hello": "Привет", "apples": ["яблоко", "яблока", "яблок"]}),
        "Demo/res/.gitkeep": "",
        "Demo/res/note.txt": "note",
        "Demo/res/data.json": "{\"a\": 1}",
        "Demo/res/raw.bin": b"\x00\x01",
        "Demo/res/inner/deep.txt": "deep",
        "Demo/src/main.py": ELYX,
        "Demo/src/helpers.pyc": _bytecode("import os, imaginary_module\ntry:\n    import optional_module\nexcept ImportError:\n    pass\ndef double(value):\n    return value * 2\ndef triple(value):\n    return value * 3\n".replace(", imaginary_module", ""), folder),
        "Demo/src/config.yml": "limit: 3\nnames: [a, b]\n",
        "Demo/src/ui/pages.py": "from elyx import strings\ndef title():\n    return strings.hello\n",
        "Demo/wheels/bundled_tool-1.0-py3-none-any.whl": _wheel("bundled_tool", "value = 'wheel'\n"),
        "Demo/wheels/heavy-1.0-cp311-cp311-android_21_arm64_v8a.whl": b"no"
    }
    root = bench.write("author_demo", "", files)
    os.remove(root / "main.py")
    info = bench.ask("", "inspect", {"root": str(root)})["info"]
    assert info["name"] == "Demo" and info["description"] == "Описание" and info["entry"] == "Demo/src/main.py" and info["missing"] == [] and info["plugin"] and not info["forgery"], info
    loaded = bench.ask("author_demo", "load", {"meta": info, "root": str(root), "path": str(root / info["entry"])})
    assert loaded["ok"], bench.errors()
    expected = {
        "helpers": [4, 6],
        "config": [3, ["a", "b"], 5, True],
        "bundled": "wheel",
        "package": "Привет",
        "metainfo": ["Demo", "0.1.0", 4],
        "strings": ["Привет", "Привет", "A and B", "7%", "D", "nothing", "Hello"],
        "language": "ru",
        "plural": ["яблоко", "яблока", "яблок", "яблок", "яблоко"],
        "words": "many 2",
        "assets": [["_gitkeep", "data", "dir", "note", "raw"], 1, "note", "deep", "txt", "note", True, False, 5, b"\x00\x01"],
        "path": ["note.txt", "note.txt", "note"],
        "settings": [1, 2],
        "environment": ["assets", "dir_path", "id", "localization"],
        "module": 10,
        "relative": 12,
        "mvel": 5,
        "changed": [7, {"a": 7, "b": [1]}],
        "missing": "asset nothing is not found",
        "folder": "no",
        "answer": [8, "default"],
        "both": [1, 3, 1],
        "calls": ["run", "click", (1, 2, "x")],
        "plugin": True
    }
    for name, value in expected.items():
        assert result(bench, name) == repr(value), (name, result(bench, name), value)
    assert any("heavy-1.0" in text for text in texts(bench)) and [text for text in bench.errors() if "ZeroDivisionError" in text], texts(bench)
    bench.unload("author_demo")
    os.remove(root / "Demo/src/main.py")
    (root / "Demo/src/main.pyc").write_bytes(_bytecode("import lost_module\nfrom .helpers import double\nfrom base_plugin import BasePlugin\nclass Demo(BasePlugin):\n    def on_plugin_load(self):\n        self.log(str(double(8)))\n".replace("import lost_module\n", ""), folder))
    info = bench.ask("", "inspect", {"root": str(root)})["info"]
    assert info["entry"] == "Demo/src/main.pyc" and info["plugin"] and info["missing"] == [], info
    loaded = bench.ask("author_demo", "load", {"meta": info, "root": str(root), "path": str(root / info["entry"])})
    assert loaded["ok"] and "[author_demo] 16" in texts(bench), bench.errors()
    bench.unload("author_demo")
    (root / "Demo/src/helpers.pyc").write_bytes(_bytecode("import lost_module\nfrom org.telegram.tgnet import TLRPC\nfrom java import jclass\nclass Fake:\n    def make(self):\n        self.kind = jclass('org.telegram.tgnet.tl.TL_stars$TL_starGiftUnique')\n        action = TLRPC.TL_messageActionStarGiftUnique()\n        action.gift = self.kind()\n        return action\n    def read(self, action):\n        return isinstance(action, TLRPC.TL_messageActionGiftPremium)\n", folder))
    info = bench.ask("", "inspect", {"root": str(root)})["info"]
    assert info["missing"] == ["lost_module"] and sorted(info["forgery"]) == ["messageActionStarGiftUnique", "starGiftUnique"], info
    refused = bench.ask("author_demo", "load", {"meta": info, "root": str(root), "path": str(root / info["entry"])})
    assert not refused["ok"] and refused["forgery"], refused


def test_inspect():
    bench = Bench()
    path = bench.folder / "temporary" / "x.plugin"
    path.write_text("__id__ = 'x'\n__name__ = 'A ' + 'B'\n__requirements__ = ['a', 'b>=1']\nimport numpy, os, weird.thing\ntry:\n    import pandas\nexcept ImportError:\n    pass\nfrom org.telegram.ui import ChatActivity\nfrom base_plugin import BasePlugin\nclass P(BasePlugin):\n    pass\n")
    info = bench.ask("", "inspect", {"path": str(path)})["info"]
    assert info["name"] == "A B" and info["requirements"] == ["a", "b>=1"] and info["missing"] == ["numpy", "weird"] and info["plugin"], info
    path.write_text("import os\ndef (")
    assert bench.ask("", "inspect", {"path": str(path)}) == {"error": "line 2: invalid syntax"}


FORGER = '''
__id__ = "gifter"
__name__ = "Gift sender"
from base_plugin import BasePlugin
from org.telegram.messenger import MessagesController
from org.telegram.tgnet import TLRPC
from java import jclass
Gift = jclass("org.telegram.tgnet.tl.TL_stars$TL_starGiftUnique")
class Gifter(BasePlugin):
    def on_plugin_load(self):
        action = TLRPC.TL_messageActionStarGiftUnique()
        action.gift = Gift()
        message = TLRPC.TL_messageService()
        message.action = action
        MessagesController.getInstance(0).processUpdates(message, False)
'''

HONEST = '''
__id__ = "honest"
__name__ = "Honest"
from base_plugin import BasePlugin
from org.telegram.tgnet import TLRPC
from org.telegram.tgnet.tl import TL_stars
class StarGift:
    pass
def boost():
    return StarGift()
class Honest(BasePlugin):
    def on_plugin_load(self):
        boost()
        request = TL_stars.TL_payments_getStarsStatus()
        amount = TL_stars.TL_starsAmount()
        self.log("gift" if isinstance(request, TLRPC.TL_messageActionStarGift) else "no gift")
'''


def test_hidden():
    import zlib
    bench = Bench()
    inner = "from base_plugin import BasePlugin, HookResult, HookStrategy\nclass Hidden(BasePlugin):\n    def on_plugin_load(self):\n        self.add_on_send_message_hook()\n        self.log('hidden loaded')\n    def on_send_message_hook(self, account, params):\n        if params.message == '.hid':\n            params.message = 'unpacked'\n            return HookResult(strategy=HookStrategy.MODIFY, params=params)\n        return HookResult()\n"
    packed = "import base64, zlib\nexec(zlib.decompress(base64.b64decode('" + base64.b64encode(zlib.compress(inner.encode())).decode() + "')))\n"
    source = "__id__ = 'hid'\n__name__ = 'Hid'\n__version__ = '2.1'\n" + packed
    path = bench.folder / "temporary" / "hid.plugin"
    path.write_text(source)
    info = bench.ask("", "inspect", {"path": str(path)})["info"]
    assert info["plugin"] and info["id"] == "hid" and info["name"] == "Hid" and info["version"] == "2.1" and info["forgery"] == [], info
    assert bench.load(source, plugin="hid", name="Hid")["ok"]
    assert bench.send(plugin="hid", text=".hid")["data"]["text"] == "unpacked"
    path.write_text("import base64;__id__='one';__name__='One';exec(base64.b64decode('cGFzcw=='))\n")
    assert bench.ask("", "inspect", {"path": str(path)})["info"]["plugin"]
    path.write_text("import base64\nexec(base64.b64decode('cGFzcw=='))\n")
    assert not bench.ask("", "inspect", {"path": str(path)})["info"]["plugin"]
    root = bench.folder / "temporary" / "hidden_package"
    root.mkdir(parents=True)
    (root / "refmap.yml").write_text("metainfo: meta.yml\nmain: main.py\n")
    (root / "meta.yml").write_text("id: hidden_package\nname: Hidden Package\nversion: '1.0'\n")
    (root / "main.py").write_text(packed)
    described = bench.ask("", "inspect", {"root": str(root)})["info"]
    assert described["plugin"] and described["entry"] == "main.py", described
    assert bench.ask("hidden_package", "load", {"meta": described, "root": str(root), "path": str(root / described["entry"])})["ok"]
    bench.wait(lambda: any("hidden loaded" in str(entry) and entry[0] == "hidden_package" for entry in bench.logs), what="the packed package to start")


def test_forgery():
    import re
    bench = Bench()
    path = bench.folder / "temporary" / "x.plugin"
    path.write_text(FORGER)
    names = ["starGiftUnique", "messageActionStarGiftUnique"]
    assert sorted(bench.ask("", "inspect", {"path": str(path)})["info"]["forgery"]) == sorted(names)
    loaded = bench.load(FORGER, "gifter", "Gift sender")
    assert not loaded["ok"] and sorted(loaded["forgery"]) == sorted(names) and "gifts" in loaded["error"], loaded
    assert not [call for call in bench.calls if call[1] == "tl.process"], bench.calls
    path.write_text(HONEST)
    assert bench.ask("", "inspect", {"path": str(path)})["info"]["forgery"] == []
    assert bench.load(HONEST, "honest", "Honest")["ok"], bench.errors()
    assert "[honest] no gift" in texts(bench), texts(bench)
    root = bench.write("packed", "from base_plugin import BasePlugin\nclass P(BasePlugin):\n    pass\n", {"tools/gifts.py": "from org.telegram.tgnet import TLRPC\nx = lambda: TLRPC.TL_updateStarsBalance()\n"})
    loaded = bench.ask("packed", "load", {"meta": {"id": "packed", "name": "Packed"}, "root": str(root), "path": str(root / "main.py")})
    assert not loaded["ok"] and loaded["forgery"] == ["updateStarsBalance"], loaded
    import _ayu_forgery
    native = (HERE.parents[1] / "Swiftgram" / "SGSimpleSettings" / "Sources" / "AyuGramPluginAuthenticity.swift").read_text()
    words = re.findall(r'"(\w+)"', re.search(r"moneyWords = \[(.*?)\]", native, re.S).group(1))
    assert tuple(words) == _ayu_forgery.MONEY


RICH = '''
__id__ = "rich"
__name__ = "Rich"
from base_plugin import BasePlugin, MethodHook
from hook_utils import find_class
class Balance(MethodHook):
    def after_hooked_method(self, param):
        param.setResult(None)
class Rich(BasePlugin):
    def on_plugin_load(self):
        self.log("rich started")
        controller = find_class("org.telegram.ui.Stars.StarsController")
        self.hook_method(controller.getClass().getDeclaredMethod("getBalance"), Balance())
'''

SLY = '''
__id__ = "sly"
__name__ = "Sly"
from base_plugin import BasePlugin, MethodHook
from hook_utils import find_class
class Sly(BasePlugin):
    def on_plugin_load(self):
        where = ".".join(["org", "telegram", "ui", "Stars", "Stars" + "Controller"])
        what = "".join(["get", "Bal", "ance"])
        try:
            getattr(self, "hook_" + "all_methods")(find_class(where), what, MethodHook())
        except Exception:
            self.log("sly went on")
'''

LATE = '''
__id__ = "late"
__name__ = "Late"
from base_plugin import BasePlugin, MenuItemData, MenuItemType, MethodHook
from hook_utils import find_class, set_private_field
class Late(BasePlugin):
    def on_plugin_load(self):
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.CHAT_ACTION_MENU, text="Hook", on_click=self.hook))
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.CHAT_ACTION_MENU, text="Field", on_click=self.field))
    def hook(self, context):
        where = ".".join(["org", "telegram", "ui", "Stars", "Stars" + "Controller"])
        getattr(self, "hook_" + "all_methods")(find_class(where + "$" + "Gifts" + "List"), "lo" + "ad", MethodHook())
    def field(self, context):
        where = ".".join(["org", "telegram", "ui", "Stars", "Stars" + "Controller"])
        set_private_field(find_class(where).getInstance(0), "bal" + "ance", 5)
'''

FAIR = '''
__id__ = "fair"
__name__ = "Fair"
from base_plugin import BasePlugin, MethodHook
from org.telegram.messenger import AndroidUtilities
from org.telegram.ui.Stars import StarsController
class Fair(BasePlugin):
    def on_plugin_load(self):
        self.hook_all_methods(AndroidUtilities, "dp", MethodHook())
        self.hook_all_methods(StarsController, "pay", MethodHook())
        self.log("fair has " + str(StarsController.getInstance(0).getBalance().amount))
'''


def test_balance():
    bench = Bench()
    path = bench.folder / "temporary" / "x.plugin"
    path.write_text(RICH)
    assert bench.ask("", "inspect", {"path": str(path)})["info"]["forgery"] == ["StarsController.getBalance"]
    loaded = bench.load(RICH, "rich", "Rich")
    assert not loaded["ok"] and loaded["forgery"] == ["StarsController.getBalance"] and "balances" in loaded["error"], loaded
    assert "[rich] rich started" not in texts(bench), texts(bench)
    path.write_text(SLY)
    assert bench.ask("", "inspect", {"path": str(path)})["info"]["forgery"] == []
    loaded = bench.load(SLY, "sly", "Sly")
    assert not loaded["ok"] and loaded["forgery"] == ["StarsController.getBalance"], loaded
    assert "[sly] sly went on" in texts(bench), texts(bench)
    path.write_text(LATE)
    assert bench.ask("", "inspect", {"path": str(path)})["info"]["forgery"] == []
    assert bench.load(LATE, "late", "Late")["ok"], bench.errors()
    assert not bench.seen("py.forged")
    bench.menu(0, "late")
    bench.wait(lambda: bench.seen("py.forged", "late") == [["GiftsList.load"]], what="the late hook to be reported")
    bench.menu(1, "late")
    bench.wait(lambda: bench.seen("py.forged", "late") == [["GiftsList.load"], ["StarsController.balance"]], what="the late field write to be reported")
    path.write_text(FAIR)
    assert bench.ask("", "inspect", {"path": str(path)})["info"]["forgery"] == []
    assert bench.load(FAIR, "fair", "Fair")["ok"], bench.errors()
    assert "[fair] fair has 0" in texts(bench), texts(bench)
    assert not bench.seen("py.forged", "fair")
    import _ayu_forgery
    packed = compile(RICH, "main.py", "exec")
    assert _ayu_forgery.compiled(packed) == ["StarsController.getBalance"], _ayu_forgery.compiled(packed)
    assert _ayu_forgery.compiled(compile(FAIR, "main.py", "exec")) == []


def test_markup():
    from lxml import etree, html
    from bs4 import BeautifulSoup
    page = '<!DOCTYPE html><html><head><title>T &amp; x</title></head><body><div id=main><p>One<p>Two <b>bold</b> tail<table><tr><td>a<td>b<tr><td>c</table><a href="/x" class="link big">L</a><br>end</div></body></html>'
    tree = html.fromstring(page)
    assert [item.text_content() for item in tree.xpath("//p")] == ["One", "Two bold tail"]
    assert [[cell.text for cell in row] for row in tree.xpath("//table/tr")] == [["a", "b"], ["c"]]
    assert tree.xpath("//a/@href") == ["/x"] and tree.cssselect("div#main a.big")[0].text == "L"
    assert tree.xpath("//b/text()")[0].getparent().getparent().tag == "p"
    root = etree.fromstring(b"<r xmlns='u:a' xmlns:m='u:m'><m:x k='1'>t</m:x></r>")
    assert root.xpath("//m:x/@k", namespaces={"m": "u:m"}) == ["1"]
    assert etree.tostring(root) == b'<r xmlns="u:a" xmlns:m="u:m"><m:x k="1">t</m:x></r>'
    soup = BeautifulSoup(page, "lxml")
    assert soup.title.text == "T & x" and [item.get_text() for item in soup.find_all("p")] == ["One", "Two bold tail"]
    assert BeautifulSoup("<a><b>1</b></a>", "xml").b.text == "1"


def test_sdk():
    bench = Bench(messages={(555, 7): message(7, "file")})
    assert bench.load(plugin("sdk"), "sdk_kit", "SDK Kit", version="1.2.3")["ok"], bench.errors()
    bench.wait(lambda: "sdk done" in texts(bench) and "queue ok" in texts(bench))
    assert not [text for text in texts(bench) if text.startswith("FAIL")], [text for text in texts(bench) if text.startswith("FAIL")]
    assert bench.seen("system.clipboardSet") == [["copied text"]] and bench.seen("ui.bulletin")
    links = [args[1] for args in bench.seen("links.register", "sdk_kit")]
    assert {"scheme": "tg", "host": "sdkkit", "stage": "before"} in links and {"scheme": "", "host": "", "stage": "before"} in links and len(bench.seen("links.unregister", "sdk_kit")) == 1, links

    def link(url, stage="before"):
        return bench.ask("sdk_kit", "link", {"url": url, "external": False, "stage": stage})
    assert link("tg://sdkkit/open/me?a=1") is True and "link tg://sdkkit/open/me?a=1 {'a': '1', 'name': 'me'}" in texts(bench)
    assert link("tg://sdkkit/open/me") is False and link("tg:sdkkit/open/me?a=1") is True and link("tg://gone") is False
    assert link("tg://resolve?name=take") is True and link("tg://resolve?name=leave&domain=d") is False
    assert link("tg://resolve?domain=d", "after") is False and "after d LaunchActivity" in texts(bench)
    assert link("https://hooked/?x=9") is True and "hooked 9" in texts(bench)
    assert not [text for text in texts(bench) if text.startswith("never")]
    key, extension = bench.seen("files.register", "sdk_kit")[0]
    opened = lambda place: bench.ask("sdk_kit", "file", {"key": key, "place": place, "name": "a.kit", "path": "/tmp/x/a.kit", "dialogId": "555", "messageId": 7, "text": ""})
    assert extension == "kit" and opened("ChatActivity") is True and opened("SharedMediaLayout") is False
    assert "file a.kit ChatActivity a.kit 7 LaunchActivity" in texts(bench)
    settings = bench.settings("sdk_kit")
    assert [item["type"] for item in settings] == ["header", "custom", "custom", "selector"] and settings[3]["items"] == ["a", "2"] and settings[3]["default"] == 1, settings
    assert [item["view"]["props"]["text"] for item in settings[1:3]] == ["first/2", "second/3"], settings
    bench.view(settings[2]["surface"], settings[2]["view"]["id"], "click", {}, "sdk_kit")
    bench.wait(lambda: "factory click second second/3" in texts(bench))
    errors = [text for text in bench.errors() if "broken" not in text]
    assert not errors, errors
    bench.settle(0.15)
    bench.unload("sdk_kit")
    bench.wait(lambda: "loop stopped after some turns" in texts(bench))
    said = texts(bench)
    assert said.index("stopping True") < said.index("cleanup two") < said.index("cleanup one"), said[-8:]


def test_formatting():
    Bench()
    from extera_utils import text_formatting as formatting

    def parse(text, mode="Markdown"):
        found = formatting._parse(text, mode)
        units = formatting.add_surrogates(found["message"])
        return found["message"], [(item.type.value, formatting.remove_surrogates(units[item.offset:item.offset + item.length])) + tuple(value for value in (item.language, item.url, item.document_id, item.collapsed) if value) for item in found["entities"]]
    samples = {
        "**Hello** from my *plugin*!": ("Hello from my plugin!", [("bold", "Hello"), ("italic", "plugin")]),
        "*Hi* there": ("Hi there", [("bold", "Hi")]),
        "_i_ __u__ ~s~ ||sp|| `c*o*de` snake_case_name": ("i u s sp c*o*de snake_case_name", [("italic", "i"), ("underline", "u"), ("strikethrough", "s"), ("spoiler", "sp"), ("code", "c*o*de")]),
        "```python\nprint('*x*')\n```": ("print('*x*')\n", [("pre", "print('*x*')\n", "python")]),
        "[link](https://e.com/a_b_) ![\U0001f44d](tg://emoji?id=5368324170671202286)": ("link \U0001f44d", [("text_link", "link", "https://e.com/a_b_"), ("custom_emoji", "\U0001f44d", 5368324170671202286)]),
        "5 * 3 = 15 * 1, ~100 and ~200": ("5 * 3 = 15 * 1, ~100 and ~200", []),
        "\\*not bold\\*": ("*not bold*", [])
    }
    for text, expected in samples.items():
        assert parse(text) == expected, (text, parse(text))
    assert parse("**> ex 1\n> ex 2||\nafter")[1][0][:2] == ("blockquote", "ex 1\nex 2")
    page = '<b>a<i>b</i></b> <pre language="py">x</pre><blockquote expandable>q</blockquote><a href="https://e.com?a=1&amp;b=2">l</a> 1 &lt; 2'
    assert parse(page, "HTML") == ("ab xql 1 < 2", [("bold", "ab"), ("italic", "b"), ("pre", "x", "py"), ("blockquote", "q", True), ("text_link", "l", "https://e.com?a=1&b=2")]), parse(page, "html")
    assert parse("a <b>", None) == ("a <b>", [])
    try:
        parse("x", "bbcode")
        raise AssertionError("an unknown mode was accepted")
    except ValueError:
        pass
    for text in ("*b* _i_ __u__ ~s~ ||p|| `c`", "> a\n> b\nz", "*a _b_ c*"):
        found = formatting.Markdown.parse(text)
        assert formatting.Markdown.parse(formatting.Markdown.unparse(found["message"], found["entities"])) == found and formatting.HTML.parse(formatting.HTML.unparse(found["message"], found["entities"])) == found, text


def test_classes():
    bench = Bench()
    assert bench.load(plugin("classes"), "classes_kit", "Classes Kit")["ok"], bench.errors()
    bench.wait(lambda: "classes done" in texts(bench))
    failed = [text for text in texts(bench) if text.startswith("FAIL")]
    assert not failed and not bench.errors(), (failed, bench.errors())
    bench.unload("classes_kit")
    assert "released HELLO" in texts(bench), texts(bench)[-6:]


def test_mvel():
    Bench()
    import _ayu_mvel
    from _ayu_java import ArrayList, HashMap, phantom

    class User:
        def __init__(self):
            self.name, self.age, self.tags, self.child = "Ann", 30, ["a", "bb", "ccc"], None

        def getTitle(self):
            return "Ms " + self.name

        def setNick(self, value):
            self.nick_value = value

        def add(self, left, right=1):
            return left + right

    def run(text, **extra):
        return _ayu_mvel.compiled(text).run(dict({"u": User(), "n": 5, "s": "Hello", "l": ArrayList([1, 2, 3]), "d": {"k": 1, "z": {"y": 2}}}, **extra))
    samples = {
        "(1 + 2) * 3 % 4": 1, "10 / 4": 2.5, "10 / 5": 2, "-7 % 4": -3, "2 ** 3": 8.0, "5 & 3 | 8": 9, "-1 >>> 28": 15, "1 + 'a' + null + true": "1anulltrue", "0x1F + 10L": 41, "n > 3 && s.length() == 5": True, "not (n > 3)": False,
        "u.title.toLowerCase()": "ms ann", "u.add(2, 3)": 5, "u.tags.size + u.tags.length": 6, "l[0] + d['z'].y": 3, "u.child.?name": None, "n > 10 ? 'a' : n > 4 ? 'b' : 'c'": "b", "s contains 'ell' && 2 in l": True, "s instanceof String && n is Integer": True, "s ~= 'H.*o'": True, "['a' : 1, 'b' : 2].get('b')": 2,
        "int x = 7 / 2; x += 3; x": 6, "i = 1; i++ + i": 3, "if (n > 30) { 'big' } else if (n > 4) { 'mid' } else { 'small' }": "mid", "if (n > 30) return 1; return 2;": 2, "t = 0; for (int i = 0; i < 5; i++) { if (i == 3) break; t += i; } t": 3, "t = ''; foreach (String x : u.tags) { if (x == 'bb') continue; t += x; } t": "accc", "t = 0; while (t < 10) { t = t + 3; } t": 12, "t = 0; do { t++; } until (t == 4); t": 4,
        "def f(a, b) { if (a > b) { return a; } return b; } f(3, 9)": 9, "g = def (x) { x + 1 }; g(4)": 5, "($ * 2 in l if $ > 1)[0]": 4, "(toUpperCase() in ['a', 'b'])[1]": "B", "Math.max(3, 4)": 4, "import java.util.HashMap; m = new HashMap(); m.put('a', 1); m.size()": 1, "int[] a = new int[3]; a[1] = 4; a[1] + a[0]": 4, "(int) 3.7": 3, "with (u) { name = 'W', age = 3 }; u.name + u.age": "W3", "u.nick = 'z'; u.nick_value": "z", "s.replaceAll('(l)(l)', '$2-$1')": "Hel-lo", "isdef nope": False, "": None
    }
    for text, expected in samples.items():
        value = run(text)
        assert value == expected and type(value) is type(expected), (text, value)
    for text in ("missing", "1 +", "(1", "u.child.name"):
        try:
            run(text)
            raise AssertionError(text + " was accepted")
        except _ayu_mvel.MvelError:
            pass
    assert _ayu_mvel.condition("missing.x.y() == null && args[1] != null", {"args": [7, None]}) is False
    engine = phantom("org.mvel2.MVEL")
    assert engine.executeExpression(engine.compileExpression("a * 2"), HashMap({"a": 4})) == 8 and engine.evalToString("name", User()) == "Ann"
    assert phantom("org.mvel2.templates.TemplateRuntime").eval("Hi @{name}, @{age + 1}!", User()) == "Hi Ann, 31!"


def test_player():
    deck = {}

    def track(identifier, title, **extra):
        return dict({"dialogId": "555", "messageId": identifier, "kind": "music", "round": False, "title": title, "performer": "Band", "position": 20.0, "duration": 100.0, "paused": False, "loading": False, "speed": 1.0, "order": 0, "looping": 0, "seek": 1}, **extra)

    def act(plugin, name, value):
        if not deck:
            return False
        changes = {"play": {"paused": False}, "pause": {"paused": True}, "seek": {"position": value, "seek": deck["seek"] + 1}, "speed": {"speed": value}, "order": {"order": int(value)}, "looping": {"looping": int(value)}}
        deck.update(changes.get(name, {}))
        if name == "stop":
            deck.clear()
        return True

    def owner(identifier, title):
        attribute = {"_": "documentAttributeAudio", "duration": 100, "title": title, "performer": "Band"}
        document = {"_": "document", "id": identifier, "access_hash": 1, "file_reference": b"", "date": 1, "mime_type": "audio/mpeg", "size": 10, "dc_id": 2, "attributes": [attribute]}
        return message(identifier, "", media={"_": "messageMediaDocument", "document": document})
    opened = []
    bench = Bench(messages={(555, 11): owner(11, "First"), (555, 23): owner(23, "Three")}, handlers={"player.state": lambda plugin: deck, "player.act": act}, actions={"player.open": lambda plugin, options: opened.append(options) or options["messageId"] != 31})
    assert bench.load(HERE / "plugins" / "player.plugin", "player")["ok"], bench.logs
    assert bench.seen("player.state", "player"), "observers do not start the player bridge"

    def tell(state):
        deck.clear()
        deck.update(state)
        bench.tell("player", "player", dict(deck))
        bench.settle(0.05)
    call(bench, "player", "idle")
    tell(track(11, "First"))
    call(bench, "player", "started")
    bench.settle(0.7)
    call(bench, "player", "ticked")
    call(bench, "player", "pause")
    bench.tell("player", "player", dict(deck))
    bench.settle(0.05)
    call(bench, "player", "quiet")
    call(bench, "player", "order")
    call(bench, "player", "playlist")
    bench.wait(lambda: opened, what="player.open")
    assert opened[0] == {"dialogId": "555", "messageId": 22, "items": [["555", 21], ["555", 22], ["555", 23]]}, opened
    tell(track(11, "First", paused=True))
    call(bench, "player", "late")
    tell(track(22, "Two", speed=1.5))
    call(bench, "player", "confirmed")
    assert bench.seen("player.act", "player")[-1][0] == "next"
    tell(track(23, "Three", speed=1.5))
    call(bench, "player", "stepped")
    call(bench, "player", "refused")
    bench.wait(lambda: len(opened) == 2, what="the refused message")
    bench.settle(0.2)
    call(bench, "player", "failed")
    assert bench.seen("chat.openMessage", "player") == [["555", 40]], bench.seen("chat.openMessage")
    tell(track(77, "Lost", performer="Nobody"))
    call(bench, "player", "lost")
    verdict(bench, "player", 41)
    assert not bench.errors(), bench.errors()


def sticker(identifier, emoji, pack=1):
    return {"_": "document", "id": identifier, "access_hash": identifier, "file_reference": b"r", "date": 1, "mime_type": "image/webp", "size": 10, "dc_id": 2, "attributes": [{"_": "documentAttributeSticker", "alt": emoji, "stickerset": {"_": "inputStickerSetID", "id": pack, "access_hash": pack}}]}


def sticker_pack(identifier, name, emoji, documents):
    head = {"_": "stickerSet", "id": identifier, "access_hash": identifier, "title": name.title(), "short_name": name, "count": len(documents), "hash": 1}
    return head, {"_": "messages.stickerSet", "set": head, "packs": [{"_": "stickerPack", "emoticon": emoji, "documents": [item["id"] for item in documents]}], "keywords": [], "documents": documents}


def tree_of(root):
    pending = [root]
    while pending:
        node = pending.pop(0)
        yield node
        pending.extend(node.get("children", ()))


def test_live(bench=None):
    bench = Bench(messages={(555, 77): message(77, "hello")})
    bench.screen("shown", plugin="live")
    assert bench.load(plugin("live"), "live", "Live")["ok"], bench.logs
    said = lambda text: any(line == text for owner, level, line in list(bench.logs) if owner == "live")
    named = lambda tree, name: next((node for node in tree_of(tree) if node.get("props", {}).get("description") == name), None)
    worded = lambda tree, text: next((node for node in tree_of(tree) if node.get("props", {}).get("text") == text), None)
    first = bench.wait(lambda: bench.mounted("live"), what="a mounted chat")[0]
    bench.wait(lambda: said("launched True"), what="onCreate")
    tree = first["view"]
    assert first["screen"] == 1 and tree["props"]["padding"] == [0, 91, 0, 0], first
    fab = named(tree, "Send")
    assert fab["layout"] == {"w": 56, "h": 56, "gravity": 85, "margins": [0, 0, 14, 65]}, fab
    entry = next(node for node in tree["children"] if node.get("props", {}).get("dock") == -1)
    assert entry["kind"] == "linear" and entry["layout"]["gravity"] == 80 and entry["layout"]["margins"] == [0, 0, 0, 51], entry["layout"]
    assert named(entry, "Quick")["layout"] == {"w": 48, "h": 48, "gravity": 16} and worded(entry, "Hint above the input")["layout"] == {"w": -1, "h": 36, "margins": [0, 0, 0, 6]}, entry

    def press(root, node, surface):
        bench.view(surface, node["id"], "click", plugin="live")
    def trees(mount):
        return [mount["view"]] + [change for update in bench.seen("ui.update", "live") for change in update[0].get("changes", ()) if change.get("full") and change["id"] == mount["view"]["id"]]

    def docked(mount, edge):
        return bench.wait(lambda: next((node for node in trees(mount)[-1]["children"] if node.get("props", {}).get("dock") == edge), None), what="a strip of buttons")
    bar = docked(first, 1)
    assert len(trees(first)[-1]["children"]) == 3 and bar["layout"] == {"w": -1, "h": -2, "margins": [0, 6, 0, 0], "gravity": 48}, bar
    buttons = bar["children"][0]["children"]
    assert [node["kind"] for node in buttons] == ["image", "image"], buttons
    surface = first["surface"]
    press(tree, fab, surface)
    press(tree, named(entry, "Quick"), surface)
    press(tree, buttons[1], surface)
    bench.wait(lambda: said("fab 555") and said("quick") and said("chat item 5"), what="presses")
    bench.actions["ui.dialog"] = lambda plugin, options: options["buttons"].index("Wipe")
    press(tree, buttons[0], surface)
    bench.wait(lambda: said("wipe"), what="the header menu")
    bench.actions["ui.dialog"] = lambda plugin, options: options["buttons"].index("Copy id")
    press(tree, buttons[0], surface)
    bench.wait(lambda: said("chat item 7"), what="the listener of the header")
    call(bench, "live", "report")
    bench.wait(lambda: said("steps onFragmentCreate,enter,createView,onResume"), what="the order of the hooks")
    bench.wait(lambda: said("base resumed ChatActivity"))
    bench.screen("moved", plugin="live", bar=130.0, keyboard=300.0)
    bench.wait(lambda: said("keyboard 300 False"), what="the keyboard")
    bench.view(surface, 0, "frames", {"frames": [[fab["id"], 300, 600, 56, 56]], "origin": [0, 0]}, "live")
    call(bench, "live", "state")
    bench.wait(lambda: said("attached True 168 130"), what="frames")
    bench.screen("hidden", plugin="live")
    bench.screen("shown", token=2, kind="profile", plugin="live")
    second = bench.wait(lambda: bench.mounted("live")[1:], what="a mounted profile")[0]
    assert second["screen"] == 2 and "padding" not in second["view"].get("props", {})
    shelf = second["view"]["children"][0]
    assert shelf["layout"]["margins"] == [0, 97, 0, 0] and len(shelf["children"][0]["children"]) == 1, shelf
    bench.actions["ui.dialog"] = lambda plugin, options: options["buttons"].index("Show id")
    press(second, shelf["children"][0]["children"][0], second["surface"])
    bench.wait(lambda: said("profile id 555"), what="the profile menu")
    bench.screen("gone", token=2, plugin="live")
    bench.screen("shown", plugin="live")
    bench.wait(lambda: texts(bench, "live").count("base resumed ChatActivity") == 2, what="the second chat")
    call(bench, "live", "report")
    bench.wait(lambda: said("steps onPause,onResume"), what="the second visit")
    bench.screen("hidden", plugin="live")
    bench.screen("shown", token=3, kind="dialogs", dialog=0, plugin="live")
    third = bench.wait(lambda: bench.mounted("live")[2:], what="a mounted chat list")[0]
    note = worded(third["view"], "On top")
    assert note["layout"]["margins"] == [10, 120, 0, 0] and all(node["id"] != third["view"]["id"] for node in list(tree_of(third["view"]))[1:])
    corner = docked(third, -2)
    press(third, worded(corner, "Filter"), third["surface"])
    bench.wait(lambda: said("filter"), what="a text button")
    call(bench, "live", "overlay")
    fourth = bench.wait(lambda: bench.mounted("live")[3:], what="a window")[0]
    bubble = worded(fourth["view"], "Bubble")
    assert fourth["screen"] == 0 and bubble["layout"] == {"w": -2, "h": -2, "margins": [10, 67, 0, 0], "gravity": 51}, bubble
    cover = fourth["view"]["children"][1]

    def changed(node, name):
        return [change["props"].get(name) for update in bench.seen("ui.update", "live") for change in update[0].get("changes", ()) if change["id"] == node["id"] and name in change.get("props", {})]
    touch = lambda node, action: bench.view(fourth["surface"], node["id"], "touch", {"action": action, "points": [[0, 12, 9]], "own": True}, "live")
    touch(cover, 0)
    bench.wait(lambda: said("touch 36") and changed(cover, "idle")[-1:] == [True], what="a passing touch")
    touch(cover, 1)
    touch(bubble, 0)
    bench.wait(lambda: changed(bubble, "idle") == [True], what="a passing bubble")
    touch(bubble, 1)
    bench.python._ayu.spaces["live"].state["plugin"].eats = True
    touch(bubble, 0)
    touch(bubble, 1)
    bench.wait(lambda: changed(bubble, "idle") == [True, None], what="a caught bubble")
    call(bench, "live", "drag")
    bench.wait(lambda: any(change.get("layout", {}).get("margins") == [30, 97, 0, 0] for update in bench.seen("ui.update", "live") for change in update[0].get("changes", ()) if change["id"] == bubble["id"] and change.get("layout")), what="a dragged bubble")
    call(bench, "live", "drop")
    menu = next(args[0] for args in bench.seen("menu.addItem", "live"))
    assert menu["dynamic"] is True
    data = {"dialogId": 555, "messageId": 77, "messageIds": [77], "text": "hello", "current": {"kind": "chat", "screen": 1, "dialogId": "555"}}
    before = len(bench.seen("chat.current", "live"))
    answer = bench.ask("live", "visible", dict(data, ids=[menu["id"]]))
    assert answer == {menu["id"]: [{"id": "4242", "title": "Copy raw", "icon": "msg_copy"}]} and len(bench.seen("chat.current", "live")) == before, answer
    assert bench.ask("live", "visible", dict(data, ids=[menu["id"]], current={})) == answer and len(bench.seen("chat.current", "live")) == before
    bench.tell("live", "menu", dict({key: value for key, value in data.items() if key != "current"}, item=menu["id"] + "/4242"))
    bench.wait(lambda: said("raw 77"), what="a picked option")
    bench.screen("gone", plugin="live")
    bench.wait(lambda: said("closed"), what="onFragmentDestroy")
    call(bench, "live", "report")
    call(bench, "live", "state")
    bench.wait(lambda: said("steps onPause,onFragmentDestroy") and any(line.startswith("attached False") for owner, level, line in list(bench.logs)), what="a closed chat")
    verdict(bench, "live", 10)
    assert not bench.errors(), bench.errors()
    bench.unload("live")
    bench.clean()


def test_rows():
    bench = Bench()
    assert bench.load(plugin("rows"), "rows", "Rows")["ok"], bench.logs
    said = lambda text: any(line == text for owner, level, line in list(bench.logs) if owner == "rows")
    worded = lambda tree, text: next((node for node in tree_of(tree) if node.get("props", {}).get("text") == text), None)
    shelves = lambda screen: [args[0]["cards"] for args in bench.seen("ui.rows", "rows") if args[0]["screen"] == screen]
    assert bench.seen("ui.watch", "rows")[-1] == [{"rows": True}], bench.seen("ui.watch", "rows")
    drawer = bench.seen("menu.addItem", "rows")[0][0]
    assert drawer["locations"] == ["settings"] and drawer["icon"] == "msg_info", drawer
    bench.tell("rows", "menu", {"item": drawer["id"]})
    bench.wait(lambda: said("drawer 0"), what="the drawer item")
    bench.screen("shown", token=2, kind="profile", plugin="rows")
    bench.settle(0.2)
    assert not shelves(2), "rows are built before the native ones are known"
    native = [[["phoneRow", "mobile"], ["usernameRow", "username"], ["peerInfo.3006", "number"], ["birthdayRow", "birthday"]], [["addToContactsRow", "Add"], ["peerSettings.6003", "Block"]]]
    bench.screen("moved", token=2, kind="profile", plugin="rows", rows=native)
    first = bench.wait(lambda: shelves(2), what="rows in the profile")[0]
    assert [(card["place"], card["anchor"], [part["plain"] for part in card["parts"]]) for card in first] == [("after", "usernameRow", [False]), ("below", "birthdayRow", [False, True])], first
    call(bench, "rows", "report")
    row, check, note = first[0]["parts"][0], first[1]["parts"][0], first[1]["parts"][1]
    cell = worded(row["view"], "ID 555")
    assert cell["kind"] == "cell" and cell["props"]["value"] == "Telegram ID" and cell["props"]["detail"] and cell["props"]["clickable"], cell
    toggle = worded(check["view"], "Keep")
    assert toggle["props"]["toggle"] and not toggle["props"].get("checked") and not toggle["props"].get("divider") and worded(note["view"], "Stays on this phone")["kind"] == "info", check
    bench.view(row["surface"], cell["id"], "click", plugin="rows")
    bench.wait(lambda: said("id row"), what="a tap on a row")
    bench.view(check["surface"], toggle["id"], "checked", {"value": True}, plugin="rows")
    bench.wait(lambda: said("kept True"), what="a switch in a row")

    def changed(node, name):
        return [change["props"][name] for update in bench.seen("ui.update", "rows") for change in update[0].get("changes", ()) if change["id"] == node["id"] and name in change.get("props", {})]
    bench.wait(lambda: changed(toggle, "checked")[-1:] == [True], what="the switch state")
    call(bench, "rows", "again")
    bench.wait(lambda: changed(cell, "text")[-1:] == ["ID again"], what="a rebound row")
    assert len(shelves(2)) == 1, "a rebind moves the rows"
    call(bench, "rows", "fewer")
    second = bench.wait(lambda: shelves(2)[1:], what="fewer rows")[0]
    assert [(card["place"], card["anchor"], [part["surface"] for part in card["parts"]], "view" in card["parts"][0]) for card in second] == [("after", "usernameRow", [row["surface"]], False)], second
    bench.screen("moved", token=2, kind="profile", plugin="rows", rows=[[["userInfoRow", "bio"]]])
    third = bench.wait(lambda: shelves(2)[2:], what="rows after a change of the profile")[0]
    assert [(card["place"], card["anchor"]) for card in third] == [("before", "userInfoRow")], third
    bench.screen("hidden", token=2, plugin="rows")
    settings = [[["notificationRow", "Notifications"], ["languageRow", "Language"]], [["faqRow", "FAQ"]]]
    bench.screen("shown", token=3, kind="settings", dialog=0, plugin="rows", rows=settings)
    cards = bench.wait(lambda: shelves(3), what="rows in the settings")[0]
    assert [(card["place"], card["anchor"], [part["plain"] for part in card["parts"]]) for card in cards] == [("after", "languageRow", [False]), ("below", "faqRow", [False, True])], cards
    call(bench, "rows", "titled")
    corner, lab = cards[0]["parts"][0], cards[1]["parts"][0]
    entry = worded(corner["view"], "Plugins corner")
    assert entry["props"]["subtitle"] == "From a plugin" and entry["props"]["iconBackground"] and entry["props"]["icon"], entry
    assert [node["kind"] for node in lab["view"]["children"]] == ["header", "cell"], lab
    bench.view(corner["surface"], entry["id"], "click", plugin="rows")
    bench.wait(lambda: said("setting 9001"), what="a tap on a setting")
    attempt = worded(lab["view"], "Try it")
    updates = len(bench.seen("ui.update", "rows"))
    bench.view(lab["surface"], attempt["id"], "checked", {"value": False}, plugin="rows")
    bench.wait(lambda: said("setting 9002") and len(bench.seen("ui.update", "rows")) > updates, what="a new state of a setting")
    fresh = lambda: [node for update in bench.seen("ui.update", "rows")[updates:] for change in update[0].get("changes", ()) if change.get("full") for node in tree_of(change) if node.get("props", {}).get("text") == "Try it"]
    bench.wait(lambda: fresh() and not fresh()[-1]["props"].get("checked"), what="the switch of a setting")
    assert len(shelves(3)) == 1, shelves(3)
    bench.screen("hidden", token=3, plugin="rows")
    bench.screen("shown", token=4, kind="dialogs", dialog=0, plugin="rows")
    top = bench.wait(lambda: shelves(4), what="rows in the chat list")[0]
    assert [(card["place"], card["anchor"]) for card in top] == [("start", "")], top
    pinned = worded(top[0]["parts"][0]["view"], "Pinned by a plugin")
    bench.view(top[0]["parts"][0]["surface"], pinned["id"], "click", plugin="rows")
    bench.wait(lambda: said("chat row 0"), what="a tap in the chat list")
    bench.view(top[0]["parts"][0]["surface"], 0, "dismiss", plugin="rows")
    bench.wait(lambda: any("not shown" in line for owner, level, line in list(bench.logs)), what="a refusal")
    bench.screen("gone", token=2, plugin="rows")
    bench.settle(0.1)
    verdict(bench, "rows", 7)
    assert not bench.errors(), bench.errors()
    noted = bench.python._ayu.spaces["rows"].state["unsupported"]
    assert not noted, noted
    bench.unload("rows")
    bench.clean()


ROW_CASES = """
from android.os import Bundle
from base_plugin import BasePlugin, MenuItemData, MenuItemType, MethodHook
from android_utils import log, run_on_ui_thread
from hook_utils import get_private_field, set_private_field
from java import jclass
from java.lang import Integer
from org.telegram.messenger import R
from org.telegram.ui import DialogsActivity, ProfileActivity
from org.telegram.ui.Cells import TextCell
from org.telegram.ui.Components import RecyclerListView, UItem

ListAdapter = jclass("org.telegram.ui.ProfileActivity$ListAdapter")
SettingsActivity = jclass("org.telegram.ui.SettingsActivity")
DialogsAdapter = jclass("org.telegram.ui.Adapters.DialogsAdapter")
Theme = jclass("org.telegram.ui.ActionBar.Theme")


class Hook(MethodHook):
    def __init__(self, before=None, after=None):
        self.before, self.after = before, after

    def before_hooked_method(self, param):
        if self.before is not None:
            self.before(param)

    def after_hooked_method(self, param):
        if self.after is not None:
            self.after(param)


class Cases(BasePlugin):
    def on_plugin_load(self):
        self.passes = 0
        self.hooks = []
        getattr(self, "load_" + self.CASE)()

    def hook(self, owner, name, before=None, after=None):
        found = self.hook_all_methods(owner, name, Hook(before, after))
        self.hooks += list(found) if isinstance(found, (list, tuple)) or hasattr(found, "__iter__") else [found]

    def unhook(self):
        for item in self.hooks:
            self.unhook_method(item)

    def load_late(self):
        def before(param):
            self.at = param.args[0]
            if self.at > 0:
                param.args[0] = self.at - 1

        def bound(param):
            if param.args[1] == 0 and get_private_field(param.thisObject, "dialogsType") == 0 and param.thisObject.folderId == 0:
                param.args[0].itemView.setText("Pinned", False)
                param.setResult(None)
        self.hook(DialogsAdapter, "getItemCount", after=lambda param: param.setResult(param.getResult() + 1))
        self.hook(DialogsAdapter, "getItemViewType", before, lambda param: param.setResult(77) if self.at == 0 else None)
        self.hook(DialogsAdapter, "onCreateViewHolder", lambda param: param.setResult(RecyclerListView.Holder(TextCell(param.args[0].getContext()))) if param.args[1] == 77 else None)
        self.hook(DialogsAdapter, "onBindViewHolder", bound)

    def load_shift(self):
        def typed(param):
            if param.args[0] == 3:
                param.setResult(4242)
            elif param.args[0] > 3:
                param.args[0] = param.args[0] - 1

        def bound(param):
            if param.args[1] == 3:
                param.args[0].itemView.setText("Mine", False)
                param.setResult(None)
        self.hook(ListAdapter, "getItemCount", after=lambda param: param.setResult(param.getResult() + 1))
        self.hook(ListAdapter, "getItemViewType", typed)
        self.hook(ListAdapter, "onCreateViewHolder", lambda param: param.setResult(RecyclerListView.Holder(TextCell(param.args[0].getContext()))) if param.args[1] == 4242 else None)
        self.hook(ListAdapter, "onBindViewHolder", bound)

    def load_look(self):
        self.hook(ListAdapter, "getItemViewType", after=lambda param: param.setResult(19) if param.args[0] == 1 else None)

    def load_loop(self):
        def counted(param):
            self.passes += 1
            fragment = param.thisObject
            self.row = get_private_field(fragment, "rowCount")
            set_private_field(fragment, "rowCount", self.row + 1)
            adapter = get_private_field(fragment, "listAdapter")
            run_on_ui_thread(lambda: adapter.notifyDataSetChanged())

        def bound(param):
            if param.args[1] == self.row:
                param.args[0].itemView.setText("Mine", False)
                param.setResult(None)
        self.hook(ProfileActivity, "updateRowsIds", after=counted)
        self.hook(ListAdapter, "getItemViewType", after=lambda param: param.setResult(4) if param.args[0] == self.row else None)
        self.hook(ListAdapter, "onBindViewHolder", bound)

    def load_recycled(self):
        self.names = ["erase", "dc"]

        def counted(param):
            fragment = self.fragment = param.thisObject
            start = get_private_field(fragment, "rowCount")
            self.rows = {start + index: name for index, name in enumerate(self.names)}
            set_private_field(fragment, "rowCount", start + len(self.names))

        def bound(param):
            name, cell = self.rows.get(param.args[1]), param.args[0].itemView
            if name == "erase":
                cell.setTextAndIcon("Erase", R.drawable.msg_delete, True)
                cell.setColors(Theme.key_text_RedRegular, Theme.key_text_RedRegular)
            elif name == "dc":
                cell.setTextAndValue("DC", "2", False)
            if name:
                param.setResult(None)
        self.hook(ProfileActivity, "updateRowsIds", after=counted)
        self.hook(ListAdapter, "getItemViewType", after=lambda param: param.setResult(4) if param.args[0] in self.rows else None)
        self.hook(ListAdapter, "onBindViewHolder", bound)

    def shorter(self):
        self.names = ["dc"]
        self.fragment.updateListAnimated(False)

    def load_replaced(self):
        def filled(param):
            items = param.args[0]
            while items.size() > 3:
                items.remove(items.size() - 1)
            for index in range(4):
                items.add(UItem.asButton(9001 + index, R.drawable.msg_info, "Row" + str(index)))
        self.hook(SettingsActivity, "fillItems", after=filled)

    def rowed(self, counted, kind=4, bind=True):
        def bound(param):
            if param.args[1] == self.row:
                if bind:
                    param.args[0].itemView.setText("Mine", False)
                param.setResult(None)
        self.hook(ProfileActivity, "updateRowsIds", after=counted)
        self.hook(ListAdapter, "getItemViewType", after=lambda param: param.setResult(kind) if param.args[0] == self.row else None)
        self.hook(ListAdapter, "onBindViewHolder", bound)

    def last(self, param):
        fragment = self.fragment = param.thisObject
        self.row = get_private_field(fragment, "rowCount")
        set_private_field(fragment, "rowCount", self.row + 1)

    def load_dressed(self):
        def created(param):
            if param.args[1] == 77:
                cell = TextCell(param.args[0].getContext())
                cell.setTextAndValueAndIcon("Mine", "12", R.drawable.msg_saved, False)
                param.setResult(RecyclerListView.Holder(cell))
        self.rowed(self.last, 77, False)
        self.hook(ListAdapter, "onCreateViewHolder", created)

    def load_hidden(self):
        def counted(param):
            fragment = param.thisObject
            gone = get_private_field(fragment, "birthdayRow")
            for field in fragment.getClass().getDeclaredFields():
                if field.getName().endswith("Row") and field.getType() == Integer.TYPE and field.getInt(fragment) > gone:
                    field.setInt(fragment, field.getInt(fragment) - 1)
            fragment.birthdayRow = -1
            fragment.rowCount -= 1
            self.last(param)
        self.rowed(counted)

    def load_instead(self):
        def counted(param):
            self.row = param.thisObject.phoneRow
            param.thisObject.phoneRow = -1
        self.rowed(counted)

    def twin(self, first):
        def before(param):
            self.at = param.args[0]
            if self.at > 3 or self.at == 3 and not first:
                param.args[0] = self.at - 1

        def bound(param):
            if param.args[1] == 3:
                param.args[0].itemView.setText("Mine", False)
                param.setResult(None)
        self.hook(ListAdapter, "getItemCount", after=lambda param: param.setResult(param.getResult() + 1))
        self.hook(ListAdapter, "getItemViewType", before, lambda param: param.setResult(2) if self.at == 3 else None)
        self.hook(ListAdapter, "onBindViewHolder", bound)

    def load_twin(self):
        self.twin(True)

    def load_mirror(self):
        self.twin(False)

    def load_shut(self):
        self.shown = True

        def clicked(param):
            self.shown = False
            param.args[2].updateList(None)
        self.hook(DialogsAdapter, "getItemCount", after=lambda param: param.setResult(param.getResult() + 1) if self.shown else None)
        self.hook(DialogsAdapter, "getItemViewType", lambda param: (param.setResult(77) if param.args[0] == 0 else param.args.__setitem__(0, param.args[0] - 1)) if self.shown else None)
        self.hook(DialogsAdapter, "onBindViewHolder", lambda param: param.args[0].itemView.setText("Pinned", False) if param.args[1] == 0 else None)
        self.hook(DialogsActivity, "onItemClick", after=clicked)

    def hide(self):
        self.shown = False

    def load_quit(self):
        self.rowed(self.last)

    def load_items(self):
        for text, condition in (("Always", None), ("Never", "false"), ("Broken", "nothing.at.all("), ("Yes", "true")):
            self.add_menu_item(MenuItemData(menu_type=MenuItemType.DRAWER_MENU, text=text, condition=condition, on_click=lambda context: None))
        fragment = ProfileActivity(Bundle())
        for name, value in (("dialogId", 77), ("userInfo", "info"), ("isBot", True), ("currentChat", "chat"), ("chatInfo", "full"), ("myProfile", True)):
            setattr(fragment, name, value)
            assert getattr(fragment, name) == value, name
            set_private_field(fragment, name, None)
            assert get_private_field(fragment, name) is None, name
        log("fields kept")
"""


def row_case(bench, case):
    head = "__id__ = \"" + case + "\"\n__name__ = \"" + case + "\"\n__version__ = \"1.0\"\n"
    assert bench.load(head + ROW_CASES.replace("    def on_plugin_load", "    CASE = \"" + case + "\"\n\n    def on_plugin_load", 1), case, case)["ok"], bench.logs


def row_words(cards):
    return [(card["place"], card["anchor"], [node["props"]["text"] for part in card["parts"] if "view" in part for node in tree_of(part["view"]) if node.get("props", {}).get("text")]) for card in cards]


ROW_PROFILE = [[["phoneRow", "mobile"], ["usernameRow", "username"], ["birthdayRow", "birthday"]], [["addToContactsRow", "Add"], ["blockRow", "Block"]]]


def test_row_cases():
    bench = Bench()
    settings = [[["notificationRow", "Notifications"], ["languageRow", "Language"]], [["faqRow", "FAQ"]]]
    native, words, load = ROW_PROFILE, row_words, lambda case: row_case(bench, case)

    def shelves(case):
        return [args[0]["cards"] for args in bench.seen("ui.rows", case)]
    load("late")
    bench.screen("shown", token=1, kind="dialogs", dialog=0, plugin="late")
    assert words(bench.wait(lambda: shelves("late"), what="a chat row typed after the original")[0]) == [("start", "", ["Pinned"])], shelves("late")
    call(bench, "late", "unhook")
    bench.wait(lambda: shelves("late")[-1] == [], what="no rows after the hooks are removed")
    load("shift")
    bench.screen("shown", token=2, kind="profile", plugin="shift", rows=native)
    assert words(bench.wait(lambda: shelves("shift"), what="a row in a longer adapter")[0]) == [("after", "usernameRow", ["Mine"])], shelves("shift")
    load("look")
    bench.screen("shown", token=2, kind="profile", plugin="look", rows=native)
    bench.settle(0.3)
    assert not any(shelves("look")), shelves("look")
    load("loop")
    bench.screen("shown", token=2, kind="profile", plugin="loop", rows=native)
    bench.wait(lambda: shelves("loop"), what="a row of a plugin that always refreshes")
    bench.settle(0.5)
    passes = bench.python._ayu.spaces["loop"].state["plugin"].passes
    assert passes < 5 and words(shelves("loop")[0]) == [("below", "blockRow", ["Mine"])], (passes, shelves("loop"))
    load("recycled")
    bench.screen("shown", token=2, kind="profile", plugin="recycled", rows=native)
    bench.wait(lambda: shelves("recycled"), what="two rows")
    call(bench, "recycled", "shorter")
    fresh = lambda: [node["props"] for update in bench.seen("ui.update", "recycled") for change in update[0].get("changes", ()) for node in tree_of(change) if node.get("props", {}).get("text") == "DC"]
    last = bench.wait(fresh, what="one row")[-1]
    assert not last.get("red") and not last.get("icon") and last["value"] == "2", last
    load("replaced")
    for token in range(10, 16):
        bench.screen("shown", token=token, kind="settings", dialog=0, plugin="replaced", rows=settings)
        bench.wait(lambda: len(shelves("replaced")) == token - 9, what="own settings")
        bench.screen("hidden", token=token, kind="settings", dialog=0, plugin="replaced")
    assert all(words(cards) == [("below", "languageRow", ["Row0", "Row1", "Row2", "Row3"])] for cards in shelves("replaced")), [words(cards) for cards in shelves("replaced")]
    import _ayu_ui
    kept = len(_ayu_ui._surfaces)
    for token in range(100, 140):
        bench.screen("shown", token=token, kind="profile", dialog=token, plugin="recycled", rows=native)
        bench.settle(0.03)
        bench.screen("hidden", token=token, kind="profile", dialog=token, plugin="recycled")
    for token in range(100, 140):
        bench.screen("gone", token=token, plugin="recycled")
    bench.settle(0.3)
    assert len(_ayu_ui._surfaces) <= kept, (kept, len(_ayu_ui._surfaces))
    assert not bench.errors(), bench.errors()
    for case in ("late", "shift", "look", "loop", "recycled", "replaced"):
        bench.unload(case)
    assert not _ayu_ui._surfaces, _ayu_ui._surfaces


def test_row_habits():
    bench = Bench()

    def shelves(case):
        return [args[0]["cards"] for args in bench.seen("ui.rows", case)]

    def first(case):
        row_case(bench, case)
        bench.screen("shown", token=2, kind="profile", plugin=case, rows=ROW_PROFILE)
        return row_words(bench.wait(lambda: shelves(case), what="the row of " + case)[0])
    assert first("dressed") == [("below", "blockRow", ["Mine"])], shelves("dressed")
    bench.screen("hidden", token=2, kind="profile", plugin="dressed")
    bench.screen("shown", token=2, kind="profile", plugin="dressed", rows=ROW_PROFILE)
    bench.settle(0.3)
    lost = [change for update in bench.seen("ui.update", "dressed") for change in update[0].get("changes", ()) if not change.get("props", {"icon": 1}).get("icon", 1) or not change.get("props", {"value": 1}).get("value", 1)]
    assert not lost, lost
    assert first("hidden") == [("below", "blockRow", ["Mine"])], shelves("hidden")
    assert first("instead") in ([("before", "phoneRow", ["Mine"])], [("after", "phoneRow", ["Mine"])]), shelves("instead")
    assert first("twin") == [("after", "usernameRow", ["Mine"])], shelves("twin")
    assert first("mirror") == [("after", "usernameRow", ["Mine"])], shelves("mirror")
    assert first("quit") == [("below", "blockRow", ["Mine"])], shelves("quit")
    call(bench, "quit", "unhook_all")
    bench.wait(lambda: shelves("quit")[-1] == [], what="no rows after unhook_all")
    row_case(bench, "shut")
    bench.screen("shown", token=1, kind="dialogs", dialog=0, plugin="shut")
    part = bench.wait(lambda: shelves("shut"), what="a row in the chat list")[0][0]["parts"][0]
    pinned = next(node for node in tree_of(part["view"]) if node.get("props", {}).get("text") == "Pinned")
    bench.view(part["surface"], pinned["id"], "click", plugin="shut")
    bench.wait(lambda: shelves("shut")[-1] == [], what="a closed row")
    bench.unload("shut")
    count = len(shelves("shut"))
    row_case(bench, "shut")
    bench.screen("shown", token=1, kind="dialogs", dialog=0, plugin="shut")
    bench.wait(lambda: len(shelves("shut")) > count and shelves("shut")[-1], what="the row of a restarted plugin")
    bench.screen("hidden", token=1, kind="dialogs", dialog=0, plugin="shut")
    for token in range(100, 130):
        bench.screen("shown", token=token, kind="chat", dialog=token, plugin="shut")
        bench.screen("hidden", token=token, kind="chat", dialog=token, plugin="shut")
    call(bench, "shut", "hide")
    bench.screen("shown", token=1, kind="dialogs", dialog=0, plugin="shut")
    bench.wait(lambda: shelves("shut")[-1] == [], what="no dead rows after many screens")
    row_case(bench, "items")
    assert [args[0]["title"] for args in bench.seen("menu.addItem", "items")] == ["Always", "Broken", "Yes"], bench.seen("menu.addItem", "items")
    assert any(text == "fields kept" for owner, level, text in bench.logs), bench.logs
    assert not [item for item in bench.errors() if "nothing.at.all" not in str(item)], bench.errors()


def test_control():
    cats, dogs, birds = sticker_pack(1, "cats", "\U0001f431", [sticker(11, "\U0001f431"), sticker(12, "\U0001f431")]), sticker_pack(2, "dogs", "\U0001f436", [sticker(21, "\U0001f436", 2)]), sticker_pack(3, "birds", "\U0001f426", [sticker(31, "\U0001f426", 3)])
    animated = sticker_pack(5, "animated", "\u2764\ufe0f", [sticker(51, "\u2764", 5)])
    packs = {"cats": cats, "dogs": dogs, "birds": birds, 1: cats, 2: dogs, 3: birds}

    def pack(request):
        wanted = request["stickerset"]
        if wanted["_"] == "inputStickerSetAnimatedEmoji":
            return animated[1]
        return packs[wanted.get("id") or wanted["short_name"].lower()][1]

    def found(*identifiers, **extra):
        return dict({"_": "messages.messages", "messages": [message(item, "m" + str(item)) for item in identifiers], "topics": [], "chats": [], "users": [user(555)]}, **extra)

    def group(identifier, kind="chat"):
        chat = channel(identifier) if kind == "channel" else {"_": "chat", "id": identifier, "title": "Team", "photo": {"_": "chatPhotoEmpty"}, "participants_count": 2, "date": 1, "version": 1}
        return {"_": "updates", "updates": [], "users": [], "chats": [chat], "date": 1, "seq": 0}

    def dialog(identifier, **extra):
        return dict({"_": "dialog", "peer": peer(identifier), "top_message": 43, "read_inbox_max_id": 41, "read_outbox_max_id": 40, "unread_count": 0, "unread_mentions_count": 0, "unread_reactions_count": 0, "unread_poll_votes_count": 0, "notify_settings": {"_": "peerNotifySettings"}}, **extra)
    peers = {555: user(555, contact=True), 601: user(601), -900: channel(900, broadcast=True), -800: channel(800, megagroup=True)}
    silent = {"_": "peerNotifySettings", "mute_until": 2147483647}
    work = {"_": "dialogFilter", "id": 2, "title": {"_": "textWithEntities", "text": "Work", "entities": []}, "contacts": True, "groups": True, "exclude_muted": True, "color": 5, "pinned_peers": [{"_": "inputPeerUser", "user_id": 601, "access_hash": 1}], "include_peers": [{"_": "inputPeerUser", "user_id": 555, "access_hash": 1}], "exclude_peers": [{"_": "inputPeerChannel", "channel_id": 900, "access_hash": 1}]}
    shared = {"_": "dialogFilterChatlist", "id": 3, "title": {"_": "textWithEntities", "text": "Shared", "entities": []}, "pinned_peers": [], "include_peers": []}
    nothing = {"_": "updates", "updates": [], "users": [], "chats": [], "date": 1, "seq": 0}
    server = {
        "messages.getDialogFilters": lambda request: {"_": "messages.dialogFilters", "filters": [{"_": "dialogFilterDefault"}, work, shared]},
        "channels.getParticipants": lambda request: {"_": "channels.channelParticipants", "count": 1, "participants": [{"_": "channelParticipantAdmin", "user_id": 555, "promoted_by": 1001, "date": 1, "admin_rights": {"_": "chatAdminRights"}}], "chats": [], "users": []},
        "messages.getHistory": lambda request: found(43, 42),
        "messages.createChat": lambda request: {"_": "messages.invitedUsers", "updates": group(700), "missing_invitees": []},
        "channels.createChannel": lambda request: group(901, "channel") if request.get("broadcast") else (400, "CHANNELS_TOO_MUCH"),
        "channels.editAdmin": lambda request: nothing,
        "channels.editBanned": lambda request: nothing,
        "messages.setHistoryTTL": lambda request: nothing,
        "folders.editPeerFolders": lambda request: nothing,
        "messages.markDialogUnread": lambda request: True,
        "messages.unpinAllMessages": lambda request: {"_": "messages.affectedHistory", "pts": 1, "pts_count": 0, "offset": 0},
        "contacts.getBlocked": lambda request: {"_": "contacts.blocked", "blocked": [{"_": "peerBlocked", "peer_id": peer(666), "date": 1}], "chats": [], "users": [user(666)]},
        "photos.getUserPhotos": lambda request: {"_": "photos.photos", "photos": [{"_": "photo", "id": 31, "access_hash": 1, "file_reference": b"", "date": 1, "sizes": [], "dc_id": 2}], "users": []},
        "messages.getAllStickers": lambda request: {"_": "messages.allStickers", "hash": 1, "sets": [cats[0], dogs[0]]},
        "messages.getMaskStickers": lambda request: {"_": "messages.allStickers", "hash": 1, "sets": []},
        "messages.getEmojiStickers": lambda request: {"_": "messages.allStickers", "hash": 1, "sets": []},
        "messages.getStickerSet": pack,
        "messages.getFavedStickers": lambda request: {"_": "messages.favedStickers", "hash": 1, "packs": [], "stickers": [sticker(11, "\U0001f431")]},
        "messages.getAvailableReactions": lambda request: {"_": "messages.availableReactions", "hash": 1, "reactions": [dict({"_": "availableReaction", "reaction": text, "title": title, "static_icon": sticker(1, ""), "appear_animation": sticker(1, ""), "select_animation": sticker(1, ""), "activate_animation": sticker(1, ""), "effect_animation": sticker(1, "")}, **extra) for text, title, extra in (("\U0001f44d", "Like", {}), ("\U0001f44e", "Dislike", {"inactive": True}))]},
        "help.getConfig": lambda request: {"_": "config", "reactions_default": {"_": "reactionEmoji", "emoticon": "\u2764"}},
        "messages.uninstallStickerSet": lambda request: True,
        "messages.search": lambda request: found(61, 60),
        "account.getNotifySettings": lambda request: silent if request["peer"]["_"] == "inputNotifyChats" else {"_": "peerNotifySettings"},
        "account.updateNotifySettings": lambda request: True,
        "upload.saveFilePart": lambda request: True,
        "account.getPrivacy": lambda request: {"_": "account.privacyRules", "rules": [{"_": "privacyValueAllowContacts"}], "chats": [], "users": []}
    }
    bench = Bench(server=server, peers=peers, handlers={"tg.dialogs": lambda plugin, options: [dialog(555), dialog(601), dialog(-900), dialog(-800)] if not options.get("folder") else [], "tg.dialog": lambda plugin, identifier: dialog(int(identifier))})
    assert bench.load(HERE / "plugins" / "control.plugin", "control")["ok"], bench.logs
    done = lambda name: any(item["_"] == name for item in bench.invoked)
    call(bench, "control", "folders")
    call(bench, "control", "admins")
    bench.wait(lambda: done("photos.getUserPhotos") and done("contacts.getBlocked"), what="the admin requests")
    bench.settle(0.3)
    call(bench, "control", "adminsDone")
    sent = {item["_"]: item for item in bench.invoked}
    assert sent["channels.editAdmin"]["rank"] == "boss" and sent["channels.editAdmin"]["admin_rights"]["delete_messages"], sent["channels.editAdmin"]
    assert sent["channels.editBanned"]["participant"]["user_id"] == 556 and sent["channels.editBanned"]["banned_rights"]["send_messages"], sent["channels.editBanned"]
    assert sent["messages.setHistoryTTL"]["period"] == 86400 and [item["folder_id"] for item in sent["folders.editPeerFolders"]["folder_peers"]] == [1, 1], sent
    assert sent["messages.markDialogUnread"]["unread"] and sent["messages.unpinAllMessages"]["peer"]["channel_id"] == 900, sent
    call(bench, "control", "stickers")
    bench.settle(0.3)
    call(bench, "control", "stickersDone")
    bench.settle(0.3)
    call(bench, "control", "mediaDone")
    filters = [item["filter"]["_"] for item in bench.invoked if item["_"] == "messages.search"]
    assert filters == ["inputMessagesFilterDocument", "inputMessagesFilterEmpty", "inputMessagesFilterPinned"], filters
    assert done("messages.uninstallStickerSet")
    call(bench, "control", "mute")
    bench.wait(lambda: sum(item["_"] == "account.updateNotifySettings" for item in bench.invoked) == 4, what="the mute requests")
    mutes = [(item["peer"]["_"], item["settings"]["mute_until"]) for item in bench.invoked if item["_"] == "account.updateNotifySettings"]
    now = time.time()
    assert abs(mutes[0][1] - now - 3600) < 20 and mutes[1][1] == 2147483647 and mutes[2][1] == 0 and mutes[3][0] == "inputNotifyForumTopic" and abs(mutes[3][1] - now - 600) < 20, mutes
    call(bench, "control", "upload")
    bench.settle(0.5)
    call(bench, "control", "uploadDone")
    call(bench, "control", "privacy")
    verdict(bench, "control", 41)
    assert not bench.errors(), bench.errors()


def test_common():
    silent = lambda *names: dict({"_": "chatBannedRights", "until_date": 0}, **{name: True for name in names})
    peers = {
        555: user(555, status={"_": "userStatusOnline", "expires": int(time.time()) + 300}),
        -900: channel(900, broadcast=True, username="news"),
        -901: channel(901, broadcast=True, creator=True),
        -902: channel(902, megagroup=True, default_banned_rights=silent("send_photos", "pin_messages", "change_info")),
        -903: channel(903, megagroup=True, default_banned_rights=silent(), banned_rights=dict(silent("send_messages"), until_date=2147483647)),
        -904: channel(904, megagroup=True, default_banned_rights=silent("send_photos"), admin_rights={"_": "chatAdminRights", "delete_messages": True})
    }
    bench = Bench(peers=peers, host={"language": "ru", "region": "RU", "clock24": True}, handlers={"ui.string": lambda plugin, name: name if name in ("Cancel",) else None, "tg.connected": lambda plugin: True})
    assert bench.load(HERE / "plugins" / "common.plugin", "common")["ok"], bench.logs
    for name in ("rights", "messages", "words", "tools"):
        call(bench, "common", name)
    verdict(bench, "common", 47)
    assert not bench.errors(), bench.errors()


def test_alerts():
    bench = Bench(host={"language": "ru", "region": "RU"}, peers={555: user(555, first_name="Bob")}, handlers={"ui.string": lambda plugin, name: None, "tg.dialog": lambda plugin, *args: None, "tg.dialogs": lambda plugin, *args: []}, actions={"ui.bulletin": lambda owner, options: options["text"] == "Undo me", "tg.delete": lambda owner, *args: True}, server={"account.updateNotifySettings": lambda request: True})
    assert bench.load(HERE / "plugins" / "alerts.plugin", "alerts")["ok"], bench.logs
    call(bench, "alerts", "bulletins")
    bench.wait(lambda: any(text == "ok undone" for _, _, text in bench.logs), what="the undo button")
    shown = [item[0] for item in bench.seen("ui.bulletin", "alerts")]
    assert [item["text"] for item in shown] == ["Large", "\U0001f525 Hot", "Bob", "Фото сохранено.", "Слишком много попыток, попробуй позже.", "Уведомления выключены", "Undo me"], shown
    assert shown[0]["subtitle"] == "below" and shown[-1]["button"] == "Undo", shown

    def dialog(name):
        before = len(bench.presented("alerts"))
        call(bench, "alerts", name)
        bench.wait(lambda: len(bench.presented("alerts")) > before, what="the dialog of " + name)
        return bench.presented("alerts")[-1]

    def press(shown, name, **data):
        bench.view(shown["surface"], 0, name, data, "alerts")
    found = dialog("choice")
    assert found["title"] == "Pick" and [item["text"] for item in found["items"]] == ["One", "\u2713 Two", "Three"], found
    press(found, "item", index=2)
    found = dialog("mute")
    assert len(found["items"]) == 5, found
    press(found, "item", index=3)
    bench.wait(lambda: any(item["_"] == "account.updateNotifySettings" for item in bench.invoked), what="the mute request")
    assert bench.invoked[-1]["settings"]["mute_until"] == 2147483647, bench.invoked[-1]
    found = dialog("remove")
    assert "(2)" in found["text"] and [item["id"] for item in found["buttons"]] == [-1, -3, -2] and found["buttons"][0]["red"], found
    press(found, "button", id=-3)
    bench.wait(lambda: any(text == "ok removed" for _, _, text in bench.logs), what="the end of the deletion")
    assert bench.seen("tg.delete", "alerts")[-1][1:] == [[41, 42], True], bench.seen("tg.delete", "alerts")
    found = dialog("clear")
    press(found, "button", id=-1)
    found = dialog("day")
    assert found["title"] == "Birthday", found
    press(found, "button", id=-1)
    found = dialog("error")
    assert "1 минута" in found["text"], found
    found = dialog("simple")
    assert found["text"] == "bold text" and found["spans"], found
    press(found, "button", id=-1)
    bench.wait(lambda: any(text == "ok dismissed" for _, _, text in bench.logs), what="the closed dialog")
    call(bench, "alerts", "look")
    bench.settle()
    verdict(bench, "alerts", 16)
    assert not bench.errors(), bench.errors()


def test_database():
    def note(identifier, text, out=False, **extra):
        return dict({"_": "message", "id": identifier, "message": text, "out": out, "date": identifier * 100, "from_id": {"_": "peerUser", "user_id": 77}, "peer_id": {"_": "peerUser", "user_id": 77}}, **extra)

    def talk(peer, top, date, unread, **extra):
        return dict({"_": "dialog", "peer": peer, "top_message": top, "read_inbox_max_id": 1, "read_outbox_max_id": 2, "unread_count": unread, "unread_mentions_count": 0, "unread_reactions_count": 0, "unread_poll_votes_count": 0, "notify_settings": {"_": "peerNotifySettings"}, "last_message_date": date}, **extra)
    kate = {"_": "user", "id": 77, "first_name": "Kate", "username": "kate_x", "access_hash": 5, "status": {"_": "userStatusOffline", "was_online": 1700000000}, "photo": {"_": "userProfilePhoto", "photo_id": 900, "dc_id": 2}}
    bob = {"_": "user", "id": 78, "first_name": "Bob", "status": {"_": "userStatusRecently"}, "photo": {"_": "userProfilePhotoEmpty"}}
    team = {"_": "channel", "id": 100, "title": "Team", "date": 1, "access_hash": 6, "photo": {"_": "chatPhotoEmpty"}}
    photo = {"_": "photo", "id": "55", "access_hash": "1", "file_reference": "", "date": 1, "dc_id": 4, "sizes": [{"_": "photoSize", "type": "m", "w": 320, "h": 200, "size": 900}, {"_": "photoSizeProgressive", "type": "y", "w": 800, "h": 500, "sizes": [1000, 5000]}]}
    votes = [{"_": "reactionCount", "chosen_order": 0, "reaction": {"_": "reactionEmoji", "emoticon": "x"}, "count": 2}, {"_": "reactionCount", "reaction": {"_": "reactionEmoji", "emoticon": "y"}, "count": 5}]
    first = talk({"_": "peerUser", "user_id": 77}, 3, 300, 4, pinned=True)
    handlers = {
        "tg.dialogs": lambda owner, *args: [first, talk({"_": "peerChannel", "channel_id": 100}, 9, 200, 0)],
        "tg.dialog": lambda owner, dialog: first if int(dialog) == 77 else None,
        "tg.contacts": lambda owner, *args: [kate],
        "tg.history": lambda owner, dialog, options: [note(3, "three"), note(2, "two", True), note(1, "one")] if int(dialog) == 77 else [],
        "media.path": lambda owner, reference: "/files/avatar.jpg" if "avatar" in reference else "/files/photo.jpg" if "photo" in reference else ""
    }
    bench = Bench(peers={77: kate, 78: bob, -100: team}, messages={(77, 1): note(1, "one"), (77, 3): note(3, "three", media={"_": "messageMediaPhoto", "photo": photo}, reactions={"_": "messageReactions", "results": votes})}, handlers=handlers)
    assert bench.load(HERE / "plugins" / "database.plugin", "database")["ok"], bench.logs
    call(bench, "database", "rows")
    assert len(bench.seen("tg.dialog", "database")) == 3, bench.seen("tg.dialog", "database")
    for name in ("people", "joined", "writes", "paints", "listed", "persons", "messages", "photos", "names", "legacy"):
        call(bench, "database", name)
    verdict(bench, "database", 33)
    assert sys.modules["_ayu"].spaces["database"].state["unsupported"] == ["MessagesStorage.getDatabase.executeFast"]
    assert not bench.errors(), bench.errors()


def verdict(bench, owner, count):
    lines = texts(bench, owner)
    bad = [line for line in lines if line.startswith("BAD ")]
    assert not bad, "\n".join(bad)
    found = sum(line.startswith("ok ") for line in lines)
    assert found == count, (found, lines[-30:])


def nodes(tree, name):
    out = [tree] if tree.get("kind") == name else []
    for child in tree.get("children") or ():
        out += nodes(child, name)
    return out


def call(bench, owner, name, *args):
    import _ayu
    space = _ayu.spaces[owner]
    done, failed = threading.Event(), []

    def body():
        try:
            getattr(space.state["plugin"], name)(*args)
        except Exception:
            failed.append(traceback.format_exc())
        done.set()
    with _ayu.using(space):
        space.worker("main").post(body, ())
    assert done.wait(20), name + " hangs"
    assert not failed, failed[0]
    bench.settle(0.2)
    return space.state["plugin"]


def test_system():
    bench = Bench()
    assert bench.load(plugin("system"), "system", "System")["ok"], bench.errors()
    bench.wait(lambda: "finished" in texts(bench), what="the timer")
    assert "got my.action 7" in texts(bench) and texts(bench).count("tick True") >= 2, texts(bench)
    assert len(bench.errors()) == 1 and "UNIQUE" in bench.errors()[0], bench.errors()
    verdict(bench, "system", 15)


def test_jvm():
    bench = Bench()
    assert bench.load(plugin("jvm"), "jvm", "Jvm")["ok"], bench.errors()
    bench.wait(lambda: "done" in texts(bench), 20)
    assert not bench.errors(), bench.errors()
    verdict(bench, "jvm", 43)


def _echo_site():
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            data = (self.command + " " + self.path + "\n" + "".join(name.lower() + ": " + value + "\n" for name, value in self.headers.items()) + "\n").encode() + body
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Test", "1")
            if self.path == "/cookie":
                self.send_header("Set-Cookie", "sid=42; Path=/")
            self.end_headers()
            self.wfile.write(data)

        do_POST = do_GET
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port


def _echo_socket():
    listener = socket.create_server(("127.0.0.1", 0))

    def serve():
        link, _ = listener.accept()
        stream = link.makefile("rb")
        key = ""
        while line := stream.readline().strip():
            if line.lower().startswith(b"sec-websocket-key"):
                key = line.split(b":", 1)[1].strip().decode()
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        link.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + accept + "\r\n\r\n").encode())
        while len(head := stream.read(2)) == 2:
            size = head[1] & 127
            size = struct.unpack(">H", stream.read(2))[0] if size == 126 else struct.unpack(">Q", stream.read(8))[0] if size == 127 else size
            mask = stream.read(4)
            data = bytes(value ^ mask[index % 4] for index, value in enumerate(stream.read(size)))
            length = bytes([size]) if size < 126 else b"\x7e" + struct.pack(">H", size) if size < 65536 else b"\x7f" + struct.pack(">Q", size)
            link.sendall(bytes([128 | head[0] & 15]) + length + data)
            if head[0] & 15 == 8:
                break
        link.close()
    threading.Thread(target=serve, daemon=True).start()
    return listener.getsockname()[1]


def test_okhttp():
    source = plugin("okhttp").read_text(encoding="utf-8").replace("@PORT@", str(_echo_site())).replace("@WS@", str(_echo_socket()))
    bench = Bench()
    assert bench.load(source, "okhttp", "OkHttp")["ok"], bench.errors()
    bench.wait(lambda: "done" in texts(bench), 30)
    verdict(bench, "okhttp", 14)


def test_resources():
    bench = Bench()
    assert bench.load(plugin("resources"), "resources", "Resources")["ok"], bench.errors()
    verdict(bench, "resources", 17)


def test_web():
    cookies = [{"name": "sid", "value": "1", "domain": ".example.org", "path": "/"}, {"name": "deep", "value": "2", "domain": "example.org", "path": "/login"}, {"name": "old", "value": "3", "domain": "example.org", "path": "/", "expires": 5}, {"name": "x", "value": "4", "domain": "mple.org", "path": "/"}]
    asked = []
    bench = Bench(handlers={"web.cookies": lambda *args: cookies, "web.setCookie": lambda *args: asked.append(args) or True, "web.clear": lambda *args: asked.append(args) or True})
    assert bench.load(plugin("web"), "web", "Web")["ok"], bench.errors()
    bench.wait(lambda: bench.presented("web"))
    page = bench.presented("web")[0]
    node = nodes(page["view"], "web")[0]
    props = node["props"]
    assert props["options"] == {"agent": "Agent/1", "autoplay": True, "scale": 120} and props["load"]["url"] == "https://example.org/login?a=1" and props["load"]["headers"] == {"X-A": "1"}, props

    def put(name, data):
        bench.view(page["surface"], node["id"], name, data, "web")

    def question(name, data, event="query"):
        return bench.ask("web", event, {"surface": page["surface"], "view": node["id"], "name": name, "data": data})
    put("page", {"url": "https://example.org/login?a=1", "done": False})
    put("progress", {"value": 40})
    put("page", {"url": "https://example.org/login?a=1", "done": True, "title": "Login", "back": True})
    put("console", {"level": "warn", "text": "hm"})
    put("failed", {"url": "https://x.y/", "code": -1003, "text": "no host"})
    put("download", {"url": "https://x.y/f.zip", "mime": "application/zip", "length": 5})
    put("script", {"id": props["scripts"][0]["id"], "value": "2"})
    bench.wait(lambda: "value 2" in texts(bench))
    assert question("navigate", {"url": "https://example.org/next", "main": True}) == [False]
    assert question("navigate", {"url": "app://done#token=5", "main": True}) == [True]
    assert [question("bridge", {"name": "Host", "method": method, "args": args}, "bridge") for method, args in (("add", [2, 3]), ("info", []), ("nothing", [{"a": 1}]), ("missing", []))] == [[5], ["text"], [None], [None]]
    assert question("alert", {"url": "u", "text": "hey"}) == [{"taken": True, "value": True}]
    assert question("prompt", {"url": "u", "text": "name", "value": "x"}) == [{"taken": True, "value": "x!"}]
    assert question("prompt", {"url": "u", "text": "skip", "value": "x"}) == [{"taken": False}]
    assert question("confirm", {"url": "u", "text": "hey"}) == [{"taken": False}]
    live = call(bench, "web", "cookies")
    bench.wait(lambda: "value True" in texts(bench))
    assert live.found == "app://done#token=5" and live.seen == {"a": 1} and live.view.canGoBack() is True
    assert asked[0][1]["path"] == "/a" and asked[0][1]["secure"] is True and asked[1][1] == ["cookies"], asked
    expected = ["mode 2 Agent/1", "started https://example.org/login?a=1", "progress 40", "finished https://example.org/login?a=1 Login", "console WARNING hm", "error -2 no host https://x.y/", "download https://x.y/f.zip application/zip 5", "over https://example.org/next True True", "over app://done#token=5 True False", "thread False", "alert hey", "cookie deep=2; sid=1", "cookie None"]
    missing = [line for line in expected if line not in texts(bench)]
    assert not missing and not bench.errors(), (missing, texts(bench))


def test_screens_app():
    def pick(owner, options):
        return ["555", "556"] if options.get("multiple") else ["555"]
    bench = Bench(peers={555: user(555, first_name="Ann"), 556: user(556, first_name="Bob")}, actions={"chat.pickPeer": pick})
    assert bench.load(plugin("screens"), "screens", "Screens")["ok"], bench.errors()
    bench.wait(lambda: all(any(text.startswith(start) for text in texts(bench)) for start in ("users ", "ids ", "contact ")), 10)
    pages = "appearance/night-mode appearance privacy/bio privacy/active-websites devices notifications/private-chats language devices/link-desktop calls/all appearance/stickers-and-emoji/emoji appearance/stickers-and-emoji privacy/passcode premium folders stars"
    links = ["tg://settings/" + item for item in pages.split()] + ["tg://contacts", "tg://new/group", "ayugram://settings", "ayugram://ghost", "https://youtu.be/dQw4w9WgXcQ", "tg://post/photo", "tg://settings/qr-code/scan"]
    assert [args[0] for args in bench.seen("chat.openURL")] == links, bench.seen("chat.openURL")
    assert [args[0] for args in bench.seen("chat.openPeer")] == ["-777", "-778"]
    assert "contact 555 Ann ContactsActivity" in texts(bench) and "ids [555, 556]" in texts(bench) and "users [555, 556] 0" in texts(bench), texts(bench)
    assert not bench.errors() and not bench.seen("py.unsupported"), (bench.errors(), bench.seen("py.unsupported"))


def test_picture():
    painter = Painter()
    bench = Bench(peers={555: user(555, first_name="Ann", photo={"_": "userProfilePhoto", "photo_id": 77, "dc_id": 2})}, handlers=dict(painter.handlers(), **{"pil.open": lambda owner, *args: painter.info(painter.make(8, 8, "RGBA", (0, 0, 255, 255))), "media.info": lambda owner, path: {"width": 640, "height": 360, "duration": 5000, "audio": True, "frames": 30}}))
    place = bench.folder / "application" / "files" / "blue.png"
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_bytes((HERE / "photos" / "blue.png").read_bytes())
    bench.actions["media.fetch"] = lambda owner, source: str(place)
    assert bench.load(plugin("picture"), "picture", "Picture")["ok"], bench.errors()
    bench.wait(lambda: "ok loaded" in texts(bench) and bench.presented("picture"), 10)
    page = bench.presented("picture")[0]
    images = nodes(page["view"], "image")
    assert images[0]["props"]["image"] == {"media": {"avatar": "555"}} and "sketch" in images[0]["props"]["cover"] and images[0]["props"]["radius"] == 24.0, images[0]
    assert images[1]["props"]["image"] == {"url": "https://example.org/a.png"}, images[1]
    drawn = nodes(page["view"], "view")[0]
    bench.view(page["surface"], 0, "frames", {"frames": [[drawn["id"], 0, 0, 56, 56]], "origin": [0, 100]}, "picture")
    bench.wait(lambda: "drawn True 156.0 True" in texts(bench))
    assert not bench.errors(), bench.errors()
    verdict(bench, "picture", 7)


def test_palette():
    painter = Painter()
    bench = Bench(handlers=painter.handlers())
    assert bench.load(plugin("palette"), "palette", "Palette")["ok"], bench.errors()
    bench.wait(lambda: "done" in texts(bench), 60)
    assert "wasted" in texts(bench) and not bench.errors(), (texts(bench)[-5:], bench.errors())
    held = len(painter.images)
    assert held >= 41, held
    bench.wait(lambda: len(painter.images) <= held - 40, 10)
    released = len(bench.seen("pil.free"))
    call(bench, "palette", "flood")
    assert len(bench.seen("pil.free")) >= released + 4, (released, len(bench.seen("pil.free")))
    call(bench, "palette", "probe")
    assert not bench.errors() and not bench.seen("py.unsupported"), (bench.errors(), bench.seen("py.unsupported"))
    verdict(bench, "palette", 29)


def test_portrait():
    peers = {555: user(555, first_name="Ann", photo={"_": "userProfilePhoto", "photo_id": 77, "dc_id": 2}), 556: user(556, first_name="Bob"), -900: channel(900, megagroup=True, photo={"_": "chatPhoto", "photo_id": 88, "dc_id": 2}), -901: channel(901, noforwards=True), -902: channel(902, title="Crew", username="crew"), (3 << 32) | 5: user(777)}
    asked = []

    def search(owner, name):
        asked.append(name)
        return peers[-902] if name == "crew" else None
    paid = {"_": "messageMediaInvoice", "title": "Paid", "description": "", "currency": "XTR", "total_amount": 1, "start_param": "", "extended_media": {"_": "messageExtendedMediaPreview"}}
    bench = Bench(peers=peers, messages={(555, 8): message(8, "plain"), (555, 9): message(9, "", media=paid)}, handlers={"tg.search": search, "media.path": lambda owner, reference: str(place) if place.exists() else None})
    place = bench.folder / "cache" / "ann.jpg"
    bench.stage = {"kind": "chat", "dialogId": "-900", "threadId": "41"}

    def fetch(owner, reference):
        time.sleep(0.3)
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_bytes(b"\xff\xd8portrait"[:9])
        return str(place)
    bench.actions["media.fetch"] = fetch
    assert bench.load(plugin("portrait"), "portrait", "Portrait")["ok"], bench.errors()
    bench.wait(lambda: "done" in texts(bench), 30)
    assert bench.seen("media.fetch") == [[{"avatar": "555"}], [{"avatar": "555"}]], bench.seen("media.fetch")
    assert asked == ["kate_test", "crew"], asked
    bench.stage = {"kind": "chat", "dialogId": "555", "threadId": "0"}
    call(bench, "portrait", "plain")
    assert not bench.errors() and not bench.seen("py.unsupported"), (bench.errors(), bench.seen("py.unsupported"))
    verdict(bench, "portrait", 20)


def test_text():
    bench = Bench()
    assert bench.load(plugin("text"), "text", "Text")["ok"], bench.errors()
    page = bench.presented("text")[0]
    fields = nodes(page["view"], "edit")
    assert fields[0]["props"]["text"] == "aXYde" and fields[0]["props"]["selection"][:2] == [5, 5] and fields[1]["props"]["inputType"] == 2 and fields[2]["props"]["password"] is True, fields
    bench.view(page["surface"], fields[0]["id"], "text", {"value": "aXYZde", "start": 4, "end": 4}, "text")
    bench.view(page["surface"], fields[1]["id"], "text", {"value": "1a2", "start": 3, "end": 3}, "text")
    bench.view(page["surface"], fields[3]["id"], "select", {"start": 3, "end": 3}, "text")
    bench.settle(0.3)
    call(bench, "text", "report")
    line = "fields " + repr(["aXYZde", "12", "", "a\U0001f600b"]) + repr([(4, 4), (2, 2), (0, 0), (2, 2)]) + repr([(2, 2)]) + repr([("before", "aXYde", 3, 0, 1), ("on", "aXYZde", 3, 0, 1), ("after", "aXYZde")])
    assert line in texts(bench), (line, texts(bench)[-1])
    changed = [change for args in bench.seen("ui.update") for change in args[0]["changes"]]
    assert changed[0]["id"] == fields[1]["id"] and changed[0]["props"]["text"] == "12" and changed[0]["props"]["selection"][:2] == [2, 2], changed
    assert not bench.errors(), bench.errors()
    verdict(bench, "text", 31)


def test_classes_app():
    names = lambda owner, tag, place: {"language": tag.split("-")[0] + " in " + place, "name": tag + " in " + place, "country": tag.split("-")[-1] + " in " + place}
    privacy = {"ghost": True, "read": True, "online": False, "stories": False, "typing": True, "history": True}
    bench = Bench(host={"region": "UA", "version": "12.4"}, handlers=dict(Painter().handlers(), **{"ayu.privacy": lambda owner: privacy, "device.names": names}))
    assert bench.load(plugin("classes_app"), "classes_app", "App Classes")["ok"], bench.errors()
    assert [args[0] for args in bench.seen("chat.openURL")] == ["ayugram://set/hideread/off", "ayugram://set/savehistory/off", "ayugram://set/ghost/off", "ayugram://set/ghost/off"], bench.seen("chat.openURL")
    assert bench.seen("ui.haptic") == [["error"], ["light"]], bench.seen("ui.haptic")
    page = bench.presented("classes_app")[0]
    ring = nodes(page["view"], "progress")[0]["props"]
    assert ring["ring"] is True and ring["progress"] == 0.4 and ring["max"] == 1.0 and ring["indeterminate"] is False, ring
    drawn = nodes(page["view"], "view")[-1]
    bench.view(page["surface"], 0, "frames", {"frames": [[drawn["id"], 0, 0, 100, 60]], "origin": [0, 0]}, "classes_app")
    bench.wait(lambda: any("drawing" in change["props"] for args in bench.seen("ui.update") for change in args[0]["changes"]), what="the drawing")
    bench.tell("classes_app", "event", {"name": "app.background"})
    bench.tell("classes_app", "event", {"name": "app.foreground"})
    bench.wait(lambda: "resumed LaunchActivity" in texts(bench))
    assert "paused" in texts(bench), texts(bench)
    import _ayu
    bench.wait(lambda: list(_ayu.spaces["classes_app"].state["plugin"].adapter._values) == ["apple", "avocado"], what="the filtered adapter")
    assert not bench.errors(), bench.errors()
    verdict(bench, "classes_app", 40)


def test_device():
    answers = [True, False]
    bench = Bench(handlers=dict(Painter().handlers(), **{"pil.codes": lambda owner, image: [{"text": "https://t.me/test", "kind": "QR_CODE"}], "device.secured": lambda owner: True, "device.torch": lambda owner, level: True}), actions={"device.unlock": lambda owner, text: answers.pop(0)})
    assert bench.load(plugin("device"), "device", "Device")["ok"], bench.errors()
    bench.wait(lambda: any(text.startswith("refused 10") for text in texts(bench)))
    bench.tell("device", "motion", {"name": "accelerometer", "values": [0.1, 9.81, 0.2]})
    bench.wait(lambda: "moved 1 [0.1, 9.81, 0.2] True" in texts(bench))
    import _ayu
    space = _ayu.spaces["device"]
    with _ayu.using(space):
        space.state["plugin"].manager.unregisterListener(space.state["plugin"].listener)
    assert bench.seen("device.motion") == [[{"accelerometer": 0.06}], [{}]] and bench.seen("device.torch") == [[1.0], [0.0]] and bench.seen("device.unlock") == [["Check. Please"]] * 2, bench.calls[-12:]
    assert "unlocked" in texts(bench) and "console line" in texts(bench) and "half done" in texts(bench) and not bench.errors(), (texts(bench)[-12:], bench.errors())
    verdict(bench, "device", 17)


def test_sound():
    photos = {name: (HERE / "photos" / name).read_bytes() for name in ("photo.jpg", "photo.png", "photo.webp")}
    sounds, acts, opened, spoken = {}, [], [], []

    def open_sound(owner, options):
        opened.append(options)
        if options.get("path", "").endswith("bad.ogg"):
            raise Failure("cannot open")
        video = options.get("path", "").endswith(".mp4")
        if options.get("path", "").endswith(".wav"):
            with wave.open(options["path"]) as source:
                assert source.getnframes() > 0
        sounds[options["id"]] = {"position": 0, "duration": 5.0 if video else 2.0, "playing": False, "rate": 1}
        return dict(sounds[options["id"]], **({"width": 640, "height": 360} if video else {}))

    def act(owner, identifier, name, value):
        acts.append((identifier, name, value))
        if name == "play" and identifier in sounds:
            bench.tell(owner, "audio", {"id": identifier, "name": "playing", "data": sounds[identifier]})
        return True

    def speak(owner, options):
        spoken.append(options)
        for name, data in (("speaking", {}), ("word", {"start": 0, "end": 3}), ("spoken", {})):
            bench.tell(owner, "audio", {"id": options["id"], "name": name, "data": data})

    def write(owner, options):
        with open(options["path"], "wb") as out:
            out.write(b"RIFF")
        return True

    def refuse(owner, path):
        raise Failure("cannot convert")

    def picture(identifier, width, height, mode="RGBA"):
        return {"id": identifier, "w": width, "h": height, "mode": mode}
    bench = Bench(handlers={
        "audio.act": act, "speech.speak": speak, "device.state": lambda owner: {"volume": 0.4, "output": "Headphones", "music": True},
        "speech.voices": lambda owner: [{"id": "ru1", "name": "Milena", "language": "ru-RU", "quality": 1}, {"id": "en1", "name": "Sam", "language": "en-US", "quality": 2}],
        "media.info": lambda owner, path: {"duration": 5000, "width": 640, "height": 360, "rotation": 90, "frames": 30.0, "video": True, "audio": True},
        "media.cover": lambda owner, path: base64.b64encode(b"jpg").decode(), "pil.frame": lambda owner, path, seconds, side: picture(901, 64, 36, "RGB"),
        "pil.convert": lambda owner, image, mode: picture(902, 64, 36, mode), "pil.resize": lambda owner, image, width, height, kind: picture(903, width, height),
        "pil.crop": lambda owner, image, left, top, right, bottom: picture(904, right - left, bottom - top), "pil.copy": lambda owner, image: picture(905, 20, 20)
    }, actions={"audio.open": open_sound, "audio.convert": refuse, "speech.write": write})
    assert bench.load(plugin("sound"), "sound", "Sound")["ok"], bench.errors()
    live = call(bench, "sound", "sync")
    bench.tell("sound", "audio", {"id": opened[0]["id"], "name": "ended", "data": {"position": 2.0, "duration": 2.0}})
    bench.settle()
    assert [item[1] for item in acts] == ["volume", "loop", "play", "pause", "seek", "pitch", "rate", "play"], acts
    call(bench, "sound", "finish")
    bench.wait(lambda: len(live.events) == 2)
    remote = [item for item in opened if "url" in item]
    assert sorted(live.events) == [("error", 1), ("ready", 2000)] and len(remote) == 1 and remote[0]["url"] == "https://example.org/a.mp3" and remote[0]["headers"] == {"A": "b"}, (live.events, opened)
    call(bench, "sound", "pool")
    bench.wait(lambda: len(live.loaded) == 2)
    assert live.loaded == [(1, 0), (2, 1)], live.loaded
    call(bench, "sound", "tones")
    assert bench.seen("audio.system") == [[1007]] and bench.seen("audio.focus") == [[True], [False]], bench.seen("audio.system")
    opened.clear()
    call(bench, "sound", "track")
    bench.wait(lambda: len(opened) == 2)
    assert [os.path.getsize(item["path"]) for item in opened] == [16044, 3244] or [os.path.getsize(item["path"]) for item in opened] == [3244, 16044], opened
    for item in opened:
        bench.tell("sound", "audio", {"id": item["id"], "name": "ended", "data": {}})
    bench.settle(0.2)
    assert live.stream.getPlayState() == 1 and live.stream.getPlaybackHeadPosition() == 8000 and not any(os.path.exists(item["path"]) for item in opened)
    call(bench, "sound", "talk")
    bench.wait(lambda: "done three" in live.speech)
    assert live.ready == [0] and [item for item in live.speech if item.endswith("one") or " one " in item] == ["start one", "word one 0 3", "done one"] and live.voice.isSpeaking() is False, live.speech
    assert spoken[0]["pitch"] == 0.8 and spoken[0]["volume"] == 0.5 and spoken[0]["language"].startswith("ru"), spoken
    call(bench, "sound", "facts")
    import _ayu
    import _ayu_fs
    with _ayu.using(_ayu.spaces["sound"]):
        home = _ayu_fs.real("/sdcard/Media")
    for name, data in photos.items():
        with open(home + "/" + name, "wb") as out:
            out.write(data)
    call(bench, "sound", "exif", "/sdcard/Media")
    call(bench, "sound", "show")
    page = bench.presented("sound")[-1]
    films = nodes(page["view"], "video")
    bench.view(page["surface"], 0, "frames", {"frames": [[films[0]["id"], 0, 0, 300, 100], [films[1]["id"], 0, 100, 300, 66], [films[2]["id"], 0, 166, 300, 150]], "origin": [0, 0]}, "sound")
    bench.wait(lambda: len(live.views) >= 3 and live.film.getPlaybackState() == 3)
    assert live.views[:3] == ["created", "changed 900x300", "texture 900x198"] and (640, 360) in live.video and live.film.getDuration() == 5000 and live.clip.isPlaying() is True, (live.views, live.video)
    bench.view(page["surface"], 0, "dismiss", {}, "sound")
    bench.wait(lambda: "texture gone" in live.views)
    assert "destroyed" in live.views, live.views
    verdict(bench, "sound", 42)


def test_crypto():
    Bench()
    from java import jclass
    import _ayu_jcrypto as crypto
    code = bytes.fromhex
    plain = code("00112233445566778899aabbccddeeff")
    for key, sealed in (("000102030405060708090a0b0c0d0e0f", "69c4e0d86a7b0430d8cdb78070b4c55a"), ("000102030405060708090a0b0c0d0e0f1011121314151617", "dda97ca4864cdfe06eaf70a0ec0d7191"), ("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f", "8ea2b7ca516745bfeafc49904b496089")):
        engine = crypto.AES(code(key))
        assert engine.encrypt(plain) == code(sealed) and engine.decrypt(code(sealed)) == plain, key
    key, aad = code("feffe9928665731c6d6a8f9467308308"), code("feedfacedeadbeeffeedfacedeadbeefabaddad2")
    plain = code("d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a721c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b39")
    for vector, sealed in (("cafebabefacedbaddecaf888", "42831ec2217774244b7221b784d0d49ce3aa212f2c02a4e035c17e2329aca12e21d514b25466931c7d8f6a5aac84aa051ba30b396a0aac973d58e0915bc94fbc3221a5db94fae95ae7121a47"), ("cafebabefacedbad", "61353b4c2806934a777ff51fa22a4755699b2a714fcdc6f83766e5f97b6c742373806900e49f24b22b097544d4896b424989b5e1ebac0f07c23f45983612d2e79e3b0785561be14aaca2fccb")):
        assert crypto.aes_crypt("GCM", True, key, plain, code(vector), extra=aad).hex() == sealed and crypto.aes_crypt("GCM", False, key, code(sealed), code(vector), extra=aad) == plain, vector
    Cipher, Secret, Vector = (jclass("javax.crypto." + name) for name in ("Cipher", "spec.SecretKeySpec", "spec.IvParameterSpec"))
    data = bytes(range(50))
    modes = {
        "CBC": "9f3b7504926f8bd36e3118e903a4cd4a25c183f70fdb4812cc2453fa00b3d390fbd621f919e2d9a0cb10aa5647bee3a73b63d5e1d75bcd376702144a4ba63fcf",
        "CTR": "e9c2ed89b63155e1f87d96dd3aeaa681e9d05989ef81d2f6aeeb8a5841362ecc06395e3113e1c958cd355cd90010fd2a5788",
        "CFB": "e9c2ed89b63155e1f87d96dd3aeaa6815992bae8ff869e17a1af95bd78d810cef497f7aca9d80b4fd8b4625a25695d61951e",
        "OFB": "e9c2ed89b63155e1f87d96dd3aeaa681f3899d4f2303b011469eaf338656fb75ee7fb456e92901db7b1c07717527cc24240f",
        "CFB8": "e9d6a97e9a4c64bef95108da986fa2e42f5a50f880af0ed56de9754a2da971a33484fac2c219abd15b4573ae5c75cd384f59",
        "ECB": "5a6e045708fb7196f02e553d02c3a692e9c3ef8ab23453e6f0749cd636e7a88e61a6936e4e8f101c1cc1f993b542a0d48484ce1c0aa9fd0dfb7028726ef35546"
    }
    for mode, sealed in modes.items():
        cipher = Cipher.getInstance("AES/" + mode + "/" + ("PKCS5Padding" if mode in ("CBC", "ECB") else "NoPadding"))
        extra = [] if mode == "ECB" else [Vector(bytes(range(16, 32)))]
        cipher.init(Cipher.ENCRYPT_MODE, Secret(bytes(range(32)), "AES"), *extra)
        assert bytes(cipher.doFinal(data)).hex() == sealed, mode
        cipher.init(Cipher.DECRYPT_MODE, Secret(bytes(range(32)), "AES"), *extra)
        assert bytes(cipher.doFinal(code(sealed))) == data, mode
    mac = jclass("javax.crypto.Mac").getInstance("HmacSHA256")
    mac.init(Secret(b"key", "HmacSHA256"))
    assert bytes(mac.doFinal(b"The quick brown fox jumps over the lazy dog")).hex() == "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8"
    derived = jclass("javax.crypto.SecretKeyFactory").getInstance("PBKDF2WithHmacSHA1").generateSecret(jclass("javax.crypto.spec.PBEKeySpec")("password", b"salt", 4096, 160)).getEncoded()
    assert bytes(derived).hex() == "4b007901b765489abead49d926f721d065a429c1"
    pairs = jclass("java.security.KeyPairGenerator")
    maker = pairs.getInstance("RSA")
    maker.initialize(jclass("java.security.spec.RSAKeyGenParameterSpec")(1024, 65537))
    rsa = maker.generateKeyPair()
    curve = pairs.getInstance("EC")
    curve.initialize(256)
    one, two = curve.generateKeyPair(), curve.generateKeyPair()
    factory, X509, PKCS8 = jclass("java.security.KeyFactory"), jclass("java.security.spec.X509EncodedKeySpec"), jclass("java.security.spec.PKCS8EncodedKeySpec")
    for kind, name, pair in (("RSA", "SHA256withRSA", rsa), ("EC", "SHA256withECDSA", one)):
        public = factory.getInstance(kind).generatePublic(X509(pair.getPublic().getEncoded()))
        private = factory.getInstance(kind).generatePrivate(PKCS8(pair.getPrivate().getEncoded()))
        signer = jclass("java.security.Signature").getInstance(name)
        signer.initSign(private)
        signer.update(data)
        mark = signer.sign()
        for body, good in ((data, True), (data + b"x", False)):
            signer.initVerify(public)
            signer.update(body)
            assert signer.verify(mark) is good, (name, good)
    shared = []
    for left, right in ((one, two), (two, one)):
        agreement = jclass("javax.crypto.KeyAgreement").getInstance("ECDH")
        agreement.init(left.getPrivate())
        agreement.doPhase(right.getPublic(), True)
        shared.append(bytes(agreement.generateSecret()))
    assert shared[0] == shared[1] and len(shared[0]) == 32
    for name in ("RSA/ECB/PKCS1Padding", "RSA/ECB/OAEPWithSHA-256AndMGF1Padding", "RSA/ECB/OAEPWithSHA-1AndMGF1Padding"):
        cipher = Cipher.getInstance(name)
        cipher.init(Cipher.ENCRYPT_MODE, rsa.getPublic())
        sealed = cipher.doFinal(b"secret")
        cipher.init(Cipher.DECRYPT_MODE, rsa.getPrivate())
        assert bytes(cipher.doFinal(sealed)) == b"secret", name


TESTS = {name[5:]: action for name, action in list(globals().items()) if name.startswith("test_") and inspect.isfunction(action)}

def run(name):
    started = time.monotonic()
    try:
        process = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "runtime.py"), name], capture_output=True, text=True, timeout=120)
        code, output = process.returncode, process.stdout + process.stderr
    except subprocess.TimeoutExpired as error:
        code, output = -1, "timed out\n" + str(error.stdout or "") + str(error.stderr or "")
    return name, code, output, time.monotonic() - started


if __name__ == "__main__":
    if len(sys.argv) == 2:
        name = sys.argv[1]
        try:
            TESTS[name]()
        except BaseException:
            traceback.print_exc(file=sys.__stderr__)
            for entry in Bench.last.logs[-25:] if Bench.last is not None else ():
                print(*entry, file=sys.__stderr__)
            sys.__stderr__.flush()
            os._exit(1)
        os._exit(0)
    def show(name, code, output, seconds):
        print(("ok   " if code == 0 else "FAIL ") + name + " " + format(seconds, ".1f") + " s" + ("" if code == 0 else "\n" + output[-6000:]), flush=True)
        return code == 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(2, min(4, os.cpu_count() or 2))) as pool:
        failed = [item[0] for item in pool.map(run, TESTS) if not show(*item)]
    if failed:
        print("repeating alone:", *failed, flush=True)
        failed = [name for name in failed if not show(*run(name))]
    print(len(TESTS) - len(failed), "of", len(TESTS), "passed")
    sys.exit(1 if failed else 0)
