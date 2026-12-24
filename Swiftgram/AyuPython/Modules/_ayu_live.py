import threading
import _ayu
import _ayu_rows
import _ayu_ui as ui
from _ayu_java import ArrayList, notify, phantom, plain_init, real, register

DENSITY = ui.DENSITY
CONTENT = 0x01020002
PANEL = 51
MENU = "fill#message"
SCREENS = {"chat": "ChatActivity", "profile": "ProfileActivity", "dialogs": "DialogsActivity", "settings": "SettingsActivity"}
TABS = ("dialogs", "settings")
GEOMETRY = ("size", "area", "status", "bar", "covered", "keyboard", "panel")
ONCE = ("<init>", "onFragmentCreate", "enter", "createView", "createActionBarMenu")
SHOWN = ("onResume", "onBecomeFullyVisible", "onTransitionAnimationStart", "onTransitionAnimationEnd")
HIDDEN = ("onPause", "onBecomeFullyHidden")
METHODS = ONCE[:2] + ONCE[3:] + SHOWN + HIDDEN + ("onFragmentDestroy",)
TRAYS = frozenset(("attachLayout", "sendButtonContainer", "textFieldContainer", "messageEditTextContainer", "audioVideoButtonContainer", "doneButtonContainer", "sendButtonLayout", "messageEditTextLayout"))


def dp(value):
    return int(-(-float(value) * DENSITY // 1))


def enabled():
    return bool(_ayu.host().get("screens"))


_making = threading.Lock()


def stages():
    state = _ayu.current().state
    with _making:
        found = state.get("live")
        if found is None:
            found = state["live"] = Stages()
        return found


def window():
    return stages().ground()


def _small(params):
    return params is None or params.width == -2 or (0 < params.width <= dp(96) and params.height <= dp(64))


def _cell(params):
    width, height = (-2, -2) if params is None else (params.width, params.height)
    out = ui.LayoutParams(width if width > 0 or width == -2 else dp(44), height if height > 0 or height == -2 else dp(44))
    out.gravity = 16
    if params is not None:
        out.leftMargin, out.rightMargin = (max(0, min(dp(8), int(value))) for value in (params.leftMargin, params.rightMargin))
    return out


def _row(params):
    out = ui.LayoutParams(params.width, params.height if params.height > 0 or params.height == -2 else dp(PANEL))
    out.gravity = int(params.gravity or 0) & 7
    out.leftMargin, out.rightMargin, out.bottomMargin = params.leftMargin, params.rightMargin, dp(6)
    return out


class Ghost:
    def _listed(self):
        return any(child._listed() for child in self._children)

    def _changed(self, structure=False):
        if structure and self._parent is not None:
            self._parent._changed(ui.FULL)
        else:
            ui.View._changed(self, structure)


class Strip(Ghost, ui.LinearLayout):
    def addView(self, child, *args):
        if self._parent is not None:
            self._parent._place(child, args)

    def _take(self, child, params, index):
        ui.ViewGroup.addView(self, child, *(() if index is None else (index,)))
        child._params = _cell(params)
        self._changed(ui.FULL)


class Dock(Ghost):
    _kind = "linear"

    def _moor(self, scene, side, edge):
        self._scene = scene
        self._props.update({"vertical": True, "dock": edge})
        self._strip = Strip(None)
        params = ui.LayoutParams(-2, -2)
        params.gravity = side
        params.setMargins(dp(8), 0, dp(8), dp(6))
        ui.ViewGroup.addView(self, self._strip, params)
        self._paint()

    def _paint(self):
        self._strip.setBackground(phantom("org.telegram.ui.ActionBar.Theme").createRoundRectDrawable(dp(21), ui.Theme.getColor("chat_messagePanelBackground" if self._scene.kind == "chat" else "windowBackgroundWhite")))

    def _place(self, child, args):
        if not isinstance(child, ui.View):
            return
        child._state()
        params, index = ui.placed(args)
        params = params if params is not None else child._params
        if _small(params):
            self._strip._take(child, params, index)
            return
        ui.ViewGroup.addView(self, child)
        child._params = _row(params)
        self._changed(ui.FULL)

    def addView(self, child, *args):
        self._place(child, args)

    def removeView(self, child):
        (self._strip if isinstance(child, ui.View) and child._parent is self._strip else super()).removeView(child)

    removeViewInLayout = removeView

    def indexOfChild(self, child):
        return self._strip.indexOfChild(child) if isinstance(child, ui.View) and child._parent is self._strip else super().indexOfChild(child)


class Enter(Dock, ui.EnterView):
    _path = ui.EnterView._path

    def __init__(self, scene):
        plain_init(ui.EnterView)(self, scene.fragment)
        self._moor(scene, 5, -1)
        params = ui.LayoutParams(-1, -2)
        params.gravity, params.bottomMargin = 80, dp(PANEL)
        self._params = params

    def __getattr__(self, name):
        if name in TRAYS and "_strip" in self.__dict__:
            return self._strip
        return super().__getattr__(name)

    def getHeight(self):
        frame = self._frame
        return dp(PANEL) + (frame[3] - frame[1] if frame is not None and self._listed() else 0)

    getMeasuredHeight = getHeight

    def getEditField(self):
        field = self.__dict__.get("_field")
        if field is None:
            field = self._field = ui._InputField(self)
        else:
            field._follow()
        return field

    getEditText = getEditField
    messageEditText = property(getEditField)


class Bar(Dock, ui.ActionBar):
    def __init__(self, scene):
        self._planned = False
        self._buttons = []
        plain_init(ui.ActionBar)(self, None)
        self._fragment = scene.fragment
        self._moor(scene, 3 if scene.kind in TABS else 5, -2 if scene.kind in TABS else 1)
        self._more = ui.ActionBarItem(0, phantom("org.telegram.messenger.R").drawable.ic_ab_other, "", self)
        self._entries.append(self._more)
        self._settle(0)

    def _settle(self, bar):
        params = ui.LayoutParams(-1, -2)
        if self._scene.kind in TABS:
            params.gravity, params.bottomMargin = 80, dp(6)
        else:
            params.gravity, params.topMargin = 48, dp(6) + (bar if self._scene.kind == "profile" else 0)
        if self._params is None or self._params.topMargin != params.topMargin:
            self.setLayoutParams(params)

    def _altered(self):
        if not self._planned:
            self._planned = True
            _ayu.later(self._rebuild, 0)

    def _rebuild(self):
        self._planned = False
        for view in self._buttons:
            self._strip.removeView(view)
        self._buttons = []
        for entry in list(self._entries):
            if entry.shown and (entry is not self._more or any(item.shown for item in entry.items)):
                view = self._button(entry)
                self._buttons.append(view)
                self._strip._take(view, view._params, None)

    def _button(self, entry):
        color = ui.Theme.getColor("actionBarDefaultIcon" if self._scene.kind == "chat" else "windowBackgroundWhiteBlackText")
        icon = real(entry.icon)
        if icon is None or isinstance(icon, str):
            view = ui.TextView(None)
            view.setText(entry.text or icon or "")
            view.setTextSize(1, 15)
            view.setTextColor(color)
            view.setGravity(17)
            view.setPadding(dp(12), 0, dp(12), 0)
            view._params = ui.LayoutParams(-2, dp(42))
        else:
            view = ui.ImageView(None)
            view.setScaleType(ui.ImageView.ScaleType.CENTER)
            view.setColorFilter(color)
            (view.setImageDrawable if isinstance(icon, ui.kit.Drawable) else view.setImageResource)(icon)
            view._params = ui.LayoutParams(dp(44), dp(42))
        view.setContentDescription(entry.text)
        view.setOnClickListener(lambda *args: self._press(entry))
        return view

    def _press(self, entry):
        if entry.listener is None and any(item.shown for item in entry.items):
            entry.openSubMenu()
        else:
            self._pick(entry)

    def _pick(self, entry):
        if entry.listener is not None:
            notify(entry.listener, "onClick", entry)
        else:
            notify(self._listener, "onItemClick", entry.identifier)

    def _name(self, text):
        _ayu.unsupported("ActionBar.setTitle on a Telegram screen")

    def setTitle(self, text, *args):
        self._name(text)

    setTitleAnimated = setTitle
    setSubtitle = setTitle

    def getTitle(self):
        dialog = self._fragment.getDialogId() if self._scene.kind not in TABS else 0
        return phantom("org.telegram.messenger.DialogObject").getName(dialog) if dialog else ""

    def getHeight(self):
        return self._scene.pixels("bar") or super().getHeight()

    getMeasuredHeight = getHeight


class Rows(ui.ListView):
    _path = "org.telegram.ui.Components.RecyclerListView"

    def _listed(self):
        return False

    def _changed(self, structure=False):
        pass

    def rebuild(self):
        board = self.__dict__.get("_board")
        if board is not None:
            board.source.changed()


class Head(ui.FrameLayout):
    _path = "org.telegram.ui.Components.ChatAvatarContainer"

    def _listed(self):
        return False

    def addView(self, child, *args):
        self._dock._place(child, args)


class Root(ui.FrameLayout):
    _path = "org.telegram.ui.Components.SizeNotifierFrameLayout"
    _scene = None
    _observer = None

    def _changed(self, structure=False):
        super()._changed(structure)
        if structure and self._scene is not None:
            self._scene.wake()

    def _filled(self):
        return any(child._listed() for child in self._children)

    def getKeyboardHeight(self):
        return self._scene.pixels("keyboard") if self._scene is not None else 0

    measureKeyboardHeight = getKeyboardHeight

    def setDelegate(self, value):
        self._observer = real(value)

    def findViewById(self, value):
        return self if int(value) == CONTENT and self._scene is not None else super().findViewById(value)


class Scene(ui.Surface):
    _path = "org.telegram.ui.ActionBar.INavigationLayout.FragmentHolder"
    _passes = True

    def __init__(self, stages, token, data):
        self.stages = stages
        self.token = token
        self.data = dict(data)
        self.kind = str(data.get("kind") or "") if token else ""
        self.shown = False
        self.visits = 0
        self.once = set()
        self.again = set()
        self.planned = False
        self.refused = False
        self.fragment = None
        self.root = Root(None)
        self.root._scene = self
        self.enter = self.bar = self.rows = self.board = None
        if self.kind in SCREENS:
            self._furnish()
        self.fit()

    def _furnish(self):
        fragment = self.fragment = ui.native_screen(self.kind, self.data)
        fragment._scene = self
        self.rows = Rows(None)
        self.root.addView(self.rows)
        head = Head(None)
        if self.kind == "chat":
            self.enter = Enter(self)
            self.root.addView(self.enter, self.enter._params)
        self.bar = head._dock = Bar(self)
        self.root.addView(self.bar, self.bar._params)
        fragment.__dict__.update({"fragmentView": self.root, "contentView": self.root, "actionBar": self.bar, "avatarContainer": head, "chatListView" if self.kind == "chat" else "listView": self.rows, "headerItem" if self.kind == "chat" else "optionsItem" if self.kind == "dialogs" else "otherItem": self.bar._more})
        if self.kind in _ayu_rows.SOURCES:
            self.board = self.rows.__dict__["_board"] = _ayu_rows.Board(self)

    def pixels(self, name):
        return dp(self.data.get(name) or 0)

    def area(self):
        host = _ayu.host()
        found = self.data.get("area" if self.token else "size") or self.data.get("size") or host.get("screen") or (390, 844)
        return dp(found[0]), dp(found[1])

    def fit(self):
        width, height = self.area()
        root, bar = self.root, self.pixels("bar")
        if not self.__dict__.get("_visible_now"):
            root._frame = (0, 0, width, height)
        if self.kind == "chat" and root.getPaddingTop() != bar:
            root.setPadding(0, bar, 0, 0)
        if self.bar is not None:
            self.bar._settle(bar)
        if self.enter is not None and not self.enter._listed():
            self.enter._frame = (0, height - dp(PANEL), width, height - dp(PANEL))
        if self.rows is not None:
            self.rows._frame = (0, bar, width, max(bar, height - (dp(PANEL) if self.enter is not None else 0)))

    def moved(self, data):
        if data.get("rows") is not None and data["rows"] != self.data.get("rows"):
            self.data = dict(self.data, rows=data["rows"])
            if self.board is not None:
                self.board.plan()
        before = self.data
        self.data = dict(before, **{name: data[name] for name in GEOMETRY if name in data})
        if self.data == before:
            return
        self.fit()
        if self.data.get("keyboard") != before.get("keyboard"):
            width, height = self.area()
            notify(self.root._observer, "onSizeChanged", self.pixels("keyboard"), width > height)

    def wake(self):
        if not self.planned and not self.refused and not self.__dict__.get("_visible_now") and self.root._filled():
            self.planned = True
            _ayu.later(self.mount, 0)

    def mount(self):
        self.planned = False
        root = self.root
        if self.refused or self.__dict__.get("_visible_now") or not root._filled():
            return
        self.stages.watch()
        self._space = _ayu.current()
        self._surface_id = ui._next()
        self._root = root
        self._visible_now = True
        ui._surfaces[self._surface_id] = self
        ui._attach(root)
        tree = root._describe()
        root._surface = self._surface_id
        _ayu.call_quiet("ui.mount", {"surface": self._surface_id, "screen": self.token, "view": tree})

    def _surface_event(self, name, data):
        if name == "dismiss" and self.__dict__.get("_visible_now"):
            self._forget()
            self.refused = True
            _ayu.log("warn", "The views for this Telegram screen are not shown: the screen is closed or the plugin has too many of them")

    def run(self, step, chain):
        fragment = self.fragment
        activity = ui.LaunchActivity.instance
        this, args, original = fragment, [], None
        if step == "<init>":
            args = [fragment.arguments]
        elif step == "onFragmentCreate":
            original = True
        elif step == "enter":
            this, args = self.enter, [activity, self.root, fragment, True, None]
        elif step == "createView":
            args, original = [activity], self.root
        elif step == "createActionBarMenu":
            args = [False]
        elif step.startswith("onTransitionAnimation"):
            args = [True, self.visits > 1]
        param, early = chain.run(this, args, lambda owner, values: original, _ayu.current())
        if step == "createView":
            self._adopt(real(param._result))

    def _adopt(self, view):
        holder = self.root._parent
        if holder is not None:
            holder.removeView(self.root)
        if isinstance(view, ui.View) and view is not self.root and view.getRootView() is not self.root:
            self.root.addView(view, ui.LayoutParams(-1, -1))

    def perform(self, steps, known=None):
        for step in steps:
            for kinds, name, chain in list(self.stages.hooks):
                if name == step and self.kind in kinds and (known is None or chain not in known):
                    if known is not None:
                        known.add(chain)
                    self.run(step, chain)

    def show(self):
        if not self.shown:
            self.shown = True
            self.visits += 1
            self.refused = False
        self.catch_up()

    def catch_up(self):
        if self.shown:
            self.perform(ONCE, self.once)
            self.perform(SHOWN, self.again)
            self.wake()
            if self.board is not None:
                self.board.plan()

    def hide(self):
        if self.shown:
            self.shown = False
            self.again.clear()
            self.perform(HIDDEN)

    def close(self):
        self.hide()
        self.perform(("onFragmentDestroy",))
        self._forget()
        if self.board is not None:
            self.board.close()


class Stages:
    def __init__(self):
        self.lock = threading.RLock()
        self.scenes = {}
        self.current = None
        self.hooks = []
        self.launches = []
        self.fillers = []
        self.choosers = []
        self.watching = False
        self.planned = False
        self.base = None
        self.wanted = set()

    def scene(self, data):
        token = int(data["screen"])
        with self.lock:
            found = self.scenes.get(token)
            if found is None:
                found = self.scenes[token] = Scene(self, token, data)
                spare = [item for item in self.scenes.values() if item is not found and item is not self.current and not item.__dict__.get("_visible_now") and not item.shown]
                for item in spare[:max(0, len(self.scenes) - 24)]:
                    self.scenes.pop(item.token, None)
                    if item.board is not None:
                        if item.board.shape:
                            _ayu.call_quiet("ui.rows", {"screen": item.token, "cards": []})
                        item.board.close()
            else:
                found.moved(data)
            return found

    def ground(self):
        with self.lock:
            if self.base is None:
                self.base = Scene(self, 0, self.current.data if self.current is not None else {})
            self.watch()
            return self.base

    def want(self, kind):
        fresh = not self.wanted
        self.wanted.add(kind)
        self.watch(fresh)
        self.plan()

    def watch(self, again=False):
        with self.lock:
            if self.watching and not again:
                return
            self.watching = True
            data = _ayu.call_quiet("ui.watch", {"rows": bool(self.wanted)})
            if data and data.get("screen"):
                scene = self.current = self.scene(data)
                scene.shown = True
                scene.visits = max(1, scene.visits)
                if self.base is not None:
                    self.base.moved(data)
        self.plan()

    def plan(self, delay=0):
        if not self.planned:
            self.planned = True
            _ayu.later(self.catch_up, delay)

    def catch_up(self):
        self.planned = False
        if not _ayu.state["loaded"]:
            self.plan(30)
            return
        launches, self.launches = self.launches, []
        for chain in launches:
            chain.run(ui.LaunchActivity.instance, [None], lambda owner, values: None, _ayu.current())
        if self.current is not None:
            self.current.catch_up()

    def hook(self, kinds, step, chain):
        self.hooks.append((kinds, step, chain))
        self.watch()
        self.plan()

    def launch(self, chain):
        self.launches.append(chain)
        self.plan()

    def event(self, data):
        state = str(data.get("state") or "")
        if state == "gone":
            scene = self.scenes.pop(int(data.get("screen") or 0), None)
            if scene is not None:
                scene.close()
                if self.current is scene:
                    self.current = None
            return
        scene = self.scene(data)
        if state == "shown":
            self.current = scene
            if not _ayu.state["loaded"]:
                scene.shown, scene.visits = True, max(1, scene.visits)
                self.plan(30)
            else:
                scene.show()
        elif state == "hidden":
            scene.hide()
        if self.base is not None and scene is self.current:
            self.base.moved(data)

    def fill(self, chain, chooses=False):
        (self.choosers if chooses else self.fillers).append(chain)
        if not chooses and len(self.fillers) == 1:
            _ayu.call_quiet("menu.addItem", {"id": MENU, "title": "Plugin", "hookName": MENU, "locations": ["message"], "dynamic": True})
        self.watch()

    def target(self, data):
        import client_utils
        context = client_utils._menu_context(data)
        fragment = self.current.fragment if self.current is not None and self.current.kind == "chat" else None
        if fragment is None or fragment.getDialogId() != context["dialog_id"]:
            fragment = ui.ChatActivity.of(context["dialog_id"])
        fragment.selectedObject = context["message"]
        fragment.selectedObjectGroup = None
        return fragment

    def filled(self, data):
        drawable = phantom("org.telegram.messenger.R").drawable
        known = {8: ("Reply", drawable.msg_reply), 3: ("Copy", drawable.msg_copy), 2: ("Forward", drawable.msg_forward), 12: ("Edit", drawable.msg_edit), 1: ("Delete", drawable.msg_delete)}
        locale = phantom("org.telegram.messenger.LocaleController")
        fragment = self.target(data)
        icons, titles, options = ArrayList(), ArrayList(), ArrayList()

        def original(owner, values):
            for option, (title, icon) in known.items():
                icons.append(icon)
                titles.append(locale.getString(title))
                options.append(option)
        for chain in list(self.fillers):
            chain.run(fragment, [fragment.selectedObject, icons, titles, options], original if not options else lambda owner, values: None, _ayu.current())
        found = []
        for index, option in enumerate(options):
            if option not in known and index < len(titles):
                icon = icons[index] if index < len(icons) else None
                found.append({"id": str(int(option)), "title": str(titles[index]), "icon": str(getattr(icon, "name", "") or "")})
        return found

    def chosen(self, data, option):
        fragment = self.target(data)
        for chain in list(self.choosers):
            chain.run(fragment, [option], lambda owner, values: None, _ayu.current())


FULLSCREEN = 256 | 512


def _margins(view, params):
    out = ui.LayoutParams(params.width, params.height)
    flags = int(getattr(params, "flags", 0) or 0)
    x, y = int(getattr(params, "x", 0) or 0), int(getattr(params, "y", 0) or 0)
    gravity = int(params.gravity or 0)
    side, level = gravity & 7, gravity & 112
    if not flags & 512 and view._frame is not None:
        width, height = window().area()
        wide, tall = view._frame[2] - view._frame[0], view._frame[3] - view._frame[1]
        if side in (3, 5):
            x = max(0, min(width - wide, x))
        if level in (48, 80):
            y = max(0, min(height - tall, y))
    if side == 5:
        out.rightMargin = x
    else:
        out.leftMargin = x
    if level == 80:
        out.bottomMargin = y
    else:
        out.topMargin = y + (window().pixels("status") if level == 48 and not flags & FULLSCREEN else 0)
    out.gravity = (side or 1) | (level or 16)
    return out


def float_view(view, params):
    params = params if isinstance(params, ui.LayoutParams) else phantom("android.view.WindowManager.LayoutParams")(-2, -2)
    alpha = float(getattr(params, "alpha", 1.0) or 0.0)
    if alpha != 1.0:
        view.setAlpha(alpha)
    window().root.addView(view, _margins(view, params))
    view.__dict__["_window_params"] = params


def move_view(view, params):
    if isinstance(params, ui.LayoutParams) and view.__dict__.get("_window_params") is not None:
        view.__dict__["_window_params"] = params
        view.setLayoutParams(_margins(view, params))
        return True
    return False


def drop_view(view):
    if view.__dict__.pop("_window_params", None) is None:
        return False
    if view._parent is not None:
        view._parent.removeView(view)
    return True


register({Root._path: Root})
