/* What the panel knows about servers, drive, computer and relay. Everything is read from HostStick every few seconds. */
(function (HS) {
  const GB = 1024 ** 3;
  const POLL = 5000,
    POLL_BUSY = 1000,
    PROBE = 10000;

  const db = (HS.db = {
    ready: false, // first answer has arrived
    servers: [],
    drive: { total: 0, used: 0, free: 0, parts: null },
    host: { name: '', os: '', cpu: 0, cores: 0, memUsed: 0, memTotal: 0, ip: '', uptime: 0 },
    relay: { connected: false, configured: false, host: '', raw: null },
    lost: null, // time since when HostStick does not answer
    leaving: false, // Stop and unplug is running
    gone: false,
  });

  HS.store = {
    get(key) {
      try {
        return localStorage.getItem('hoststick.' + key);
      } catch {
        return null;
      }
    },
    set(key, value) {
      try {
        localStorage.setItem('hoststick.' + key, value);
      } catch {}
    },
  };

  /* Number helpers. Sizes come in bytes and leave as text. */
  HS.plural = (n, one, many = one + 's') => `${n.toLocaleString('en')} ${n === 1 ? one : many}`;
  HS.gb = n => (n >= 100 ? Math.round(n) + ' GB' : n >= 1 ? n.toFixed(1).replace('.0', '') + ' GB' : Math.round(n * 1024) + ' MB');
  HS.bytes = b =>
    b >= GB ? HS.gb(b / GB) : b >= 1024 ** 2 ? Math.round(b / 1024 ** 2) + ' MB' : b >= 1024 ? Math.round(b / 1024) + ' KB' : b + ' B';
  HS.dur = s => {
    const d = Math.floor(s / 86400),
      h = Math.floor((s % 86400) / 3600),
      m = Math.floor((s % 3600) / 60);
    return d ? `${HS.plural(d, 'day')} ${h} h` : h ? `${h} h ${m} min` : m ? `${m} min` : 'a few seconds';
  };
  /* "Today, 14:00". Takes seconds since 1970, an ISO string or a Date. */
  HS.when = value => {
    const d = value instanceof Date ? value : new Date(typeof value === 'number' ? value * 1000 : value);
    if (isNaN(d)) return '';
    const day = x => new Date(x.getFullYear(), x.getMonth(), x.getDate()),
      diff = Math.round((day(d) - day(new Date())) / 864e5);
    const time = d.toTimeString().slice(0, 5),
      date = d.toLocaleDateString('en-GB', {
        day: 'numeric',
        month: 'short',
        ...(d.getFullYear() !== new Date().getFullYear() && { year: 'numeric' }),
      });
    return `${{ '-1': 'Yesterday', 0: 'Today', 1: 'Tomorrow' }[diff] || date}, ${time}`;
  };
  const LABELS = { neoforge: 'NeoForge', spigot: 'Spigot', bukkit: 'Bukkit' };
  HS.softName = id => LABELS[id] || String(id || 'vanilla').replace(/^./, c => c.toUpperCase());

  /* ---------- Servers ---------- */
  /* What a click has started but the server list does not show yet: name -> STARTING or STOPPING */
  const pending = new Map();
  const probes = new Map(); // name -> {ready, players, log...}, read from the server's log
  const toMb = v => {
    const m = String(v ?? '').match(/^(\d+(?:\.\d+)?)\s*([kmgt]?)/i);
    return m ? m[1] * ({ k: 1 / 1024, g: 1024, t: 1024 * 1024 }[m[2].toLowerCase()] || 1) : 0;
  };
  const normal = r => {
    const state = pending.get(r.name) || (['RUNNING', 'STARTING', 'STOPPING', 'CRASHED'].includes(r.state) ? r.state : 'STOPPED');
    const probe = state === 'RUNNING' ? probes.get(r.name) : null;
    return {
      name: r.name,
      type: r.type || 'minecraft',
      software: r.software || 'vanilla',
      version: r.version || '',
      state,
      ready: state === 'RUNNING' && probe?.ready !== false, // false until the log says "Done"
      players: probe?.players || [],
      port: r.port,
      memMax: toMb(r.memory_max) / 1024,
      memMin: toMb(r.memory_min) / 1024,
      memUsed: r.memory_used_gb || 0,
      up: r.uptime_seconds || 0,
      lanOn: !r.secure_access,
      relayOn: r.relay_enabled !== false,
      inRestart: Boolean(r.include_in_restart),
      hasIcon: Boolean(r.has_icon),
      crash: state === 'CRASHED' ? probes.get(r.name)?.crash || null : null,
    };
  };
  let raw = [];
  const build = () => (db.servers = raw.map(normal));
  HS.find = name => db.servers.find(s => s.name === name);
  HS.running = () => db.servers.filter(s => s.state !== 'STOPPED' && s.state !== 'CRASHED');
  HS.setPending = (name, state) => {
    state ? pending.set(name, state) : pending.delete(name);
    build();
    HS.refresh();
  };

  /* Addresses */
  HS.lan = s => (db.host.ip || location.hostname) + ':' + s.port;
  HS.relayAddr = s => (db.relay.configured && s.relayOn && db.relay.raw?.addresses?.['server-' + s.name]) || null;
  HS.address = s => HS.relayAddr(s) || (s.lanOn ? HS.lan(s) : '127.0.0.1:' + s.port);
  /* What servers may take together. 2 GB stay with the computer itself. */
  HS.memLimit = () => Math.max(1, Math.floor(db.host.memTotal) - 2);

  /* ---------- Reading a server's log ----------
     HostStick reports RUNNING as soon as the process exists. Whether players can join, who is online and why
     a server went down is only written in its log. */
  const TEXT = /^\[[^\]]+\](?: \[[^\]]+\])*: ?(.*)$/,
    MOVE = /^(\S{1,32}) (joined|left) the game$/;
  async function probe(s) {
    const p = probes.get(s.name) || {};
    probes.set(s.name, p);
    if (p.busy) return;
    p.busy = true;
    try {
      if (s.state === 'CRASHED') {
        const { lines } = await HS.get(HS.srv(s.name, 'logs?lines=400'));
        const bad = lines.filter(l => /OutOfMemoryError|insufficient memory/.test(l)).pop();
        const error = bad || lines.filter(l => /Exception|FATAL|\bERROR\b|Error:/.test(l)).pop();
        p.crash = { memory: Boolean(bad), line: (error || lines.filter(Boolean).pop() || '').replace(TEXT, '$1').slice(0, 300) };
        p.from = null;
        return;
      }
      const full = !p.from,
        { lines } = await HS.get(HS.srv(s.name, `logs?lines=${full ? 5000 : 400}`));
      let start = 0;
      if (!full) {
        start = lines.lastIndexOf(p.last) + 1;
        if (!start) {
          p.from = null;
          p.busy = false;
          return probe(s);
        }
      } else Object.assign(p, { from: true, ready: true, online: new Set(), crash: null });
      for (const line of lines.slice(start)) {
        const text = (line.match(TEXT) || [])[1];
        if (text === undefined) continue;
        if (/^Starting minecraft server version/.test(text)) {
          p.ready = false;
          p.online.clear();
        } else if (/^Done \(/.test(text)) p.ready = true;
        const move = text.match(MOVE);
        if (move) p.online[move[2] === 'joined' ? 'add' : 'delete'](move[1]);
      }
      if (full && s.up < 60 && !lines.some(l => / Done \(/.test(l) || /]: Done \(/.test(l))) p.ready = false;
      p.last = lines[lines.length - 1];
      p.players = [...p.online];
    } catch {
      /* No log yet, or HostStick is busy. The next round tries again. */
    } finally {
      p.busy = false;
      p.at = Date.now();
    }
  }

  /* ---------- Reading everything ---------- */
  const readSystem = d => {
    db.host = {
      name: d.hostname || '',
      os: [d.os, d.os_release].filter(Boolean).join(' '),
      cpu: Math.round(d.cpu_usage_percent || 0),
      cores: (d.cpu_cores || []).length || 1,
      memUsed: (d.memory_used_bytes || 0) / GB,
      memTotal: (d.memory_total_bytes || 0) / GB,
      ip: (d.addresses || [])[0] || '',
      uptime: d.hoststick_uptime_seconds || 0,
      raw: d,
    };
    if (!db.drive.parts && d.storage)
      Object.assign(db.drive, { total: d.storage.total_bytes / GB, used: d.storage.used_bytes / GB, free: d.storage.free_bytes / GB });
  };
  const PARTS = [
    ['worlds', 'servers', 'Servers and worlds', '/'],
    ['backups', 'backups', 'Backups', '/backups'],
    ['mods', 'mods', 'Mods', ''],
    ['software', 'software', 'Versions and Java', '/minecraft'],
    ['other', 'other', 'Other files', ''],
  ];
  const readUsage = d => {
    db.drive = {
      total: d.total_bytes / GB,
      used: d.used_bytes / GB,
      free: d.free_bytes / GB,
      parts: d.parts && PARTS.map(([id, key, label, to]) => ({ id, label, to, gb: (d.parts[key] || 0) / GB })),
      servers: d.servers || {},
    };
  };
  const readRelay = r =>
    (db.relay = { connected: Boolean(r.connected), configured: Boolean(r.configured || r.connected), host: r.public_host || '', raw: r });

  /* What would change the look of a page. Numbers that move all the time are left out, HS.tick() writes them in place. */
  const picture = () =>
    JSON.stringify([
      db.servers.map(s => ({ ...s, up: 0, memUsed: 0 })),
      db.drive.parts?.map(p => HS.gb(p.gb)),
      Math.round(db.drive.free * 10),
      db.relay.raw?.addresses,
      db.relay.connected,
      db.relay.configured,
      db.lost,
      db.host.ip,
    ]);

  let timer = 0,
    stopped = false,
    round = 0,
    seen = '';
  HS.stopPolling = () => {
    stopped = true;
    clearTimeout(timer);
  };
  HS.poll = async () => {
    clearTimeout(timer);
    if (stopped) return;
    const n = ++round,
      optional = (path, use) => HS.get(path).then(use, () => {});
    try {
      const list = await HS.get('/api/servers');
      if (n !== round) return;
      raw = Array.isArray(list) ? list : [];
      build();
      await Promise.all([optional('/api/system', readSystem), optional('/api/usage', readUsage), optional('/api/relay', readRelay)]);
      await Promise.all(
        db.servers
          .filter(
            s =>
              (s.state === 'RUNNING' && Date.now() - (probes.get(s.name)?.at || 0) > (s.ready && probes.get(s.name)?.from ? PROBE : 0)) ||
              (s.state === 'CRASHED' && !probes.get(s.name)?.crash),
          )
          .map(probe),
      );
      for (const s of db.servers) if (s.state === 'STOPPED') probes.delete(s.name);
      build();
      if (db.lost) HS.toast('Connected again');
      Object.assign(db, { ready: true, lost: null });
    } catch (error) {
      if (n !== round || HS.signedOut) return;
      if (error instanceof HS.Offline) db.lost ||= new Date().toTimeString().slice(0, 5);
      else console.error(error);
      db.ready = true;
    }
    const now = picture();
    if (now !== seen) {
      seen = now;
      HS.refresh();
    } else HS.tick();
    if (!stopped)
      timer = setTimeout(
        HS.poll,
        pending.size || db.servers.some(s => ['STARTING', 'STOPPING'].includes(s.state) || (s.state === 'RUNNING' && !s.ready))
          ? POLL_BUSY
          : POLL,
      );
  };

  /* Values that move without a click: <span data-live="up" data-of="server"> */
  const LIVE = {
    up: s => HS.dur(s.up),
    mem: s => HS.gb(s.memUsed),
    cpu: () => `${db.host.cpu}% of ${HS.plural(db.host.cores, 'core')}`,
    memory: () => `${db.host.memUsed.toFixed(1)} of ${db.host.memTotal.toFixed(1)} GB`,
  };
  HS.live = (kind, s) => `<span data-live="${kind}"${s ? ` data-of="${HS.esc(s.name)}"` : ''}>${LIVE[kind](s)}</span>`;
  HS.tick = () => {
    for (const el of document.querySelectorAll('[data-live]')) {
      const s = el.dataset.of && HS.find(el.dataset.of);
      if (el.dataset.of && !s) continue;
      const text = LIVE[el.dataset.live](s);
      if (el.textContent !== text) el.textContent = text;
    }
  };

  /* Work that writes to the drive. The drive is only safe to unplug when no server is up and this list is empty. */
  HS.jobs = new Map();
  HS.work = (label, promise) => {
    const key = Symbol(label);
    HS.jobs.set(key, label);
    return Promise.resolve(promise).finally(() => HS.jobs.delete(key));
  };
})(window.HS);
