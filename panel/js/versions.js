/* Versions: the server software on the drive, and getting more of it. */
(function (HS) {
  const { db, esc } = HS,
    A = HS.actions;
  const V = { soft: 'paper', q: '', previews: false, open: {} };
  const name = id => HS.softName(id);
  const users = (id, version) => db.servers.filter(s => s.software === id && s.version === version);
  /* 1.21.4 belongs to 1.21, and 26.4.1 to 26.4 */
  const family = v => (HS.isPreview(v) ? 'Previews' : v.version.split('.').slice(0, 2).join('.'));

  const installed = () =>
    HS.software.flatMap(([id]) => (HS.versionsRes(id).data || []).filter(v => v.installed).map(v => ({ id, version: v.version })));
  const link = s => `<a href="${HS.url(s.name)}">${esc(s.name)}</a>`;
  const mine = ({ id, version }) => {
    const u = users(id, version),
      used = u.slice(0, 3).map(link).join(', ') + (u.length > 3 ? ` and ${u.length - 3} more` : '');
    return `<li class="inst"><span class="strong">${esc(name(id))} ${esc(version)}</span><span></span><span class="by">${u.length ? 'Used by ' + used : '<span class="muted">Not used by any server</span>'}</span>${u.length ? '<span></span>' : `<span class="acts">${HS.btn('Remove', { act: 'v-remove', arg: id + ' ' + version, aria: `Remove ${name(id)} ${version}` })}</span>`}</li>`;
  };
  const row = v => {
    const key = V.soft + ' ' + v.version,
      job = HS.installJob(V.soft, v.version);
    return `<li><span class="strong">${esc(v.version)}</span>${job ? HS.jobBar(job) : v.installed ? `<span class="state muted">${HS.icon('check', 18)}On this drive</span>` : HS.btn('Install', { act: 'install', arg: key, aria: `Install ${name(V.soft)} ${v.version}` })}</li>`;
  };
  const list = () => {
    const res = HS.versionsRes(V.soft),
      q = V.q.trim().toLowerCase();
    if (!res.data || (res.error && !res.data.length)) return HS.wait({ ...res, data: null });
    const groups = new Map();
    for (const v of res.data)
      if ((V.previews || !HS.isPreview(v)) && v.version.toLowerCase().includes(q))
        groups.set(family(v), [...(groups.get(family(v)) || []), v]);
    if (!groups.size)
      return HS.empty(
        q ? `No ${esc(name(V.soft))} version matches "${esc(V.q)}"` : `No ${esc(name(V.soft))} versions found`,
        q ? 'Check the number, or pick other software.' : 'Check the internet connection and load the list again.',
        q ? HS.btn('Clear search', { act: 'v-clear' }) : HS.btn('Load again', { act: 'v-refresh' }),
      );
    return `<div class="rows">${[...groups].map(([g, vs], i) => `<details class="fold" data-group="${esc(g)}"${q || (V.open[V.soft + g] ?? i === 0) ? ' open' : ''}><summary><h3>${esc(g)}</h3><span class="muted">${HS.plural(vs.length, 'version')}</span></summary><ul class="vers">${vs.map(row).join('')}</ul></details>`).join('')}</div>`;
  };

  HS.screens.versions = {
    render() {
      const have = installed(),
        loading = HS.software.some(([id]) => HS.versionsRes(id).loading && !HS.versions(id)),
        java = db.drive.parts?.find(p => p.id === 'software')?.gb;
      return `${HS.pageHead('Versions', 'The server software on the drive. Every server gets its own copy of it.')}
<section class="stack"><div class="bar"><h2>On this drive</h2>${java ? `<p class="muted">${HS.gb(java)} with Java</p>` : ''}</div>${have.length ? `<ul class="rows">${have.map(mine).join('')}</ul>` : loading ? HS.wait({}) : '<p class="muted">Nothing yet. Install a version below, or make a server and HostStick downloads what it needs.</p>'}</section>
<section class="stack"><h2>Get another version</h2>
<div class="pick"><div class="as-seg">${HS.seg(
        'v-soft',
        V.soft,
        HS.software.map(([id]) => [id, name(id)]),
        'Software',
      )}</div><div class="as-select field"><label for="v-soft">Software</label>${HS.select(
        'v-soft',
        V.soft,
        HS.software.map(([id]) => [id, name(id)]),
        'data-change="v-soft"',
      )}</div><p>${HS.software.find(x => x[0] === V.soft)[1]}</p></div>
<div class="bar"><div class="vfind"><label class="sr" for="v-q">Search versions</label>${HS.input('v-q', V.q, 'type="search" placeholder="Search, for example 1.20" autocomplete="off" spellcheck="false"')}</div><div class="cluster"><label class="cluster" for="v-previews">${HS.switch_('v-previews', V.previews, { act: 'v-previews' })}<span>Show previews</span></label>${HS.btn('Load the list again', { act: 'v-refresh', icon: 'restart', iconOnly: true, plain: true })}</div></div>
<div id="v-list">${list()}</div></section>`;
    },
    mount(root) {
      const q = root.querySelector('#v-q'),
        box = root.querySelector('#v-list');
      q.oninput = () => {
        V.q = q.value;
        box.innerHTML = list();
      };
      box.addEventListener('click', e => {
        const summary = e.target.closest('summary');
        if (summary && !V.q) V.open[V.soft + summary.parentNode.dataset.group] = !summary.parentNode.open;
      });
    },
  };
  HS.segs['v-soft'] = id => {
    V.soft = id;
    HS.update();
  };
  Object.assign(A, {
    'v-soft'(_, el) {
      V.soft = el.value;
      el.blur();
      HS.update();
      document.getElementById('v-soft').focus();
    },
    'v-previews'(_, el) {
      V.previews = el.checked;
      HS.update();
    },
    'v-clear'() {
      V.q = '';
      HS.update();
      document.getElementById('v-q').focus();
    },
    async 'v-refresh'() {
      try {
        await HS.post('/api/minecraft/versions/refresh');
        await HS.reloadVersions(V.soft);
        HS.toast('The list is up to date');
      } catch (error) {
        HS.toast(error.message, true);
      }
    },
    'v-remove'(key) {
      const [software, version] = key.split(' ');
      HS.confirm({
        title: `Remove ${esc(name(software))} ${esc(version)}?`,
        body: '<p>No server uses it. You can install it again at any time.</p>',
        ok: 'Remove version',
        bad: true,
        working: 'Removing',
        async done() {
          await HS.post('/api/minecraft/software/remove', { software, version });
          await HS.reloadVersions(software);
          HS.poll();
        },
      });
    },
  });
})(window.HS);
