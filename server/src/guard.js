// Counting tries in time windows (sign-ins, admin keys) without growing for ever (audit 2026-12-13 #3):
// an entry is dropped once its window is over (swept now and then). Past MAX entries the per-install ones ("u:") go
// first - the per-name and shared counts are kept, so a flood of new installs can't reset them (review R-1 P3).
const MAX = 10000;

export class Tries {
  constructor() { this.m = new Map(); this.n = 0; }
  // count one try for key; true when it is over max within windowMs
  hit(key, max, windowMs) {
    const now = Date.now();
    if (++this.n % 500 === 0) this.sweep(now);
    if (this.m.size >= MAX) {
      this.sweep(now);
      if (this.m.size >= MAX) for (const k of this.m.keys()) if (k.startsWith("u:")) this.m.delete(k);
      if (this.m.size >= MAX) this.m.clear();            // (only if names alone fill it: 10k names over their window)
    }
    const t = this.m.get(key);
    if (!t || now - t.since > t.win) { this.m.set(key, { count: 1, since: now, win: windowMs }); return 1 > max; }
    t.count++;
    return t.count > max;
  }
  sweep(now = Date.now()) {
    for (const [k, t] of this.m) if (now - t.since > t.win) this.m.delete(k);
  }
  get size() { return this.m.size; }
}

// the admin key (owner/login and /v1/admin/*): the right key always gets in - nobody can lock the owner out (#11);
// wrong keys are counted per install and for everyone (20 a minute), shared by every place that checks it (#10).
// The key is long and random (the user's SYNC_ADMIN_KEY), so the limits are against floods, not guessing.
export const MIN_KEY = 24;          // a shorter admin key is refused outright (user, 2026-12-13; the live one is 43)
export function checkAdminKey(hub, given, who) {
  const key = hub.env.ADMIN_KEY || hub.env.MOD_KEY || "";
  if (key.length < MIN_KEY) return { ok: false, limited: false, short: true };
  if (typeof given === "string" && given.length === key.length) {
    let x = 0;
    for (let i = 0; i < key.length; i++) x |= key.charCodeAt(i) ^ given.charCodeAt(i);
    if (x === 0) return { ok: true };
  }
  const tries = hub.keyTries || (hub.keyTries = new Tries());
  const busy = tries.hit("all", 20, 60000);
  const mine = who ? tries.hit("u:" + who, 5, 15 * 60000) : false;
  return { ok: false, limited: busy || mine };
}
