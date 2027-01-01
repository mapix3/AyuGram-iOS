import _ayu


def _space(plugin_id):
    mine = _ayu.current()
    if not plugin_id or str(plugin_id) == mine.id:
        return mine
    if mine.id:
        _ayu.log("warn", "Settings of " + str(plugin_id) + " belong to another plugin")
        return None
    found = _ayu.spaces.get(str(plugin_id))
    if found is None:
        _ayu.log("warn", "Settings of " + str(plugin_id) + " are not available while it is off")
    return found


def init(plugins_dir_path=None, all_shared_prefs=None):
    pass


def get_setting(plugin_id, key, default=None):
    space = _space(plugin_id)
    if space is None:
        return default
    with _ayu.using(space):
        return _ayu.setting(key, default)


def set_setting(plugin_id, key, value):
    space = _space(plugin_id)
    if space is not None:
        with _ayu.using(space):
            _ayu.set_setting(key, value)


def get_all_settings(plugin_id):
    space = _space(plugin_id)
    if space is None:
        return {}
    with _ayu.using(space):
        return _ayu.all_settings()


def set_all_settings(plugin_id, settings):
    clear_settings(plugin_id)
    for key, value in dict(settings or {}).items():
        set_setting(plugin_id, key, value)


def clear_settings(plugin_id):
    space = _space(plugin_id)
    if space is None:
        return
    with _ayu.using(space):
        for key in _ayu.call_quiet("kv.keys", "s:") or []:
            _ayu.call_quiet("kv.remove", key)
