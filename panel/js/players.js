/* Players tab: who is online, the whitelist, operators and bans. HostStick talks to the running server or edits its files. */
(function (HS) {
  const { esc } = HS,
    A = HS.actions,
    D = HS.drafts;
  const CAP = 10;
  const path = s => HS.srv(s.name, 'player-lists');
  const open = {}; // long lists somebody has opened

  const act = async (action, data = {}) => {
    const s = HS.current(),
      before = JSON.stringify(HS.peek(path(s)));
    const result = await HS.post(HS.srv(s.name, 'player-action'), { action, ...data });
    await HS.reload(path(s));
    /* A running server answers with a sentence of its own, for example that a player does not exist. */
    if (s.state === 'RUNNING' && action !== 'kick' && JSON.stringify(HS.peek(path(s))) === before)
      throw new Error(result.message || 'The server did not change anything.');
    return result;
  };
  const go = (promise, text) =>
    promise.then(
      () => text && HS.toast(text),
      error => HS.toast(error.message, true),
    );

  const nameError = (v, taken, where) =>
    !v
      ? 'Enter a player name.'
      : !/^\w{1,16}$/.test(v) || /[^\x00-\x7f]/.test(v)
        ? 'Use up to 16 letters, digits and underscores.'
        : taken.some(p => p.name.toLowerCase() === v.toLowerCase())
          ? `${v} is already ${where}.`
          : '';
  const ipError = v => (/^(\d{1,3}\.){3}\d{1,3}$|^[0-9a-f:]*:[0-9a-f:]*$/i.test(v) ? '' : 'Enter an address like 203.0.113.7.');
  const reason = `${HS.field('ask-why', 'Reason (optional)', HS.input('ask-why', '', 'maxlength="200" autocomplete="off"'), 'The player sees it.')}`;
  const why = d => d.querySelector('#ask-why').value.trim();

  const names = (key, list, row) =>
    `<ul class="rows">${(open[key] ? list : list.slice(0, CAP)).map(row).join('')}</ul>${list.length > CAP ? `<div>${HS.btn(open[key] ? 'Show fewer' : `Show all ${list.length}`, { act: 'pl-all', arg: key, attrs: `aria-expanded="${Boolean(open[key])}"` })}</div>` : ''}`;
  const person = (name, note, end) =>
    `<li class="row">${HS.head(name, 28)}<span class="grow"><span class="strong" title="${esc(name)}">${esc(name)}</span>${note ? `<span class="small muted">${esc(note)}</span>` : ''}</span>${end}</li>`;
  const remove = (act_, label, name) => HS.btn(`${label} ${name}`, { act: act_, arg: name, icon: 'x', iconOnly: true, plain: true });

  HS.tabs.players = {
    label: 'Players',
    render(s) {
      const res = HS.res(path(s)),
        p = res.data;
      if (!p) return HS.wait(res);
      const ops = new Map(p.ops.map(o => [o.name, o.level])),
        on = p.whitelist_enabled,
        bans = p.banned.length + p.banned_ips.length;
      return `<div class="cols"><div class="st-col"><section class="stack"><h2>${s.players.length ? `${HS.plural(s.players.length, 'player')} online` : 'Nobody online'}</h2>${s.players.length ? names('online', s.players, n => person(n, ops.has(n) ? 'Operator' : '', HS.moreBtn('pl-menu', n, n))) : `<p class="muted">${s.state === 'RUNNING' ? 'Send the address to your friends.' : 'Players show up here once the server runs.'}</p>`}</section>
<section class="stack"><div class="bar"><h2>Banned</h2><div class="cluster">${HS.btn('Ban a player', { act: 'pl-ban' })}${HS.btn('More ways to ban', { act: 'pl-ban-menu', icon: 'more', iconOnly: true, plain: true, attrs: 'aria-haspopup="menu" aria-expanded="false"' })}</div></div>${bans ? '' : '<p class="muted">Nobody is banned.</p>'}${p.banned.length ? names('banned', p.banned, b => person(b.name, b.reason || 'No reason given', HS.btn('Unban', { act: 'pl-pardon', arg: b.name, aria: 'Unban ' + b.name }))) : ''}${p.banned_ips.length ? names('ips', p.banned_ips, b => `<li class="row"><span class="grow"><code>${esc(b.ip)}</code><span class="small muted">${esc(b.reason || 'No reason given')}</span></span>${HS.btn('Unban', { act: 'pl-pardon-ip', arg: b.ip, aria: 'Unban ' + b.ip })}</li>`) : ''}</section></div>
<div class="st-col"><section class="stack"><div class="bar"><h2><label for="wl-on">Whitelist</label></h2><span class="state">${on ? 'On' : 'Off'}${HS.switch_('wl-on', on, { act: 'pl-wl', arg: s.name })}</span></div><p class="muted">${on ? (p.whitelist.length ? 'Only operators and the players below can join.' : 'Only operators can join until you add names.') : 'Everybody who has the address can join. Turn it on to let in only the players below.'}</p>
<form class="field" data-form="wl" novalidate><label for="wl-name">Player name</label><div class="st-add-name">${HS.input('wl-name', D['wl:' + s.name] || '', `data-loose data-draft="${esc('wl:' + s.name)}" list="wl-known" autocomplete="off" autocapitalize="off" spellcheck="false" aria-describedby="wl-e"`)}<datalist id="wl-known">${p.known.map(k => `<option value="${esc(k.name)}">`).join('')}</datalist>${HS.btn('Add', { submit: true, aria: 'Add to whitelist' })}</div><p class="err st-err" id="wl-e" role="alert"></p></form>${p.whitelist.length ? names('wl', p.whitelist, x => person(x.name, '', remove('pl-wl-del', 'Remove from whitelist:', x.name))) : ''}</section>
<section class="stack"><div class="bar"><h2>Operators</h2>${HS.btn('Add operator', { act: 'pl-op' })}</div><p class="muted">Operators can use commands in the game.</p>${p.ops.length ? names('ops', p.ops, o => person(o.name, o.level === 4 ? '' : `Level ${o.level} of 4`, remove('pl-deop', 'Remove operator:', o.name))) : ''}</section></div></div>`;
    },
    mount(root, s, fresh) {
      if (fresh) HS.reload(path(s));
      const form = root.querySelector('[data-form=wl]');
      if (!form) return;
      const input = form.querySelector('#wl-name'),
        note = form.querySelector('#wl-e');
      const say = text => {
        note.textContent = text;
        input.toggleAttribute('aria-invalid', Boolean(text));
        if (text) input.setAttribute('aria-invalid', 'true');
      };
      input.addEventListener('input', () => say(''));
      form.onsubmit = async e => {
        e.preventDefault();
        const name = input.value.trim(),
          error = nameError(name, HS.peek(path(s)).whitelist, 'on the whitelist');
        if (error) {
          say(error);
          return input.focus();
        }
        D['wl:' + s.name] = input.value = '';
        input.focus();
        try {
          await act('whitelist_add', { player: name });
        } catch (err) {
          D['wl:' + s.name] = name;
          HS.update();
          HS.toast(err.message, true);
        }
      };
    },
  };

  Object.assign(A, {
    'pl-all'(key) {
      open[key] = !open[key];
      HS.update();
    },
    async 'pl-wl'(name, el) {
      await go(act('whitelist_enabled', { enabled: el.checked }));
      HS.reload(HS.srv(name, 'settings'));
      HS.update();
    },
    'pl-wl-del': name => go(act('whitelist_remove', { player: name }), name + ' is off the whitelist'),
    'pl-deop': name => go(act('deop', { player: name }), name + ' is no longer an operator'),
    'pl-pardon': name => go(act('pardon', { player: name }), name + ' can join again'),
    'pl-pardon-ip': ip => go(act('pardon_ip', { ip }), ip + ' can join again'),
    'pl-op'(preset) {
      const p = HS.peek(path(HS.current()));
      HS.ask({
        title: 'Add operator',
        label: 'Player name',
        ok: 'Make operator',
        value: preset || '',
        list: p.known.map(k => k.name),
        more: HS.field(
          'ask-level',
          'What they may do',
          HS.select('ask-level', 4, [
            [4, 'Everything (level 4)'],
            [3, 'Also kick and ban (level 3)'],
            [2, 'Cheat commands (level 2)'],
            [1, 'Build in the spawn area (level 1)'],
          ]),
        ),
        check: v => nameError(v, p.ops, 'an operator'),
        done: (player, d) =>
          act('op', { player, ...(d.querySelector('#ask-level').value !== '4' && { level: d.querySelector('#ask-level').value }) }).then(
            () => {},
          ),
      });
    },
    'pl-ban'(preset) {
      const p = HS.peek(path(HS.current()));
      HS.ask({
        title: 'Ban a player',
        text: 'Works for players who are offline too.',
        label: 'Player name',
        ok: 'Ban player',
        value: preset || '',
        list: p.known.map(k => k.name),
        more: reason,
        check: v => nameError(v, p.banned, 'banned'),
        done: (player, d) => act('ban', { player, reason: why(d) }).then(() => HS.poll()),
      });
    },
    'pl-ban-menu': (_, el) =>
      HS.menu(el, [
        {
          label: 'Ban an IP address',
          run: () =>
            HS.ask({
              title: 'Ban an IP address',
              text: 'Nobody can join from this address, whatever name they use.',
              label: 'IP address',
              ok: 'Ban address',
              more: reason,
              check: ipError,
              done: (ip, d) => act('ban_ip', { ip, reason: why(d) }).then(() => {}),
            }),
        },
      ]),
    'pl-menu'(name, el) {
      const p = HS.peek(path(HS.current())),
        has = list => list.some(x => x.name === name);
      HS.menu(el, [
        has(p.ops)
          ? { label: 'Remove as operator', run: () => A['pl-deop'](name) }
          : { label: 'Make operator', run: () => A['pl-op'](name) },
        ...(has(p.whitelist)
          ? []
          : [{ label: 'Add to whitelist', run: () => go(act('whitelist_add', { player: name }), name + ' is on the whitelist') }]),
        { label: 'Kick', run: () => go(act('kick', { player: name }).then(HS.poll), name + ' was kicked and can join again') },
        { label: 'Ban', bad: true, run: () => A['pl-ban'](name) },
      ]);
    },
  });
})(window.HS);
