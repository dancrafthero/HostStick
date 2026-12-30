/* Router, frame and the actions every page shares. A screen is {title?, render(args) -> html, mount?(root, args, fresh)}. */
(function (HS) {
  const { esc, db } = HS,
    A = HS.actions,
    $ = s => document.querySelector(s);

  /* ---------- Addresses. They are the ones the panel always had, so old bookmarks keep working. ---------- */
  const PAGES = {
    '/': 'home',
    '/servers': 'home',
    '/minecraft': 'versions',
    '/backups': 'backups',
    '/schedule': 'schedule',
    '/network': 'relay',
    '/resources': 'computer',
    '/plans': 'plans',
    '/settings': 'about',
  };
  const NAV = [
    ['/minecraft', 'cube', 'Versions'],
    ['/backups', 'backup', 'Backups'],
    ['/schedule', 'clock', 'Schedule'],
    ['/network', 'relay', 'Relay'],
    ['/resources', 'chip', 'This computer'],
    ['/plans', 'globe', 'Plans'],
    ['/settings', 'info', 'About'],
  ];
  HS.url = (name, tab) => `/servers/${encodeURIComponent(name)}${tab && tab !== 'overview' ? '/' + tab : ''}`;
  const route = (HS.route = () => {
    const path = location.pathname.replace(/\/+$/, '') || '/',
      parts = path
        .split('/')
        .filter(Boolean)
        .map(p => {
          try {
            return decodeURIComponent(p);
          } catch {
            return p;
          }
        });
    return parts[0] === 'servers' && parts[1]
      ? { screen: 'server', args: [parts[1], parts[2] || 'overview'], path }
      : { screen: PAGES[path] || 'missing', args: [], path };
  });

  /* ---------- Unsaved changes. A screen sets HS.dirty = {save(), discard()} while something is unsaved and null when not. ---------- */
  HS.dirty = null;
  let here = location.pathname;
  const askFirst = go => {
    const d = HS.dialog({
      title: 'Save your changes?',
      body: '<p>You changed something on this page and have not saved it.</p>',
      ok: 'Save and continue',
      async onSubmit() {
        if ((await HS.dirty.save()) === false) return true;
        HS.dirty = null;
        setTimeout(go);
      },
    });
    d.querySelector('.dlg-foot').insertAdjacentHTML(
      'afterbegin',
      HS.btn('Discard changes', { act: 'none', bad: true, attrs: 'data-discard' }),
    );
    d.querySelector('[data-discard]').onclick = () => {
      HS.dirty.discard();
      HS.dirty = null;
      d.close();
      go();
    };
  };
  HS.go = (path, replace) => {
    if (HS.dirty && path !== here) return askFirst(() => HS.go(path, replace));
    if (path !== location.pathname) history[replace ? 'replaceState' : 'pushState'](null, '', path);
    here = path;
    HS.update();
  };
  addEventListener('popstate', () => {
    const to = location.pathname;
    if (HS.dirty && to !== here) {
      history.pushState(null, '', here);
      return askFirst(() => HS.go(to));
    }
    here = to;
    HS.update();
  });
  addEventListener('beforeunload', e => {
    if (HS.dirty || HS.jobs.size) e.preventDefault();
  });
  addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key === 's' && HS.dirty) {
      e.preventDefault();
      HS.dirty.save();
    }
  });

  /* ---------- Frame ---------- */
  const cur = on => (on ? ' aria-current="page"' : '');
  const dark = () => document.documentElement.dataset.theme === 'dark';
  const side = r => `<a class="brand" href="/">${HS.mark()}<span>HostStick</span></a>
<nav class="nav" aria-label="Servers"><a href="/"${cur(r.screen === 'home')}>${HS.icon('home')}<span class="name">All servers</span></a>${db.servers.map(s => `<a href="${HS.url(s.name)}"${cur(r.screen === 'server' && r.args[0] === s.name)}>${HS.srvImg(s, 20)}<span class="name" title="${esc(s.name)}">${esc(s.name)}</span>${HS.led(s.state === 'RUNNING' && !s.ready ? 'STARTING' : s.state)}<span class="sr">${HS.stateWord(s)}</span></a>`).join('')}<button type="button" data-act="create">${HS.icon('plus')}<span class="name">New server</span></button></nav>
<nav class="nav" aria-label="HostStick">${NAV.map(([path, icon, text]) => `<a href="${path}"${cur(r.path === path)}>${HS.icon(icon)}<span class="name">${text}</span></a>`).join('')}</nav>
<div class="nav side-foot">${HS.updateReady ? `<button type="button" data-act="update">${HS.icon('down')}<span class="name">Update to ${esc(HS.updateReady)}</span></button>` : ''}<button type="button" data-act="theme">${HS.icon(dark() ? 'sun' : 'moon')}<span class="name">${dark() ? 'Light' : 'Dark'} theme</span></button>${HS.isRemote() ? `<button type="button" data-act="sign-out">${HS.icon('back')}<span class="name">Sign out</span></button>` : ''}</div>`;

  /* Focus survives drawing a page again. The place is remembered by meaning, not by element: the same power button, the same id,
     the same action, the next row after a delete, and as a last resort the page title. */
  const inFrame = '.main, .side, .topbar',
    usable = e => e && !e.disabled && e.getClientRects().length > 0 && !e.closest('[inert]');
  HS.focusKey = el => {
    const box = el && el.closest && el.closest(inFrame);
    if (!box) return null;
    const d = el.dataset,
      q = [],
      v = CSS.escape(d.arg || '');
    if (d.power != null) q.push(`[data-power][data-arg="${v}"]`);
    if (el.id) q.push('#' + CSS.escape(el.id));
    if (d.act) q.push(`[data-act="${d.act}"]${d.name ? `[data-name="${d.name}"]` : ''}[data-arg="${v}"]`);
    if (el.tagName === 'A') q.push(`a[href="${CSS.escape(el.getAttribute('href'))}"]`);
    const same = d.act && d.power == null ? `[data-act="${d.act}"]` : '';
    let sel = null;
    try {
      if (typeof el.selectionStart === 'number') sel = [el.selectionStart, el.selectionEnd];
    } catch {}
    return { q, same, i: same ? [...box.querySelectorAll(same)].indexOf(el) : 0, box: '.' + box.classList[0], sel };
  };
  let want = null;
  HS.refocus = k => {
    const box = $(k.box);
    if (!box) return;
    let el = k.q.map(q => box.querySelector(q)).find(usable);
    if (!el && k.same && !k.q.some(q => box.querySelector(q))) {
      const list = [...box.querySelectorAll(k.same)].filter(usable);
      el = list[Math.min(k.i, list.length - 1)];
    }
    want = el ? null : k;
    el ||= $('.main h1');
    if (!el) return;
    el.focus({ preventScroll: true });
    if (k.sel && el.setSelectionRange)
      try {
        el.setSelectionRange(...k.sel);
      } catch {}
  };

  /* While HostStick stops or does not answer, nothing on the page may promise an effect. Reading, copying and moving around still work. */
  const freeze = why =>
    document.querySelectorAll('.main :is(button, input, select, textarea), .side [data-act="create"]').forEach(e => {
      if (
        e.disabled ||
        e.matches('[data-free], [data-act="copy"], [data-act="skip"], [data-act="seg"], [data-act="reconnect"], [type="search"]')
      )
        return;
      e.disabled = true;
      e.title = why;
    });

  /* ---------- Drawing ---------- */
  let last = null;
  HS.update = () => {
    if (HS.signedOut || db.gone) return;
    if (!db.ready) return;
    const r = route(),
      S = HS.screens[r.screen] || HS.screens.missing,
      main = $('.main'),
      fresh = r.path !== last,
      first = last === null;
    const a = document.activeElement,
      keep = a && a.matches('.main h1') && want ? want : HS.focusKey(a),
      inTabs = a && a.closest && a.closest('.tabs'),
      y = scrollY;
    HS.unmount && HS.unmount();
    HS.unmount = null;
    drawSide(r);
    main.innerHTML = `<div class="page">${db.lost ? HS.note(`<p class="strong">HostStick does not answer</p><p>Everything below is from ${db.lost}. Check that the drive is plugged in and HostStick is running.</p>`, { bad: true, end: HS.btn('Try again', { act: 'reconnect' }) }) : db.leaving && r.screen !== 'home' ? HS.note(`<p class="strong">HostStick is stopping</p><p>${HS.waiting()} Keep the drive plugged in until this page says you can unplug it.</p>`) : ''}${S.render(r.args)}</div>`;
    last = r.path;
    const h1 = main.querySelector('h1');
    if (h1) h1.tabIndex = -1;
    document.title = (h1?.textContent || 'HostStick') + ' - HostStick';
    if (S.mount) HS.unmount = S.mount(main, r.args, fresh);
    if (db.lost || db.leaving) freeze(db.lost ? 'HostStick does not answer' : 'HostStick is stopping');
    if (fresh) {
      scrollTo(0, 0);
      want = null;
      if (document.body.classList.contains('side-open')) menu(false, true);
      if (!first && !$('dialog[open]')) ((inTabs && $('.tabs [aria-current]')) || h1)?.focus({ preventScroll: true });
    } else {
      scrollTo(0, y);
      if (keep) HS.refocus(keep);
    }
  };
  const drawSide = r => {
    document.body.classList.toggle('live', HS.running().length > 0 && !db.lost);
    document.body.classList.toggle('is-lost', Boolean(db.lost));
    const el = $('.side'),
      y = el.scrollTop;
    el.innerHTML = side(r);
    el.scrollTop = y;
  };
  /* Something changed on its own. If somebody is typing, has unsaved changes or a dialog open, only the sidebar follows now
     and the page follows as soon as they are done. */
  let late = false;
  const held = () => {
    const a = document.activeElement;
    return Boolean(
      HS.dirty ||
      HS.hold?.() ||
      $('dialog[open]') ||
      (a && a.closest?.('.main') && a.matches('textarea, select, input:not([type=checkbox], [type=radio], [type=search], [data-loose])')),
    );
  };
  HS.refresh = () => {
    if (HS.signedOut || db.gone || !db.ready) return;
    if (!held() || db.lost !== HS.wasLost) {
      HS.wasLost = db.lost;
      late = false;
      return HS.update();
    }
    late = true;
    const a = document.activeElement,
      key = a?.closest?.('.side') && HS.focusKey(a);
    drawSide(route());
    if (key) HS.refocus(key);
    HS.tick();
  };
  document.addEventListener('focusout', () => setTimeout(() => late && !held() && HS.refresh()));

  /* The menu on phones. The page behind it is inert, so focus stays inside, and it returns to the Menu button. */
  const menu = (open, stay) => {
    const b = $('.topbar [data-act="menu"]');
    document.body.classList.toggle('side-open', open);
    b.setAttribute('aria-expanded', open);
    $('.main').inert = $('.topbar').inert = open;
    if (open) ($('.side [aria-current]') || $('.side a')).focus();
    else if (!stay) b.focus();
  };
  matchMedia('(min-width: 861px)').addEventListener('change', e => {
    if (e.matches && document.body.classList.contains('side-open')) menu(false, true);
  });

  /* ---------- Starting and stopping ---------- */
  const PORTS = c => `${c.type === 'management' ? 'The management port' : 'Port'} ${c.old} was taken, so HostStick moved it to ${c.new}.`;
  const power = async (name, action, during) => {
    HS.setPending(name, during);
    try {
      const result = await HS.post(HS.srv(name, action));
      const moved = (result.port_changes || []).map(PORTS);
      if (moved.length) (HS.portNotes ||= {})[name] = moved;
      return true;
    } catch (error) {
      HS.toast(`${name}: ${error.message}`, true);
      return false;
    } finally {
      HS.setPending(name, null);
      await HS.poll();
    }
  };
  HS.start = name => (HS.restarted(name), power(name, 'start', 'STARTING'));
  HS.stop = name => power(name, 'stop', 'STOPPING');
  const restart = async name => {
    if (await power(name, 'restart', 'STOPPING')) (HS.restarted(name), HS.toast(name + ' is restarting'));
  };
  const online = (name, title, text, ok, go) => {
    const n = HS.find(name)?.players.length;
    if (!n) return go();
    HS.dialog({
      title,
      body: `<p>${HS.plural(n, 'player')} will be disconnected${text}. The world is saved first.</p>`,
      ok,
      onSubmit() {
        go();
      },
    });
  };
  Object.assign(A, {
    none() {},
    start: name => HS.start(name),
    stop: name => online(name, `Stop ${esc(name)}?`, '', 'Stop server', () => HS.stop(name)),
    restart: name => online(name, `Restart ${esc(name)}?`, ' for about a minute', 'Restart server', () => restart(name)),
    'port-ok': name => {
      delete HS.portNotes[name];
      HS.update();
    },
    reconnect: () => HS.poll(),
    refetch() {
      HS.forget('/api/');
      HS.update();
    },
    theme() {
      const to = dark() ? 'light' : 'dark';
      document.documentElement.dataset.theme = to;
      HS.store.set('theme', to);
      drawSide(route());
      $('.side [data-act="theme"]').focus();
    },
    menu: () => menu(!document.body.classList.contains('side-open')),
    skip() {
      $('.main h1')?.focus();
      $('.main').scrollIntoView();
    },
    'dlg-close'(arg, el) {
      const d = el.closest('dialog');
      if (!d.isBusy?.()) d.close();
    },
    seg(value, el) {
      const name = el.dataset.name;
      HS.segs[name]?.(value);
      document.querySelector(`[data-name="${name}"][aria-checked="true"]`)?.focus();
    },
    async copy(text, el) {
      try {
        await navigator.clipboard.writeText(text);
      } catch {
        /* Browsers only allow the clipboard on https and localhost. Over the network this is the way that works. */
        const x = Object.assign(document.createElement('textarea'), { value: text });
        (el.closest('dialog') || document.body).append(x);
        x.select();
        document.execCommand('copy');
        x.remove();
        el.focus();
      }
      HS.toast('Copied ' + text);
      const svg = el.querySelector('svg'),
        label = el.querySelector('span');
      if (!svg || el.copied) return;
      const old = [svg.outerHTML, label?.textContent];
      el.copied = true;
      svg.outerHTML = HS.icon('check', 18);
      if (label) label.textContent = 'Copied';
      setTimeout(() => {
        el.copied = false;
        const now = el.querySelector('svg');
        if (now) now.outerHTML = old[0];
        if (label) label.textContent = old[1];
      }, 1600);
    },
    eject() {
      const on = HS.running(),
        players = on.reduce((n, s) => n + s.players.length, 0),
        jobs = [...HS.jobs.values()];
      HS.dialog({
        title: 'Stop HostStick?',
        body: `<p>${on.length ? `This stops ${HS.plural(on.length, 'server')}${players ? ` and disconnects ${HS.plural(players, 'player')}` : ''}. Worlds are saved first.` : 'No server is running.'}${jobs.length ? ` HostStick also finishes ${esc(HS.names(jobs))}.` : ''}</p><p>Keep the drive plugged in until this page says you can unplug it.</p>`,
        ok: on.length ? 'Stop everything' : 'Stop HostStick',
        onSubmit() {
          leave();
        },
      });
    },
  });

  /* ---------- Stop and unplug ----------
     HostStick stops answering before its servers are down. So the panel stops the servers first and waits until each one is off,
     and only then asks HostStick itself to stop. "You can unplug" appears when nothing answers any more. */
  HS.waiting = () => {
    const n = HS.running().length,
      jobs = [...HS.jobs.values()],
      list = [n ? HS.plural(n, 'server') : '', jobs.length ? HS.names(jobs) : ''].filter(Boolean);
    return list.length ? `Waiting for ${esc(list.join(' and '))}.` : 'Almost done.';
  };
  const pause = ms => new Promise(done => setTimeout(done, ms));
  const leave = async () => {
    db.leaving = true;
    HS.dirty = null;
    HS.update();
    const failed = new Set();
    try {
      while (HS.running().length || HS.jobs.size) {
        await Promise.all(
          HS.running()
            .filter(s => s.state === 'RUNNING')
            .map(async s => {
              if (await HS.stop(s.name)) return failed.delete(s.name);
              if (failed.has(s.name)) throw new Error(`${s.name} did not stop. The drive is still in use.`);
              failed.add(s.name);
            }),
        );
        await pause(700);
        await HS.poll();
        if (db.lost) throw new Error('HostStick stopped answering. Check that it has ended before you unplug the drive.');
        HS.update();
      }
      await HS.post('/api/hoststick/shutdown');
    } catch (error) {
      db.leaving = false;
      HS.update();
      return HS.toast(error.message, true);
    }
    HS.stopPolling();
    for (let quiet = 0; quiet < 2;) {
      await pause(700);
      quiet = await HS.get('/api').then(
        () => 0,
        () => quiet + 1,
      );
    }
    db.gone = true;
    document.title = 'You can unplug the drive - HostStick';
    document.body.className = '';
    document.body.innerHTML = `<main class="gone"><div class="page">${HS.stick({ live: false, out: true })}<div class="stick-say"><div><h1 tabindex="-1">You can unplug the drive</h1><p>HostStick has stopped and all worlds are saved. Start it from the drive to open this page again.</p></div></div></div></main>`;
    $('h1').focus();
  };

  /* ---------- Clicks ---------- */
  document.addEventListener('click', e => {
    const el = e.target.closest('[data-act]');
    if (el) {
      if (el.getAttribute('aria-disabled') === 'true' || el.hasAttribute('aria-disabled')) return;
      const f = A[el.dataset.act];
      if (!f) return console.error('No action', el.dataset.act);
      if (el.tagName !== 'A') e.preventDefault();
      return f(el.dataset.arg, el);
    }
    const a = e.target.closest('a[href^="/"]');
    if (!a || a.target || a.hasAttribute('download') || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    HS.go(a.getAttribute('href'));
  });
  document.addEventListener('change', e => {
    const f = A[e.target.dataset.change];
    f && f(e.target.dataset.arg, e.target);
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && document.body.classList.contains('side-open')) menu(false);
    const r = e.target.closest?.('[role=radiogroup]');
    if (!r || !/^Arrow/.test(e.key)) return;
    const b = [...r.querySelectorAll('button')],
      i = b.indexOf(e.target);
    if (i < 0) return;
    e.preventDefault();
    const n = b[(i + (/Right|Down/.test(e.key) ? 1 : -1) + b.length) % b.length];
    n.focus();
    n.click();
  });

  HS.screens.missing = {
    render: () => HS.pageHead('Page not found', 'This address does not exist in HostStick.', HS.btn('All servers', { href: '/' })),
  };

  setInterval(() => {
    if (db.lost) return;
    for (const s of db.servers) if (s.state === 'RUNNING') s.up += 1;
    HS.tick();
  }, 1000);

  HS.boot = async () => {
    if (HS.isRemote()) {
      const status = await HS.get('/api/remote/status').catch(() => ({}));
      if (!status.authenticated) return HS.signIn('');
    }
    await HS.poll();
    HS.update();
    HS.checkUpdate?.();
  };
})(window.HS);
