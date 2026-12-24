import _ayu
from _ayu_java import phantom

BaseFragment = phantom("org.telegram.ui.ActionBar.BaseFragment")
Theme = phantom("org.telegram.ui.ActionBar.Theme")


def _show(text, subtitle="", icon=None, button=None, action=None, closed=None, duration=0):
    from _ayu_ui import show_bulletin
    show_bulletin(text, subtitle, icon, button, action, duration, closed)


def _string(name, fallback):
    try:
        return phantom("org.telegram.messenger.LocaleController").getString(name) or fallback
    except Exception:
        return fallback


class BulletinHelper:
    DURATION_SHORT = 1500
    DURATION_LONG = 2750
    DURATION_PROLONG = 5000

    @classmethod
    def show_info(cls, message, fragment=None):
        _show(message, icon="info")

    @classmethod
    def show_error(cls, message, fragment=None):
        _show(message, icon="error")

    @classmethod
    def show_success(cls, message, fragment=None):
        _show(message, icon="contact_check")

    @classmethod
    def show_simple(cls, text, icon_res_id=0, fragment=None):
        _show(text, icon=icon_res_id)

    @classmethod
    def show_two_line(cls, title, subtitle="", icon_res_id=0, fragment=None):
        _show(title, subtitle or "", icon_res_id)

    @classmethod
    def show_with_button(cls, text, icon_res_id=0, button_text="", on_click=None, fragment=None, duration=5000):
        if on_click is None:
            _show(text, icon=icon_res_id, duration=duration)
            return
        _show(text, icon=icon_res_id, button=button_text or "OK", action=on_click, duration=duration)

    @classmethod
    def show_undo(cls, text, on_undo=None, on_action=None, subtitle=None, fragment=None):
        if on_undo is None:
            _show(text, subtitle or "", icon="undo")
            if on_action is not None:
                _ayu.later(on_action, cls.DURATION_PROLONG)
            return
        _show(text, subtitle or "", "undo", _string("Undo", "Undo"), on_undo, on_action, cls.DURATION_PROLONG)

    @classmethod
    def show_copied_to_clipboard(cls, message=None, fragment=None):
        _show(message or _string("TextCopied", "Copied to clipboard"), icon="copy")

    @classmethod
    def show_link_copied(cls, is_private_link_info=False, fragment=None):
        _show(_string("LinkCopied", "Link copied to clipboard"), icon="voip_invite")

    @classmethod
    def show_file_saved_to_gallery(cls, is_video=False, amount=1, fragment=None):
        _show(_string("VideoSavedHint" if is_video else "PhotoSavedHint", "Saved to gallery"), icon="ic_save_to_gallery")

    @classmethod
    def show_file_saved_to_downloads(cls, file_type_enum_name=None, amount=1, fragment=None):
        _show(_string("FileSavedHint", "Saved to downloads"), icon="ic_download")

    @classmethod
    def show_error_with_retry(cls, message, on_retry=None, fragment=None):
        if on_retry is None:
            cls.show_error(message, fragment)
            return
        _show(message, icon="error", button=_string("Retry", "Retry"), action=on_retry, duration=cls.DURATION_PROLONG)
