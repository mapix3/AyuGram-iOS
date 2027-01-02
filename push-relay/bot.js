import { paymentHealth, paymentHealthText } from './badges.js';
import { botUsername, profileAdmin, profileVerify } from './profile.js';
import { marketCallback, marketPendingText } from './market.js';
import { BUILTIN_DANGEROUS_HOSTS, normalizeHost, resetLinkCache } from './links.js';
import { reasonNote, reportMessage, statsStub } from './stats.js';

const kyiv = new Intl.DateTimeFormat('ru-RU', { timeZone: 'Europe/Kyiv', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });

function when(time) {
  return time ? kyiv.format(new Date(time)) : '-';
}

function sameSecret(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || !a || a.length !== b.length) {
    return false;
  }
  let diff = 0;
  for (let index = 0; index < a.length; index += 1) {
    diff |= a.charCodeAt(index) ^ b.charCodeAt(index);
  }
  return diff === 0;
}

async function telegram(env, method, body) {
  const response = await fetch('https://api.telegram.org/bot' + env.REPORT_BOT_TOKEN + '/' + method, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    console.log('telegram ' + method + ' failed: ' + response.status);
  }
  return response;
}

function installLine(install) {
  const parts = ['сборка ' + (install.build || '?') + (install.variant ? ' ' + install.variant : ''), install.source, install.status, install.country];
  if (install.device || install.os) {
    parts.push([install.device, install.os ? 'iOS ' + install.os : ''].filter(Boolean).join(' '));
  }
  const lines = [parts.filter(Boolean).join(' · ')];
  lines.push('первый запуск ' + when(install.first) + ', последняя активность ' + when(install.seen));
  if (install.team || install.teamName || install.cert) {
    lines.push('сертификат: ' + [install.team, install.teamName, install.cert].filter(Boolean).join(' / ') + (install.own ? ' (подписал сам, имя скрыто)' : ''));
  }
  if (install.profile || install.bundle) {
    lines.push('профиль: ' + [install.profile, install.bundle].filter(Boolean).join(' / '));
  }
  if (install.devices) {
    lines.push('устройств в профиле: ' + install.devices);
  }
  return lines.join('\n   ');
}

function statusLines(review) {
  const target = review.target;
  if (!target) {
    return ['Скамер не определён: в жалобе нет @юзернейма, который удалось найти.'];
  }
  const lines = ['Скамер: ' + (target.name || '-') + ' (ID ' + target.id + ')'];
  if (target.installs.length) {
    lines.push('AyuGram: ✅ установлен (' + target.installs.length + ' устр.), активность ' + when(target.installs[0].seen));
  } else {
    lines.push('AyuGram: ❌ не установлен или выключена статистика');
  }
  return lines;
}

function reviewText(review) {
  return reportMessage(review.report) + '\n\n' + statusLines(review).join('\n');
}

function menu(review) {
  const rid = review.report.rid;
  return {
    inline_keyboard: [
      [{ text: '📋 Полные данные', callback_data: 'd:' + rid }],
      [{ text: '« Назад', callback_data: 'm:' + rid }],
    ],
  };
}

function profileLines(profile) {
  if (!profile) {
    return [];
  }
  const lines = ['Метка: #' + profile.tag + ' · жалоб с этой установки: ' + profile.reports + ' · аккаунтов: ' + profile.accounts];
  if (profile.self) {
    lines.push('⚠️ Жалоба на собственный аккаунт');
  }
  profile.others.forEach((item) => lines.push('  ранее: ' + when(item.time) + ' → ' + (item.targetName || (item.target ? 'ID ' + item.target : 'без цели'))));
  return lines;
}

export function detailsText(review) {
  const report = review.report;
  const lines = ['📋 Жалоба ' + report.rid, 'Время: ' + when(report.time), 'Текст: ' + report.text, 'Вложений: ' + (report.received || 0) + ' из ' + (report.attachments || 0), ''];
  const target = review.target;
  lines.push('👤 Скамер');
  if (target) {
    lines.push('ID: ' + target.id);
    lines.push('Юзернейм и имя: ' + (target.name || '-'));
    lines.push('AyuGram: ' + (target.installs.length ? 'установлен на ' + target.installs.length + ' устр.' : 'не установлен или выключена статистика'));
    target.installs.forEach((install, index) => lines.push((index + 1) + '. ' + installLine(install)));
  } else {
    lines.push('не определён: ' + (report.targetName || 'в жалобе нет @юзернейма'));
  }
  lines.push('');
  lines.push('📨 Кто пожаловался');
  for (const line of profileLines(review.profile)) {
    lines.push(line);
  }
  if (review.reporter) {
    lines.push('Установка: ✅ найдена');
    lines.push('1. ' + installLine(review.reporter));
  } else {
    lines.push('Установка: ❌ не найдена (жалоба не с реальной установки или выключена статистика)');
    lines.push('сборка ' + (report.build || '?') + ' · ' + report.source + ' · ' + report.status + ' · ' + report.country);
  }
  return lines.join('\n').slice(0, 4000);
}

async function linkCommand(env, owner, text) {
  const [command, raw] = text.trim().split(/\s+/);
  const name = command.replace(/@.*$/, '');
  if (name === '/links') {
    const response = await stats(env, '/linkblock', 'GET');
    const list = response && response.ok ? await response.json() : [];
    const own = list.map((item) => item.host);
    const lines = ['Опасные домены (ссылки на них AyuGram открывает только после предупреждения):', '', 'Встроенные: ' + BUILTIN_DANGEROUS_HOSTS.join(', '), '', own.length ? 'Твои (' + own.length + '): ' + own.slice(-100).join(', ') : 'Твоих пока нет.', '', '/blocklink домен — добавить, /unblocklink домен — убрать.'];
    await telegram(env, 'sendMessage', { chat_id: owner, text: lines.join('\n').slice(0, 4000), link_preview_options: { is_disabled: true } });
    return;
  }
  const host = normalizeHost(raw);
  if (!host) {
    await telegram(env, 'sendMessage', { chat_id: owner, text: 'Напиши домен: ' + name + ' example.com' });
    return;
  }
  const remove = name === '/unblocklink';
  const response = await stats(env, remove ? '/linkblock/remove' : '/linkblock/add', 'POST', { host });
  resetLinkCache();
  await telegram(env, 'sendMessage', { chat_id: owner, text: response && response.ok ? (remove ? '✅ Убран из опасных: ' : '⛔ Добавлен в опасные: ') + host : 'Не получилось, попробуй ещё раз', link_preview_options: { is_disabled: true } });
}

function growthText(data) {
  const lines = ['📈 Рост AyuGram', '', '🆕 Новые установки (уникальные аккаунты, переустановки не считаются)', 'сегодня: ' + data.newToday, 'за 7 дней: ' + data.newWeek, 'за 30 дней: ' + data.newMonth, 'за всё время: ' + data.newTotal, '', '👥 Активные', 'за сутки: ' + data.active1d, 'за 7 дней: ' + data.active7d, 'живых (заходили за 60 дней): ' + data.alive];
  lines.push('', '📅 Новые по дням');
  const peak = Math.max(1, ...data.perDay.map((item) => item.count));
  for (const item of data.perDay) {
    lines.push(item.day.slice(5).split('-').reverse().join('.') + '  ' + '▇'.repeat(item.count ? Math.max(1, Math.round(item.count * 12 / peak)) : 0) + ' ' + item.count);
  }
  lines.push('', 'Считается по анонимной статистике приложения: установка засчитывается, когда в ней впервые появляется аккаунт, которого раньше не было ни в одной установке.');
  return lines.join('\n').slice(0, 4000);
}

async function stats(env, path, method, body) {
  const stub = statsStub(env);
  if (!stub) {
    return null;
  }
  const response = await stub.fetch('https://stats.ayugram.invalid' + path, { method: method || 'GET', body: body ? JSON.stringify(body) : undefined });
  return response;
}

const RETIRED_ACTIONS = ['w', 'b', 'B', 'u', 'U', 'V', 'X', 'L', 'Z', 'k', 'K', 'x', 'y'];
const RETIRED_COMMANDS = /^\/(bans|blocks|ban|unban|blockrepo|unblockrepo)(\s|$|@)/;
const RETIRED_TEXT = 'Баны и блокировки убраны: никто не забанен, копии не отслеживаются.';

async function handleCallback(env, query, note) {
  const message = query.message;
  const [action, rid, reason] = String(query.data || '').split(':');
  const answer = (text, alert) => (query.id ? telegram(env, 'answerCallbackQuery', { callback_query_id: query.id, text: text || undefined, show_alert: Boolean(alert) }) : (text && Array.isArray(query.said) ? query.said.push(text) : null));
  if (['MA', 'MR', 'MB', 'MU', 'MV', 'MO', 'MH', 'MX', 'MS'].includes(action)) {
    await marketCallback(env, query, action, rid, reason, note, answer, (data) => stats(env, '/pending', 'POST', { data, chat: message.chat.id, message: message.message_id }));
    return;
  }
  if (RETIRED_ACTIONS.includes(action)) {
    await answer(RETIRED_TEXT, true);
    return;
  }
  if (action === 'G' || action === 'D') {
    const done = await stats(env, '/badge-' + (action === 'G' ? 'grant' : 'deny') + '/' + rid, 'POST');
    if (!done || !done.ok) {
      await answer('Запрос не найден или уже обработан', true);
      return;
    }
    const result = await done.json();
    if (message) {
      await telegram(env, 'editMessageText', { chat_id: message.chat.id, message_id: message.message_id, text: (action === 'G' ? '✅ Бейдж выдан: ID ' : '❌ Отклонено: ID ') + result.id + (result.name ? ' · ' + result.name : ''), reply_markup: action === 'G' ? { inline_keyboard: [[{ text: 'Забрать бейдж', callback_data: 'R:' + result.id }]] } : undefined });
    }
    await answer(action === 'G' ? 'Выдан' : 'Отклонён');
    return;
  }
  if (action === 'R') {
    const done = await stats(env, '/badge-revoke/' + rid, 'POST');
    if (message && done && done.ok) {
      await telegram(env, 'editMessageText', { chat_id: message.chat.id, message_id: message.message_id, text: '🚫 Бейдж забран: ID ' + rid });
    }
    await answer(done && done.ok ? 'Забран' : 'Не получилось', !(done && done.ok));
    return;
  }
  if (['P', 'J', 'O'].includes(action)) {
    const done = await profileAdmin(env, rid, { P: 'background', J: 'block', O: 'unblock' }[action]);
    if (message && done) {
      const next = action === 'J' ? [[{ text: '✅ Снять запрет', callback_data: 'O:' + rid }]] : [[{ text: '⛔ Стереть всё и запретить', callback_data: 'J:' + rid }]];
      await telegram(env, 'editMessageReplyMarkup', { chat_id: message.chat.id, message_id: message.message_id, reply_markup: { inline_keyboard: next } });
    }
    const texts = { P: '🗑 Фон удалён', J: '⛔ Профиль стёрт, менять его больше нельзя', O: '✅ Запрет снят' };
    await answer(done ? texts[action] : 'Не получилось', true);
    return;
  }
  const response = await stats(env, '/review/' + rid);
  if (!response || !response.ok || !message) {
    await answer('Жалоба не найдена', true);
    return;
  }
  const review = await response.json();
  const edit = (markup, text) => telegram(env, 'editMessageText', {
    chat_id: message.chat.id,
    message_id: message.message_id,
    text: text || reviewText(review),
    link_preview_options: { is_disabled: true },
    reply_markup: markup,
  });
  if (action === 'v') {
    await edit(menu(review));
    await answer();
    return;
  }
  if (action === 'm') {
    await edit({ inline_keyboard: [[{ text: '🔎 Рассмотреть жалобу', callback_data: 'v:' + rid }]] }, reportMessage(review.report));
    await answer();
    return;
  }
  if (action === 'd') {
    await telegram(env, 'sendMessage', {
      chat_id: message.chat.id,
      text: detailsText(review),
      reply_parameters: { message_id: message.message_id },
      link_preview_options: { is_disabled: true },
    });
    await answer();
    return;
  }
  await answer();
}

const CHECK_COMMAND = /^\/check(?:@([A-Za-z0-9_]+))?(?:\s+([\s\S]*))?$/;

function personName(user) {
  if (!user) {
    return '';
  }
  const name = [user.first_name, user.last_name].filter(Boolean).join(' ');
  return [name, user.username ? '@' + user.username : ''].filter(Boolean).join(' ');
}

function forwardedUser(message) {
  const origin = message && message.forward_origin;
  if (origin && origin.type === 'user' && origin.sender_user) {
    return { user: origin.sender_user };
  }
  if (origin && origin.type === 'hidden_user') {
    return { hidden: origin.sender_user_name || 'скрытый аккаунт' };
  }
  if (message && message.forward_from) {
    return { user: message.forward_from };
  }
  if (message && message.forward_sender_name) {
    return { hidden: message.forward_sender_name };
  }
  if (message && (origin || message.forward_from_chat)) {
    return { chat: true };
  }
  return null;
}

async function checkTarget(env, message, argument) {
  const raw = String(argument || '').trim().split(/\s+/)[0] || '';
  if (raw) {
    const id = raw.replace(/^ID/i, '');
    if (/^[1-9][0-9]{0,19}$/.test(id)) {
      return { id, name: 'ID ' + id };
    }
    const username = /^(?:@|(?:https?:\/\/)?(?:t\.me|telegram\.me)\/)?([A-Za-z][A-Za-z0-9_]{3,31})\/?$/.exec(raw);
    if (!username) {
      return { error: 'Напиши ID или @юзернейм: /check 123456789' };
    }
    const response = await stats(env, '/check-name?name=' + encodeURIComponent(username[1].toLowerCase()));
    if (response && response.ok) {
      const found = await response.json();
      const others = (Array.isArray(found.ids) ? found.ids : []).filter((item) => String(item.id) !== String(found.id)).map((item) => item.id + ' ×' + item.count);
      return { id: String(found.id), name: '@' + username[1] + ' (ID ' + found.id + ', взят из жалобы, не проверен' + (others.length ? '; в других жалобах: ' + others.join(', ') : '') + ')' };
    }
    return { error: 'По @' + username[1] + ' ID не нашёл: Telegram не даёт ботам искать людей по юзернейму. Перешли мне любое его сообщение, ответь /check на его сообщение в группе или напиши /check ID.' };
  }
  const reply = message.reply_to_message;
  if (reply && !reply.forum_topic_created) {
    const origin = forwardedUser(reply);
    if (origin) {
      return origin.user ? { id: String(origin.user.id), name: personName(origin.user) } : { error: origin.hidden ? origin.hidden + ' скрыл аккаунт в пересылке, по такому сообщению ID не узнать. Напиши /check ID.' : 'Это пересылка из канала или группы, а не от человека.' };
    }
    if (reply.sender_chat) {
      return { error: 'Это сообщение от имени канала или группы, а не от человека.' };
    }
    if (reply.from && !reply.from.is_bot) {
      return { id: String(reply.from.id), name: personName(reply.from) };
    }
  }
  return { id: String(message.from.id), name: personName(message.from) || 'ты' };
}

function checkText(target, data) {
  const lines = ['🔎 ' + (target.name || 'ID ' + target.id) + (target.name && target.name.includes(target.id) ? '' : ' · ID ' + target.id)];
  if (data.installs.length) {
    lines.push('AyuGram: ✅ установлен (' + data.installs.length + ' устр.), последняя активность ' + when(data.installs[0].seen));
  } else {
    lines.push('AyuGram: ❌ не найден. Либо не установлен, либо в нём выключена статистика, либо этот аккаунт в нём ни разу не открывали.');
  }
  data.installs.slice(0, 10).forEach((install, index) => lines.push((index + 1) + '. ' + installLine(install)));
  return lines.join('\n').slice(0, 4000);
}

function checkShort(target, data) {
  const name = target.name || 'ID ' + target.id;
  return data.installs.length ? '✅ ' + name + ': AyuGram установлен, последняя активность ' + when(data.installs[0].seen) : '❌ ' + name + ': AyuGram не найден';
}

async function isCheck(env, message) {
  if (typeof message.text !== 'string') {
    return false;
  }
  const match = CHECK_COMMAND.exec(message.text.trim());
  if (!match) {
    return false;
  }
  if (match[1]) {
    const own = await botUsername(env);
    return !own || own.toLowerCase() === match[1].toLowerCase();
  }
  return true;
}

async function checkCommand(env, owner, message, forward) {
  const own = String(message.chat.id) === owner;
  const match = forward ? null : CHECK_COMMAND.exec(message.text.trim());
  const target = forward ? (forward.user ? { id: String(forward.user.id), name: personName(forward.user) } : { error: forward.hidden ? forward.hidden + ' скрыл аккаунт в пересылке, по такому сообщению ID не узнать. Напиши /check ID.' : 'Это пересылка из канала или группы, а не от человека.' }) : await checkTarget(env, message, match && match[2]);
  const answer = (text) => telegram(env, 'sendMessage', { chat_id: message.chat.id, text, reply_parameters: { message_id: message.message_id, allow_sending_without_reply: true }, link_preview_options: { is_disabled: true } });
  if (target.error) {
    await answer(target.error);
    return;
  }
  const response = await stats(env, '/check/' + target.id);
  const data = response && response.ok ? await response.json() : null;
  if (!data) {
    await answer('Не получилось, попробуй ещё раз');
    return;
  }
  if (own) {
    await answer(checkText(target, data));
    return;
  }
  await answer(checkShort(target, data));
  await telegram(env, 'sendMessage', { chat_id: owner, text: checkText(target, data), link_preview_options: { is_disabled: true } });
}

const VERIFY_TEXTS = {
  ready: (code) => '🔐 AyuGram: confirm Profile extras\n\nTap the button to link Profile extras in AyuGram to this Telegram account. Check that AyuGram shows the same code: ' + code + '.\nConfirm only if you started this yourself in your own AyuGram. Never confirm a link someone sent you.\n\n🔐 AyuGram: подтверждение украшений профиля\n\nНажмите кнопку, чтобы привязать украшения профиля в AyuGram к этому аккаунту Telegram. Проверьте, что AyuGram показывает тот же код: ' + code + '.\nПодтверждайте, только если сами начали проверку в своём AyuGram. Никогда не подтверждайте ссылку, которую вам прислали.',
  verified: '✅ Done. Go back to AyuGram: Profile extras can be edited now.\n\n✅ Готово. Вернитесь в AyuGram: теперь украшения профиля можно менять.',
  wrong: '❌ This link was created for another Telegram account. Open it from the account you use in AyuGram.\n\n❌ Эта ссылка создана для другого аккаунта Telegram. Откройте её с того аккаунта, который используете в AyuGram.',
  invalid: '⌛ This link has expired or was already used. Create a new one in AyuGram > Profile extras.\n\n⌛ Ссылка истекла или уже использована. Создайте новую в AyuGram > Украшения профиля.',
  error: '⚠️ Something went wrong. Try again in a minute.\n\n⚠️ Что-то пошло не так. Попробуйте через минуту.',
  limited: '⏳ Too many attempts today. Try again tomorrow.\n\n⏳ Слишком много попыток за сегодня. Попробуйте завтра.',
};

function forwarded(message) {
  return Boolean(message.forward_origin || message.forward_from || message.forward_from_chat || message.forward_sender_name || message.forward_date || message.is_automatic_forward || message.via_bot || message.sender_chat);
}
const VERIFY_BUTTON = '✅ Confirm · Подтвердить';

function verifyRequest(update) {
  const message = update && update.message;
  if (message && message.chat && message.chat.type === 'private' && message.from && String(message.chat.id) === String(message.from.id) && !forwarded(message) && typeof message.text === 'string') {
    const match = /^\/start(?:@[A-Za-z0-9_]+)?\s+pv_(\S*)\s*$/.exec(message.text.trim());
    if (match) {
      return { nonce: match[1], from: message.from, chat: message.chat.id, commit: false };
    }
  }
  const query = update && update.callback_query;
  const data = query ? String(query.data || '') : '';
  if (query && query.from && data.startsWith('pv:')) {
    const chat = query.message && query.message.chat;
    const own = chat && chat.type === 'private' && String(chat.id) === String(query.from.id) && !query.inline_message_id;
    return { nonce: data.slice(3), from: query.from, chat: own ? chat.id : null, message: query.message, query, commit: true };
  }
  return null;
}

async function handleVerify(env, request) {
  if (request.commit && !request.chat) {
    await telegram(env, 'answerCallbackQuery', { callback_query_id: request.query.id, text: VERIFY_TEXTS.invalid.split('\n')[0], show_alert: true });
    return;
  }
  const result = await profileVerify(env, request.nonce, request.from, request.commit);
  if (result.status === 'limited') {
    if (request.commit) {
      await telegram(env, 'answerCallbackQuery', { callback_query_id: request.query.id, text: VERIFY_TEXTS.limited.split('\n')[0], show_alert: true });
    }
    return;
  }
  const text = result.status === 'ready' ? VERIFY_TEXTS.ready(result.code) : VERIFY_TEXTS[result.status] || VERIFY_TEXTS.error;
  if (!request.commit) {
    const markup = result.status === 'ready' ? { inline_keyboard: [[{ text: VERIFY_BUTTON, callback_data: 'pv:' + request.nonce }]] } : undefined;
    await telegram(env, 'sendMessage', { chat_id: request.chat, text, reply_markup: markup });
    return;
  }
  if (request.message && request.message.message_id) {
    await telegram(env, 'editMessageText', { chat_id: request.chat, message_id: request.message.message_id, text });
  } else {
    await telegram(env, 'sendMessage', { chat_id: request.chat, text });
  }
  await telegram(env, 'answerCallbackQuery', { callback_query_id: request.query.id, text: text.split('\n')[0], show_alert: result.status !== 'verified' });
}

const LOOKUP_LIMIT = 30;
const LOOKUP_WINDOW = 60000;
const lookupHits = new Map();

function lookupAllowed(env, from) {
  if (!from || !from.id) {
    return false;
  }
  if (String(env.LOOKUP_PUBLIC || '') !== '1' && String(from.id) !== String(env.REPORT_CHAT_ID)) {
    return false;
  }
  const now = Date.now();
  const key = String(from.id);
  const hits = (lookupHits.get(key) || []).filter((time) => now - time < LOOKUP_WINDOW);
  if (hits.length >= LOOKUP_LIMIT) {
    lookupHits.set(key, hits);
    return false;
  }
  hits.push(now);
  lookupHits.set(key, hits);
  if (lookupHits.size > 5000) {
    lookupHits.clear();
  }
  return true;
}

async function lookupUser(env, id) {
  const response = await telegram(env, 'getChat', { chat_id: id }).catch(() => null);
  const data = response && response.ok ? await response.json().catch(() => null) : null;
  const chat = data && data.ok ? data.result : null;
  if (!chat || chat.type !== 'private' || String(chat.id) !== id) {
    return null;
  }
  return chat;
}

async function handleLookup(env, query) {
  const empty = () => telegram(env, 'answerInlineQuery', { inline_query_id: query.id, results: [], cache_time: 0, is_personal: true });
  const raw = String(query.query || '').trim().replace(/^ID/i, '');
  if (!/^[1-9][0-9]{0,19}$/.test(raw) || !lookupAllowed(env, query.from)) {
    await empty();
    return;
  }
  const chat = await lookupUser(env, raw);
  if (!chat) {
    await empty();
    return;
  }
  const name = [chat.first_name, chat.last_name].filter(Boolean).join(' ').trim() || 'ID ' + raw;
  const username = chat.username ? '@' + chat.username : '';
  const result = {
    type: 'article',
    id: 'u' + raw,
    title: name,
    description: [username, 'ID ' + raw].filter(Boolean).join(' · '),
    input_message_content: {
      message_text: [name, username].filter(Boolean).join(' '),
      entities: [{ type: 'text_mention', offset: 0, length: name.length, user: { id: Number(raw), is_bot: false, first_name: chat.first_name || name } }],
    },
  };
  const answered = await telegram(env, 'answerInlineQuery', { inline_query_id: query.id, results: [result], cache_time: 0, is_personal: true });
  if (answered && answered.ok) {
    return;
  }
  delete result.input_message_content.entities;
  const plain = await telegram(env, 'answerInlineQuery', { inline_query_id: query.id, results: [result], cache_time: 0, is_personal: true });
  if (!plain || !plain.ok) {
    await empty();
  }
}

let menuCleared = false;

export async function handleBot(request, env, ctx) {
  if (request.method !== 'POST' || !env.REPORT_BOT_TOKEN || !env.REPORT_CHAT_ID) {
    return new Response('not found\n', { status: 404 });
  }
  if (!sameSecret(request.headers.get('x-telegram-bot-api-secret-token') || '', env.REPORT_WEBHOOK_SECRET || '')) {
    return new Response('forbidden\n', { status: 403 });
  }
  let update;
  try {
    update = await request.json();
  } catch {
    return new Response('ok\n');
  }
  if (update && update.inline_query) {
    const task = handleLookup(env, update.inline_query).catch(() => console.log('bot lookup failed'));
    if (ctx && typeof ctx.waitUntil === 'function') {
      ctx.waitUntil(task);
    } else {
      await task;
    }
    return new Response('ok\n');
  }
  const verify = verifyRequest(update);
  if (verify) {
    const task = handleVerify(env, verify).catch(() => console.log('bot verify failed'));
    if (ctx && typeof ctx.waitUntil === 'function') {
      ctx.waitUntil(task);
    } else {
      await task;
    }
    return new Response('ok\n');
  }
  const owner = String(env.REPORT_CHAT_ID);
  const query = update.callback_query;
  const message = update.message;
  const from = query ? query.from : message ? message.from : null;
  if (!from || String(from.id) !== owner) {
    return new Response('ok\n');
  }
  const work = (async () => {
    if (!menuCleared) {
      menuCleared = true;
      await telegram(env, 'deleteMyCommands', {});
      await telegram(env, 'deleteMyCommands', { scope: { type: 'chat', chat_id: owner } });
      await telegram(env, 'setChatMenuButton', { chat_id: owner, menu_button: { type: 'default' } });
    }
    const forward = message && message.chat && String(message.chat.id) === owner ? forwardedUser(message) : null;
    if (query) {
      await handleCallback(env, query);
    } else if (!forward && message && message.chat && message.from && await isCheck(env, message)) {
      await checkCommand(env, owner, message);
    } else if (forward && !forward.chat) {
      await checkCommand(env, owner, message, forward);
    } else if (message && message.chat && String(message.chat.id) === owner && typeof message.text === 'string' && !(forward && message.text.startsWith('/'))) {
      if (/^\/market(\s|$|@)/.test(message.text)) {
        const pending = await marketPendingText(env);
        await telegram(env, 'sendMessage', { chat_id: owner, text: pending.text, link_preview_options: { is_disabled: true }, reply_markup: pending.markup });
      } else if (/^\/(growth|stats)(\s|$|@)/.test(message.text)) {
        const response = await stats(env, '/growth', 'GET');
        const data = response && response.ok ? await response.json() : null;
        await telegram(env, 'sendMessage', { chat_id: owner, text: data ? growthText(data) : 'Не получилось, попробуй ещё раз' });
      } else if (RETIRED_COMMANDS.test(message.text)) {
        await telegram(env, 'sendMessage', { chat_id: owner, text: RETIRED_TEXT });
      } else if (/^\/pay(\s|$|@)/.test(message.text)) {
        await telegram(env, 'sendMessage', { chat_id: owner, text: paymentHealthText(await paymentHealth(env)) });
      } else if (/^\/(un)?badge(\s|$)/.test(message.text)) {
        const [command, raw] = message.text.trim().split(/\s+/);
        const id = String(raw || '').replace(/^ID/i, '');
        if (!/^[1-9][0-9]{0,15}$/.test(id)) {
          await telegram(env, 'sendMessage', { chat_id: owner, text: 'Напиши числовой ID: ' + command + ' 123456789' });
        } else {
          const revoke = command.startsWith('/unbadge');
          const done = await stats(env, (revoke ? '/badge-revoke/' : '/badge-grant-id/') + id, 'POST');
          await telegram(env, 'sendMessage', { chat_id: owner, text: done && done.ok ? (revoke ? '🚫 Бейдж забран: ID ' : '✅ Бейдж выдан: ID ') + id : 'Не получилось, попробуй ещё раз' });
        }
      } else if (/^\/(unprofile|reprofile|unbg)(\s|$|@)/.test(message.text)) {
        const [command, raw] = message.text.trim().split(/\s+/);
        const id = String(raw || '').replace(/^ID/i, '');
        const name = command.replace(/@.*$/, '');
        if (!/^[1-9][0-9]{0,15}$/.test(id)) {
          await telegram(env, 'sendMessage', { chat_id: owner, text: 'Напиши числовой ID: ' + name + ' 123456789' });
        } else {
          const action = { '/unprofile': 'block', '/reprofile': 'unblock', '/unbg': 'background' }[name];
          const done = await profileAdmin(env, id, action);
          const texts = { block: '⛔ Профиль стёрт (фейк-NFT, юзернеймы, фон), менять его больше нельзя: ID ', unblock: '✅ Запрет на профиль снят: ID ', background: '🗑 Фон профиля удалён: ID ' };
          await telegram(env, 'sendMessage', { chat_id: owner, text: done ? texts[action] + id : 'Не получилось, попробуй ещё раз' });
        }
      } else if (/^\/(un)?blocklink(\s|$|@)/.test(message.text) || /^\/links(\s|$|@)/.test(message.text)) {
        await linkCommand(env, owner, message.text);
      } else if (message.text.startsWith('/cancel')) {
        const taken = await stats(env, '/pending/take', 'POST');
        const pending = taken && taken.ok ? await taken.json() : null;
        await telegram(env, 'sendMessage', { chat_id: owner, text: pending ? 'Отменено.' : 'Отменять нечего.' });
      } else if (!message.text.startsWith('/')) {
        const taken = await stats(env, '/pending/take', 'POST');
        const pending = taken && taken.ok ? await taken.json() : null;
        const note = reasonNote(message.text);
        if (pending && note) {
          const said = [];
          await handleCallback(env, { data: pending.data, message: { chat: { id: pending.chat }, message_id: pending.message }, said }, note);
          await telegram(env, 'sendMessage', { chat_id: owner, text: (said.length ? said[said.length - 1] : 'Готово.') + '\nПричина: ' + note });
        }
      } else if (message.text.startsWith('/start')) {
        await telegram(env, 'sendMessage', { chat_id: owner, text: 'Готов. Жалобы на скам и заявки в маркетплейс плагинов приходят сюда. /market — плагины, которые ждут проверки. /stats — рост: новые установки за день, неделю и всё время. /check — стоит ли у человека AyuGram: ответь так на его сообщение в группе, перешли мне его сообщение или напиши /check ID. /links — опасные домены, /blocklink домен — добавить, /unblocklink домен — убрать.' });
      }
    }
  })().catch(() => console.log('bot update failed'));
  if (ctx && typeof ctx.waitUntil === 'function') {
    ctx.waitUntil(work);
  } else {
    await work;
  }
  return new Response('ok\n');
}
