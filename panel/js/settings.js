/* Settings tab. Fields, texts, ranges and which ones exist for a version come from core/mcsettings.py through /settings. */
(function (HS) {
  const { db, esc } = HS,
    A = HS.actions,
    D = HS.drafts,
    GB = 1024;
  const path = s => HS.srv(s.name, 'settings');
  const cap = text =>
    text
      .replace(/^minecraft:/, '')
      .replace(/_/g, ' ')
      .replace(/^./, c => c.toUpperCase());
  /* These settings decide how heavy a server is, so they sit next to its memory. */
  const HEAVY = ['view_distance', 'simulation_distance'];

  const extra = {
    memory: { key: 'memory', type: 'memory', label: 'Memory', live: false },
    restart: {
      key: 'restart',
      type: 'bool',
      label: 'Scheduled restart',
      description: 'Restarts together with the others in the restart group. The time is on the Schedule page.',
      live: true,
    },
    icon: { key: 'icon', type: 'icon', label: 'Icon', description: 'Shown in the multiplayer list and in HostStick.' },
  };
  /* A world keeps the seed it was made with. */
  const prepare = f =>
    f.key === 'seed' && f.generated
      ? { ...f, type: 'fixed', description: 'Set when the world was created. It cannot be changed afterwards.' }
      : f;
  const groups = data => {
    const map = new Map([
      ['General', [extra.icon]],
      ['Performance', [extra.memory]],
    ]);
    for (const f of data.fields.map(prepare)) {
      const g = HEAVY.includes(f.key) ? 'Performance' : f.group;
      map.set(g, [...(map.get(g) || []), f]);
    }
    map.get('General').push(extra.restart);
    return [...map].map(([title, fields]) => [title.toLowerCase().replace(/\W+/g, '-'), title, fields]);
  };
  const fieldsOf = data =>
    new Map(
      groups(data)
        .flatMap(g => g[2])
        .map(f => [f.key, f]),
    );
  const saved = (data, f) =>
    f.key === 'memory' ? data.general.memory_max_mb / GB : f.key === 'restart' ? data.general.include_in_restart : f.value;
  const draft = s => (D['set:' + s.name] ||= {});
  /* returns [value, error] */
  const parse = (f, raw) => {
    if (f.type === 'text')
      return String(raw).trim().length > 200 ? [raw, `${f.label} can have up to 200 characters.`] : [String(raw).trim()];
    if (f.type !== 'int') return [raw];
    const text = String(raw).trim(),
      n = Number(text);
    if (!/^-?\d+$/.test(text)) return [raw, 'Enter a whole number.'];
    return n < f.min || n > f.max ? [raw, `Enter a number from ${f.min} to ${f.max}.`] : [n];
  };

  const memoryHint = (s, gb) => {
    const total = Math.round(db.host.memTotal),
      others = HS.running().filter(x => x.name !== s.name),
      sum = Math.round(others.reduce((n, x) => n + x.memMax, 0));
    return sum && sum + gb > total - 2
      ? `<span class="st-warn-t">Together with ${esc(
          HS.names(
            others.map(x => x.name),
            2,
          ),
        )} that can use ${sum + gb} GB. This computer has ${total} GB.</span>`
      : `Leaves ${Math.max(0, total - gb)} of ${total} GB for this computer and other programs.`;
  };
  const control = (s, data, f) => {
    const id = 'set-' + f.key,
      v = f.key in draft(s) ? draft(s)[f.key] : saved(data, f),
      at = `data-set="${f.key}" aria-describedby="${id}-h ${id}-e"`;
    if (f.type === 'bool') return HS.switch_(id, v).replace('>', ` ${at}>`);
    if (f.type === 'choice')
      return HS.select(
        id,
        v,
        f.choices.map(c => [c, f.labels?.[c] || cap(c)]),
        at,
      );
    if (f.type === 'text') return HS.input(id, v ?? '', at + ' maxlength="200" autocomplete="off"');
    if (f.type === 'memory')
      return `<div class="st-mem"><input type="range" id="${id}" min="0.5" max="${Math.max(HS.memLimit(), v)}" step="0.5" value="${v}" ${at} aria-valuetext="${v} GB"><output for="${id}" id="${id}-o">${v} GB</output></div>`;
    if (f.type === 'icon')
      return `<div class="cluster">${HS.srvImg(s, 48)}${HS.btn('Change', { act: 'icon-pick', aria: 'Change the icon' })}${s.hasIcon ? HS.btn('Remove', { act: 'icon-remove', arg: s.name, plain: true, aria: 'Remove the icon' }) : ''}<input type="file" id="icon-file" accept="image/*" hidden data-change="icon-file" aria-label="Image for the icon"></div>`;
    if (f.type === 'fixed') return HS.copy(v);
    return `<div class="st-num"><input class="input" id="${id}" value="${esc(v)}" inputmode="numeric" autocomplete="off" ${at}>${f.unit ? `<span class="muted">${esc(f.unit)}</span>` : ''}</div>`;
  };
  const row = (s, data, f) => {
    const id = 'set-' + f.key,
      hint = f.type === 'memory' ? memoryHint(s, draft(s).memory ?? saved(data, f)) : esc(f.description),
      noLabel = f.type === 'fixed' || f.type === 'icon';
    const html = HS.setting(
      id,
      esc(f.label),
      hint,
      `<div class="st-ctl-in">${control(s, data, f)}<p class="err st-err" id="${id}-e" role="alert"></p></div>`,
      f.type === 'bool',
    );
    const words = [f.label, f.description, f.key, f.property].join(' ').toLowerCase();
    return `<div class="set${f.type === 'text' || f.type === 'fixed' ? ' st-wide' : ''}" data-q="${esc(words)}">${noLabel ? html.replace(/<label for="[^"]*" class="strong">(.*?)<\/label>/, '<span class="strong">$1</span>') : html}</div>`;
  };
  const summary = (s, fields, keys) => {
    const late =
      s.state === 'RUNNING'
        ? keys
            .map(k => fields.get(k))
            .filter(f => f && !f.live)
            .map(f => f.label)
        : [];
    return `<span class="strong">${HS.plural(keys.length, 'unsaved change')}${late.length ? '.' : ''}</span>${late.length ? ` <span class="muted">${esc(late.length > 3 ? HS.plural(late.length, 'change') : HS.names(late))} ${late.length > 1 ? 'need' : 'needs'} a restart.</span>` : ''}`;
  };

  HS.tabs.settings = {
    label: 'Settings',
    render(s) {
      const res = HS.res(path(s)),
        data = res.data;
      if (!data) return HS.wait(res);
      HS.res('/api/backups');
      const list = groups(data),
        keys = Object.keys(draft(s)),
        stopped = !HS.isUp(s),
        backups = (HS.peek('/api/backups') || []).filter(b => b.server === s.name).length,
        first = 'Stop the server first';
      const act = (label, hint, btn) =>
        `<div class="set" data-q="${esc((label + ' ' + hint).toLowerCase())}"><div class="setting st-act"><div><h3>${label}</h3><p class="hint">${hint}</p></div><div class="ctl">${btn}</div></div></div>`;
      const danger =
        act(
          'Rename server',
          stopped ? 'The folder on the drive gets the new name too.' : 'Stop the server first, then you can rename it.',
          HS.btn('Rename', { act: 'srv-rename', arg: s.name, off: stopped ? '' : first }),
        ) +
        act(
          'Delete server',
          stopped
            ? `Deletes the world, the settings and all files.${backups ? ` ${backups === 1 ? 'The backup is' : `The ${backups} backups are`} kept.` : ''}`
            : 'Stop the server first, then you can delete it.',
          HS.btn('Delete server', { act: 'srv-delete', arg: s.name, bad: true, off: stopped ? '' : first }),
        );
      return `<div class="st-set-page"><nav class="st-index" aria-label="On this page"><ul>${[...list, ['danger', 'Rename and delete']].map(([id, title]) => `<li><button type="button" data-act="set-jump" data-arg="${id}">${esc(title)}</button></li>`).join('')}</ul></nav><div class="st-set-main">${HS.search('sq', 'Find a setting', 'sq:' + s.name)}
${list.map(([id, title, fields]) => `<section class="st-set-group" id="g-${id}"><h2 tabindex="-1">${esc(title)}</h2><div class="rows">${fields.map(f => row(s, data, f)).join('')}</div></section>`).join('')}
<section class="st-set-group" id="g-danger"><h2 tabindex="-1">Rename and delete</h2><div class="rows">${danger}</div></section>
<div id="sq-none" hidden>${HS.empty('No setting found', 'Nothing here matches "<b></b>". Rare settings are in <code>server.properties</code> on the Files tab.', HS.btn('Clear search', { act: 'set-clear', arg: s.name }))}</div>
${HS.saveBar(!keys.length, summary(s, fieldsOf(data), keys))}${HS.restartBar(s)}</div></div>`;
    },
    mount(root, s, fresh) {
      if (fresh && !Object.keys(draft(s)).length) HS.reload(path(s));
      const page = root.querySelector('.st-set-page');
      if (!page) return;
      const $ = id => document.getElementById(id),
        data = HS.peek(path(s)),
        fields = fieldsOf(data),
        q = $('sq');
      const mark = (key, error) => {
        const el = $('set-' + key),
          note = $(`set-${key}-e`);
        note.textContent = error || '';
        error ? el.setAttribute('aria-invalid', 'true') : el.removeAttribute('aria-invalid');
      };
      const api = {
        async save() {
          const d = draft(s),
            keys = Object.keys(d),
            bad = keys.filter(k => {
              const [, e] = parse(fields.get(k), d[k]);
              mark(k, e);
              return e;
            })[0];
          if (bad) {
            if (q.value) {
              q.value = D['sq:' + s.name] = '';
              filter();
            }
            $('set-' + bad).focus();
            $('set-' + bad).scrollIntoView({ block: 'center' });
            $('savebar-t').textContent = `Not saved. Check ${fields.get(bad).label}.`;
            return false;
          }
          const values = {},
            general = {};
          for (const k of keys) {
            const [v] = parse(fields.get(k), d[k]);
            if (k === 'memory')
              Object.assign(general, {
                memory_max_mb: Math.round(v * GB),
                memory_min_mb: Math.min(data.general.memory_min_mb, Math.round(v * GB)),
              });
            else if (k === 'restart') general.include_in_restart = v;
            else values[k] = v;
          }
          let result;
          try {
            result = await HS.post(path(s), { values, general });
          } catch (error) {
            $('savebar-t').textContent = 'Not saved. ' + error.message;
            return false;
          }
          delete D['set:' + s.name];
          HS.dirty = null;
          HS.needsRestart(s.name, result.restart_required.map(cap));
          await HS.reload(path(s));
          HS.forget(HS.srv(s.name, 'player-lists'));
          HS.forget('/api/schedules');
          HS.poll();
          HS.update();
          HS.toast(keys.length === 1 ? 'The change is saved' : keys.length + ' changes are saved');
        },
        discard() {
          delete D['set:' + s.name];
          HS.dirty = null;
          HS.update();
          $('sq')?.focus({ preventScroll: true });
        },
      };
      const paint = () => {
        const keys = Object.keys(draft(s)),
          restart = $('restartbar');
        $('savebar').hidden = !keys.length;
        if (restart) restart.hidden = keys.length > 0;
        $('savebar-t').innerHTML = summary(s, fields, keys);
        HS.dirty = keys.length ? api : null;
      };
      let alive = true; // the browser still sends a change event for a field that is being replaced
      const read = e => {
        if (!alive) return;
        const el = e.target,
          f = fields.get(el.dataset.set);
        if (!f) return;
        const raw = f.type === 'bool' ? el.checked : f.type === 'memory' ? Number(el.value) : el.value,
          [value, error] = parse(f, raw);
        if (!error && String(value) === String(saved(data, f))) delete draft(s)[f.key];
        else draft(s)[f.key] = raw;
        mark(f.key, e.type === 'change' ? error : '');
        if (f.type === 'memory') {
          $('set-memory-o').textContent = el.value + ' GB';
          el.setAttribute('aria-valuetext', el.value + ' GB');
          $('set-memory-h').innerHTML = memoryHint(s, raw);
        }
        paint();
      };
      page.addEventListener('input', read);
      page.addEventListener('change', read);

      const filter = () => {
        const words = q.value.trim().toLowerCase().split(/\s+/);
        let any = false;
        for (const g of page.querySelectorAll('.st-set-group')) {
          const rows = [...g.querySelectorAll('.set')];
          for (const r of rows) r.hidden = !words.every(w => r.dataset.q.includes(w));
          g.hidden = rows.every(r => r.hidden);
          page.querySelector(`.st-index [data-arg="${g.id.slice(2)}"]`).parentElement.hidden = g.hidden;
          any ||= !g.hidden;
        }
        $('sq-none').hidden = any;
        $('sq-none').querySelector('b').textContent = q.value.trim();
      };
      q.addEventListener('input', filter);
      if (q.value) filter();

      const spy = () => {
        const all = [...page.querySelectorAll('.st-set-group:not([hidden])')],
          end = scrollY > 0 && innerHeight + scrollY >= document.documentElement.scrollHeight - 4;
        const now =
          all.find(g => g.id === 'g-' + pinned) ||
          (end ? all.at(-1) : all.filter(g => g.getBoundingClientRect().top < 140).pop() || all[0]);
        for (const b of page.querySelectorAll('.st-index button'))
          now && b.dataset.arg === now.id.slice(2) ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current');
      };
      addEventListener('scroll', spy, { passive: true });
      spy();
      paint();
      return () => {
        alive = false;
        removeEventListener('scroll', spy);
        HS.dirty = null;
      };
    },
  };
  /* After a jump the chosen group stays marked, also when the page is too short to bring it to the top. */
  let pinned = null;
  for (const type of ['wheel', 'touchmove', 'keydown', 'pointerdown']) addEventListener(type, () => (pinned = null), { passive: true });
  A['set-jump'] = id => {
    pinned = id;
    const g = document.getElementById('g-' + id);
    g.scrollIntoView();
    g.querySelector('h2').focus({ preventScroll: true });
    dispatchEvent(new Event('scroll'));
  };
  A['set-clear'] = name => {
    D['sq:' + name] = '';
    HS.update();
    document.getElementById('sq')?.focus();
  };

  /* ---------- Icon: Minecraft wants a PNG with 64 x 64 pixels, so any picture is cropped to a square here. ---------- */
  const SIZE = 64,
    VIEW = 256;
  const sendIcon = async (name, blob) => {
    await HS.upload(HS.srv(name, 'icon'), blob, 'image/png');
    HS.iconVersion[name] = Date.now();
    HS.needsRestart(name, ['Icon']);
    await HS.poll();
    HS.refresh();
  };
  const crop = (name, img) => {
    const fit = VIEW / Math.min(img.width, img.height),
      at = { zoom: 1, x: 0.5, y: 0.5 }; // x and y: the middle of the crop, as a part of the picture
    let canvas;
    const draw = (target, size) => {
      const c = target.getContext('2d'),
        k = fit * at.zoom * (size / VIEW),
        w = img.width * k,
        h = img.height * k;
      at.x = Math.min(1 - size / 2 / w, Math.max(size / 2 / w, at.x));
      at.y = Math.min(1 - size / 2 / h, Math.max(size / 2 / h, at.y));
      c.clearRect(0, 0, size, size);
      c.imageSmoothingEnabled = k < 1;
      c.imageSmoothingQuality = 'high';
      c.drawImage(img, size / 2 - at.x * w, size / 2 - at.y * h, w, h);
    };
    HS.dialog({
      title: 'Choose the part to show',
      ok: 'Use as icon',
      working: 'Saving',
      body: `<canvas class="crop" width="${VIEW}" height="${VIEW}" tabindex="0" role="img" aria-label="Icon preview. Move it with the arrow keys."></canvas>${HS.field('zoom', 'Zoom', '<input type="range" id="zoom" min="1" max="5" step="0.05" value="1">')}<p class="muted small">Drag the picture to move it. Minecraft shows the icon with 64 x 64 pixels.</p>`,
      mount(d) {
        canvas = d.querySelector('.crop');
        const paint = () => draw(canvas, VIEW),
          move = (dx, dy) => {
            at.x -= dx / (img.width * fit * at.zoom);
            at.y -= dy / (img.height * fit * at.zoom);
            paint();
          };
        canvas.onpointerdown = e => canvas.setPointerCapture(e.pointerId);
        canvas.onpointermove = e => canvas.hasPointerCapture(e.pointerId) && move(e.movementX, e.movementY);
        canvas.onkeydown = e => {
          const step = { ArrowLeft: [-8, 0], ArrowRight: [8, 0], ArrowUp: [0, -8], ArrowDown: [0, 8] }[e.key];
          if (!step) return;
          e.preventDefault();
          move(...step);
        };
        d.querySelector('#zoom').oninput = e => {
          at.zoom = Number(e.target.value);
          paint();
        };
        paint();
      },
      async onSubmit() {
        const out = Object.assign(document.createElement('canvas'), { width: SIZE, height: SIZE });
        draw(out, SIZE);
        await sendIcon(name, await new Promise(done => out.toBlob(done, 'image/png')));
      },
    });
  };
  A['icon-pick'] = () => document.getElementById('icon-file').click();
  A['icon-file'] = async (_, el) => {
    const file = el.files[0],
      name = HS.current().name;
    el.value = '';
    if (!file) return;
    try {
      crop(name, await createImageBitmap(file));
    } catch {
      HS.toast(`${file.name} is not a picture this browser can read`, true);
    }
  };
  A['icon-remove'] = async name => {
    try {
      await HS.del(HS.srv(name, 'icon'));
      HS.needsRestart(name, ['Icon']);
      await HS.poll();
    } catch (error) {
      HS.toast(error.message, true);
    }
  };

  /* ---------- Rename and delete ---------- */
  const forget = name => {
    HS.dirty = null;
    for (const key of Object.keys(D)) if (key.split(':')[1] === name) delete D[key];
    HS.forget(HS.srv(name));
    HS.forget('/api/schedules');
    HS.forget('/api/backups');
  };
  A['srv-rename'] = name =>
    HS.ask({
      title: 'Rename server',
      label: 'New name',
      value: name,
      ok: 'Rename server',
      check: v => HS.nameError(v, name),
      async done(to) {
        if (to === name) return;
        await HS.post(HS.srv(name, 'rename'), { name: to });
        forget(name);
        await HS.poll();
        setTimeout(() => HS.go(HS.url(to, 'settings'), true));
        HS.toast('The server is now called ' + to);
      },
    });
  A['srv-delete'] = name => {
    const backups = (HS.peek('/api/backups') || []).filter(b => b.server === name).length;
    HS.confirmName({
      title: 'Delete this server?',
      name,
      ok: 'Delete server',
      working: 'Deleting',
      text: `This deletes the world, the settings and all files of ${esc(name)} from the drive. ${backups ? `${backups === 1 ? 'Its backup is' : `Its ${backups} backups are`} kept.` : 'There is no backup, so nothing can be brought back.'}`,
      async done() {
        await HS.work('deleting ' + name, HS.del(HS.srv(name)));
        forget(name);
        await HS.poll();
        setTimeout(() => HS.go('/', true));
        HS.toast(name + ' is deleted');
      },
    });
  };
})(window.HS);
