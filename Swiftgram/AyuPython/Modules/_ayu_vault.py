import re
import _ayu
import _ayu_system
import _ayu_tg
import _ayu_tl

LIFE = 3.0
MOST = 2000
ROOMS = 40
SHARE = 100
SCHEMA = """
CREATE TABLE messages_holes(uid INTEGER, start INTEGER, end INTEGER, PRIMARY KEY(uid, start));
CREATE TABLE media_holes_v2(uid INTEGER, type INTEGER, start INTEGER, end INTEGER, PRIMARY KEY(uid, type, start));
CREATE TABLE scheduled_messages_v2(mid INTEGER, uid INTEGER, send_state INTEGER, date INTEGER, data BLOB, ttl INTEGER, replydata BLOB, reply_to_message_id INTEGER, PRIMARY KEY(mid, uid));
CREATE TABLE messages_v2(mid INTEGER, uid INTEGER, read_state INTEGER, send_state INTEGER, date INTEGER, data BLOB, out INTEGER, ttl INTEGER, media INTEGER, replydata BLOB, imp INTEGER, mention INTEGER, forwards INTEGER, replies_data BLOB, thread_reply_id INTEGER, is_channel INTEGER, reply_to_message_id INTEGER, custom_params BLOB, group_id INTEGER, reply_to_story_id INTEGER, PRIMARY KEY(mid, uid));
CREATE TABLE download_queue(uid INTEGER, type INTEGER, date INTEGER, data BLOB, parent TEXT, PRIMARY KEY(uid, type));
CREATE TABLE dialogs(did INTEGER PRIMARY KEY, date INTEGER, unread_count INTEGER, last_mid INTEGER, inbox_max INTEGER, outbox_max INTEGER, last_mid_i INTEGER, unread_count_i INTEGER, pts INTEGER, date_i INTEGER, pinned INTEGER, flags INTEGER, folder_id INTEGER, data BLOB, unread_reactions INTEGER, last_mid_group INTEGER, ttl_period INTEGER);
CREATE TABLE randoms_v2(random_id INTEGER, mid INTEGER, uid INTEGER, PRIMARY KEY(random_id, mid, uid));
CREATE TABLE params(id INTEGER PRIMARY KEY, seq INTEGER, pts INTEGER, date INTEGER, qts INTEGER, lsv INTEGER, sg INTEGER, pbytes BLOB);
CREATE TABLE media_v4(mid INTEGER, uid INTEGER, date INTEGER, type INTEGER, data BLOB, PRIMARY KEY(mid, uid, type));
CREATE TABLE media_counts_v2(uid INTEGER, type INTEGER, count INTEGER, old INTEGER, PRIMARY KEY(uid, type));
CREATE TABLE bot_keyboard(uid INTEGER PRIMARY KEY, mid INTEGER, info BLOB);
CREATE TABLE chat_settings_v2(uid INTEGER PRIMARY KEY, info BLOB, pinned INTEGER, online INTEGER, inviter INTEGER, links INTEGER);
CREATE TABLE user_settings(uid INTEGER PRIMARY KEY, info BLOB, pinned INTEGER);
CREATE TABLE chat_pinned_v2(uid INTEGER, mid INTEGER, data BLOB, PRIMARY KEY(uid, mid));
CREATE TABLE chat_hints(did INTEGER, type INTEGER, rating REAL, date INTEGER, PRIMARY KEY(did, type));
CREATE TABLE botcache(id TEXT PRIMARY KEY, date INTEGER, data BLOB);
CREATE TABLE users_data(uid INTEGER PRIMARY KEY, about TEXT);
CREATE TABLE users(uid INTEGER PRIMARY KEY, name TEXT, status INTEGER, data BLOB);
CREATE TABLE chats(uid INTEGER PRIMARY KEY, name TEXT, data BLOB);
CREATE TABLE enc_chats(uid INTEGER PRIMARY KEY, user INTEGER, name TEXT, data BLOB, g BLOB, authkey BLOB, ttl INTEGER, layer INTEGER, seq_in INTEGER, seq_out INTEGER, use_count INTEGER, exchange_id INTEGER, key_date INTEGER, fprint INTEGER, fauthkey BLOB, khash BLOB, in_seq_no INTEGER, admin_id INTEGER, mtproto_seq INTEGER);
CREATE TABLE channel_users_v2(did INTEGER, uid INTEGER, date INTEGER, data BLOB, PRIMARY KEY(did, uid));
CREATE TABLE channel_admins_v3(did INTEGER, uid INTEGER, data BLOB, PRIMARY KEY(did, uid));
CREATE TABLE contacts(uid INTEGER PRIMARY KEY, mutual INTEGER);
CREATE TABLE dialog_settings(did INTEGER PRIMARY KEY, flags INTEGER);
CREATE TABLE dialog_photos(uid INTEGER, id INTEGER, num INTEGER, data BLOB, PRIMARY KEY(uid, id));
CREATE TABLE sent_files_v2(uid TEXT, type INTEGER, data BLOB, parent TEXT, PRIMARY KEY(uid, type));
CREATE TABLE search_recent(did INTEGER PRIMARY KEY, date INTEGER);
CREATE TABLE keyvalue(id TEXT PRIMARY KEY, value TEXT);
CREATE TABLE stickers_v2(id INTEGER PRIMARY KEY, data BLOB, date INTEGER, hash INTEGER);
CREATE TABLE web_recent_v3(id TEXT, type INTEGER, image_url TEXT, thumb_url TEXT, local_url TEXT, width INTEGER, height INTEGER, size INTEGER, date INTEGER, document BLOB, PRIMARY KEY(id, type));
CREATE TABLE topics(did INTEGER, topic_id INTEGER, data BLOB, top_message INTEGER, topic_message BLOB, unread_count INTEGER, max_read_id INTEGER, unread_mentions INTEGER, unread_reactions INTEGER, read_outbox INTEGER, pinned INTEGER, total_messages_count INTEGER, hidden INTEGER, edit_date INTEGER, PRIMARY KEY(did, topic_id));
INSERT INTO params VALUES(1, 0, 0, 0, 0, 0, 0, NULL);
"""
_PEERS = re.compile(r"\b(?:uid|did)\s*(?:==?|\bIN\b)\s*(\([^()]*\)|-?\d+|\?)", re.I)
_LIMIT = re.compile(r"\bLIMIT\s+(\d+)(?:\s*(?:,|OFFSET)\s*(\d+))?", re.I)
number = _ayu_tg.number


def _whole(value, name, default=0):
    return number(getattr(value, name, default) or default, default)


def wanted(sql, values):
    spots = [match.start() for match in re.finditer(r"\?", sql)]
    found = []
    for match in _PEERS.finditer(sql):
        for item in re.finditer(r"\?|-?\d+", match.group(1)):
            if item.group() != "?":
                found.append(int(item.group()))
                continue
            index = spots.index(match.start(1) + item.start())
            if index < len(values):
                found.append(number(values[index]))
    return [item for item in dict.fromkeys(found) if item]


class StorageDatabase(_ayu_system.TelegramDatabase):
    def __init__(self):
        super().__init__()
        self._base.executescript(SCHEMA)
        self._fed = {}

    def _run(self, sql, args=None):
        text = str(sql)
        if text.lstrip()[:6].upper().split(" ")[0] in ("SELECT", "WITH"):
            with self._guard:
                self._feed(text, list(_ayu_system.real(args) or ()))
        else:
            _ayu.unsupported("MessagesStorage.getDatabase.executeFast")
        return super()._run(sql, args)

    def _feed(self, sql, values):
        names = {name for name in ("messages_v2", "dialogs", "users", "chats", "contacts") if re.search(r"\b" + name + r"\b", sql, re.I)}
        if not names:
            return
        ids = wanted(sql, values)
        if "dialogs" in names:
            self._dialogs()
        if "contacts" in names:
            self._contacts()
        if "users" in names:
            self._people("users", [_ayu_tg.user_of(item) for item in ids] if ids and "messages_v2" not in names and "dialogs" not in names else None)
        if "chats" in names:
            self._people("chats", [_ayu_tg.chat_of(item) for item in ids] if ids and "messages_v2" not in names and "dialogs" not in names else None)
        if "messages_v2" in names:
            limits = [int(match.group(1)) + int(match.group(2) or 0) for match in _LIMIT.finditer(sql)]
            if ids:
                for item in ids[:ROOMS]:
                    self._messages(item, max(200, min(MOST, max(limits))) if limits else MOST)
            else:
                for dialog in self._listed()[:ROOMS]:
                    self._messages(_whole(dialog, "id"), SHARE)

    def _stale(self, key, weight=1):
        moment, known = self._fed.get(key, (-LIFE, 0))
        if _ayu.clock() - moment < LIFE and known >= weight:
            return False
        self._fed[key] = _ayu.clock(), weight
        return True

    def _listed(self):
        if self._stale("list"):
            self._known = _ayu_tg.MessagesController.getInstance().getDialogs(0)
        return self._known

    def _dialogs(self):
        if not self._stale("dialogs"):
            return
        rows = []
        for item in self._listed():
            rows.append((_whole(item, "id"), _whole(item, "last_message_date"), _whole(item, "unread_count"), _whole(item, "top_message"), _whole(item, "read_inbox_max_id"), _whole(item, "read_outbox_max_id"), 0, _whole(item, "unread_mentions_count"), _whole(item, "pts"), 0, _whole(item, "pinnedNum") or int(bool(getattr(item, "pinned", False))), int(bool(getattr(item, "unread_mark", False))), _whole(item, "folder_id"), None, _whole(item, "unread_reactions_count"), 0, _whole(item, "ttl_period")))
        self._base.execute("DELETE FROM dialogs")
        self._base.executemany("INSERT OR REPLACE INTO dialogs VALUES(" + ", ".join("?" * 17) + ")", rows)

    def _contacts(self):
        if self._stale("contacts"):
            self._base.execute("DELETE FROM contacts")
            self._base.executemany("INSERT OR REPLACE INTO contacts VALUES(?, ?)", [(_whole(item, "user_id"), int(bool(item.mutual))) for item in _ayu_tg.ContactsController.getInstance().contacts])

    def _people(self, table, found):
        if found is None:
            if not self._stale(table):
                return
            if table == "users":
                found = list(_ayu_tl.native_objects("tg.contacts")) + [_ayu_tg.user_of(item.id) for item in self._listed() if _whole(item, "id") > 0] + list(_ayu_tg._users.values())
            else:
                found = [_ayu_tg.chat_of(item.id) for item in self._listed() if _whole(item, "id") < 0] + list(_ayu_tg._chats.values())
        for item in found:
            if item is None:
                continue
            if table == "users":
                status = getattr(item, "status", None)
                names = " ".join(str(part) for part in (getattr(item, "first_name", ""), getattr(item, "last_name", "")) if part)
                title = names + (";;;" + str(item.username) if getattr(item, "username", None) else "")
                self._base.execute("INSERT OR REPLACE INTO users VALUES(?, ?, ?, ?)", (_whole(item, "id"), title.lower(), _whole(status, "expires"), _ayu_tl.serialize(item)))
            else:
                self._base.execute("INSERT OR REPLACE INTO chats VALUES(?, ?, ?)", (_whole(item, "id"), str(getattr(item, "title", "") or "").lower(), _ayu_tl.serialize(item)))

    def _messages(self, dialog_id, limit):
        if not dialog_id or not self._stale(("messages", dialog_id), limit):
            return
        rows = []
        dialog = _ayu_tl.native_object("tg.dialog", str(dialog_id))
        seen = [_whole(dialog, "read_inbox_max_id"), _whole(dialog, "read_outbox_max_id")]
        for item in _ayu_tl.native_objects("tg.history", str(dialog_id), {"limit": limit}):
            answer = getattr(item, "reply_to", None)
            unread = dialog is not None and _whole(item, "id") > seen[bool(getattr(item, "out", False))]
            state = (0 if unread else 1) | (0 if getattr(item, "media_unread", False) else 2)
            rows.append((_whole(item, "id"), dialog_id, state, 0, _whole(item, "date"), _ayu_tl.serialize(item), int(bool(getattr(item, "out", False))), 0, -1, None, 0, int(bool(getattr(item, "mentioned", False))), _whole(item, "forwards"), None, 0, 0, _whole(answer, "reply_to_msg_id"), None, _whole(item, "grouped_id"), _whole(answer, "story_id")))
        self._base.execute("DELETE FROM messages_v2 WHERE uid = ?", (dialog_id,))
        self._base.executemany("INSERT OR REPLACE INTO messages_v2 VALUES(" + ", ".join("?" * 20) + ")", rows)


def database():
    state = _ayu.current().state
    found = state.get("vault")
    if found is None or not found.isOpen():
        found = state["vault"] = StorageDatabase()
    return found
