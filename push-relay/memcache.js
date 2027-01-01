const LIMIT = 20000;
const BYTES = 67108864;
const SWEEP_MS = 30000;
const entries = new Map();
let held = 0;
let sweptAt = 0;
let native = null;
let nativeBroken = false;
let nativeWorks = false;

function drop(key) {
  const entry = entries.get(key);
  if (entry) {
    held -= entry.body.byteLength;
    entries.delete(key);
  }
}

export async function readCapped(request, limit) {
  const declared = Number(request.headers.get('content-length') || 0);
  if (declared > limit) {
    return null;
  }
  if (!request.body) {
    return new Uint8Array(0);
  }
  const reader = request.body.getReader();
  const parts = [];
  let total = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    const part = value instanceof Uint8Array ? value : new Uint8Array(value);
    total += part.byteLength;
    if (total > limit) {
      await reader.cancel().catch(() => null);
      return null;
    }
    parts.push(part);
  }
  const bytes = new Uint8Array(total);
  let at = 0;
  for (const part of parts) {
    bytes.set(part, at);
    at += part.byteLength;
  }
  return bytes;
}

export async function readCappedText(request, limit) {
  const bytes = await readCapped(request, limit);
  return bytes === null ? null : new TextDecoder().decode(bytes);
}

function keyOf(request) {
  return typeof request === 'string' ? request : request.url;
}

function maxAge(response) {
  const match = /max-age=(\d+)/.exec(response.headers.get('cache-control') || '');
  return match ? Number(match[1]) : 60;
}

const memory = {
  async match(request) {
    const key = keyOf(request);
    const entry = entries.get(key);
    if (!entry) {
      return undefined;
    }
    if (entry.expires <= Date.now()) {
      drop(key);
      return undefined;
    }
    return new Response(entry.body.slice(0), { status: entry.status, headers: entry.headers });
  },
  async put(request, response) {
    const key = keyOf(request);
    const body = await response.arrayBuffer();
    drop(key);
    if (body.byteLength > 262144) {
      return;
    }
    const now = Date.now();
    entries.set(key, { body, status: response.status, headers: [...response.headers], expires: now + maxAge(response) * 1000 });
    held += body.byteLength;
    if ((entries.size > LIMIT || held > BYTES) && now - sweptAt > SWEEP_MS) {
      sweptAt = now;
      for (const [name, entry] of entries) {
        if (entry.expires <= now) {
          drop(name);
        }
      }
    }
    while (entries.size > LIMIT || held > BYTES) {
      drop(entries.keys().next().value);
    }
  },
  async delete(request) {
    const key = keyOf(request);
    const had = entries.has(key);
    drop(key);
    return had;
  },
};

function fallback(name) {
  return async (...args) => {
    if (!nativeBroken && native) {
      const spare = name === 'put' && !nativeWorks && args[1] && typeof args[1].clone === 'function' ? args[1].clone() : null;
      try {
        const result = await native[name](...args);
        nativeWorks = true;
        if (spare && spare.body) {
          spare.body.cancel().catch(() => null);
        }
        return result;
      } catch (error) {
        if (!String(error && error.message).includes('No Cache')) {
          throw error;
        }
        nativeBroken = true;
        if (spare) {
          args[1] = spare;
        }
      }
    }
    return memory[name](...args);
  };
}

const wrapped = { match: fallback('match'), put: fallback('put'), delete: fallback('delete') };

export function cacheStats() {
  return { entries: entries.size, bytes: held };
}

export function sharedCache() {
  if (!native && typeof caches !== 'undefined' && caches.default) {
    native = caches.default;
  }
  return wrapped;
}
