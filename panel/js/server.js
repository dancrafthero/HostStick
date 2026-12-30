/* One server: head, tabs, overview and console. The other tabs live in their own files and add themselves to HS.tabs:
   HS.tabs.<id> = {label, render(server) -> html, mount?(root, server, fresh) -> unmount?} */
(function (HS) {
  const { db, esc } = HS,
    A = HS.actions;
  const T = (HS.tabs = {}),
    ORDER = ['overview', 'console', 'players', 'mods', 'files', 'backups', 'settings'];

  /* ---------- Overview ---------- */
  let shareMode = null;
  HS.segs.share = v => {
    shareMode = v;
    HS.update();
  };
  const share = s => {
    const relay = HS.relayAddr(s),
      mode = shareMode || (relay ? 'relay' : 'lan');
    const access = (kind, on, title, hint) =>
      `<div class="rows access">${HS.setting('acc-' + kind, title, hint, HS.switch_('acc-' + kind, on, { act: 'access-' + kind, arg: s.name }), true)}</div>`;
    const lan = `${s.lanOn ? HS.address_(HS.lan(s)) + '<p class="muted">Works for everyone on the same network as this computer.</p>' : HS.address_('127.0.0.1:' + s.port) + '<p class="muted">Works on this computer only.</p>'}${access('local', s.lanOn, 'Let others on this network join', s.state === 'RUNNING' ? 'Applies after a restart.' : '')}`;
    const web = !db.relay.configured
      ? `<p>No relay is set up, so friends outside your network cannot join yet.</p><div>${HS.btn('Set up a relay', { href: '/network' })}</div>`
      : `${relay ? HS.address_(relay) + '<p class="muted">Works from anywhere. Friends paste it under Multiplayer, Add server.</p>' : `<p>${s.relayOn ? 'Connecting to the relay.' : 'This server is not published, so the relay has no address for it.'}</p>`}${access('relay', s.relayOn, 'Publish through the relay', '')}`;
    return `<section class="stack box"><div class="bar"><h2>Address for friends</h2>${HS.seg(
      'share',
      mode,
      [
        ['relay', 'Over the internet'],
        ['lan', 'Same network'],
      ],
      'Which address',
    )}</div>${mode === 'relay' ? web : lan}</section>`;
  };
  const access = kind => async (name, el) => {
    try {
      await HS.post(HS.srv(name, 'access'), { [kind]: el.checked });
    } catch (error) {
      el.checked = !el.checked;
      HS.toast(error.message, true);
    }
    HS.poll();
  };
  A['access-local'] = access('local');
  A['access-relay'] = access('relay');

  const people = s => {
    const n = s.players.length;
    const list = n
      ? `<ul class="rows">${s.players
          .slice(0, 8)
          .map(p => `<li class="row">${HS.head(p, 28)}<span class="grow strong">${esc(p)}</span></li>`)
          .join('')}</ul>${n > 8 ? `<p class="muted">and ${n - 8} more</p>` : ''}`
      : `<p class="muted">${s.state !== 'RUNNING' ? 'Players show up here once the server runs.' : s.ready ? 'Send the address to your friends.' : 'The world is loading. Players can join in a moment.'}</p>`;
    return `<section class="stack"><div class="bar"><h2>${n ? HS.plural(n, 'player') + ' online' : 'Nobody online'}</h2><a class="link" href="${HS.url(s.name, 'players')}">Manage players</a></div>${list}</section>`;
  };
  const details = s => {
    const backups = HS.res(HS.srv(s.name, 'backups')),
      newest = (backups.data || []).reduce((a, b) => Math.max(a, b.created_at || 0), 0),
      size = db.drive.servers?.[s.name];
    return `<section class="stack"><h2>Details</h2>${HS.kv([
      ['Memory', s.state === 'RUNNING' ? `${HS.live('mem', s)} of ${HS.gb(s.memMax)}` : `Up to ${HS.gb(s.memMax)}`],
      ['Port', s.port],
      ...(size ? [['On the drive', HS.bytes(size)]] : []),
      ['Last backup', newest ? HS.when(newest) : backups.data ? 'Never' : ''],
      ['Folder', `<code>servers/${esc(s.name)}</code>`],
    ])}</section>`;
  };
  T.overview = {
    label: 'Overview',
    render: s => `<div class="cols"><div class="stack roomy">${share(s)}${people(s)}</div>${details(s)}</div>`,
  };

  /* ---------- Console ---------- */
  const PARSE = /^\[(\d\d:\d\d:\d\d)(?: (\w+))?\](?: \[([^\]]*)\])*: ?(.*)$/;
  const line = text => {
    const m = text.match(PARSE),
      level = m && (m[2] || (m[3] || '').split('/').pop()),
      kind = level === 'WARN' ? 'w' : /ERROR|FATAL/.test(level || '') ? 'e' : '';
    return m
      ? `<p class="${kind}"><time>${m[1]}</time><span>${esc(m[4])}</span></p>`
      : `<p class="c"><span></span><span>${esc(text)}</span></p>`;
  };
  const terms = {},
    history = [];
  T.console = {
    label: 'Console',
    render(s) {
      const on = s.state === 'RUNNING';
      return `<div class="stack tight"><div class="term"><div class="term-out" role="log" aria-label="Server output" tabindex="0"></div><form><label class="sr" for="cmd">Command</label><input id="cmd" data-loose autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="${on ? 'Command, for example: say hello' : 'Start the server to send commands'}" ${on ? '' : 'disabled'}><button class="btn" ${on ? '' : 'disabled'}>Send</button></form></div><div class="bar"><p class="muted small">Arrow up brings back earlier commands.</p><a class="link small" href="${HS.srv(s.name, 'download?path=server.log')}" download>Download the whole log</a></div></div>`;
    },
    mount(root, s, fresh) {
      const mem = (terms[s.name] ||= { v: '', end: true, top: 0, lines: null }),
        out = root.querySelector('.term-out'),
        form = root.querySelector('.term form'),
        input = root.querySelector('#cmd');
      let at = history.length,
        alive = true,
        timer = 0;
      const draw = () => {
        const atEnd = out.scrollHeight - out.scrollTop - out.clientHeight < 40,
          top = out.scrollTop;
        out.innerHTML = mem.lines?.length
          ? mem.lines.map(line).join('')
          : `<p class="c"><span></span><span>${mem.lines ? 'No output yet. Start the server to see it here.' : 'Loading'}</span></p>`;
        out.scrollTop = atEnd ? out.scrollHeight : top;
      };
      draw();
      out.scrollTop = fresh || mem.end ? out.scrollHeight : mem.top;
      input.value = mem.v;
      const read = async () => {
        clearTimeout(timer);
        try {
          const { lines } = await HS.get(HS.srv(s.name, 'logs?lines=500'));
          if (!alive) return;
          if (JSON.stringify(lines) !== JSON.stringify(mem.lines)) {
            mem.lines = lines;
            if (getSelection().toString() === '' || !out.contains(getSelection().anchorNode)) draw();
          }
        } catch {}
        if (alive) timer = setTimeout(read, 1500);
      };
      read();
      input.addEventListener('keydown', e => {
        if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
        e.preventDefault();
        at = Math.max(0, Math.min(history.length, at + (e.key === 'ArrowUp' ? -1 : 1)));
        input.value = history[at] || '';
      });
      form.addEventListener('submit', async e => {
        e.preventDefault();
        const command = input.value.trim().replace(/^\//, '');
        if (!command) return;
        history.push(command);
        at = history.length;
        input.value = '';
        out.scrollTop = out.scrollHeight;
        try {
          await HS.post(HS.srv(s.name, 'console'), { command });
          setTimeout(read, 150);
        } catch (error) {
          input.value = command;
          HS.toast(error.message, true);
        }
      });
      return () => {
        alive = false;
        clearTimeout(timer);
        Object.assign(mem, { v: input.value, top: out.scrollTop, end: out.scrollHeight - out.scrollTop - out.clientHeight < 40 });
      };
    },
  };

  /* ---------- After a crash. Advice has to fit this computer and what already runs on it. ---------- */
  const crash = s => {
    const last = s.crash?.line ? ` The log says <code>${esc(s.crash.line)}</code>` : '';
    if (!s.crash?.memory)
      return HS.note(`<p class="strong">The server stopped by itself</p><p>The console shows what happened.${last}</p>`, {
        bad: true,
        end: HS.btn('Open console', { href: HS.url(s.name, 'console') }),
      });
    const max = HS.memLimit(),
      others = HS.running().filter(x => x.name !== s.name),
      taken = Math.round(others.reduce((a, x) => a + x.memMax, 0)),
      now = HS.gb(s.memMax),
      next = Math.min(Math.ceil(s.memMax) + 2, max);
    const [text, end] =
      next <= s.memMax
        ? [
            `It has ${now}, and this computer cannot give it more. Fewer mods or a lower render distance help.`,
            HS.btn('Open settings', { href: HS.url(s.name, 'settings'), main: true }),
          ]
        : next + taken <= max
          ? [
              `It has ${now}. This computer has room for ${next} GB.`,
              HS.btn(`Give it ${next} GB and start`, { act: 'more-mem', arg: s.name, main: true }),
            ]
          : [
              `It has ${now}. ${esc(
                HS.names(
                  others.map(x => x.name),
                  2,
                ),
              )} may already take ${taken} of the ${Math.round(db.host.memTotal)} GB in this computer. Stop ${others.length > 1 ? 'one of them' : 'it'} before you start this one with more.`,
              HS.btn(`Give it ${next} GB`, { act: 'set-mem', arg: s.name, main: true }),
            ];
    return HS.note(`<p class="strong">The server ran out of memory</p><p>${text}${last}</p>`, { bad: true, end });
  };
  const more = async name => {
    const s = HS.find(name),
      next = Math.min(Math.ceil(s.memMax) + 2, HS.memLimit());
    await HS.post(HS.srv(name, 'settings'), { general: { memory_min_mb: Math.round(s.memMin * 1024), memory_max_mb: next * 1024 } });
    HS.reload(HS.srv(name, 'settings'));
    return next;
  };
  A['more-mem'] = name =>
    more(name).then(
      () => HS.start(name),
      e => HS.toast(e.message, true),
    );
  A['set-mem'] = name =>
    more(name).then(
      gb => {
        HS.toast(`${name} can now use ${gb} GB`);
        HS.poll();
      },
      e => HS.toast(e.message, true),
    );

  /* ---------- The page ---------- */
  const edges = n => {
    const f = () => {
      n.classList.toggle('more-l', n.scrollLeft > 4);
      n.classList.toggle('more-r', n.scrollLeft + n.clientWidth < n.scrollWidth - 4);
    };
    n.addEventListener('scroll', f, { passive: true });
    f();
  };
  HS.screens.server = {
    render([name, tab]) {
      const s = HS.find(name);
      if (!s)
        return HS.pageHead(
          'Server not found',
          `There is no server called ${esc(name)} on this drive.`,
          HS.btn('All servers', { href: '/' }),
        );
      const t = T[tab] ? tab : 'overview',
        on = s.state === 'RUNNING',
        moved = HS.portNotes?.[name];
      return `<div class="stack group"><header class="head">${HS.srvImg(s, 64)}<div class="grow"><h1>${esc(s.name)}</h1><p class="cluster facts">${HS.state(s)}${on && s.ready ? `<span>for ${HS.live('up', s)}</span>` : ''}<span>${esc(HS.softName(s.software))} ${esc(s.version)}</span></p></div><div class="cluster">${on ? HS.btn('Restart', { act: 'restart', arg: name, icon: 'restart' }) : ''}${HS.power(s, s.state === 'STOPPED')}</div></header>
${s.state === 'CRASHED' ? crash(s) : ''}${moved ? HS.note(`<p class="strong">The port changed</p><p>${moved.map(esc).join(' ')} Friends need the new address.</p>`, { end: HS.btn('Got it', { act: 'port-ok', arg: name }) }) : ''}
<nav class="tabs" aria-label="${esc(name)}">${ORDER.filter(k => T[k])
        .map(
          k =>
            `<a href="${HS.url(name, k)}"${k === t ? ' aria-current="page"' : ''}>${typeof T[k].label === 'function' ? T[k].label(s) : T[k].label}</a>`,
        )
        .join('')}</nav></div>${T[t].render(s)}`;
    },
    mount(root, [name, tab], fresh) {
      const s = HS.find(name),
        bar = root.querySelector('.tabs');
      if (!s) return;
      root.querySelector('.tabs [aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' });
      if (bar) edges(bar);
      if (fresh) scrollTo(0, 0);
      return (T[tab] || T.overview).mount?.(root, s, fresh);
    },
  };
})(window.HS);
