/* About: version and updates. */
(function (HS) {
  const { esc } = HS,
    A = HS.actions,
    GITHUB = 'https://github.com/dancrafthero/HostStick';
  const U = { state: '', info: null, at: '', text: '' }; // state: '', check, ok, new, fail, install, done
  const notes = text =>
    text
      .split(/\r?\n/)
      .map(l => l.replace(/^[\s*#-]+/, '').trim())
      .filter(Boolean);

  const status = () => {
    const i = U.info,
      line = (icon, text) => `<p class="state">${icon}${text}</p>`;
    if (U.state === 'check') return line('<i class="spin"></i>', 'Asking GitHub for the newest version');
    if (U.state === 'ok') return line(HS.icon('check', 18), `Up to date, checked at ${U.at}`);
    if (U.state === 'fail') return line(HS.icon('alert', 18), esc(U.text));
    if (U.state === 'install') return line('<i class="spin"></i>', 'Downloading, saving worlds, stopping servers and installing');
    if (U.state === 'done') return `<p>${esc(U.text)}</p>`;
    if (U.state === 'new')
      return `<div class="stack"><p><span class="strong">Version ${esc(i.latest)} is available.</span> Worlds, settings and backups stay as they are. Installing it stops all servers.</p>${
        notes(i.notes || '').length
          ? `<ul class="bullets">${notes(i.notes)
              .map(n => `<li>${esc(n)}</li>`)
              .join('')}</ul>`
          : ''
      }</div>`;
    return '';
  };
  const button = () => {
    if (U.state === 'new') return HS.btn('Install ' + U.info.latest, { act: 'u-install', main: true, icon: 'down' });
    if (U.state === 'done') return HS.btn('Stop HostStick', { act: 'eject', main: true });
    if (U.state === 'check') return HS.btn('Checking', { busy: true, act: 'none' });
    return U.state === 'install' ? '' : HS.btn(U.state ? 'Check again' : 'Check for updates', { act: 'u-check' });
  };
  HS.screens.about = {
    render: () => `${HS.pageHead('About', 'HostStick makes a USB drive into a place for Minecraft servers.')}
<div class="rows about"><section><h2>${U.info ? 'Version ' + esc(U.info.current) : 'Version'}</h2><div class="stack" aria-live="polite">${status()}<div class="cluster">${button()}</div></div></section>
<section><h2>Free and open source</h2><div class="stack"><p class="measure">The code is public under the MIT licence, so you may use it, change it and share it.</p><div>${HS.btn('Open on GitHub', { href: GITHUB, attrs: 'target="_blank" rel="noopener"' })}</div></div></section></div>`,
  };
  const check = async quiet => {
    if (!quiet) U.state = 'check';
    HS.refresh();
    try {
      const info = (U.info = await HS.get('/api/update/check'));
      U.at = new Date().toTimeString().slice(0, 5);
      U.state = info.error ? 'fail' : info.update_available ? 'new' : 'ok';
      U.text = info.error || '';
      HS.updateReady = info.update_available ? info.latest : '';
    } catch (error) {
      Object.assign(U, { state: 'fail', text: error.message });
    }
    HS.refresh();
  };
  HS.checkUpdate = () => check(true);
  const install = async () => {
    U.state = 'install';
    HS.update();
    try {
      const r = await HS.work('the update', HS.post('/api/update/apply'));
      Object.assign(U, {
        state: 'done',
        text: `Version ${r.latest} is installed. All servers are stopped. HostStick uses it the next time you start it.`,
      });
      HS.updateReady = '';
    } catch (error) {
      Object.assign(U, { state: 'fail', text: error.data?.message || error.message });
    }
    HS.poll();
    HS.update();
  };
  Object.assign(A, {
    update: () => HS.go('/settings'),
    'u-check': () => check(),
    'u-install'() {
      const on = HS.running(),
        players = on.reduce((n, s) => n + s.players.length, 0);
      if (!on.length) return install();
      HS.dialog({
        title: `Install version ${esc(U.info.latest)}?`,
        body: `<p>After the download this stops ${HS.plural(on.length, 'server')}${players ? ` and disconnects ${HS.plural(players, 'player')}` : ''}. Worlds are saved first.</p>`,
        ok: 'Install',
        onSubmit() {
          install();
        },
      });
    },
  });
})(window.HS);
