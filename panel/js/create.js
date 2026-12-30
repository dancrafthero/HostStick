/* New server: name, software and version, memory. Everything else waits behind one fold.
   The dialog downloads the software if needed, creates the server and copies an imported world, in that order. */
(function (HS) {
  const { db, esc } = HS;
  const GB = 1024 ** 3,
    UPLOADS = 3,
    MAX_FILE = 512 * 1024 ** 2;
  const WORLD_TYPES = [
    ['normal', 'Default'],
    ['flat', 'Superflat'],
    ['large_biomes', 'Large biomes'],
    ['amplified', 'Amplified'],
    ['single_biome_surface', 'Single biome'],
  ];
  const RANGES = [
    ['c-max', 1, 1000],
    ['c-view', 2, 32],
    ['c-sim', 3, 32],
  ];

  /* Same rules as core/servers.py. Used for renaming too. */
  HS.nameError = (name, self) => {
    const wrong = [...name].find(c => /[^A-Za-z0-9._-]/.test(c));
    if (!name) return 'Enter a name.';
    if (/\s/.test(name)) return 'Spaces are not allowed. Use a hyphen instead.';
    if (wrong) return `${wrong} is not allowed. Use letters, digits, dot, underscore and hyphen.`;
    if (!/^[A-Za-z0-9]/.test(name)) return 'Start with a letter or a digit.';
    if (name.length > 64) return `${name.length} characters. At most 64 fit.`;
    if (db.servers.some(s => s.name !== self && s.name.toLowerCase() === name.toLowerCase()))
      return 'You already have a server with this name.';
    return '';
  };
  HS.isPreview = v => ['snapshot', 'old_beta', 'old_alpha'].includes(v.type) || /-(rc|pre|snapshot|alpha|beta)|^\d\dw\d\d/i.test(v.version);

  /* A picked folder can hold the world itself or wrap it once more. The world is where level.dat is. */
  const findWorld = files => {
    const level = files
      .filter(f => f.name === 'level.dat')
      .sort((a, b) => a.webkitRelativePath.split('/').length - b.webkitRelativePath.split('/').length)[0];
    if (!level) return null;
    const root = level.webkitRelativePath.slice(0, -'level.dat'.length);
    /* session.lock belongs to the game that had the world open. Empty files carry nothing and HostStick refuses them. */
    const list = files
      .filter(f => f.webkitRelativePath.startsWith(root) && f.size && f.name !== 'session.lock')
      .map(f => ({ file: f, to: 'world/' + f.webkitRelativePath.slice(root.length) }));
    return {
      dir: root.split('/').filter(Boolean).pop() || 'world',
      list,
      bytes: list.reduce((n, x) => n + x.file.size, 0),
      big: list.find(x => x.file.size > MAX_FILE),
    };
  };
  const copyWorld = async (server, world, onProgress) => {
    const queue = [...world.list];
    let sent = 0;
    const worker = async () => {
      for (let x; (x = queue.shift());) {
        await HS.upload(HS.srv(server, 'upload?path=' + encodeURIComponent(x.to)), x.file);
        onProgress((sent += x.file.size) / world.bytes);
      }
    };
    await Promise.all(Array.from({ length: UPLOADS }, worker));
  };

  const number = (id, label, value, min, max) =>
    HS.field(id, label, HS.input(id, value, `type="number" inputmode="numeric" min="${min}" max="${max}" step="1"`));
  const body = (
    amounts,
    mem,
  ) => `${HS.field('c-name', 'Name', HS.input('c-name', '', 'autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="friday-survival" aria-describedby="c-name-h"'), 'Folder on the drive: <code data-folder>servers/</code>')}
<div class="stack tight"><div class="pair">${HS.field(
    'c-soft',
    'Software',
    HS.select(
      'c-soft',
      'paper',
      HS.software.map(([id]) => [id, HS.softName(id)]),
    ),
  )}${HS.field('c-ver', 'Version', '<select class="input" id="c-ver"></select>')}</div><p class="muted small" data-soft></p><p class="small" data-dl aria-live="polite"></p></div>
<div class="field"><span class="label">Memory</span><div class="memseg">${HS.seg('c-mem', mem, [...amounts.map(a => [String(a), a + ' GB']), ['custom', 'Custom']], 'Memory')}</div><div data-custom hidden>${HS.field('c-gb', 'Amount in GB', HS.input('c-gb', '', 'inputmode="decimal" autocomplete="off"'))}</div><p class="hint" data-mem aria-live="polite"></p></div>
<details class="fold more"><summary><h3>World and more options</h3></summary><div class="stack roomy2">
<div class="field"><span class="label">Import a world</span><div class="cluster"><input type="file" id="c-world" class="sr" webkitdirectory multiple aria-label="Choose a world folder"><label for="c-world" class="btn">${HS.icon('folder', 18)}<span data-wlabel>Choose world folder</span></label>${HS.btn('Do not import', { act: 'none', plain: true, attrs: 'data-wclear hidden data-touch' })}</div><p class="hint" data-world aria-live="polite">${HINT}</p></div>
<div class="pair" data-newworld>${HS.field('c-seed', 'Seed', HS.input('c-seed', '', 'maxlength="200" autocomplete="off" spellcheck="false" placeholder="Random"'))}${HS.field('c-type', 'World type', HS.select('c-type', 'normal', WORLD_TYPES))}</div>
<div class="trio">${number('c-max', 'Max players', 20, 1, 1000)}${number('c-view', 'Render distance', 10, 2, 32)}${number('c-sim', 'Simulation distance', 10, 3, 32)}</div><p class="muted small">Distances are in chunks. Lower numbers help if the server lags.</p>
<div class="rows">${HS.setting('c-white', 'Whitelist', 'Only players you add can join.', HS.switch_('c-white', false), true)}${HS.setting('c-restart', 'Scheduled restart', 'Restarts together with the others in the restart group.', HS.switch_('c-restart', true), true)}</div></div></details>
<div class="stack tight" data-progress hidden><p class="small" data-step aria-live="polite"></p><div class="meter"><i style="width:0"></i></div></div>`;
  const HINT = 'HostStick copies the folder to the drive. The original stays where it is.';

  HS.actions.create = () => {
    const total = Math.max(1, Math.floor(db.host.memTotal || 8));
    const amounts = [...new Set([total / 8, total / 4, (total * 3) / 8, total / 2].map(x => Math.max(1, Math.round(x))))];
    const st = { mem: String(amounts[Math.min(1, amounts.length - 1)]), world: null };
    const d = HS.dialog({
      title: 'New server',
      ok: 'Create server',
      working: 'Creating',
      body: body(amounts, st.mem),
      onSubmit: () => submit(),
    });
    const $ = sel => d.querySelector(sel),
      soft = $('#c-soft'),
      ver = $('#c-ver'),
      world = $('#c-world');

    const memory = () => (st.mem === 'custom' ? Number($('#c-gb').value.replace(',', '.')) : Number(st.mem));
    const memoryError = () => (!(memory() >= 0.5) ? 'Enter at least 0.5.' : memory() > total ? `This computer has ${total} GB.` : '');
    const rangeError = ([id, min, max]) =>
      /^\d+$/.test($('#' + id).value) && +$('#' + id).value >= min && +$('#' + id).value <= max ? '' : `Enter ${min} to ${max}.`;
    const fits = () => !st.world || st.world.bytes < db.drive.free * GB;

    /* Versions arrive from the internet, so the list may still be on its way when the dialog opens. */
    const versions = async () => {
      const id = soft.value;
      if (!HS.versions(id)) {
        ver.innerHTML = '<option value="">Loading</option>';
        ver.disabled = true;
        paint();
        await HS.loadVersions(id);
        if (soft.value !== id || !d.isConnected) return;
      }
      const all = HS.versions(id) || [],
        group = (label, list) =>
          list.length
            ? `<optgroup label="${label}">${list.map(v => `<option value="${esc(v.version)}">${esc(v.version)}</option>`).join('')}</optgroup>`
            : '';
      ver.disabled = !all.length;
      ver.innerHTML = all.length
        ? group(
            'On this drive',
            all.filter(v => v.installed),
          ) +
          group(
            'Needs a download',
            all.filter(v => !v.installed && !HS.isPreview(v)),
          )
        : '<option value="">No versions found</option>';
      paint();
    };
    const paint = () => {
      const name = $('#c-name').value.trim(),
        v = ver.value,
        dl = $('[data-dl]'),
        label = `${HS.softName(soft.value)} ${v}`;
      $('[data-folder]').textContent = 'servers/' + name;
      if (name) HS.fieldError(d, 'c-name', HS.nameError(name));
      for (const r of RANGES) if ($('#' + r[0]).getAttribute('aria-invalid')) HS.fieldError(d, r[0], rangeError(r));
      $('[data-soft]').textContent = HS.software.find(x => x[0] === soft.value)[1];
      const error = HS.versionsRes(soft.value).error;
      dl.textContent = !v
        ? error
          ? 'The version list could not be loaded. ' + error
          : ''
        : !fits()
          ? `The world does not fit on the drive. ${HS.gb(db.drive.free)} is free.`
          : HS.isInstalled(soft.value, v)
            ? `${label} is already on the drive.`
            : `${label} is not on the drive yet. HostStick downloads it first.`;
      dl.classList.toggle('bad-text', !fits() || Boolean(!v && error));
      const taken = Math.round(HS.running().reduce((n, s) => n + s.memMax, 0));
      if (st.mem === 'custom' && $('#c-gb').value) HS.fieldError(d, 'c-gb', memoryError());
      $('[data-mem]').textContent =
        `This computer has ${total} GB.${taken ? ` Running servers may take ${taken} GB of it.` : ''}${memory() + taken > total ? ' With this one it gets tight, so do not run them all at once.' : ''}`;
      $('[data-custom]').hidden = st.mem !== 'custom';
    };
    const step = (text, part) => {
      $('[data-progress]').hidden = false;
      $('[data-step]').textContent = text;
      $('[data-progress] .meter').hidden = part == null;
      $('[data-progress] i').style.width = Math.round((part || 0) * 100) + '%';
      $('[data-progress]').scrollIntoView({ block: 'nearest' });
    };

    const check = () => {
      const errors = [
        ['c-name', HS.nameError($('#c-name').value.trim())],
        ...(st.mem === 'custom' ? [['c-gb', memoryError()]] : []),
        ...RANGES.map(r => [r[0], rangeError(r)]),
      ];
      const bad = errors.filter(([id, text]) => !HS.fieldError(d, id, text))[0];
      if (bad) {
        const el = $('#' + bad[0]),
          fold = el.closest('details');
        if (fold) fold.open = true;
        el.focus();
        return false;
      }
      if (ver.value && fits()) return true;
      ver.focus();
      return false;
    };
    const submit = () => {
      if (!check()) return false;
      const name = $('#c-name').value.trim(),
        software = soft.value,
        version = ver.value,
        mb = Math.round(memory() * 1024);
      return (async () => {
        const inputs = d.querySelectorAll('.dlg-body :is(input, select, button)');
        inputs.forEach(el => (el.inert = true));
        try {
          if (!HS.isInstalled(software, version)) {
            const what = `${HS.softName(software)} ${version}`;
            step('Downloading ' + what);
            await HS.install(software, version, job =>
              step(
                job.pct == null ? 'Downloading ' + what : `Downloading ${what}, ${Math.round(job.pct)}%`,
                job.pct == null ? null : job.pct / 100,
              ),
            );
          }
          step(software === 'fabric' ? 'Creating the server and adding Fabric API' : 'Creating the server');
          await HS.work(
            'creating ' + name,
            HS.post('/api/servers', {
              name,
              server_type: 'minecraft',
              software,
              version,
              enabled: true,
              memory_min: Math.min(1024, mb) + 'M',
              memory_max: mb + 'M',
              include_in_restart: $('#c-restart').checked,
              whitelist: $('#c-white').checked,
              max_players: $('#c-max').value,
              view_distance: $('#c-view').value,
              simulation_distance: $('#c-sim').value,
            }),
          );
          /* Seed and world type are server settings. They count because the world is made on the first start. */
          const values = {
            ...($('#c-seed').value.trim() && { seed: $('#c-seed').value.trim() }),
            ...($('#c-type').value !== 'normal' && { level_type: 'minecraft:' + $('#c-type').value }),
          };
          if (!st.world && Object.keys(values).length) await HS.post(HS.srv(name, 'settings'), { values });
        } catch (error) {
          $('[data-progress]').hidden = true;
          throw error;
        } finally {
          inputs.forEach(el => (el.inert = false));
        }
        /* From here on the server exists. If the world fails, say so and keep the server. */
        let failed = '';
        if (st.world) {
          step('Copying the world', 0);
          await HS.work(
            'copying the world',
            copyWorld(name, st.world, part => step(`Copying the world, ${Math.round(part * 100)}%`, part)),
          ).catch(error => (failed = error.message));
        }
        await HS.poll();
        setTimeout(() => {
          HS.go(HS.url(name));
          if (failed)
            HS.dialog({
              title: 'The world was not copied completely',
              body: `<p>${esc(failed)}</p><p>${esc(name)} was created. Copy the world folder again on its Files tab before you start it, or delete the server and try once more.</p>`,
            });
          else HS.toast(name + ' is ready to start');
        });
      })();
    };

    HS.segs['c-mem'] = v => {
      const old = st.mem;
      st.mem = v;
      HS.segSet(d, 'c-mem', v);
      if (v === 'custom' && !$('#c-gb').value) $('#c-gb').value = old;
      paint();
    };
    const useWorld = (w, text, bad) => {
      st.world = w;
      $('[data-newworld]').hidden = Boolean(w);
      $('[data-wclear]').hidden = !w;
      $('[data-wlabel]').textContent = w ? 'Choose another folder' : 'Choose world folder';
      $('[data-world]').textContent = text;
      $('[data-world]').classList.toggle('bad-text', Boolean(bad));
      paint();
    };
    world.onchange = () => {
      const files = [...world.files];
      if (!files.length) return;
      const w = findWorld(files),
        dir = files[0].webkitRelativePath.split('/')[0] || 'This folder';
      if (!w) useWorld(null, `${dir} is not a Minecraft world. A world folder has a file called level.dat in it.`, true);
      else if (w.big)
        useWorld(null, `${w.big.file.name} is larger than 512 MB. Copy this world into the server folder on the drive yourself.`, true);
      else useWorld(w, `${w.dir}, ${HS.plural(w.list.length, 'file')}, ${HS.bytes(w.bytes)}. Seed and world type come from it.`);
    };
    $('[data-wclear]').onclick = () => {
      world.value = '';
      useWorld(null, HINT);
    };
    soft.onchange = versions;
    d.addEventListener('input', paint);
    d.addEventListener('change', paint);
    HS.guard(d);
    versions();
    $('#c-name').focus();
  };
})(window.HS);
