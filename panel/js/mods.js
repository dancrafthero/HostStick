/* Mods and plugins tab. Search and install come from Modrinth through HostStick. Files can only change while the server is stopped. */
(function (HS) {
  const { esc } = HS,
    A = HS.actions,
    D = HS.drafts;
  const KIND = {
    paper: 'plugin',
    purpur: 'plugin',
    spigot: 'plugin',
    bukkit: 'plugin',
    folia: 'plugin',
    sponge: 'plugin',
    fabric: 'mod',
    quilt: 'mod',
    forge: 'mod',
    neoforge: 'mod',
  };
  const kind = s => KIND[s.software] || '';
  const path = s => HS.srv(s.name, 'mods');
  const view = {}; // server name -> installed or find
  const busy = new Set(); // "server project" while it installs
  const found = {}; // server name -> {q, hits, total, error, loading}

  const count = n => (n >= 1e6 ? `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)} million` : n.toLocaleString('en'));
  const cube = n => `<span class="mod-ic" style="width:${n}px;height:${n}px">${HS.icon('cube')}</span>`;
  const icon = (url, n) =>
    /^https:/.test(url || '')
      ? `<img class="mod-ic" src="${esc(url)}" width="${n}" height="${n}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">`
      : cube(n);
  /* An icon that does not load, for example without internet, turns into the cube. */
  document.addEventListener(
    'error',
    e => {
      if (e.target.matches?.('img.mod-ic')) e.target.outerHTML = cube(e.target.width);
    },
    true,
  );

  /* One card is one project. Description and buttons sit on the same lines in every card of a row. */
  const card = (s, h, installed) => {
    const loading = busy.has(s.name + ' ' + h.project_id),
      has = installed.some(m => m.project_id === h.project_id);
    const state = has
      ? `<span class="state">${HS.icon('check', 18)}Installed</span>`
      : loading
        ? HS.btn('Installing', { busy: true, act: 'none' })
        : HS.btn('Install', {
            act: 'mod-install',
            arg: h.project_id,
            aria: 'Install ' + h.title,
            off: HS.isUp(s) ? 'Stop the server first' : '',
          });
    return `<li class="mod-card">${icon(h.icon_url, 48)}<div class="mod-head"><h3>${esc(h.title)}</h3><p class="small muted">by ${esc(h.author)}</p><p class="small muted">${count(h.downloads)} downloads</p></div><p class="mod-text">${esc(h.description)}</p><div class="mod-foot"><a class="small" href="${esc(h.project_url)}" target="_blank" rel="noopener" aria-label="${esc(h.title)} on Modrinth">View on Modrinth</a>${state}</div></li>`;
  };
  const results = (s, data) => {
    const f = found[s.name],
      what = kind(s),
      on = `${esc(HS.softName(s.software))} ${esc(s.version)}`;
    if (f?.error)
      return HS.note(`<p class="strong">Modrinth could not be searched</p><p>${esc(f.error)}</p>`, {
        end: HS.btn('Try again', { act: 'mod-again', arg: s.name }),
      });
    if (!f?.hits) return '<p class="muted waiting"><i class="spin"></i>Loading</p>';
    if (!f.hits.length)
      return HS.empty(
        `No ${what} found`,
        `Nothing on Modrinth for ${on} matches "${esc(f.q)}".`,
        HS.btn('Clear search', { act: 'mod-clear', arg: s.name }),
      );
    return `<p class="muted small" role="status">${f.q ? `${HS.plural(f.total, what)} for ${on}${f.total > f.hits.length ? `, the best ${f.hits.length} are shown` : ''}` : `Most downloaded for ${on}`}</p><ul class="mod-grid">${f.hits.map(h => card(s, h, data.installed)).join('')}</ul>`;
  };
  const paint = s => {
    const box = document.getElementById('hits'),
      data = HS.peek(path(s));
    if (box && data && HS.route().args[0] === s.name) box.innerHTML = results(HS.find(s.name) || s, data);
  };
  let timer = 0;
  const find = s => {
    const q = (D['mq:' + s.name] || '').trim(),
      run = (found[s.name] = { ...found[s.name], q, error: '', run: (found[s.name]?.run || 0) + 1 });
    HS.get(HS.srv(s.name, 'mods/search?q=' + encodeURIComponent(q)))
      .then(
        r => ({ hits: r.hits, total: r.total_hits ?? r.hits.length }),
        e => ({ error: e.message }),
      )
      .then(r => {
        if (found[s.name].run !== run.run) return;
        Object.assign(found[s.name], r);
        paint(s);
      });
  };

  const row = (s, m, what) => {
    const name = m.title || m.filename,
      text = m.description || 'Added by hand';
    return `<li class="st-mod" data-q="${esc((name + ' ' + text).toLowerCase())}">${icon(m.icon_url, 40)}<div class="st-m-name"><span class="strong">${esc(name)}</span><span class="small muted">${esc(text)}</span></div><span class="st-m-ver">${esc(m.version_number || '')}</span><span class="st-m-size">${HS.bytes(m.size_bytes)}</span>${HS.btn('Remove ' + name, { act: 'mod-remove', arg: m.filename, icon: 'trash', iconOnly: true, plain: true, off: HS.isUp(s) ? `Stop the server to remove a ${what}` : '' })}</li>`;
  };

  HS.tabs.mods = {
    label: s => ({ plugin: 'Plugins', mod: 'Mods' })[kind(s)] || 'Mods and plugins',
    render(s) {
      const what = kind(s);
      if (!what)
        return HS.empty(
          `${esc(HS.softName(s.software))} cannot load mods or plugins`,
          'Create a server with Paper to use plugins, or with Fabric to use mods.',
          HS.btn('New server', { act: 'create', main: HS.leads(s) }),
        );
      const res = HS.res(path(s)),
        d = res.data;
      if (!d) return HS.wait(res);
      const v = view[s.name] || (d.installed.length ? 'installed' : 'find'),
        many = what + 's';
      const stop = HS.isUp(s)
        ? HS.note(
            `<p class="strong">Stop the server to change ${many}</p><p>You can look around while it runs. Installing and removing needs a stopped server.</p>`,
            s.state === 'RUNNING' ? { end: HS.btn('Stop', { act: 'stop', arg: s.name, icon: 'stop', aria: 'Stop ' + s.name }) } : {},
          )
        : '';
      const list = d.installed.length
        ? `<ul class="rows" id="mods">${d.installed.map(m => row(s, m, what)).join('')}</ul>${HS.noMatch('mods', 'installed ' + what)}`
        : HS.empty(`No ${many} installed`, `Find one on Modrinth, or put a .jar file into the ${esc(d.folder)} folder on the Files tab.`);
      const none =
        d.compatibility?.supported === false ? HS.empty(`Modrinth has no ${many} for this version`, esc(d.compatibility.message)) : '';
      return `<section class="stack"><div class="bar">${HS.seg(
        'modview',
        v,
        [
          ['installed', `Installed (${d.installed.length})`],
          ['find', 'Find on Modrinth'],
        ],
        'View',
      )}${v === 'find' ? (none ? '' : HS.search('mq', `Search ${many}`, 'mq:' + s.name)) : d.installed.length > 8 ? HS.search('mf', `Filter ${d.installed.length} ${many}`, 'mf:' + s.name, 'mods') : ''}</div>${stop}${v === 'find' ? none || `<div class="stack" id="hits">${results(s, d)}</div>` : list}</section>`;
    },
    mount(root, s, fresh) {
      if (!kind(s)) return;
      if (fresh) HS.reload(path(s));
      HS.refilter(root);
      if (!root.querySelector('#hits')) return;
      if (!found[s.name]) find(s);
      root.querySelector('#mq').addEventListener('input', () => {
        clearTimeout(timer);
        timer = setTimeout(() => find(s), 350);
      });
    },
  };
  HS.segs.modview = v => {
    view[HS.current().name] = v;
    HS.update();
  };

  Object.assign(A, {
    'mod-clear'(name) {
      D['mq:' + name] = '';
      find(HS.find(name));
      HS.update();
      document.getElementById('mq')?.focus();
    },
    'mod-again'(name) {
      found[name].hits = null;
      find(HS.find(name));
      paint(HS.find(name));
    },
    async 'mod-install'(id) {
      const s = HS.current(),
        hit = found[s.name].hits.find(h => h.project_id === id),
        key = s.name + ' ' + id;
      view[s.name] = 'find';
      busy.add(key);
      paint(s);
      try {
        const before = HS.peek(path(s)).installed.length;
        const { installed } = await HS.work('the download of ' + hit.title, HS.post(HS.srv(s.name, 'mods/install'), { project_id: id }));
        const extra = installed.length - before - 1;
        HS.toast(`${hit.title} is installed${extra > 0 ? `, with ${HS.plural(extra, 'file')} it needs` : ''}`);
      } catch (error) {
        HS.toast(`${hit.title}: ${error.message}`, true);
      }
      busy.delete(key);
      await HS.reload(path(s));
      HS.refresh();
      paint(s);
    },
    'mod-remove'(file) {
      const s = HS.current(),
        d = HS.peek(path(s)),
        m = d.installed.find(x => x.filename === file);
      HS.confirm({
        title: `Remove ${esc(m.title || file)}?`,
        bad: true,
        ok: `Remove ${kind(s)}`,
        working: 'Removing',
        body: `<p>This deletes <code>${esc(file)}</code> from the ${esc(d.folder)} folder. Its settings stay on the drive.</p>`,
        async done() {
          await HS.post(HS.srv(s.name, 'mods/remove'), { filename: file });
          await HS.reload(path(s));
        },
      });
    },
  });
})(window.HS);
