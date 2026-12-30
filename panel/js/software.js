/* Server software: what exists, what is on the drive, and downloads with their progress. */
(function (HS) {
  const { esc } = HS;
  /* Order and wording of every place that offers software. */
  HS.software = [
    ['paper', 'Runs faster than Vanilla and takes plugins. A good choice for most servers with friends.'],
    ['vanilla', 'The original from Mojang. No plugins, no mods.'],
    ['fabric', 'For mods. Light, and quick with new Minecraft versions.'],
    ['forge', 'For mods. The one most big modpacks were made for.'],
    ['neoforge', 'For mods. The successor of Forge for newer versions.'],
    ['purpur', 'Like Paper, with many more gameplay settings.'],
    ['spigot', 'Takes plugins. HostStick builds it on this computer, which takes several minutes.'],
    ['bukkit', 'The oldest plugin server. Only needed for very old plugins. Built on this computer.'],
    ['sponge', 'Takes Sponge plugins.'],
  ];
  const path = id => (id === 'vanilla' ? '/api/minecraft/versions?snapshots=true' : '/api/minecraft/software/versions?software=' + id);
  /* Newest first: [{version, installed, type}], or null while the list is on its way. */
  HS.versionsRes = id => HS.res(path(id));
  HS.versions = id => HS.versionsRes(id).data;
  HS.loadVersions = id => HS.load(path(id));
  HS.reloadVersions = id => HS.reload(path(id));
  HS.isInstalled = (id, version) => Boolean(HS.peek(path(id))?.some(v => v.version === version && v.installed));

  /* Running downloads: key -> {software, version, pct, text, error}. They keep going when you change the page. */
  const jobs = new Map();
  HS.installJob = (id, version) => jobs.get(id + ' ' + version);
  const show = j =>
    document.querySelectorAll(`[data-job="${CSS.escape(j.key)}"]`).forEach(el => {
      el.querySelector('i').style.width = (j.pct ?? 0) + '%';
      el.classList.toggle('unsure', j.pct == null);
      el.querySelector('[data-text]').textContent = j.text;
    });
  HS.jobBar = j =>
    `<div class="job${j.pct == null ? ' unsure' : ''}" data-job="${esc(j.key)}"><span class="small" data-text>${esc(j.text)}</span><div class="meter"><i style="width:${j.pct ?? 0}%"></i></div></div>`;
  const label = (id, version) => `${HS.softName(id)} ${version}`;
  /* Resolves when the version is on the drive, rejects with the reason when it is not. */
  HS.install = (id, version, onStep) => {
    const key = id + ' ' + version;
    if (jobs.has(key)) return jobs.get(key).done;
    const job = { key, software: id, version, pct: null, text: 'Starting download' };
    jobs.set(key, job);
    const run = async () => {
      const { job: ticket } = await HS.post('/api/minecraft/software/install', { software: id, version });
      let missed = 0;
      for (;;) {
        await new Promise(done => setTimeout(done, 700));
        let s;
        try {
          s = await HS.get('/api/minecraft/software/install/status?job=' + encodeURIComponent(ticket));
          missed = 0;
        } catch (error) {
          if (++missed > 20) throw error;
          continue;
        }
        if (s.status === 'done') return;
        if (s.status === 'error' || !s.status) throw new Error(s.error || 'The download stopped.');
        job.pct = typeof s.progress === 'number' ? Math.min(100, s.progress) : null;
        job.text = job.pct == null ? 'Working on it' : `Downloading, ${Math.round(job.pct)}%`;
        show(job);
        onStep?.(job);
      }
    };
    job.done = HS.work('the download of ' + label(id, version), run()).finally(async () => {
      jobs.delete(key);
      await HS.reloadVersions(id);
      HS.refresh();
    });
    HS.refresh();
    return job.done;
  };
  HS.actions.install = async key => {
    const [id, version] = key.split(' ');
    try {
      await HS.install(id, version);
      HS.toast(label(id, version) + ' is on the drive');
    } catch (error) {
      HS.toast(`${label(id, version)}: ${error.message}`, true);
    }
  };
})(window.HS);
