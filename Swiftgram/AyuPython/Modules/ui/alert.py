import weakref
import _ayu
import _ayu_java
from _ayu_java import notify, is_phantom, phantom

Context = phantom("android.content.Context")
DialogInterface = phantom("android.content.DialogInterface")
Drawable = phantom("android.graphics.drawable.Drawable")
View = phantom("android.view.View")


class _Listener(_ayu_java.JavaObject):
    def __init__(self, py_callable, builder_instance=None):
        self.callable = py_callable
        self.builder = builder_instance

    def _call(self, dialog, *args):
        if self.callable is not None:
            return self.callable(self.builder or dialog, *args)


class _ButtonClickListenerProxy(_Listener):
    _path = "org.telegram.ui.ActionBar.AlertDialog.OnButtonClickListener"

    def onClick(self, dialog_java_instance, which):
        return self._call(dialog_java_instance, which)


class _ItemsClickListenerProxy(_ButtonClickListenerProxy):
    _path = "android.content.DialogInterface.OnClickListener"


class _DismissListenerProxy(_Listener):
    _path = "android.content.DialogInterface.OnDismissListener"

    def onDismiss(self, dialog_java_instance):
        return self._call(dialog_java_instance)


class _CancelListenerProxy(_Listener):
    _path = "android.content.DialogInterface.OnCancelListener"

    def onCancel(self, dialog_java_instance):
        return self._call(dialog_java_instance)


class _PreDismissListenerProxy(_DismissListenerProxy):
    def __init__(self, builder_instance):
        super().__init__(None, builder_instance)


class _Weak:
    def __init__(self, obj):
        self.ref = weakref.ref(obj)


class _JavaRef:
    def __set_name__(self, owner, name):
        self.name = "_ref_" + name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        value = obj.__dict__.get(self.name)
        return value.ref() if isinstance(value, _Weak) else value

    def __set__(self, obj, value):
        obj.__dict__[self.name] = value

    def make_weak(self, obj):
        value = obj.__dict__.get(self.name)
        if value is not None and not isinstance(value, _Weak):
            obj.__dict__[self.name] = _Weak(value)


class AlertDialogBuilder:
    ALERT_TYPE_MESSAGE = 0
    ALERT_TYPE_SPINNER_DETAIL = 1
    ALERT_TYPE_LOADING = 2
    ALERT_TYPE_SPINNER = 3
    BUTTON_POSITIVE = -1
    BUTTON_NEGATIVE = -2
    BUTTON_NEUTRAL = -3

    def __init__(self, context=None, progress_style=0, resources_provider=None):
        self.context = context
        self.progress_style = progress_style if isinstance(progress_style, int) else 0
        self.title = ""
        self.message = ""
        self.spans = None
        self.buttons = []
        self.items = None
        self.items_listener = None
        self.icons = []
        self.red = set()
        self.colors = {}
        self.cancelable = True
        self.outside = True
        self.on_dismiss = None
        self.on_cancel = None
        self.on_back = None
        self.showing = False
        self.view = None
        self.height = -2
        self.top = None
        self.progress = None
        self.sheet = False
        self.revision = 0
        self._handles = {}
        self._surface = None

    def get_context(self):
        return self.context

    def get_dialog(self):
        return self

    def set_title(self, title):
        from _ayu_ui import text_out
        self.title = text_out(title)[0]
        self._update({"title": self.title})
        return self

    def set_message(self, message):
        from _ayu_ui import text_out
        self.message, self.spans = text_out(message)
        self._update({"text": self.message, "spans": self.spans})
        return self

    def set_message_text_view_clickable(self, clickable=True):
        return self

    def _button(self, which, text, listener):
        from _ayu_ui import text_out
        self.buttons = [b for b in self.buttons if b[0] != which]
        self.buttons.append((which, text_out(text)[0], listener))
        self._refresh_buttons()
        return self

    def set_positive_button(self, text, listener=None):
        return self._button(self.BUTTON_POSITIVE, text, listener)

    def set_negative_button(self, text, listener=None):
        return self._button(self.BUTTON_NEGATIVE, text, listener)

    def set_neutral_button(self, text, listener=None):
        return self._button(self.BUTTON_NEUTRAL, text, listener)

    def make_button_red(self, button_type):
        self.red.add(button_type)
        self._refresh_buttons()
        return self

    def set_on_back_button_listener(self, listener=None):
        self.on_back = listener
        return self

    def set_view(self, view, height=-2):
        self.view = view
        self.height = height if isinstance(height, int) else -2
        return self

    def set_items(self, items, listener=None, icons=None):
        from _ayu_ui import text_out
        self.items = []
        for item in items or []:
            if len(self.items) == 96:
                break
            self.items.append(text_out(item)[0][:120])
        self.items_listener = listener
        self.icons = list(icons or [])
        return self

    def set_on_dismiss_listener(self, listener=None):
        self.on_dismiss = listener
        return self

    def set_on_cancel_listener(self, listener=None):
        self.on_cancel = listener
        return self

    def set_cancelable(self, cancelable):
        self.cancelable = bool(cancelable)
        self._update({"cancel": self.cancelable})
        return self

    def set_canceled_on_touch_outside(self, cancel):
        self.outside = bool(cancel)
        self._update({"outside": self.outside})
        return self

    def set_top_image(self, res_id=None, background_color=0):
        self.top = (res_id, background_color)
        return self

    def set_top_drawable(self, drawable=None, background_color=0):
        self.top = (drawable, background_color)
        return self

    def set_top_animation(self, res_id=None, size=0, auto_repeat=False, background_color=0, layer_colors=None):
        self.top = (res_id, background_color)
        return self

    def set_top_animation_is_new(self, is_new=True):
        return self

    def set_dim_enabled(self, enabled=True):
        return self

    def set_dialog_button_color_key(self, theme_key=None):
        self.colors["key"] = theme_key
        return self

    def set_blurred_background(self, blur=True, blur_behind_if_possible=True):
        return self

    def set_progress(self, progress):
        self.progress = max(0, min(100, int(progress or 0)))
        self._update({"progress": self.progress})
        return self

    def get_button(self, button_type):
        if not any(button[0] == button_type for button in self.buttons):
            return None
        if button_type not in self._handles:
            self._handles[button_type] = _button_handle(self, button_type)
        return self._handles[button_type]

    def create(self):
        return self

    def is_showing(self):
        return self.showing

    def dismiss(self):
        if not self.showing:
            return
        self.showing = False
        self.revision += 1
        if self._surface is not None:
            surface, self._surface = self._surface, None
            surface._close()
        notify(self.on_dismiss, "onDismiss", self)

    def show(self):
        if self.showing:
            return self
        self.showing = True
        from _ayu_ui import supported
        if supported():
            self._show_native()
        elif self.progress_style != self.ALERT_TYPE_MESSAGE:
            if self.title or self.message:
                _ayu.call_quiet("ui.toast", self.title or self.message)
        else:
            self._present(0)
        shown = getattr(self, "on_show", None)
        if shown is not None and not is_phantom(shown):
            _ayu.later(notify, 0, shown, "onShow", self)
        return self

    def _describe_buttons(self):
        from _ayu_ui import Theme
        order = {self.BUTTON_POSITIVE: 0, self.BUTTON_NEUTRAL: 1, self.BUTTON_NEGATIVE: 2}
        out = []
        for which, text, listener in sorted(self.buttons, key=lambda b: order.get(b[0], 3)):
            item = {"id": which, "text": text}
            handle = self._handles.get(which)
            if handle is not None:
                item["text"] = handle.text or text
                item["enabled"] = handle.enabled
                item["hidden"] = not handle.visible
                color = handle._props.get("textColor")
                if color is not None:
                    item["color"] = color
            if which in self.red:
                item["red"] = True
            elif self.colors.get("key") is not None and which == self.BUTTON_POSITIVE:
                item["color"] = Theme.getColor(self.colors["key"])
            out.append(item)
        return out

    def _refresh_buttons(self):
        if self.__dict__.get("_surface") is not None:
            self._update({"buttons": self._describe_buttons()})

    def _update(self, values):
        surface = self.__dict__.get("_surface")
        if surface is not None:
            values["surface"] = surface._surface_id
            _ayu.call_quiet("ui.update", values)

    def _show_native(self):
        from _ayu_ui import Surface, View, image_out, points
        owner = self

        class Card(Surface):
            def _surface_event(self, name, data):
                owner._native_event(name, data)
        surface = Card()
        options = {"title": self.title, "text": self.message, "spans": self.spans, "buttons": self._describe_buttons(), "cancel": self.cancelable, "outside": self.outside}
        if self.items is not None:
            options["items"] = [{"text": item, "icon": image_out(self.icons[index]) if index < len(self.icons) and self.icons[index] else None} for index, item in enumerate(self.items)]
        if self.progress_style != self.ALERT_TYPE_MESSAGE:
            options["style"] = "loading" if self.progress_style == self.ALERT_TYPE_LOADING else "spinner"
            options["progress"] = self.progress
        elif self.sheet:
            options["style"] = "sheet"
        if self.top is not None:
            image = image_out(self.top[0])
            if image:
                options["top"] = {"image": image, "color": self.top[1] if isinstance(self.top[1], int) else 0}
        view = self.view if isinstance(self.view, View) else None
        if view is not None and self.height not in (-2, -1, 0):
            options["height"] = points(self.height * 3)
        self._surface = surface
        surface._present(options, view)

    def _native_event(self, name, data):
        if not self.showing:
            return
        if name == "button":
            which = int(data.get("id") or 0)
            handle = self._handles.get(which)
            if handle is not None and handle.click is not None:
                handle.performClick()
                return
            listener = next((button[2] for button in self.buttons if button[0] == which), None)
            notify(listener, "onClick", self, which)
            self.dismiss()
        elif name == "item":
            notify(self.items_listener, "onClick", self, int(data.get("index") or 0))
            self.dismiss()
        elif name in ("dismiss", "back"):
            if self._surface is not None:
                surface, self._surface = self._surface, None
                surface._forget()
            if self.on_back is not None and name == "back":
                notify(self.on_back, "onClick", self, self.BUTTON_NEGATIVE)
            notify(self.on_cancel, "onCancel", self)
            self.showing = False
            self.revision += 1
            notify(self.on_dismiss, "onDismiss", self)

    def _present(self, page):
        from _ayu_ui import Dialog, EditText, Toggle, rows
        self.revision += 1
        revision = self.revision
        adapted = self.view is not None or isinstance(self, Dialog)
        text = [self.message[:4000]]
        entries = []
        if self.view is not None:
            converted = rows(self.view)
            if not converted:
                _ayu.log("warn", "No supported controls in this Android view")
            for label, item in converted:
                if item is None:
                    text.append(label)
                else:
                    entries.append((label, "view", item))
        for index, item in enumerate(self.items or []):
            entries.append((item, "item", index))
        order = {self.BUTTON_POSITIVE: 0, self.BUTTON_NEUTRAL: 1, self.BUTTON_NEGATIVE: 2}
        buttons = [(label, "button", (which, listener)) for which, label, listener in sorted(self.buttons[:3], key=lambda b: order.get(b[0], 3))]
        if not buttons and (not entries or any(e[1] == "view" and isinstance(e[2], (EditText, Toggle)) for e in entries)):
            buttons.append(("OK", "button", (self.BUTTON_POSITIVE, None)))
        limit = (6 if adapted else 10) - len(buttons)
        page = min(max(0, page), max(0, (len(entries) - 1) // limit))
        actions = entries[page * limit:(page + 1) * limit]
        if page:
            actions.append(("\u2039", "page", page - 1))
        if len(entries) > (page + 1) * limit:
            actions.append(("\u203a", "page", page + 1))
        actions.extend(buttons)
        reds = [i for i, a in enumerate(actions) if a[1] == "button" and a[2][0] in self.red]

        def active():
            return self.showing and self.revision == revision

        def done(value, error=None):
            if not active():
                return
            if error:
                _ayu.log("warn", error)
                self.dismiss()
                return
            index = value if isinstance(value, int) else -1
            if not 0 <= index < len(actions):
                notify(self.on_cancel, "onCancel", self)
                self.dismiss()
                return
            label, kind, target = actions[index]
            if kind == "page":
                self._present(target)
                return
            if kind == "view":
                if isinstance(target, EditText):
                    def edited(result, failure=None):
                        if not active():
                            return
                        if failure:
                            _ayu.log("warn", failure)
                            self.dismiss()
                            return
                        if result is not None:
                            target.setText(result)
                        self._present(page)
                    _ayu.call_async("ui.androidPrompt", [label, {"value": target.text, "placeholder": target.hint}], edited)
                    return
                target.performClick()
                if isinstance(target, Toggle) and active():
                    self._present(page)
                    return
            elif kind == "item":
                notify(self.items_listener, "onClick", self, target)
            elif kind == "button":
                notify(target[1], "onClick", self, target[0])
            if active():
                self.dismiss()
        options = {"title": self.title[:160], "text": "\n".join(t for t in text if t)[:4000], "buttons": [a[0][:120] for a in actions], "destructive": reds, "cancel": self.cancelable}
        _ayu.call_async("ui.androidDialog" if adapted else "ui.dialog", [options], done)


def _button_handle(owner, which):
    from _ayu_ui import TextView

    class Handle(TextView):
        def _set(self, name, value):
            if value is None:
                self._props.pop(name, None)
            else:
                self._props[name] = value
            owner._refresh_buttons()

    handle = Handle(None)
    label = next((button[1] for button in owner.buttons if button[0] == which), "")
    handle._text = label
    handle._props["text"] = label
    return handle
