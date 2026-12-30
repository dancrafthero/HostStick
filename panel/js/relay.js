/* Relay: connect to a relay so friends can join from anywhere, publish servers, and check whether an address answers. */
(function (HS) {
  const { db, esc } = HS,
    A = HS.actions,
    POINTS = '/api/relay/access';
  const REPO = 'https://github.com/dancrafthero/HostStick-Relay';
  const F = { host: '', port: '64002', claim: '', pw: '', tls: true }; // the form keeps what was typed
  const checks = new Map(); // access point id -> 'busy' or the answer
  const link = (href, text) => `<a href="${href}" target="_blank" rel="noopener">${text}</a>`;

  const fields = (f, known) =>
    `<div class="pair host">${HS.field('r-host', 'Relay address', HS.input('r-host', f.host, 'autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="relay.example.net" aria-describedby="r-host-h"'), 'A name or an IP address, without http.')}${HS.field('r-port', 'Port', HS.input('r-port', f.port, 'inputmode="numeric" autocomplete="off" aria-describedby="r-port-h"'), 'Usually 64002.')}</div>${HS.field('r-claim', 'Claim code', HS.input('r-claim', f.claim, 'autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="XXXX-XXXX" aria-describedby="r-claim-h"'), known ? 'Only needed for a different relay.' : 'The relay installer shows it once.')}${HS.field('r-pw', 'Password for this panel', HS.input('r-pw', f.pw, 'type="password" autocomplete="new-password" aria-describedby="r-pw-h"'), db.relay.raw?.remote_password_set ? 'Leave it empty to keep the current one.' : 'Asked when someone opens this panel over the internet. At least 6 characters.')}${HS.setting('r-tls', 'Encrypt the connection', 'Turn it off only for a relay on your own network.', HS.switch_('r-tls', f.tls !== false), true)}`;
  const readForm = root => {
    const v = id => root.querySelector('#r-' + id).value.trim();
    return {
      host: v('host'),
      port: v('port'),
      claim: v('claim'),
      pw: root.querySelector('#r-pw').value,
      tls: root.querySelector('#r-tls').checked,
    };
  };
  const valid = (root, f, known) => {
    const errors = {
      host: !f.host
        ? 'Enter the address of your relay.'
        : /:\/\//.test(f.host)
          ? 'Leave out http:// and enter only the name.'
          : /[\s/]/.test(f.host)
            ? 'Enter only the name, without spaces or slashes.'
            : '',
      port: /^\d+$/.test(f.port) && +f.port >= 1 && +f.port <= 65535 ? '' : 'Enter a number from 1 to 65535.',
      claim: f.claim || known ? '' : 'Enter the claim code your relay shows.',
      pw: (!f.pw && db.relay.raw?.remote_password_set) || f.pw.length >= 6 ? '' : 'Use at least 6 characters.',
    };
    const bad = Object.keys(errors).filter(k => !HS.fieldError(root, 'r-' + k, errors[k]))[0];
    if (bad) root.querySelector('#r-' + bad).focus();
    return !bad;
  };
  const connect = async f => {
    if (f.pw) await HS.post('/api/relay/password', { password: f.pw });
    await HS.post('/api/relay/connect', { relay_host: f.host, relay_port: Number(f.port), claim_code: f.claim, tls: f.tls });
    checks.clear();
    await HS.poll();
    HS.reload(POINTS);
  };

  const safety =
    '<section class="stack"><h2>Stay safe</h2><p class="measure">Anyone on the internet can find a published server. Turn on the whitelist so only people you know can join, and give this panel a password nobody can guess. The relay only passes traffic to this HostStick, and your home address stays hidden.</p></section>';
  const setup =
    () => `<div class="cols"><section class="stack box" aria-labelledby="r-t"><h2 id="r-t">Connect to your relay</h2><form id="r-form" class="stack roomy2" novalidate>${fields(F)}<p class="bad-text" data-error role="alert" hidden></p><div>${HS.btn('Connect', { main: true, submit: true })}</div></form></section>
<div class="stack roomy"><section class="stack"><h2>What a relay does</h2><p class="measure">A relay is a small program on a computer that is always online. Your friends connect to it, and it passes them on to your server, so you do not have to change your router.</p><p>You run it yourself, for free. ${link(REPO, 'How to set up a relay')}</p></section>${safety}</div></div>`;

  /* Every address this HostStick has. Useful with a relay and without one. */
  const SCOPE = { local: 'This computer', lan: 'Same network', relay: 'Internet' };
  const answer = p => {
    const r = checks.get(p.id);
    if (!r) return '<span class="muted">Not checked yet</span>';
    if (r === 'busy') return '<span class="state"><i class="spin"></i>Checking</span>';
    return r.reachable
      ? `<span class="state">${HS.icon('check', 18)}Answers${r.ms != null ? ` in ${r.ms} ms` : ''}</span>`
      : `<span class="state">${HS.icon('alert', 18)}No answer. <button type="button" class="link" data-act="r-why" data-arg="${esc(p.id)}">Why?</button></span>`;
  };
  const addresses = () => {
    const res = HS.res(POINTS),
      points = res.data?.points;
    if (!points) return HS.wait(res);
    const busy = [...checks.values()].includes('busy');
    return `<section class="stack"><div class="bar"><h2>All addresses</h2>${busy ? HS.btn('Checking', { busy: true, act: 'none' }) : HS.btn('Check all', { act: 'r-check-all' })}</div><ul class="rows">${points.map(p => `<li class="pt"><div class="grow"><span class="strong">${esc(p.kind === 'panel' ? 'This panel' : p.label)}</span><p class="muted">${SCOPE[p.scope] || esc(p.scope)}</p></div>${HS.copy(p.url || p.address, { wrap: true })}<div class="res">${answer(p)}</div><div class="act">${HS.btn('Check', { act: 'r-check', arg: p.id, aria: `Check ${p.address}`, off: checks.get(p.id) === 'busy' ? 'Checking' : '' })}</div></li>`).join('')}</ul></section>`;
  };
  const connected = r => {
    const raw = r.raw,
      on = db.servers.filter(s => s.relayOn),
      panel = raw.addresses?.panel;
    const servers = db.servers.length
      ? `<ul class="rows">${db.servers.map((s, i) => `<li class="pub">${HS.switch_('r-on-' + i, s.relayOn, { act: 'access-relay', arg: s.name, aria: 'Publish ' + s.name })}<div class="grow"><span class="strong" title="${esc(s.name)}"><a href="${HS.url(s.name)}">${esc(s.name)}</a></span></div><div class="res">${!s.relayOn ? '<span class="muted">Not published</span>' : HS.relayAddr(s) ? HS.copy(HS.relayAddr(s), { wrap: true }) : '<span class="muted">Waiting for an address</span>'}</div></li>`).join('')}</ul>`
      : HS.empty(
          'No servers yet',
          'Make a server, then publish it here.',
          HS.btn('New server', { act: 'create', main: true, icon: 'plus' }),
        );
    return `${raw.last_error && !r.connected ? HS.note(`<p class="strong">The relay does not answer</p><p>${esc(raw.last_error)}</p>`, { bad: true, end: HS.btn('Edit connection', { act: 'r-edit' }) }) : ''}
<section class="stack"><h2>${on.length} of ${HS.plural(db.servers.length, 'server')} published</h2>${servers}</section>${addresses()}
<div class="cols">${safety}<section class="stack"><h2>Connection</h2>${HS.kv([
      ['Relay', `<code>${esc(raw.relay_host)}:${raw.relay_port}</code>`],
      ['Public name', raw.public_host ? `<code>${esc(raw.public_host)}</code>` : 'Not known yet'],
      ...(raw.box_id ? [['Box ID', `<code>${esc(raw.box_id)}</code>`]] : []),
      ...(panel ? [['This panel', `<code>http://${esc(panel)}</code>`]] : []),
      ['Encrypted', raw.tls === false ? 'No' : 'Yes'],
      ['Panel password', raw.remote_password_set ? 'Set' : 'Not set'],
      ['Reconnects', raw.reconnects || 0],
    ])}<div class="cluster">${HS.btn('Edit connection', { act: 'r-edit' })}${HS.btn('Show log', { act: 'r-log' })}${HS.btn('Disconnect', { act: 'r-off', bad: true })}</div><p>You run this relay yourself. ${link(REPO, 'Relay instructions')}</p></section></div>`;
  };

  HS.screens.relay = {
    render() {
      const r = db.relay;
      if (r.raw && !r.raw.agent_binary)
        return (
          HS.pageHead('Relay', 'Not available on this computer.') +
          HS.empty(
            'The relay program is missing',
            'HostStick needs a file called <code>hoststick-agent</code> for this system in its <code>bin</code> folder. Servers still work on your own network.',
          )
        );
      const state = r.connected
        ? 'Connected. Friends can join from anywhere.'
        : r.configured
          ? 'Connecting. This can take a moment.'
          : 'Not connected. Friends can only join from your own network.';
      return HS.pageHead('Relay', state) + (r.configured ? connected(r) : setup() + addresses());
    },
    mount(root, args, fresh) {
      if (fresh) HS.reload(POINTS);
      const form = root.querySelector('#r-form');
      if (!form) return;
      form.addEventListener('input', () => Object.assign(F, readForm(form)));
      form.addEventListener('submit', async e => {
        e.preventDefault();
        const f = readForm(form),
          button = form.querySelector('[type=submit]'),
          note = form.querySelector('[data-error]');
        if (button.hasAttribute('aria-disabled') || !valid(form, f)) return;
        button.outerHTML = HS.btn('Connecting', { main: true, busy: true, submit: true });
        note.hidden = true;
        try {
          await connect(f);
          F.pw = F.claim = '';
          document.activeElement?.blur();
          HS.update();
          HS.toast('Connected to ' + f.host);
        } catch (error) {
          if (!form.isConnected) return HS.toast(error.message, true);
          note.hidden = false;
          note.textContent = error.message;
          form.querySelector('[type=submit]').outerHTML = HS.btn('Connect', { main: true, submit: true });
        }
      });
    },
  };

  const check = async id => {
    checks.set(id, 'busy');
    HS.refresh();
    checks.set(id, await HS.post('/api/relay/check', { id }).catch(error => ({ reachable: false, reasons: [error.message] })));
    HS.refresh();
  };
  Object.assign(A, {
    'r-check': check,
    async 'r-check-all'() {
      for (const p of HS.peek(POINTS).points) await check(p.id);
    },
    'r-why'(id) {
      const p = HS.peek(POINTS).points.find(x => x.id === id),
        reasons = checks.get(id).reasons || [];
      HS.dialog({
        title: 'Why there is no answer',
        body: `<p><code>${esc(p.address)}</code></p>${reasons.length ? `<ul class="bullets">${reasons.map(r => `<li>${esc(r)}</li>`).join('')}</ul>` : '<p>The address did not respond.</p>'}`,
      });
    },
    'r-edit'() {
      const raw = db.relay.raw;
      const d = HS.dialog({
        title: 'Edit connection',
        ok: 'Save and reconnect',
        working: 'Connecting',
        body: fields({ host: raw.relay_host, port: raw.relay_port, claim: '', pw: '', tls: raw.tls }, true),
        onSubmit(d) {
          const f = readForm(d);
          return valid(d, f, f.host === raw.relay_host) ? connect(f).then(() => HS.toast('Connected to ' + f.host)) : false;
        },
      });
      HS.guard(d);
    },
    async 'r-log'() {
      const { log } = await HS.get('/api/relay/log').catch(error => ({ log: error.message }));
      HS.dialog({ title: 'Relay log', body: `<pre class="logbox" tabindex="0">${esc(log || 'The log is empty.')}</pre>` });
    },
    'r-off'() {
      const players = db.servers.filter(s => s.relayOn).reduce((n, s) => n + s.players.length, 0),
        raw = db.relay.raw;
      HS.confirm({
        title: 'Disconnect from the relay?',
        ok: 'Disconnect',
        bad: true,
        working: 'Disconnecting',
        body: `<p>Friends outside your network can no longer join${players ? `, and up to ${HS.plural(players, 'player')} may be disconnected now` : ''}. Servers keep running on your own network.</p>`,
        async done() {
          await HS.post('/api/relay/disconnect');
          Object.assign(F, { host: raw.relay_host, port: String(raw.relay_port), claim: '', pw: '', tls: raw.tls });
          checks.clear();
          await HS.poll();
          HS.reload(POINTS);
        },
      });
    },
  });
})(window.HS);
