/* Schedule: tasks that run at a time or when HostStick starts. */
(function (HS) {
  const { db, esc } = HS,
    A = HS.actions,
    PATH = '/api/schedules';
  const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  const PRESETS = {
    every: ['Every day', [0, 1, 2, 3, 4, 5, 6], 'every day'],
    work: ['Weekdays', [0, 1, 2, 3, 4], 'from Monday to Friday'],
    end: ['Weekend', [5, 6], 'every Saturday and Sunday'],
  };
  const ACTION = { restart: 'Restart', backup: 'Back up', stop: 'Stop', start: 'Start', command: 'Run a command on' };
  const taskPath = (id, suffix = '') => `${PATH}/${encodeURIComponent(id)}${suffix}`;

  const targets = t =>
    db.servers.filter(s => t.scope === 'all' || (t.scope === 'included' ? s.inRestart : t.servers.includes(s.name))).map(s => s.name);
  const what = t => {
    const n = targets(t);
    return `${ACTION[t.action]} ${t.scope === 'all' ? 'all servers' : n.length === 1 ? n[0] : n.length ? HS.plural(n.length, 'server') : t.scope === 'included' ? 'the restart group' : 'no server yet'}`;
  };
  const dayWords = days =>
    Object.values(PRESETS).find(p => p[1].join() === [...days].sort().join())?.[2] ||
    'every ' +
      HS.names(
        [...days].sort().map(i => DAYS[i]),
        7,
      );
  const whenWords = t => (t.trigger === 'startup' ? 'when HostStick starts' : `${dayWords(t.days)} at ${t.time}`);
  const upper = text => text[0].toUpperCase() + text.slice(1);
  const nextRuns = (t, n = 3) => {
    const out = [],
      now = new Date(),
      [h, m] = t.time.split(':').map(Number);
    for (let i = 0; i <= 7 * n && out.length < n; i++) {
      const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i, h, m);
      if (d > now && t.days.includes((d.getDay() + 6) % 7)) out.push(d);
    }
    return out;
  };

  const row = t => {
    const n = targets(t),
      same = t.name === what(t),
      detail = upper(`${same ? '' : what(t) + ' '}${whenWords(t)}`);
    const next = !n.length
      ? '<span class="muted">No server chosen</span>'
      : !t.enabled
        ? '<span class="muted">Off</span>'
        : t.trigger === 'startup'
          ? 'Next start'
          : HS.when(t.next_run);
    return `<li class="task">${HS.switch_('t-on-' + t.id, t.enabled, { act: 't-on', arg: t.id, aria: t.name })}<div class="grow"><span class="strong">${esc(t.name)}</span><p class="muted">${esc(detail)}</p>${t.command ? `<p class="muted"><code>${esc(t.command)}</code></p>` : ''}</div><div class="nx">${next}</div><div class="end">${t.running ? HS.btn('Running', { busy: true, act: 'none', arg: t.id }) : HS.btn('Run now', { act: 't-run', arg: t.id, aria: 'Run now: ' + t.name, off: n.length ? '' : 'Choose a server first' })}${HS.btn('Edit', { act: 't-edit', arg: t.id, icon: 'edit', iconOnly: true, plain: true, aria: 'Edit ' + t.name })}</div></li>`;
  };
  const run = r => {
    const bad = r.results.filter(x => !x.ok),
      text = bad.length
        ? `${bad[0].server}: ${bad[0].message}`
        : r.results.map(x => `${x.server}: ${x.message}`).join(', ') || 'Nothing to do';
    return `<li class="run"><span class="state">${HS.icon(r.ok ? 'check' : 'alert', 18)}${r.ok ? 'Done' : 'Failed'}</span><span class="what">${esc(r.task)}</span><span class="muted note-text">${esc(text)}</span><span class="muted at">${HS.when(r.time)}</span></li>`;
  };

  let timer = 0;
  HS.screens.schedule = {
    render() {
      const res = HS.res(PATH),
        d = res.data,
        some = db.servers.length > 0;
      const head = HS.pageHead(
        'Schedule',
        'Tasks only run while HostStick runs. A time that passes while it is off is skipped.',
        some ? HS.btn('New task', { act: 't-new', main: true, icon: 'plus' }) : '',
      );
      if (!some)
        return (
          head +
          HS.empty(
            'Nothing to schedule yet',
            'Make a server first. Then you can restart it at night or back it up every day without thinking about it.',
            HS.btn('New server', { act: 'create', main: true, icon: 'plus' }),
          )
        );
      if (!d) return head + HS.wait(res);
      return `${head}<section class="stack"><h2>Tasks</h2><ul class="rows">${d.tasks.map(row).join('')}</ul></section><section class="stack"><h2>Recent runs</h2>${d.history.length ? `<ul class="rows">${d.history.slice(0, 10).map(run).join('')}</ul>` : '<p class="muted">No task has run yet.</p>'}</section>`;
    },
    mount(root, args, fresh) {
      if (fresh) HS.reload(PATH);
      /* While the page is open it follows running tasks. */
      timer = setInterval(() => HS.reload(PATH), HS.peek(PATH)?.tasks.some(t => t.running) ? 1500 : 10000);
      return () => clearInterval(timer);
    },
  };

  const form = old => {
    const one = db.servers.length === 1;
    const t = old
      ? structuredClone(old)
      : {
          name: '',
          enabled: true,
          action: 'backup',
          scope: one ? 'selected' : 'all',
          servers: one ? [db.servers[0].name] : [],
          trigger: 'time',
          time: '04:00',
          days: [0, 1, 2, 3, 4, 5, 6],
          command: '',
          warn_seconds: 30,
        };
    t.trigger ||= 'time';
    const auto = old && old.name === what(old);
    const warns = [
      [0, 'No warning'],
      [30, '30 seconds before'],
      [60, '1 minute before'],
      [300, '5 minutes before'],
      [600, '10 minutes before'],
    ];
    if (!warns.some(w => w[0] === t.warn_seconds)) warns.push([t.warn_seconds, t.warn_seconds + ' seconds before']);
    const commands = (HS.peek(PATH)?.suggestions || []).filter(s => s.command);
    const d = HS.dialog({
      title: old ? 'Edit task' : 'New task',
      ok: old ? 'Save task' : 'Create task',
      working: 'Saving',
      body: `<div class="pair">${HS.field(
        't-action',
        'What to do',
        HS.select('t-action', t.action, [
          ['backup', 'Back up'],
          ['restart', 'Restart'],
          ['stop', 'Stop'],
          ['start', 'Start'],
          ['command', 'Run a command'],
        ]),
      )}${HS.field('t-name', 'Name', HS.input('t-name', auto ? '' : t.name, 'maxlength="80" autocomplete="off" placeholder="Optional"'))}</div>
<div data-only="command">${HS.field('t-command', 'Command', HS.input('t-command', t.command, 'maxlength="400" list="t-commands" autocomplete="off" spellcheck="false" placeholder="say Good evening"'), 'The same as in the console, without the slash.')}<datalist id="t-commands">${commands.map(c => `<option value="${esc(c.command)}">${esc(c.label)}</option>`).join('')}</datalist></div>
<div class="field"><span class="label">Servers</span><div>${HS.seg(
        't-scope',
        t.scope,
        [
          ['all', 'All'],
          ['included', 'Restart group'],
          ['selected', 'Choose'],
        ],
        'Servers',
      )}</div><p class="hint" data-scope></p><div data-choose class="checks">${db.servers.map((s, i) => `<label class="pickrow"><input type="checkbox" name="t-srv" id="t-srv-${i}" value="${esc(s.name)}"${t.servers.includes(s.name) ? ' checked' : ''}><span class="clip" title="${esc(s.name)}">${esc(s.name)}</span></label>`).join('')}</div><p class="err" data-srv-err hidden>Choose at least one server.</p></div>
<div class="field"><span class="label">When</span><div>${HS.seg(
        't-trigger',
        t.trigger,
        [
          ['time', 'At a time'],
          ['startup', 'When HostStick starts'],
        ],
        'When',
      )}</div></div>
<div class="stack" data-time>${HS.field('t-time', 'Time', HS.input('t-time', t.time, 'type="time" required'), 'The clock of the computer HostStick runs on.')}<fieldset class="plainset field"><legend class="strong">Days</legend><div class="cluster">${Object.entries(
        PRESETS,
      )
        .map(([k, p]) => HS.btn(p[0], { act: 't-pre', arg: k, attrs: 'data-touch' }))
        .join(
          '',
        )}</div><div class="days">${DAYS.map((n, i) => `<label><input type="checkbox" name="t-day" value="${i}" aria-label="${n}"${t.days.includes(i) ? ' checked' : ''}><span>${n.slice(0, 3)}</span></label>`).join('')}</div><p class="err" data-day-err hidden>Choose at least one day.</p></fieldset></div>
<div data-only="restart stop">${HS.field('t-warn', 'Warn players before', HS.select('t-warn', t.warn_seconds, warns))}</div>
<div class="sum" aria-live="polite"><p class="strong" data-say></p><p class="muted" data-next></p></div>${!old ? '' : t.builtin ? '<p class="muted small">This task comes with HostStick. You can switch it off, but not delete it.</p>' : `<div>${HS.btn('Delete task', { act: 't-del', arg: t.id, bad: true, icon: 'trash' })}</div>`}`,
      onSubmit() {
        read();
        const noServer = t.scope === 'selected' && !t.servers.length,
          noDay = t.trigger === 'time' && !t.days.length;
        $('[data-srv-err]').hidden = !noServer;
        $('[data-day-err]').hidden = !noDay;
        const first = [
          noServer && $('[name=t-srv]'),
          !HS.fieldError(d, 't-command', t.action === 'command' && !t.command ? 'Enter the command to run.' : '') && $('#t-command'),
          !HS.fieldError(d, 't-time', t.trigger === 'time' && !t.time ? 'Enter a time.' : '') && $('#t-time'),
          noDay && $('[name=t-day]'),
        ].find(Boolean);
        if (first) {
          first.focus();
          return false;
        }
        const { name, enabled, action, scope, servers, trigger, time, days, command, warn_seconds } = t;
        return HS.post(old ? taskPath(old.id) : PATH, {
          name: name || what(t).slice(0, 80),
          enabled,
          action,
          scope,
          servers,
          trigger,
          time,
          days,
          command,
          warn_seconds,
        })
          .then(() => HS.reload(PATH))
          .then(() => HS.toast(old ? 'Task saved' : 'Task created'));
      },
    });
    const $ = s => d.querySelector(s),
      picked = name => [...d.querySelectorAll(`[name="${name}"]:checked`)].map(i => i.value);
    const read = () =>
      Object.assign(t, {
        action: $('#t-action').value,
        name: $('#t-name').value.trim(),
        command: $('#t-action').value === 'command' ? $('#t-command').value.trim().replace(/^\//, '') : '',
        time: $('#t-time').value,
        warn_seconds: +$('#t-warn').value,
        servers: picked('t-srv'),
        days: picked('t-day').map(Number),
      });
    const paint = () => {
      read();
      for (const el of d.querySelectorAll('[data-only]')) el.hidden = !el.dataset.only.split(' ').includes(t.action);
      const group = db.servers.filter(s => s.inRestart).map(s => s.name),
        hint = $('[data-scope]'),
        n = targets(t);
      $('[data-choose]').hidden = t.scope !== 'selected';
      hint.hidden = t.scope === 'selected';
      hint.textContent =
        t.scope === 'all'
          ? 'Every server, also ones you add later.'
          : group.length
            ? `Servers with scheduled restart on in their settings: ${HS.names(group)}.`
            : 'No server has scheduled restart on in its settings.';
      $('[data-time]').hidden = t.trigger !== 'time';
      const ready = (t.trigger === 'startup' || (t.days.length && t.time)) && (n.length || t.scope === 'all');
      $('[data-say]').textContent = ready
        ? `${ACTION[t.action]} ${t.scope === 'all' ? 'all servers' : HS.names(n)} ${whenWords(t)}.`
        : 'Choose servers, a time and at least one day.';
      $('[data-next]').textContent = !ready
        ? ''
        : t.trigger === 'startup'
          ? 'Runs once each time you start HostStick.'
          : 'Next: ' + nextRuns(t).map(HS.when).join('; ');
      if (t.servers.length) $('[data-srv-err]').hidden = true;
      if (t.days.length) $('[data-day-err]').hidden = true;
      if (t.command) HS.fieldError(d, 't-command', '');
      if (t.time) HS.fieldError(d, 't-time', '');
    };
    HS.segs['t-scope'] = v => {
      t.scope = v;
      HS.segSet(d, 't-scope', v);
      paint();
    };
    HS.segs['t-trigger'] = v => {
      t.trigger = v;
      HS.segSet(d, 't-trigger', v);
      paint();
    };
    A['t-pre'] = k => {
      for (const i of d.querySelectorAll('[name=t-day]')) i.checked = PRESETS[k][1].includes(+i.value);
      paint();
    };
    d.addEventListener('input', paint);
    d.addEventListener('change', paint);
    HS.guard(d);
    paint();
    $('#t-action').focus();
  };

  const find = id => HS.peek(PATH).tasks.find(t => t.id === id);
  const start = async id => {
    try {
      await HS.post(taskPath(id, '/run'));
      await HS.reload(PATH);
      HS.refresh();
    } catch (error) {
      HS.toast(error.message, true);
    }
  };
  Object.assign(A, {
    't-new': () => form(),
    't-edit': id => form(find(id)),
    async 't-on'(id, el) {
      await HS.post(taskPath(id), { enabled: el.checked }).catch(error => HS.toast(error.message, true));
      await HS.reload(PATH);
      HS.update();
    },
    't-del'(id, el) {
      const t = find(id);
      el.closest('dialog').close();
      HS.confirm({
        title: 'Delete this task?',
        body: `<p>${esc(t.name)}, ${esc(whenWords(t))}. Backups it made are kept.</p>`,
        ok: 'Delete task',
        bad: true,
        async done() {
          await HS.del(taskPath(id));
          await HS.reload(PATH);
        },
      });
    },
    't-run'(id) {
      const t = find(id),
        players = ['restart', 'stop'].includes(t.action) ? targets(t).reduce((n, name) => n + HS.find(name).players.length, 0) : 0;
      if (!players) return start(id);
      HS.dialog({
        title: `Run ${esc(t.name)} now?`,
        body: `<p>${HS.plural(players, 'player')} will be disconnected. Worlds are saved first.</p>`,
        ok: t.action === 'stop' ? 'Stop now' : 'Restart now',
        onSubmit() {
          start(id);
        },
      });
    },
  });
})(window.HS);
