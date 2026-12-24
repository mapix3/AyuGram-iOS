import time
import _ayu
import _ayu_ui as ui
from _ayu_java import ArrayList, JavaObject, build, hooked, implements, notify, phantom, real, register

LIMIT = 40
BURST = 20.0
RATE = 4.0
LOOKS = ("red", "icon", "iconTint", "iconBackground", "value", "subtitle", "textColor", "valueColor", "subtitleColor")
MAIN = ("phoneRow", "usernameRow", "userInfoRow", "channelInfoRow", "birthdayRow", "bizHoursRow", "bizLocationRow", "noteRow")
SPARE = tuple("ayu" + str(index) + "Row" for index in range(48))
FIELDS = tuple("""
setAvatarRow setAvatarSectionRow numberSectionRow numberRow setUsernameRow bioRow phoneSuggestionSectionRow graceSuggestionRow
graceSuggestionSectionRow phoneSuggestionRow passwordSuggestionSectionRow passwordSuggestionRow settingsSectionRow settingsSectionRow2
notificationRow languageRow privacyRow dataRow chatRow filtersRow stickersRow liteModeRow devicesRow devicesSectionRow helpHeaderRow
questionRow faqRow policyRow helpSectionCell debugHeaderRow sendLogsRow sendLastLogsRow clearLogsRow switchBackendRow versionRow emptyRow
bottomPaddingRow infoHeaderRow phoneRow locationRow userInfoRow channelInfoRow usernameRow notificationsDividerRow notificationsRow
bizHoursRow bizLocationRow notificationsSimpleRow infoStartRow infoEndRow infoSectionRow affiliateRow infoAffiliateRow sendMessageRow
reportRow reportReactionRow reportDividerRow addToContactsRow addToGroupButtonRow addToGroupInfoRow premiumRow starsRow tonRow businessRow
premiumGiftingRow premiumSectionsRow botAppRow botPermissionsHeader botPermissionLocation botPermissionEmojiStatus botPermissionBiometry
botPermissionsDivider settingsTimerRow settingsKeyRow secretSettingsSectionRow membersHeaderRow membersStartRow membersEndRow addMemberRow
subscribersRow subscribersRequestsRow administratorsRow settingsRow botStarsBalanceRow botTonBalanceRow channelBalanceRow
channelBalanceSectionRow balanceDividerRow blockedUsersRow membersSectionRow sharedMediaRow unblockRow joinRow lastSectionRow noteRow
birthdayRow channelRow channelDividerRow
""".split())


class Base:
    def __init__(self, role, section, key="", title="", field=None):
        self.role = role
        self.section = section
        self.key = key
        self.title = title
        self.field = field


class Own:
    def __init__(self, view):
        self.view = view
        kind = getattr(view, "_kind", "")
        words = view._props.get("text") if kind == "info" else None
        self.role = "shadow" if kind == "shadow" or (kind == "info" and not words) else "info" if kind == "info" else "row"


class Card:
    def __init__(self, place, anchor, parts):
        self.place = place
        self.anchor = anchor
        self.parts = parts


def _segments(items):
    out = [[[], None, False]]
    for item in items:
        if item.role == "row":
            if out[-1][2]:
                out.append([[], None, False])
            out[-1][0].append(item.view)
        elif item.role == "info":
            if out[-1][2]:
                out.append([[], None, False])
            out[-1][1:] = [item.view, True]
        elif out[-1][2]:
            out.append([[], None, True])
        else:
            out[-1][2] = True
    return out


def _parts(segment):
    return ([(segment[0], False)] if segment[0] else []) + ([([segment[1]], True)] if segment[1] is not None else [])


def arrange(sequence):
    native = {}
    for item in sequence:
        if isinstance(item, Base) and item.role == "native":
            native.setdefault(item.section, []).append(item.key)
    cards = []

    def lay(place, anchor, parts):
        if parts:
            cards.append(Card(place, anchor, parts))

    def below(section, parts):
        known = [item for item in native if section is not None and item <= section]
        if known:
            lay("below", native[max(known)][-1], parts)
        else:
            lay("start", "", parts)
    index = 0
    while index < len(sequence):
        if isinstance(sequence[index], Base):
            index += 1
            continue
        start = index
        while index < len(sequence) and isinstance(sequence[index], Own):
            index += 1
        before = sequence[start - 1] if start else None
        after = sequence[index] if index < len(sequence) else None
        segments = _segments(sequence[start:index])
        inside = before is not None and before.role != "shadow"
        leads = after is not None and after.role != "shadow"
        if inside and leads and before.section == after.section:
            views = [view for rows, note, closed in segments for view in rows + ([note] if note is not None else [])]
            earlier = [item.key for item in sequence[:start] if isinstance(item, Base) and item.role == "native" and item.section == before.section]
            later = [item.key for item in sequence[index:] if isinstance(item, Base) and item.role == "native" and item.section == before.section]
            if earlier:
                lay("after", earlier[-1], [(views, False)] if views else [])
            elif later:
                lay("before", later[0], [(views, False)] if views else [])
            else:
                below(before.section, [(views, False)] if views else [])
            continue
        if inside:
            first = segments.pop(0)
            if before.section in native:
                lay("after", native[before.section][-1], _parts(first))
            else:
                below(before.section, _parts(first))
        last = segments.pop() if segments and leads and not segments[-1][2] else None
        for segment in segments:
            below(before.section if before is not None else None, _parts(segment))
        if last is not None:
            if after.section in native:
                lay("before", native[after.section][0], _parts(last))
            else:
                below(before.section if before is not None else None, _parts(last))
    return cards


class Part(ui.Inline):
    def __init__(self, board, views):
        self.__dict__["board"] = board
        box = self.__dict__["box"] = ui.LinearLayout(None)
        box.setOrientation(1)
        self.fill(views)
        super().__init__(box)

    def fill(self, views):
        box = self.box
        if len(box._children) != len(views) or any(one is not other for one, other in zip(box._children, views)):
            box.removeAllViews()
            for view in views:
                if view._parent is not None:
                    view._parent.removeView(view)
                known = view._params
                params = ui.LayoutParams(-1, known.height if known is not None and known.height > 0 else -2)
                if known is not None:
                    params.setMargins(known.leftMargin, known.topMargin, known.rightMargin, known.bottomMargin)
                box.addView(view, params)
        for index, view in enumerate(views):
            if view._kind == "cell":
                view._set("divider", index < len(views) - 1)

    def _surface_event(self, name, data):
        if name == "dismiss":
            self.board.refuse(self)


class Board:
    def __init__(self, scene):
        self.scene = scene
        self.source = SOURCES[scene.kind](self)
        self.parts = {}
        self.shape = ()
        self.planned = False
        self.refused = False
        self.closed = False
        self.fuel = BURST
        self.clock = time.monotonic()

    def plan(self, whole=True):
        if whole:
            self.source.stale = True
        if not self.planned and not self.closed and self.scene.kind in self.scene.stages.wanted:
            self.planned = True
            now = time.monotonic()
            self.fuel = min(BURST, self.fuel + (now - self.clock) * RATE)
            self.clock = now
            wait = max(0.0, (1.0 - self.fuel) / RATE)
            self.fuel -= 1.0
            _ayu.later(self.refresh, wait * 1000.0)

    def refresh(self):
        self.planned = False
        if self.closed or self.refused or not self.scene.shown or not self.source.ready():
            return
        sequence = _ayu.guard(self.source.collect)
        if sequence is None:
            return
        own = [item for item in sequence if isinstance(item, Own)]
        if len(own) > LIMIT:
            _ayu.log("warn", "Only the first " + str(LIMIT) + " rows of the plugin are shown in this Telegram list")
            spare = {id(item) for item in own[LIMIT:]}
            sequence = [item for item in sequence if id(item) not in spare]
        self.publish(arrange(sequence))

    def publish(self, cards):
        parts, out, counts = {}, [], {}
        for card in cards:
            listed = []
            for views, plain in card.parts:
                spot = (card.place, card.anchor, plain)
                counts[spot] = counts.get(spot, 0) + 1
                key = spot + (counts[spot],)
                part = self.parts.get(key)
                entry = {"plain": plain}
                if part is None:
                    part = Part(self, views)
                    entry["view"] = part.tree
                else:
                    part.fill(views)
                parts[key] = part
                entry["surface"] = part.identifier
                listed.append(entry)
            out.append({"anchor": card.anchor, "place": card.place, "parts": listed})
        gone = [part for key, part in self.parts.items() if key not in parts]
        self.parts = parts
        for part in gone:
            part.release()
        shape = tuple((card["anchor"], card["place"], tuple(part["surface"] for part in card["parts"])) for card in out)
        if shape != self.shape:
            self.shape = shape
            _ayu.call_quiet("ui.rows", {"screen": self.scene.token, "cards": out})

    def refuse(self, part):
        if part in self.parts.values() and not self.refused:
            self.refused = True
            self.drop()
            _ayu.log("warn", "The rows for this Telegram list are not shown: the screen is closed or the plugin has too many of them")

    def drop(self):
        parts, self.parts, self.shape = self.parts, {}, ()
        for part in parts.values():
            part.release()

    def close(self):
        self.closed = True
        self.drop()


def _press(view, action, hold=None):
    listener = view._on.get("click")
    if listener is None or getattr(listener, "_ayu_row", False):
        def pressed(*args):
            action(view)
        pressed._ayu_row = True
        view.setOnClickListener(pressed)
    listener = view._on.get("longClick")
    if hold is not None and (listener is None or getattr(listener, "_ayu_row", False)):
        def held(*args):
            return bool(hold(view))
        held._ayu_row = True
        view.setOnLongClickListener(held)


def _bind(adapter, holder, position):
    view, marks = holder.itemView, []
    props, before = view._props, dict(view._props)
    for name in LOOKS:
        props.pop(name, None)
    props.update(getattr(holder, "_look", None) or {})
    view.__dict__["_changed"] = lambda structure=False: marks.append(int(structure))
    try:
        _ayu.guard(adapter.onBindViewHolder, holder, position)
    finally:
        view.__dict__.pop("_changed", None)
    for name in LOOKS:
        if before.get(name) is not None:
            props.setdefault(name, None)
    if any(marks) or {name: value for name, value in props.items() if value is not None} != {name: value for name, value in before.items() if value is not None}:
        view._changed(max(marks, default=0))


def _empty(view):
    return view._kind == "cell" and not str(view._props.get("text") or view._props.get("value") or view._props.get("subtitle") or "").strip() and not view._children


class Source:
    def __init__(self, board):
        self.board = board
        self.scene = board.scene
        self.fragment = board.scene.fragment
        self.holders = {}
        self.busy = False
        self.stale = True

    def ready(self):
        return "rows" in self.scene.data

    def changed(self, whole=True):
        if not self.busy:
            self.board.plan(whole)

    def held(self, position, kind, counts):
        order = counts[kind] = counts.get(kind, 0) + 1
        holder = self.holders.get((kind, order))
        known = holder is not None
        if not known:
            holder = real(_ayu.guard(self.adapter.onCreateViewHolder, self.scene.rows, kind))
            if holder is None or not isinstance(getattr(holder, "itemView", None), ui.View):
                return None
            holder._look = {name: value for name, value in holder.itemView._props.items() if name in LOOKS and value is not None}
            self.holders[(kind, order)] = holder
        holder._position = position
        holder._type = kind
        if known and isinstance(holder.itemView, ui.View) and holder.itemView._kind == "cell":
            _bind(self.adapter, holder, position)
        else:
            _ayu.guard(self.adapter.onBindViewHolder, holder, position)
        view = holder.itemView
        if not isinstance(view, ui.View) or _empty(view) or view.getVisibility() == 8:
            return None
        item = Own(view)
        if item.role == "row" and view._kind != "header" and _ayu.guard(self.adapter.isEnabled, holder) is not False:
            _press(view, lambda target, one=holder: self.pressed(one, target), (lambda target, one=holder: self.pushed(one, target)) if self.scene.rows._on.get("itemLong") is not None else None)
        self.scene.rows._holders.append(holder)
        return item

    def pressed(self, holder, view):
        listener = self.scene.rows._on.get("item")
        if listener is not None:
            notify(listener, "onItemClick", view, holder._position, 0.0, 0.0)

    def pushed(self, holder, view):
        return notify(self.scene.rows._on.get("itemLong"), "onItemClick", view, holder._position, 0.0, 0.0)


class RowAdapter(ui.Adapter):
    _path = "org.telegram.ui.Components.RecyclerListView.SelectionAdapter"
    _source = None
    _whole = True

    def notifyDataSetChanged(self, *args):
        if self._source is not None:
            self._source.changed(self._whole)

    notifyItemChanged = notifyDataSetChanged
    notifyItemInserted = notifyDataSetChanged
    notifyItemRemoved = notifyDataSetChanged
    notifyItemMoved = notifyDataSetChanged
    notifyItemRangeChanged = notifyDataSetChanged
    notifyItemRangeInserted = notifyDataSetChanged
    notifyItemRangeRemoved = notifyDataSetChanged

    def _own(self, source, fragment):
        self._source = source
        self._list = source.scene.rows
        self.__dict__.update({"this$0": fragment, "mContext": ui.LaunchActivity.instance})
        source.scene.rows._adapter = self
        source.scene.rows.__dict__["adapter"] = self
        return self


def _cell(kind):
    cells = {1: ui.HeaderCell, 2: ui.DetailCell, 3: ui.DetailCell, 5: ui.ShadowCell, 6: ui.CheckCell, 7: ui.ShadowCell, 17: ui.InfoCell, 19: ui.DetailCell, 20: ui.CheckCell, 26: ui.InfoCell}
    return (phantom("org.telegram.ui.Cells.UserCell") if kind == 8 else cells.get(kind, ui.TextCell))(ui.LaunchActivity.instance)


class ListAdapter(RowAdapter):
    _path = "org.telegram.ui.ProfileActivity.ListAdapter"
    _whole = False
    VIEW_TYPE_HEADER = 1
    VIEW_TYPE_TEXT_DETAIL = 2
    VIEW_TYPE_ABOUT_LINK = 3
    VIEW_TYPE_TEXT = 4
    VIEW_TYPE_DIVIDER = 5
    VIEW_TYPE_NOTIFICATIONS_CHECK = 6
    VIEW_TYPE_SHADOW = 7
    VIEW_TYPE_USER = 8
    VIEW_TYPE_EMPTY = 11
    VIEW_TYPE_ADDTOGROUP_INFO = 17
    VIEW_TYPE_PREMIUM_TEXT_CELL = 18
    VIEW_TYPE_TEXT_DETAIL_MULTILINE = 19
    VIEW_TYPE_NOTIFICATIONS_CHECK_SIMPLE = 20
    VIEW_TYPE_STARS_TEXT_CELL = 24
    VIEW_TYPE_SHADOW_TEXT = 26
    VIEW_TYPE_COLORFUL_TEXT = 27

    @hooked
    def getItemCount(self):
        return int(getattr(self.__dict__.get("this$0"), "rowCount", 0) or 0)

    @hooked
    def getItemViewType(self, position=0):
        entry = self._source.taken.get(int(position)) if self._source is not None else None
        kind = 0 if entry is None else 7 if entry.role == "shadow" else 1 if entry.role == "mark" else 2
        self._asked = (int(position), kind)
        return kind

    @hooked
    def onCreateViewHolder(self, parent=None, kind=0):
        return ui.ViewHolder(_cell(int(kind or 0)))

    @hooked
    def onBindViewHolder(self, holder=None, position=0, *args):
        return None

    @hooked
    def isEnabled(self, holder=None):
        return True


class ProfileRows(Source):
    def __init__(self, board):
        super().__init__(board)
        self.base = []
        self.taken = {}
        self.adapter = build(ListAdapter)._own(self, self.fragment)
        self.fragment.__dict__["listAdapter"] = self.adapter

    def table(self):
        out, spare, main = [], iter(SPARE), None
        sections = [section for section in self.scene.data.get("rows") or () if section]
        for index, section in enumerate(sections):
            if main is None and any(key in MAIN for key, title in section):
                main = index
        if main is None:
            sections.insert(0, [])
            main = 0
        for index, section in enumerate(sections):
            if index == main:
                out.append(Base("mark", index, field="infoHeaderRow"))
            for key, title in section:
                out.append(Base("native", index, key, title, key if key in FIELDS else next(spare, None)))
            if index == main:
                out.append(Base("mark", index, field="notificationsRow"))
            out.append(Base("shadow", index, field="infoSectionRow" if index == main else next(spare, None)))
        return out

    def fill(self, fragment):
        values = fragment.__dict__
        for name in FIELDS + SPARE:
            values.pop(name, None)
        self.base = self.table()
        for index, entry in enumerate(self.base):
            if entry.field is not None:
                values[entry.field] = index
        values["rowCount"] = len(self.base)

    def settled(self):
        values = self.fragment.__dict__
        total = real(values.get("rowCount"), 0)
        places = [values.get(entry.field, index) if entry.field is not None else index for index, entry in enumerate(self.base)]
        places = [now if isinstance(now, int) else index for index, now in enumerate(places)]
        shown = sum(now >= 0 for now in places)
        total = max(shown, int(total) if isinstance(total, (int, float)) else 0)
        extra = total - shown
        self.taken, self.lost, taken, place, count = {}, {}, {}, 0, 0
        for index, (entry, now) in enumerate(zip(self.base, places)):
            if now < 0:
                _ayu.unsupported("ProfileActivity." + str(entry.field) + ": hiding a Telegram row")
                self.lost.setdefault(place, []).append(entry)
                continue
            if place <= now <= count + extra and (now > index or entry.field in FIELDS):
                place = now
            else:
                while place < count + extra and self.claimed(place):
                    place += 1
            taken[place] = entry
            place, count = place + 1, count + 1
        self.taken = taken
        return total

    def claimed(self, position):
        return bool(real(_ayu.guard(self.adapter.getItemViewType, position), 0))

    def shared(self, total):
        found, owners, taken, sure = [], {}, {}, 0
        self.twins = {}
        for position in range(min(total, len(self.base) + 2 * LIMIT)):
            self.adapter._asked = None
            kind = int(real(_ayu.guard(self.adapter.getItemViewType, position), 0) or 0)
            asked, answer = self.adapter._asked or (None, None)
            found.append((kind, asked))
            if asked not in self.taken:
                sure += asked is None or kind != answer
            elif kind == answer and asked not in taken:
                owners[position] = asked
                taken[asked] = position
            elif kind == answer:
                self.twins[position] = taken[asked]
        moved = [position for position, (kind, asked) in enumerate(found) if asked in self.taken and position not in owners]
        if sure + len(moved) > total - len(self.taken):
            for position in moved:
                asked = found[position][1]
                if asked not in taken:
                    owners[position] = asked
                    taken[asked] = position
        return [(kind, self.taken.get(owners.get(position))) for position, (kind, asked) in enumerate(found)]

    def collect(self):
        self.busy = True
        try:
            if self.stale or not self.base:
                self.stale = False
                self.fragment.updateRowsIds()
            total = self.settled()
            total = max(total, int(real(_ayu.guard(self.adapter.getItemCount), 0) or 0))
            self.scene.rows._holders = []
            out, counts = [], {}
            rows = self.shared(total)
            for position, (kind, entry) in enumerate(rows):
                out += self.lost.pop(position, ())
                if entry is None:
                    entry = self.held(position, kind, counts)
                    if entry is None and position in self.twins:
                        entry = self.held(self.twins[position], kind, counts)
                        if entry is not None:
                            out.insert(out.index(rows[self.twins[position]][1]), entry)
                            continue
                if entry is not None:
                    out.append(entry)
            for position in sorted(self.lost):
                out += self.lost[position]
            return out
        finally:
            self.busy = False

    def pressed(self, holder, view):
        if _ayu.guard(self.fragment.processOnClickOrPress, holder._position, view, 0.0, 0.0) is not True:
            super().pressed(holder, view)


class ItemAdapter(RowAdapter):
    _path = "org.telegram.ui.Components.UniversalAdapter"

    def update(self, *args):
        self.notifyDataSetChanged()

    def getItem(self, position):
        items = self._source.items if self._source is not None else ()
        return items[int(position)] if 0 <= int(position) < len(items) else None

    def getItemCount(self):
        return len(self._source.items) if self._source is not None else 0

    def findItem(self, identifier):
        return next((item for item in self._source.items if getattr(item, "id", None) == identifier), None) if self._source is not None else None

    def whiteSectionStart(self, *args):
        pass

    whiteSectionEnd = whiteSectionStart
    setApplyBackground = whiteSectionStart


class SettingRows(Source):
    def __init__(self, board):
        super().__init__(board)
        self.items = ArrayList()
        self.made = {}
        self.adapter = build(ItemAdapter)._own(self, self.fragment)
        self.fragment.__dict__["adapter"] = self.adapter

    def table(self):
        items, known, number = ArrayList(), {}, 0
        for index, section in enumerate(section for section in self.scene.data.get("rows") or () if section):
            for key, title in section:
                number += 1
                item = ui.UItem("button", id=number, text=str(title or ""))
                item.key = key
                items.append(item)
                known[id(item)] = Base("native", index, key, title)
            shadow = ui.UItem.asShadow(None)
            items.append(shadow)
            known[id(shadow)] = Base("shadow", index)
        return items, known

    def collect(self):
        self.busy = True
        try:
            items, known = self.table()
            alive = list(items)
            self.fragment.fillItems(items, self.adapter)
            self.items = items
            out, made, counts = [], {}, {}
            for position, item in enumerate(list(items)):
                if id(item) in known:
                    out.append(known.pop(id(item)))
                    continue
                if not isinstance(item, ui.UItem):
                    continue
                spot = (item.kind, item.id)
                counts[spot] = counts.get(spot, 0) + 1
                view = self.view(item, spot + (counts[spot],), made)
                if view is None or view.getVisibility() == 8:
                    continue
                entry = Own(view)
                if entry.role == "row" and item.clickable():
                    _press(view, lambda target, one=item, at=position: self.tapped(one, target, at), lambda target, one=item, at=position: self.fragment.onLongClick(one, target, at, 0.0, 0.0))
                out.append(entry)
            if any(id(item) in known and known[id(item)].role == "native" for item in alive):
                _ayu.unsupported("SettingsActivity.fillItems: hiding a Telegram row")
            self.made = made
            return out
        finally:
            self.busy = False

    def view(self, item, spot, made):
        values = {name: value for name, value in item.__dict__.items() if not name.startswith("_") and name != "clickCallback"}
        before = self.made.get(spot)
        if before is not None and before[0] == values:
            made[spot] = before
            return before[1]
        view = _ayu.guard(item.build, ui.LaunchActivity.instance, self.scene.rows)
        if not isinstance(view, ui.View):
            return None
        view._state()
        made[spot] = (values, view)
        return view

    def tapped(self, item, view, position):
        if item.clickCallback is not None:
            notify(item.clickCallback, "onClick", view)
        else:
            _ayu.guard(self.fragment.onClick, item, view, position, 0.0, 0.0)


class ItemInternal(JavaObject):
    _path = "org.telegram.ui.Adapters.DialogsAdapter.ItemInternal"

    def __init__(self, kind=0, *args):
        self.viewType = next((item for item in (kind,) + args if isinstance(item, int) and not isinstance(item, bool)), 0)
        self.stableId = 0
        self.isPinned = False
        self.dialog = None


class DialogsAdapter(RowAdapter):
    _path = "org.telegram.ui.Adapters.DialogsAdapter"
    VIEW_TYPE_DIALOG = 0
    VIEW_TYPE_FLICKER = 1
    VIEW_TYPE_RECENTLY_VIEWED = 2
    VIEW_TYPE_DIVIDER = 3
    VIEW_TYPE_HEADER = 7
    VIEW_TYPE_SHADOW = 8
    VIEW_TYPE_TEXT = 14
    ItemInternal = ItemInternal
    dialogsType = 0
    folderId = 0
    currentAccount = 0
    openedDialogId = 0
    isOnlySelect = False
    hasHints = False
    hasChatlistHint = False
    dialogsListFrozen = False
    isReordering = False

    def _start(self):
        self.itemInternals = ArrayList()
        self.selectedDialogs = ArrayList()
        self.parentFragment = self._source.fragment
        self.recyclerListView = self._source.scene.rows
        self._place = build(ItemInternal, 0)

    @property
    def currentCount(self):
        return len(self.itemInternals)

    itemsCount = currentCount

    def getDialogsType(self):
        return self.dialogsType

    def fixPosition(self, position):
        return int(position)

    def updateList(self, *args):
        self.notifyDataSetChanged()

    @hooked
    def updateItemList(self, *args):
        self.itemInternals = ArrayList([self._place])

    @hooked
    def getItemCount(self):
        return len(self.itemInternals)

    @hooked
    def getItemViewType(self, position=0):
        items = self.itemInternals
        found = items[int(position)] if 0 <= int(position) < len(items) else None
        kind = int(getattr(found, "viewType", 0) or 0)
        if found is None or found is self._place:
            self._asked = (0, kind)
        return kind

    @hooked
    def getItem(self, position=0):
        return None

    @hooked
    def onCreateViewHolder(self, parent=None, kind=0):
        cells = {7: ui.HeaderCell, 3: ui.ShadowCell, 8: ui.ShadowCell}
        return ui.ViewHolder(cells.get(int(kind or 0), ui.TextCell)(ui.LaunchActivity.instance))

    @hooked
    def onBindViewHolder(self, holder=None, position=0, *args):
        return None

    @hooked
    def isEnabled(self, holder=None):
        return True


class Page(JavaObject):
    _path = "org.telegram.ui.DialogsActivity.ViewPage"

    def __init__(self, rows, adapter):
        self.listView = rows
        self.dialogsAdapter = adapter
        self.dialogsType = 0
        self.selectedType = 0

    def updateList(self, *args):
        self.dialogsAdapter.notifyDataSetChanged()


class ChatRows(Source):
    def __init__(self, board):
        super().__init__(board)
        self.adapter = build(DialogsAdapter)._own(self, self.fragment)
        self.adapter._start()
        self.fragment.__dict__["viewPages"] = ArrayList([Page(self.scene.rows, self.adapter)])

    def ready(self):
        return True

    def collect(self):
        self.busy = True
        try:
            adapter = self.adapter
            adapter.updateItemList()
            self.scene.rows._holders = []
            own, moved, placed, out, counts = {}, [], False, [], {}
            total = min(int(real(_ayu.guard(adapter.getItemCount), 0) or 0), 2 * LIMIT)
            for position in range(total):
                adapter._asked = None
                kind = int(real(_ayu.guard(adapter.getItemViewType, position), 0) or 0)
                if adapter._asked is not None and adapter._asked[1] == kind:
                    placed = True
                    continue
                if adapter._asked is not None:
                    moved.append(position)
                own[position] = kind
            if moved and not placed and len(own) >= total:
                own.pop(moved[0])
            for position, kind in sorted(own.items()):
                entry = self.held(position, kind, counts)
                if entry is not None:
                    out.append(entry)
            return out
        finally:
            self.busy = False

    def pressed(self, holder, view):
        _ayu.guard(self.fragment.onItemClick, view, holder._position, self.adapter, 0.0, 0.0)
        super().pressed(holder, view)


class SettingCell(ui.SettingsCell):
    _path = "org.telegram.ui.SettingsActivity.SettingCell"

    def set(self, item, *args):
        numbers = [value for value in item.object or () if value is not None]
        self.setText(item.text)
        self._colorful(numbers)
        self.setValue(item.textValue)
        self.setSubtitle(item.subtext or "")


class SettingFactory(ui.UItemFactory):
    _path = "org.telegram.ui.SettingsActivity.SettingCell.Factory"

    def createView(self, context, owner, account, guid, provider):
        return SettingCell(context)

    def bindView(self, view, item, divider, adapter, owner):
        view.set(item)

    @staticmethod
    def of(*args):
        numbers, texts, flags = ui.UItem._split(args)
        looks = [item for item in args[1:] if isinstance(item, int) and not isinstance(item, bool) or implements(item, "getIntrinsicWidth")]
        return ui.UItem("factory", factory=FACTORY, id=int(numbers[0]) if numbers else 0, text=texts[0] if texts else "", subtext=texts[1] if len(texts) > 1 else None, object=looks)


FACTORY = SettingFactory()
SettingCell.Factory = SettingFactory
SOURCES = {"profile": ProfileRows, "settings": SettingRows, "dialogs": ChatRows}
HOOKS = {
    "org.telegram.ui.ProfileActivity": ("profile", ("updateRowsIds", "updateListAnimated", "processOnClickOrPress")),
    "org.telegram.ui.ProfileActivity.ListAdapter": ("profile", ("getItemCount", "getItemViewType", "onCreateViewHolder", "onBindViewHolder", "isEnabled")),
    "org.telegram.ui.SettingsActivity": ("settings", ("fillItems", "onClick", "onLongClick")),
    "org.telegram.ui.Adapters.DialogsAdapter": ("dialogs", ("updateItemList", "getItemCount", "getItemViewType", "getItem", "onCreateViewHolder", "onBindViewHolder", "isEnabled")),
    "org.telegram.ui.DialogsActivity": ("dialogs", ("onItemClick",))
}
for _name in FIELDS + SPARE:
    type.__setattr__(ui.ProfileActivity, _name, -1)
ui.ProfileActivity.ListAdapter = ListAdapter
register({item._path: item for item in (ListAdapter, DialogsAdapter, ItemInternal, SettingCell, SettingFactory, Page)})
