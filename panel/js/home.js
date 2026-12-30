/* All servers: the drive, what runs, and what comes next. */
(function (HS) {
  const { db, esc } = HS;

  const row = s => {
    const on = s.state === 'RUNNING' && s.ready;
    const who = on
      ? s.players.length
        ? `<span class="who">${HS.heads(s.players, 3)}<span>${s.players.length} online</span></span>`
        : `<span class="state">${HS.led('RUNNING')}Running, nobody online</span>`
      : HS.state(s);
    const where = s.state === 'RUNNING' ? HS.copy(HS.address(s)) : s.crash?.memory ? '<span class="soft">Ran out of memory</span>' : '';
    return `<li class="srv">${HS.srvImg(s)}<div><h3><a href="${HS.url(s.name)}">${esc(s.name)}</a></h3><p class="muted">${esc(HS.softName(s.software))} ${esc(s.version)}</p></div>
<div class="st">${who}</div><div class="ad">${where}</div><div class="act">${HS.power(s)}</div></li>`;
  };

  /* What the schedule does next, in words */
  const VERB = { restart: 'Restart', stop: 'Stop', start: 'Start', backup: 'Back up' };
  HS.nextTasks = () => {
    const d = HS.peek('/api/schedules');
    return (d?.tasks || [])
      .filter(t => t.enabled && t.next_run)
      .sort((a, b) => new Date(a.next_run) - new Date(b.next_run))
      .map(t => ({
        when: HS.when(t.next_run),
        what:
          t.action === 'command'
            ? t.name || 'Run a command'
            : `${VERB[t.action] || t.action} ${t.scope === 'all' ? 'all servers' : t.scope === 'included' ? 'the restart group' : HS.names(t.servers || [], 2) || 'servers'}`,
      }));
  };

  const sentence = n => {
    if (db.lost)
      return [
        `${HS.plural(n, 'server')} ${n === 1 ? 'was' : 'were'} running at ${db.lost}`,
        'Keep the drive plugged in until HostStick answers again.',
      ];
    if (db.leaving) return ['HostStick is stopping', `${HS.waiting()} Keep the drive plugged in.`];
    if (!db.servers.length) return ['Make your first server', 'Pick a name and a version. HostStick downloads the rest onto the drive.'];
    if (n) return [`${HS.plural(n, 'server')} running`, 'Keep the drive plugged in. Stop HostStick before you unplug it.'];
    return ['Nothing is running', 'Stop HostStick before you unplug the drive.'];
  };

  /* A drive without servers explains how the three steps go. */
  const firstSteps = `<section class="stack"><h2>How it works</h2><ol class="rows steps">
<li class="row"><span class="grow"><strong>Make a server.</strong> Paper is a good start. You can bring a world you already have.</span></li>
<li class="row"><span class="grow"><strong>Start it</strong> and copy its address. Friends on your network can join right away.</span></li>
<li class="row"><span class="grow"><strong>Friends somewhere else?</strong> They need a relay, set it up once on the <a class="link" href="/network">Relay</a> page.</span></li>
<li class="row"><span class="grow"><strong>Done playing?</strong> Press Stop and unplug, wait for the all clear, then take the drive with you.</span></li></ol></section>`;

  HS.screens.home = {
    render() {
      HS.res('/api/schedules');
      const n = HS.running().length,
        next = HS.nextTasks().slice(0, 3),
        [title, text] = sentence(n),
        d = db.drive;
      const stop = db.leaving
        ? HS.btn('Stopping', { busy: true, act: 'none' })
        : HS.btn('Stop and unplug', { act: 'eject', icon: 'eject', main: db.servers.length > 0 });
      const full =
        d.total && d.free / d.total < 0.05
          ? HS.note(`<p class="strong">The drive is almost full</p><p>${HS.gb(d.free)} left. Worlds stop saving when it runs out.</p>`, {
              end: HS.btn('Look at backups', { href: '/backups' }),
            })
          : '';
      const lists = `<section class="stack"><div class="bar"><h2>Servers</h2>${HS.btn('New server', { act: 'create', icon: 'plus' })}</div><ul class="rows">${db.servers.map(row).join('')}</ul></section>
<section class="cols"><div class="stack"><h2>Coming up</h2>${next.length ? `<ul class="rows">${next.map(x => `<li class="row"><span class="grow">${esc(x.what)}</span><span class="muted">${esc(x.when)}</span></li>`).join('')}</ul>` : '<p class="muted">Nothing is scheduled.</p>'}</div>
<div class="stack"><h2>This computer</h2><ul class="rows"><li class="row"><span class="grow">Processor</span>${HS.live('cpu')}</li><li class="row"><span class="grow">Memory</span>${HS.live('memory')}</li></ul></div></section>`;
      return `${HS.stick({ live: n > 0 })}<div class="stick-say"><div><h1>${title}</h1><p>${text}</p></div><div class="cluster">${db.servers.length ? '' : HS.btn('New server', { act: 'create', main: true, icon: 'plus' })}${stop}</div></div>${full}${db.servers.length ? lists : firstSteps}`;
    },
  };
})(window.HS);
