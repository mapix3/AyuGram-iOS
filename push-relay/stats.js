import { badgePurge, badgeStorage } from './badges.js';
import { readCapped, readCappedText } from './memcache.js';
import { network } from './profile.js';
const INSTALL_TTL_MS = 60 * 24 * 60 * 60 * 1000;
const REPORT_TTL_MS = 180 * 24 * 60 * 60 * 1000;
const REPORTS_PER_DAY = 5;
const REPORTS_PER_IP = 8;
const REPORTS_PER_DAY_TOTAL = 300;
const NEW_INSTALLS_PER_IP = 12;
const NEW_INSTALLS_PER_DAY = 20000;
const REPORTS_HARD_LIMIT = 3000;
const ACCOUNTS_PER_INSTALL = 16;
const PURGE_EVERY_MS = 24 * 60 * 60 * 1000;
const MAX_BODY = 4096;
const MAX_ATTACHMENTS = 5;
const ATTACH_TTL_MS = 2 * 60 * 60 * 1000;
const ATTACH_TYPES = { 'image/jpeg': ['photo', 'jpg', 8 * 1024 * 1024], 'image/png': ['photo', 'png', 8 * 1024 * 1024], 'video/mp4': ['video', 'mp4', 21 * 1024 * 1024], 'video/quicktime': ['video', 'mov', 21 * 1024 * 1024] };

const SOURCES = new Set(['sideload', 'enterprise', 'testflight', 'appstore', 'unknown']);
const STATUSES = new Set(['official', 'modified', 'unknown', 'checking']);

function text(value, max) {
  if (typeof value !== 'string' && typeof value !== 'number') {
    return '';
  }
  return String(value).replace(/[\u0000-\u001f\u007f]/g, ' ').trim().slice(0, max);
}

export function cleanAccounts(value) {
  if (!Array.isArray(value)) {
    return [];
  }
  return [...new Set(value.filter((item) => typeof item === 'string' && /^[0-9a-f]{32}$/.test(item)))].slice(0, 8);
}

export async function accountHash(id) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('ayugram-account|' + id));
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, '0')).join('').slice(0, 32);
}

export function selfSigned(install) {
  return Boolean(install) && install.source === 'sideload' && (install.devices || 0) <= 3 && !/distribution/i.test(install.cert || '');
}

export function cleanInstall(body, country, now) {
  if (!body || typeof body !== 'object') {
    return null;
  }
  const id = text(body.id, 64);
  if (!/^[A-Za-z0-9-]{8,64}$/.test(id)) {
    return null;
  }
  const source = text(body.source, 16);
  const status = text(body.status, 16);
  return {
    id,
    build: Number.parseInt(text(body.build, 12), 10) || 0,
    variant: text(body.variant, 16),
    source: SOURCES.has(source) ? source : 'unknown',
    status: STATUSES.has(status) ? status : 'unknown',
    team: text(body.team, 32),
    teamName: text(body.teamName, 120),
    cert: text(body.cert, 160),
    profile: text(body.profile, 120),
    bundle: text(body.bundle, 160),
    os: text(body.os, 40),
    device: text(body.device, 40),
    devices: Math.min(Math.max(Number.parseInt(text(body.devices, 6), 10) || 0, 0), 100000),
    accounts: cleanAccounts(body.accounts),
    country: text(country, 4) || '??',
    seen: now,
  };
}

export function reasonNote(value) {
  return text(value, 400).replace(/\s+/g, ' ').trim().slice(0, 200);
}

const RETIRED = ['ban:', 'warn:', 'blk:', 'c:'];

async function shortHash(value) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value));
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, '0')).join('').slice(0, 12);
}

export async function reporterTag(id) {
  return (await shortHash('ayugram-reporter|' + id)).slice(0, 6).toUpperCase();
}

export function cleanReport(body, country, now) {
  if (!body || typeof body !== 'object') {
    return null;
  }
  const id = text(body.id, 64);
  const message = text(body.text, 600);
  if (!/^[A-Za-z0-9-]{8,64}$/.test(id) || message.length < 2) {
    return null;
  }
  const install = cleanInstall(body, country, now);
  const target = text(body.target, 20);
  return {
    id,
    text: message,
    target: /^[1-9][0-9]{0,19}$/.test(target) ? target : '',
    targetName: text(body.targetName, 160),
    attachments: Math.min(Math.max(Number.parseInt(text(body.attachments, 2), 10) || 0, 0), MAX_ATTACHMENTS),
    build: install ? install.build : 0,
    source: install ? install.source : 'unknown',
    status: install ? install.status : 'unknown',
    team: install ? install.team : '',
    teamName: install && !selfSigned(install) ? install.teamName : '',
    country: text(country, 4) || '??',
    time: now,
  };
}

function bump(map, key) {
  const name = key === '' || key === undefined ? '-' : String(key);
  map[name] = (map[name] || 0) + 1;
}

function addUnique(list, value) {
  if (value && !list.includes(value) && list.length < 10) {
    list.push(value);
  }
}

export function summarize(installs, reports, now) {
  const summary = { total: 0, active7d: 0, bySource: {}, byStatus: {}, byBuild: {}, byCountry: {}, teams: [], reports: [] };
  const teams = new Map();
  for (const install of installs) {
    summary.total += 1;
    if (now - install.seen < 7 * 24 * 60 * 60 * 1000) {
      summary.active7d += 1;
    }
    bump(summary.bySource, install.source);
    bump(summary.byStatus, install.status);
    bump(summary.byBuild, install.build);
    bump(summary.byCountry, install.country);
    const key = install.team || '-';
    let team = teams.get(key);
    if (!team) {
      team = { team: key, installs: 0, devices: 0, names: [], certs: [], profiles: [], bundles: [], countries: {}, sources: {}, statuses: {}, builds: {}, lastSeen: 0 };
      teams.set(key, team);
    }
    team.installs += 1;
    team.devices = Math.max(team.devices, install.devices || 0);
    addUnique(team.names, install.teamName);
    addUnique(team.certs, install.cert);
    addUnique(team.profiles, install.profile);
    addUnique(team.bundles, install.bundle);
    bump(team.countries, install.country);
    bump(team.sources, install.source);
    bump(team.statuses, install.status);
    bump(team.builds, install.build);
    team.lastSeen = Math.max(team.lastSeen, install.seen);
  }
  summary.teams = [...teams.values()].sort((a, b) => b.installs - a.installs || b.lastSeen - a.lastSeen);
  summary.reports = [...reports].sort((a, b) => b.time - a.time).slice(0, 100).map((report) => ({
    time: new Date(report.time).toISOString(),
    text: report.text,
    team: report.team,
    teamName: report.teamName,
    source: report.source,
    status: report.status,
    build: report.build,
    country: report.country,
    targetName: report.targetName || '',
  }));
  return summary;
}

export class Stats {
  constructor(state) {
    this.state = state;
  }

  async allowIp(request, prefix, perIp, total, now, hard) {
    const storage = this.state.storage;
    const day = Math.floor(now / 86400000);
    if ((await storage.get('limday')) !== day) {
      for (const old of ['pip:', 'rip:', 'cip:', 'pall:', 'rall:', 'call:', 'l:']) {
        const keys = [...(await storage.list({ prefix: old })).keys()].filter((key) => !key.endsWith(':' + day));
        for (let index = 0; index < keys.length; index += 128) {
          await storage.delete(keys.slice(index, index + 128));
        }
      }
      await storage.put('limday', day);
    }
    const allKey = prefix[0] + 'all:' + day;
    const all = (await storage.get(allKey)) || 0;
    if (all >= (hard || total)) {
      return false;
    }
    const header = request.headers.get('x-ayugram-ip') || '';
    const tag = /^[0-9a-f]{24}$/.test(header) ? header : 'none';
    const ipKey = prefix + ':' + tag + ':' + day;
    const own = (await storage.get(ipKey)) || 0;
    if (own >= perIp) {
      return false;
    }
    await storage.put(ipKey, own + 1);
    await storage.put(allKey, all + 1);
    return all >= total ? 'quiet' : true;
  }

  async seedNew() {
    const storage = this.state.storage;
    if ((await storage.get('utot')) !== undefined) {
      return;
    }
    const installs = [...(await storage.list({ prefix: 'i:' })).values()].sort((x, y) => (x.first || x.seen || 0) - (y.first || y.seen || 0));
    const seen = new Set();
    const days = new Map();
    let total = 0;
    for (const value of installs) {
      const hashes = cleanAccounts(value.accounts);
      if (!hashes.length || hashes.some((hash) => seen.has(hash))) {
        hashes.forEach((hash) => seen.add(hash));
        continue;
      }
      hashes.forEach((hash) => seen.add(hash));
      const day = kyivDay(value.first || value.seen || Date.now());
      days.set(day, (days.get(day) || 0) + 1);
      total += 1;
    }
    const entries = [...[...days].map(([day, count]) => ['ud:' + day, count]), ...[...seen].map((hash) => ['ua:' + hash, true])];
    for (let index = 0; index < entries.length; index += 128) {
      await storage.put(Object.fromEntries(entries.slice(index, index + 128)));
    }
    await storage.put('utot', total);
  }

  async countNew(accounts, now, fresh, room) {
    const storage = this.state.storage;
    const hashes = cleanAccounts(accounts);
    if (!hashes.length) {
      return 0;
    }
    await this.seedNew();
    const found = await storage.get(hashes.map((hash) => 'ua:' + hash));
    const known = hashes.filter((hash) => found.get('ua:' + hash));
    if (known.length === hashes.length) {
      return 0;
    }
    const added = hashes.filter((hash) => !found.get('ua:' + hash)).slice(0, Math.max(0, room));
    if (!added.length) {
      return 0;
    }
    await storage.put(Object.fromEntries(added.map((hash) => ['ua:' + hash, true])));
    if (known.length || !fresh) {
      return added.length;
    }
    const key = 'ud:' + kyivDay(now);
    await storage.put(key, ((await storage.get(key)) || 0) + 1);
    await storage.put('utot', ((await storage.get('utot')) || 0) + 1);
    return added.length;
  }

  async purge(now) {
    const storage = this.state.storage;
    const stale = [];
    for (const [key, value] of await storage.list({ prefix: 'i:' })) {
      if (now - value.seen > INSTALL_TTL_MS) {
        stale.push(key);
      }
    }
    for (const [key, value] of await storage.list({ prefix: 'r:' })) {
      if (now - value.time > REPORT_TTL_MS) {
        stale.push(key);
        if (value.rid) {
          stale.push('q:' + value.rid, 't:' + value.rid);
        }
      }
    }
    for (const [key, value] of await storage.list({ prefix: 't:' })) {
      if (now - ((value && value.time) || 0) > ATTACH_TTL_MS) {
        stale.push(key);
      }
    }
    for (const prefix of ['l:', 'lc:']) {
      for (const [key] of await storage.list({ prefix })) {
        if (Number(key.split(':').pop()) < Math.floor(now / 86400000) - 1) {
          stale.push(key);
        }
      }
    }
    for (const prefix of RETIRED) {
      stale.push(...(await storage.list({ prefix })).keys());
    }
    stale.push(...(await badgePurge(storage, now)));
    const unique = [...new Set(stale)];
    for (let index = 0; index < unique.length; index += 128) {
      await storage.delete(unique.slice(index, index + 128));
    }
    return unique.length;
  }

  async growth(now) {
    const storage = this.state.storage;
    await this.seedNew();
    const days = Array.from({ length: 31 }, (_, index) => kyivDay(now - index * 86400000));
    const unique = [...new Set(days)];
    const fresh = await storage.get(unique.map((day) => 'ud:' + day));
    const perDay = unique.map((day) => ({ day, count: fresh.get('ud:' + day) || 0 }));
    const sum = (count) => perDay.slice(0, count).reduce((total, item) => total + item.count, 0);
    let active1d = 0;
    let active7d = 0;
    let alive = 0;
    for (const value of (await storage.list({ prefix: 'i:' })).values()) {
      if (now - value.seen > INSTALL_TTL_MS) {
        continue;
      }
      alive += 1;
      if (now - value.seen < 86400000) {
        active1d += 1;
      }
      if (now - value.seen < 7 * 86400000) {
        active7d += 1;
      }
    }
    return {
      newToday: perDay[0].count,
      newWeek: sum(7),
      newMonth: sum(30),
      newTotal: (await storage.get('utot')) || 0,
      active1d,
      active7d,
      alive,
      perDay: perDay.slice(0, 14),
    };
  }

  async fetch(request) {
    const url = new URL(request.url);
    const storage = this.state.storage;
    const now = Date.now();
    const badge = await badgeStorage(storage, request, url, now);
    if (badge) {
      return badge;
    }
    if (request.method === 'POST' && url.pathname === '/ping') {
      const install = await request.json();
      const previous = await storage.get('i:' + install.id);
      if (!previous && !(await this.allowIp(request, 'pip', NEW_INSTALLS_PER_IP, NEW_INSTALLS_PER_DAY, now))) {
        return new Response('limit\n', { status: 429 });
      }
      install.first = previous && previous.first ? previous.first : install.seen;
      const already = previous && Number(previous.added) > 0 ? Number(previous.added) : 0;
      install.added = already + await this.countNew(install.accounts, now, !previous, ACCOUNTS_PER_INSTALL - already);
      await storage.put('i:' + install.id, install);
      return new Response('ok\n');
    }
    if (request.method === 'GET' && url.pathname === '/growth') {
      return Response.json(await this.growth(now));
    }
    if (request.method === 'POST' && url.pathname === '/pending') {
      await storage.put('pend', { ...(await request.json()), time: now });
      return new Response('ok\n');
    }
    if (request.method === 'POST' && url.pathname === '/pending/take') {
      const pending = await storage.get('pend');
      await storage.delete('pend');
      return Response.json(pending && now - pending.time < 15 * 60 * 1000 ? pending : null);
    }
    if (request.method === 'GET' && url.pathname === '/linkblock') {
      return Response.json((await storage.get('linkblock')) || []);
    }
    if (request.method === 'POST' && (url.pathname === '/linkblock/add' || url.pathname === '/linkblock/remove')) {
      const body = await request.json().catch(() => ({}));
      const host = typeof body.host === 'string' ? body.host : '';
      if (!host) {
        return new Response('bad request\n', { status: 400 });
      }
      const list = ((await storage.get('linkblock')) || []).filter((item) => item.host !== host);
      if (url.pathname === '/linkblock/add') {
        list.push({ host, time: now });
      }
      await storage.put('linkblock', list.slice(-5000));
      return Response.json({ ok: true, count: list.length });
    }
    if (request.method === 'GET' && url.pathname.startsWith('/check/')) {
      const id = url.pathname.slice(7);
      if (!/^[1-9][0-9]{0,19}$/.test(id)) {
        return new Response('bad request\n', { status: 400 });
      }
      const hash = await accountHash(id);
      const installs = [];
      for (const [, value] of await storage.list({ prefix: 'i:' })) {
        if ((value.accounts || []).includes(hash)) {
          const { id: installId, accounts, ...rest } = value;
          installs.push(rest);
        }
      }
      installs.sort((a, b) => (b.seen || 0) - (a.seen || 0));
      return Response.json({ id, installs });
    }
    if (request.method === 'GET' && url.pathname === '/check-name') {
      const name = String(url.searchParams.get('name') || '').toLowerCase();
      if (!/^[a-z0-9_]{4,32}$/.test(name)) {
        return new Response('bad request\n', { status: 400 });
      }
      const pattern = new RegExp('@' + name + '(?![a-z0-9_])', 'i');
      let found = null;
      const counts = new Map();
      for (const [, value] of await storage.list({ prefix: 'r:' })) {
        if (value && value.target && pattern.test(value.targetName || '')) {
          counts.set(String(value.target), (counts.get(String(value.target)) || 0) + 1);
          if (!found || value.time > found.time) {
            found = value;
          }
        }
      }
      const ids = [...counts].map(([id, count]) => ({ id, count })).sort((a, b) => b.count - a.count).slice(0, 8);
      return found ? Response.json({ id: found.target, name: found.targetName, ids }) : new Response('not found\n', { status: 404 });
    }
    if (request.method === 'GET' && url.pathname.startsWith('/review/')) {
      const review = await this.review(url.pathname.slice(8));
      return review ? Response.json(review) : new Response('not found\n', { status: 404 });
    }
    if (request.method === 'POST' && url.pathname === '/report') {
      const report = await request.json();
      const day = Math.floor(now / 86400000);
      const limitKey = 'l:' + report.id + ':' + day;
      const count = (await storage.get(limitKey)) || 0;
      if (count >= REPORTS_PER_DAY) {
        return new Response('limit\n', { status: 429 });
      }
      const allowed = await this.allowIp(request, 'rip', REPORTS_PER_IP, REPORTS_PER_DAY_TOTAL, now, REPORTS_HARD_LIMIT);
      if (!allowed) {
        return new Response('limit\n', { status: 429 });
      }
      const quiet = allowed === 'quiet';
      if (quiet) {
        report.quiet = true;
      }
      await storage.put(limitKey, count + 1);
      report.rid = crypto.randomUUID().replace(/-/g, '').slice(0, 12);
      const key = 'r:' + String(now).padStart(15, '0') + ':' + report.id + ':' + report.rid;
      await storage.put(key, report);
      await storage.put('q:' + report.rid, key);
      if (quiet) {
        return Response.json({ ok: true, rid: report.rid, token: '', quiet: true });
      }
      const token = crypto.randomUUID().replace(/-/g, '');
      await storage.put('t:' + report.rid, { token, used: 0, time: now });
      return Response.json({ ok: true, rid: report.rid, token });
    }
    if (request.method === 'POST' && url.pathname.startsWith('/notice/')) {
      const rid = url.pathname.slice(8);
      const body = await request.json();
      const ticket = await storage.get('t:' + rid);
      if (ticket) {
        ticket.notice = body.messageId;
        await storage.put('t:' + rid, ticket);
      }
      return new Response('ok\n');
    }
    if (request.method === 'POST' && url.pathname.startsWith('/attach-peek/')) {
      const ticket = await storage.get('t:' + url.pathname.slice(13));
      const token = request.headers.get('x-ayugram-token') || '';
      if (!ticket || !token || ticket.token !== token || now - ticket.time > ATTACH_TTL_MS) {
        return new Response('forbidden\n', { status: 403 });
      }
      return ticket.used >= MAX_ATTACHMENTS ? new Response('limit\n', { status: 429 }) : new Response('ok\n');
    }
    if (request.method === 'POST' && url.pathname.startsWith('/attach/')) {
      const rid = url.pathname.slice(8);
      const ticket = await storage.get('t:' + rid);
      const token = request.headers.get('x-ayugram-token') || '';
      if (!ticket || !token || ticket.token !== token || now - ticket.time > ATTACH_TTL_MS) {
        return new Response('forbidden\n', { status: 403 });
      }
      if (ticket.used >= MAX_ATTACHMENTS) {
        return new Response('limit\n', { status: 429 });
      }
      ticket.used += 1;
      await storage.put('t:' + rid, ticket);
      const key = await storage.get('q:' + rid);
      const report = key ? await storage.get(key) : null;
      return Response.json({ notice: ticket.notice || 0, index: ticket.used, targetName: report ? report.targetName || '' : '' });
    }
    if (request.method === 'GET' && url.pathname === '/summary') {
      await this.purge(now);
      await storage.put('purged', now);
      const installs = [...(await storage.list({ prefix: 'i:' })).values()];
      const reports = [...(await storage.list({ prefix: 'r:' })).values()];
      return Response.json(summarize(installs, reports, now));
    }
    if (request.method === 'POST' && url.pathname === '/purge') {
      if (now - ((await storage.get('purged')) || 0) < PURGE_EVERY_MS) {
        return Response.json({ purged: 0, skipped: true });
      }
      await storage.put('purged', now);
      return Response.json({ purged: await this.purge(now) });
    }
    return new Response('not found\n', { status: 404 });
  }

  async review(rid) {
    if (!/^[0-9a-f]{12}$/.test(rid || '')) {
      return null;
    }
    const storage = this.state.storage;
    const key = await storage.get('q:' + rid);
    const report = key ? await storage.get(key) : null;
    if (!report) {
      return null;
    }
    const found = (await storage.get('i:' + report.id)) || null;
    const reporter = selfSigned(found) ? { ...found, teamName: '', cert: '', profile: '', own: true } : found;
    const ticket = await storage.get('t:' + rid);
    report.received = ticket ? ticket.used : 0;
    let target = null;
    if (report.target) {
      const hash = await accountHash(report.target);
      const installs = [];
      for (const [, value] of await storage.list({ prefix: 'i:' })) {
        if ((value.accounts || []).includes(hash)) {
          installs.push(value);
        }
      }
      installs.sort((a, b) => b.seen - a.seen);
      target = {
        id: report.target,
        name: report.targetName || '',
        hash,
        installs: installs.map(({ id, accounts, ...rest }) => rest),
      };
    }
    let reporterInstall = null;
    const reporterAccounts = reporter ? reporter.accounts || [] : [];
    if (reporter) {
      const { id, accounts, ...rest } = reporter;
      reporterInstall = rest;
    }
    const history = [];
    for (const [, value] of await storage.list({ prefix: 'r:' })) {
      if (value && value.id === report.id) {
        history.push({ rid: value.rid, time: value.time, targetName: value.targetName || '', target: value.target || '' });
      }
    }
    history.sort((a, b) => b.time - a.time);
    const profile = {
      tag: await reporterTag(report.id),
      reports: history.length,
      others: history.filter((item) => item.rid !== report.rid).slice(0, 5),
      accounts: reporterAccounts.length,
      self: Boolean(target && reporterAccounts.includes(target.hash)),
    };
    const { id, ...publicReport } = report;
    publicReport.tag = profile.tag;
    publicReport.reports = profile.reports;
    return { report: publicReport, reporter: reporterInstall, target, profile };
  }
}

export function statsStub(env) {
  return env && env.STATS ? env.STATS.get(env.STATS.idFromName('global')) : null;
}

async function readBody(request) {
  const raw = await readCappedText(request, MAX_BODY * 4);
  if (raw === null || raw.length > MAX_BODY) {
    return null;
  }
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

let tagSalt = '';

export function primeTags(env) {
  tagSalt = env && typeof env.STATS_TOKEN === 'string' ? env.STATS_TOKEN : '';
}

export async function ipTag(ip) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('ayugram-ip|' + (tagSalt ? tagSalt + '|' : '') + ip));
  return [...new Uint8Array(digest).slice(0, 12)].map((byte) => byte.toString(16).padStart(2, '0')).join('');
}

async function forwardHeaders(request) {
  const ip = network(request.headers.get('cf-connecting-ip') || '');
  return ip ? { 'x-ayugram-ip': await ipTag(ip) } : {};
}

export function sameToken(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length || !a) {
    return false;
  }
  let diff = 0;
  for (let index = 0; index < a.length; index += 1) {
    diff |= a.charCodeAt(index) ^ b.charCodeAt(index);
  }
  return diff === 0;
}

export function reportMessage(report) {
  const lines = ['🚨 Жалоба на скам', '', report.text, ''];
  if (report.attachments) {
    lines.push('Вложений: ' + report.attachments + ' (придут ответом на это сообщение)');
  }
  if (report.target || report.targetName) {
    lines.push('На кого: ' + (report.targetName || '-') + (report.target ? ' (ID ' + report.target + ')' : ''));
  }
  lines.push(['Сборка ' + (report.build || '?'), report.status, report.source, report.country].join(' · '));
  if (report.tag) {
    lines.push('Жалобщик: #' + report.tag + (report.reports > 1 ? ' · жалоб: ' + report.reports : ''));
  }
  if (report.team) {
    lines.push('Сертификат: ' + report.team + (report.teamName ? ' (' + report.teamName + ')' : ''));
  }
  return lines.join('\n');
}

const kyivDate = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Kyiv', year: 'numeric', month: '2-digit', day: '2-digit' });

export function kyivDay(time) {
  return kyivDate.format(new Date(time));
}

export async function notifyReport(report, env) {
  if (!env || !env.REPORT_BOT_TOKEN || !env.REPORT_CHAT_ID) {
    return false;
  }
  const response = await fetch('https://api.telegram.org/bot' + env.REPORT_BOT_TOKEN + '/sendMessage', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      chat_id: env.REPORT_CHAT_ID,
      text: reportMessage(report),
      link_preview_options: { is_disabled: true },
      reply_markup: report.rid ? { inline_keyboard: [[{ text: '🔎 Рассмотреть жалобу', callback_data: 'v:' + report.rid }]] } : undefined,
    }),
  });
  if (!response.ok) {
    console.log('report not sent to Telegram: ' + response.status);
    return false;
  }
  const sent = await response.json().catch(() => null);
  const stub = statsStub(env);
  if (stub && report.rid && sent && sent.result && sent.result.message_id) {
    await stub.fetch('https://stats.ayugram.invalid/notice/' + report.rid, { method: 'POST', body: JSON.stringify({ messageId: sent.result.message_id }) });
  }
  return true;
}

async function forwardAttachment(env, kind, extension, type, bytes, info) {
  const caption = '📎 Вложение ' + info.index + ' к жалобе' + (info.targetName ? ' на ' + info.targetName : '');
  const send = async (method, field) => {
    const form = new FormData();
    form.append('chat_id', String(env.REPORT_CHAT_ID));
    form.append('caption', caption);
    if (info.notice) {
      form.append('reply_parameters', JSON.stringify({ message_id: info.notice, allow_sending_without_reply: true }));
    }
    form.append(field, new Blob([bytes], { type }), 'attachment-' + info.index + '.' + extension);
    const response = await fetch('https://api.telegram.org/bot' + env.REPORT_BOT_TOKEN + '/' + method, { method: 'POST', body: form });
    if (!response.ok) {
      console.log('attachment not sent with ' + method + ': ' + response.status);
    }
    return response.ok;
  };
  return (await send(kind === 'photo' ? 'sendPhoto' : 'sendVideo', kind)) || send('sendDocument', 'document');
}

let moderationKeyPromise = null;

function moderationKey(env) {
  if (!env || !env.MODERATION_KEY) {
    return null;
  }
  if (!moderationKeyPromise) {
    try {
      const der = Uint8Array.from(atob(env.MODERATION_KEY.trim()), (ch) => ch.charCodeAt(0));
      moderationKeyPromise = crypto.subtle.importKey('pkcs8', der, 'Ed25519', false, ['sign']).catch(() => null);
    } catch {
      console.log('MODERATION_KEY is not valid base64');
      moderationKeyPromise = Promise.resolve(null);
    }
  }
  return moderationKeyPromise;
}

async function clearSignature(env, id, now) {
  const key = env && env.MODERATION_KEY ? await moderationKey(env) : null;
  if (!key) {
    return null;
  }
  const ts = Math.floor(now / 1000);
  const message = new TextEncoder().encode('ayugram-mod|' + id + '|0|0|' + ts);
  const signature = new Uint8Array(await crypto.subtle.sign('Ed25519', key, message));
  return { ts, sig: btoa(String.fromCharCode(...signature)) };
}

export async function statsSweep(env) {
  const stub = statsStub(env);
  if (stub) {
    await stub.fetch('https://stats.ayugram.invalid/purge', { method: 'POST' });
  }
}

export async function handleStats(request, env, url, ctx) {
  const stub = statsStub(env);
  if (!stub) {
    return new Response('stats unavailable\n', { status: 503 });
  }
  const country = request.cf && request.cf.country ? request.cf.country : '';
  const now = Date.now();
  if (request.method === 'POST' && url.pathname === '/stats/ping') {
    const install = cleanInstall(await readBody(request), country, now);
    if (!install) {
      return new Response('bad request\n', { status: 400 });
    }
    return stub.fetch('https://stats.ayugram.invalid/ping', { method: 'POST', headers: await forwardHeaders(request), body: JSON.stringify(install) });
  }
  if (request.method === 'POST' && url.pathname === '/stats/report') {
    const report = cleanReport(await readBody(request), country, now);
    if (!report) {
      return new Response('bad request\n', { status: 400 });
    }
    const response = await stub.fetch('https://stats.ayugram.invalid/report', { method: 'POST', headers: await forwardHeaders(request), body: JSON.stringify(report) });
    if (response.ok) {
      const stored = await response.clone().json().catch(() => ({}));
      if (stored.quiet) {
        return Response.json({ ok: true, rid: stored.rid || '', token: '' });
      }
      report.rid = stored.rid || '';
      report.tag = await reporterTag(report.id);
      const notify = notifyReport(report, env).catch((error) => console.log('report not sent to Telegram: ' + error));
      if (ctx && typeof ctx.waitUntil === 'function') {
        ctx.waitUntil(notify);
      } else {
        await notify;
      }
    }
    return response;
  }
  if (request.method === 'POST' && url.pathname.startsWith('/stats/attach/')) {
    const rid = url.pathname.slice(14);
    const type = (request.headers.get('content-type') || '').split(';')[0].trim().toLowerCase();
    const spec = ATTACH_TYPES[type];
    if (!/^[0-9a-f]{12}$/.test(rid) || !spec) {
      return new Response('bad request\n', { status: 400 });
    }
    if (!env.REPORT_BOT_TOKEN || !env.REPORT_CHAT_ID) {
      return new Response('attachments unavailable\n', { status: 503 });
    }
    const declared = Number(request.headers.get('content-length') || 0);
    if (declared > spec[2]) {
      return new Response('too large\n', { status: 413 });
    }
    const ticket = { method: 'POST', headers: { 'x-ayugram-token': request.headers.get('x-ayugram-token') || '' } };
    const peek = await stub.fetch('https://stats.ayugram.invalid/attach-peek/' + rid, ticket);
    if (!peek.ok) {
      return new Response(await peek.text(), { status: peek.status });
    }
    const read = await readCapped(request, spec[2]);
    if (read === null || !read.byteLength) {
      return new Response('too large\n', { status: 413 });
    }
    const bytes = read.buffer;
    const checked = await stub.fetch('https://stats.ayugram.invalid/attach/' + rid, { method: 'POST', headers: { 'x-ayugram-token': request.headers.get('x-ayugram-token') || '' } });
    if (!checked.ok) {
      return new Response(await checked.text(), { status: checked.status });
    }
    const info = await checked.json();
    const sent = await forwardAttachment(env, spec[0], spec[1], type, bytes, info);
    return sent ? new Response('ok\n') : new Response('not delivered\n', { status: 502 });
  }
  if (request.method === 'POST' && url.pathname === '/stats/status') {
    const body = await readBody(request);
    if (!body || !/^[A-Za-z0-9-]{8,64}$/.test(text(body.id, 64))) {
      return new Response('bad request\n', { status: 400 });
    }
    const result = { banned: false, warning: null, blocked: false, banReason: null, blockReason: null };
    const signed = await clearSignature(env, text(body.id, 64), now);
    if (signed) {
      result.ts = signed.ts;
      result.sig = signed.sig;
    }
    return Response.json(result);
  }
  if (request.method === 'GET' && url.pathname === '/stats/summary') {
    const header = request.headers.get('authorization') || '';
    const token = header.startsWith('Bearer ') ? header.slice(7) : '';
    if (!sameToken(token, env.STATS_TOKEN)) {
      return new Response('forbidden\n', { status: 403 });
    }
    return stub.fetch('https://stats.ayugram.invalid/summary');
  }
  return new Response('not found\n', { status: 404 });
}
