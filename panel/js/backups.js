/* Backups: the page with all of them, and the tab of one server. Making, restoring and deleting works the same in both places. */
(function (HS) {
  const { db, esc } = HS,
    A = HS.actions,
    GB = 1024 ** 3;
  const all = () => HS.peek('/api/backups') || [];
  const lower = text => text.replace(/^[TY]/, c => c.toLowerCase());
  const at = b => esc(lower(HS.when(b.created_at)));
  const sum = list => list.reduce((n, b) => n + b.size_bytes, 0);
  const key = b => b.server + '/' + b.id;
  const find = k => all().find(b => key(b) === k);
  const target = () => HS.peek('/api/storage')?.find(d => d.is_backup_destination);
  const working = new Map(); // server name -> what happens with its backups right now
  const reload = async () => {
    await Promise.all([HS.reload('/api/backups'), HS.reload('/api/storage')]);
    HS.poll();
  };

  /* ---------- Making one ---------- */
  const make = async (name, description, stop) => {
    working.set(name, 'Backing up');
    HS.refresh();
    try {
      return await HS.work('the backup of ' + name, HS.post(HS.srv(name, 'backups'), { description, stop_running: Boolean(stop) }));
    } finally {
      working.delete(name);
      HS.refresh();
    }
  };
  const makeMany = async (names, description, stop) => {
    const failed = [];
    for (const name of names) await make(name, description, stop).catch(e => failed.push(`${name}: ${e.message}`));
    await reload();
    const done = names.length - failed.length;
    if (failed.length)
      HS.toast(
        `${failed.length === names.length ? 'The backup failed' : `${HS.plural(done, 'backup')} made, ${failed.length} failed`}. ${failed[0]}`,
        true,
      );
    else HS.toast(names.length === 1 ? names[0] + ' is backed up' : HS.plural(done, 'backup') + ' made');
  };
  const checks = one =>
    `<fieldset class="plainset"><legend class="strong">Servers</legend><div class="checks">${db.servers.map((s, i) => `<label class="pickrow"><input type="checkbox" name="b-srv" id="b-srv-${i}" value="${esc(s.name)}"${one ? (s.name === one ? ' checked' : '') : HS.isUp(s) || db.servers.length === 1 ? ' checked' : ''}><span class="clip" title="${esc(s.name)}">${esc(s.name)}</span></label>`).join('')}</div><p class="err" data-none hidden>Choose at least one server.</p></fieldset>`;
  const dialog = only => {
    const picked = d => (only ? [only] : [...d.querySelectorAll('[name="b-srv"]:checked')].map(i => i.value));
    const paint = d => {
      const names = picked(d),
        up = names.some(n => HS.isUp(HS.find(n)));
      d.querySelector('[data-running]').hidden = !up;
      if (names.length && !only) d.querySelector('[data-none]').hidden = true;
    };
    const to = target();
    HS.dialog({
      title: only ? `Back up ${esc(only)}` : 'Back up now',
      ok: 'Back up',
      body: `${only ? '' : checks(filter)}${HS.field('b-text', 'Note (optional)', HS.input('b-text', '', 'maxlength="200" autocomplete="off" placeholder="Before installing plugins"'))}<div data-running><label class="pickrow" for="b-stop"><input type="checkbox" id="b-stop"><span>Stop the server first</span></label><p class="muted small">Safest for the world. If it keeps running, Minecraft saves first, but files can change while they are copied.</p></div>${to ? `<p class="muted">Goes to ${esc(place(to))}, which has ${HS.gb(to.free_bytes / GB)} free.</p>` : ''}`,
      mount(d) {
        d.addEventListener('change', () => paint(d));
        paint(d);
      },
      onSubmit(d) {
        const names = picked(d);
        if (!names.length) {
          d.querySelector('[data-none]').hidden = false;
          d.querySelector('[name="b-srv"]').focus();
          return false;
        }
        makeMany(
          names,
          d.querySelector('#b-text').value.trim(),
          !d.querySelector('[data-running]').hidden && d.querySelector('#b-stop').checked,
        );
      },
    });
  };
  A['b-new'] = name => dialog(name);

  /* ---------- Restoring and deleting ---------- */
  A['b-restore'] = k => {
    const b = find(k),
      s = HS.find(b.server);
    if (!s)
      return HS.dialog({
        title: `${esc(b.server)} was deleted`,
        body: `<p>A backup can only go back into a server with the same name. Make a new server called <strong>${esc(b.server)}</strong>, then restore this backup. The world, settings and files come back with it.</p>`,
      });
    const up = HS.isUp(s);
    HS.dialog({
      title: `Restore ${esc(s.name)}?`,
      ok: up ? 'Stop and restore' : 'Restore backup',
      bad: true,
      body: `<p>The server goes back to ${at(b)}. Everything built or changed since then is lost.</p>${up ? `<p>The server is running. It stops first${s.players.length ? `, which disconnects ${HS.plural(s.players.length, 'player')}` : ''}, and stays stopped.</p>` : ''}<label class="pickrow" for="b-first"><input type="checkbox" id="b-first" checked><span>Back up the current state first</span></label>`,
      mount: d => d.querySelector('.dlg-foot .btn').focus(),
      onSubmit(d) {
        const first = d.querySelector('#b-first').checked;
        restore(b, first).catch(error => HS.toast(`${s.name} was not restored. ${error.message}`, true));
      },
    });
  };
  const restore = async (b, first) => {
    const name = b.server;
    if (HS.isUp(HS.find(name)) && !(await HS.stop(name))) throw new Error('It did not stop.');
    if (first) await make(name, 'Before a restore');
    working.set(name, 'Restoring');
    HS.refresh();
    try {
      await HS.work('the restore of ' + name, HS.post(HS.srv(name, 'restore'), { backup_id: b.id }));
    } finally {
      working.delete(name);
      HS.forget(HS.srv(name));
      await reload();
      HS.refresh();
    }
    HS.toast(`${name} is back at ${lower(HS.when(b.created_at))}`);
  };
  A['b-delete'] = k => {
    const b = find(k),
      left = all().filter(x => x.server === b.server).length - 1;
    HS.confirm({
      title: 'Delete this backup?',
      ok: 'Delete backup',
      bad: true,
      working: 'Deleting',
      body: `<p>${esc(b.server)}, ${at(b)}, ${HS.bytes(b.size_bytes)}. ${left ? `${HS.plural(left, 'other backup')} of this server ${left === 1 ? 'stays' : 'stay'}.` : 'It is the only backup of this server.'} This cannot be undone.</p>`,
      async done() {
        await HS.del(HS.srv(b.server, 'backups/' + encodeURIComponent(b.id)));
        await reload();
      },
    });
  };

  const actions = b => {
    const t = `${b.server}, ${HS.when(b.created_at)}`,
      wait = working.has(b.server) ? 'Wait until the current job is done' : '';
    return `<div class="end">${HS.btn('Restore', { act: 'b-restore', arg: key(b), aria: 'Restore ' + t, off: wait })}${HS.btn('Delete backup', { act: 'b-delete', arg: key(b), icon: 'trash', iconOnly: true, plain: true, aria: 'Delete backup of ' + t, off: wait })}</div>`;
  };
  const job = name =>
    working.has(name)
      ? `<p class="state" role="status"><i class="spin"></i>${working.get(name)} ${esc(name)}. Large worlds take a few minutes.</p>`
      : '';

  /* ---------- Tab of one server ---------- */
  HS.tabs.backups = {
    label: 'Backups',
    render(s) {
      const res = HS.res('/api/backups');
      if (!res.data) return HS.wait(res);
      HS.res('/api/storage');
      const list = all().filter(b => b.server === s.name);
      return `<section class="stack"><div class="bar"><h2>${list.length ? `${HS.plural(list.length, 'backup')}, ${HS.bytes(sum(list))}` : 'No backups yet'}</h2>${HS.btn('Back up now', { act: 'b-new', arg: s.name, icon: 'backup', main: HS.leads(s), off: working.has(s.name) ? 'Wait until the current job is done' : '' })}</div>${job(s.name)}
${list.length ? `<ul class="rows">${list.map(b => `<li class="row bkrow"><div class="grow"><span class="strong">${HS.when(b.created_at)}</span><p class="muted">${esc(b.description || 'Full copy')}<span class="only-phone">, ${HS.bytes(b.size_bytes)}</span></p></div><span class="size">${HS.bytes(b.size_bytes)}</span>${actions(b)}</li>`).join('')}</ul>` : '<p class="muted">A backup holds the world, the settings and all other files of this server. You can also <a href="/schedule">schedule backups</a>.</p>'}</section>`;
    },
    mount(root, s, fresh) {
      if (fresh) HS.reload('/api/backups');
    },
  };

  /* ---------- Page ---------- */
  const PAGE = 12;
  let filter = '',
    shown = PAGE;
  const place = d => (d.is_hoststick ? 'the HostStick drive' : d.name);
  const drives = devices => {
    if (!devices.length) return '';
    const now = target(),
      radio = (d, i) =>
        `<label class="row choice"><input type="radio" name="b-dest" id="b-dest-${i}" value="${esc(d.mount)}" data-change="b-dest" data-arg="${esc(d.mount)}"${d.is_backup_destination ? ' checked' : ''}><span class="grow"><span class="strong">${esc(d.is_hoststick ? 'HostStick drive' : d.name)}</span><span class="muted">${esc(d.is_hoststick ? 'The drive HostStick runs from' : d.kind_label || d.model || d.mount)}</span></span><span class="muted">${HS.gb(d.free_bytes / GB)} free</span></label>`;
    return `<section class="stack"><h2>Where new backups go</h2><div class="rows" role="radiogroup" aria-label="Where new backups go">${devices.map(radio).join('')}</div>${now?.is_hoststick ? HS.note('<p>If you lose the drive, you lose the backups on it too. Choose another drive to be safe.</p>') : now ? `<p class="muted">New backups survive losing the HostStick drive. This list only shows backups on ${esc(now.name)}. Older ones on another drive show up again when you choose that drive.</p>` : ''}</section>`;
  };
  const row = b => {
    const s = HS.find(b.server);
    return `<li class="row bkrow">${s ? HS.srvImg(s, 36) : HS.srvIcon('none', 36)}<div class="grow"><span class="strong" title="${esc(b.server)}">${esc(b.server)}</span><p class="muted">${HS.when(b.created_at)}<span class="only-phone">, ${HS.bytes(b.size_bytes)}</span>${b.description ? ', ' + esc(b.description) : ''}${s ? '' : '. Server deleted'}</p></div><span class="size">${HS.bytes(b.size_bytes)}</span>${actions(b)}</li>`;
  };
  HS.screens.backups = {
    render() {
      const res = HS.res('/api/backups'),
        storage = HS.res('/api/storage').data || [],
        b = all(),
        names = [...new Set(b.map(x => x.server))];
      if (!names.includes(filter)) filter = '';
      const list = b.filter(x => !filter || x.server === filter);
      const head = HS.pageHead(
        'Backups',
        b.length
          ? `${HS.plural(b.length, 'backup')}, ${HS.bytes(sum(b))} in total`
          : 'A backup is a full copy of one server, with world, mods and settings.',
        db.servers.length ? HS.btn('Back up now', { act: 'b-new', main: true, icon: 'backup' }) : '',
      );
      const none = HS.empty(
        'No backups yet',
        db.servers.length
          ? 'Press Back up now, or let the schedule make one every day.'
          : 'Make a server first. Then you can back it up here.',
        db.servers.length
          ? HS.btn('Open the schedule', { href: '/schedule' })
          : HS.btn('New server', { act: 'create', icon: 'plus', main: true }),
      );
      const body = !res.data
        ? HS.wait(res)
        : !b.length
          ? none
          : `<div class="bar"><h2>${filter ? `${HS.plural(list.length, 'backup')}, ${HS.bytes(sum(list))}` : 'Newest first'}</h2>${names.length > 1 ? `<div class="filter"><label class="sr" for="b-filter">Show backups of</label>${HS.select('b-filter', filter, [['', 'All servers'], ...names.map(n => [n, n])], 'data-change="b-filter"')}</div>` : ''}</div><ul class="rows">${list.slice(0, shown).map(row).join('')}</ul>${list.length > shown ? `<div>${HS.btn(`Show ${Math.min(20, list.length - shown)} more`, { act: 'b-more' })}</div>` : ''}`;
      return `${head}<div class="${storage.length ? 'cols' : 'stack'}"><section class="stack">${[...working.keys()].map(job).join('')}${body}</section>${drives(storage)}</div>`;
    },
    mount(root, args, fresh) {
      if (fresh) reload();
    },
  };
  Object.assign(A, {
    'b-filter'(_, el) {
      filter = el.value;
      shown = PAGE;
      el.blur();
      HS.update();
      document.getElementById('b-filter').focus();
    },
    'b-more'() {
      shown += 20;
      HS.update();
    },
    async 'b-dest'(mount) {
      try {
        await HS.post('/api/storage/backup-destination', { mount });
      } catch (error) {
        HS.toast(error.message, true);
      }
      await reload();
      HS.update();
    },
  });
})(window.HS);
