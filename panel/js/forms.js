/* Pieces the server tabs share: small dialogs, row menus, search fields, the bar for unsaved changes and the restart reminder. */
(function (HS) {
  const { esc } = HS,
    A = HS.actions;

  /* What somebody typed or chose but has not saved. It survives drawing the page again. */
  const D = (HS.drafts = {});
  HS.current = () => HS.find(HS.route().args[0]);
  HS.isUp = s => ['RUNNING', 'STARTING', 'STOPPING'].includes(s.state);
  /* A stopped server already has the dark button "Start" in the page head. Then a tab must not add a second one. */
  HS.leads = s => s.state !== 'STOPPED' && s.state !== 'CRASHED';

  /* Dialog with one text field. check(value) returns an error text or ''. done(value) may return a promise. */
  HS.ask = o =>
    HS.dialog({
      title: o.title,
      ok: o.ok,
      body: `${o.text ? `<p>${o.text}</p>` : ''}${HS.field('ask', o.label, HS.input('ask', o.value || '', `autocomplete="off" autocapitalize="off" spellcheck="false"${o.list ? ' list="ask-list"' : ''}`))}${o.list ? `<datalist id="ask-list">${o.list.map(x => `<option value="${esc(x)}">`).join('')}</datalist>` : ''}${o.more || ''}`,
      mount(d) {
        const input = d.querySelector('#ask'),
          dot = input.value.lastIndexOf('.');
        input.focus();
        input.setSelectionRange(0, o.stem && dot > 0 ? dot : input.value.length);
        input.oninput = () => HS.fieldError(d, 'ask', '');
      },
      onSubmit(d) {
        const input = d.querySelector('#ask'),
          value = input.value.trim();
        if (HS.fieldError(d, 'ask', o.check(value))) return o.done(value, d);
        input.focus();
        return false;
      },
    });
  /* A plain question. Focus starts on Cancel when something gets lost. */
  HS.confirm = o =>
    HS.dialog({
      title: o.title,
      body: o.body,
      ok: o.ok,
      bad: o.bad,
      working: o.working,
      mount: d => o.bad && d.querySelector('.dlg-foot .btn').focus(),
      onSubmit: o.done,
    });

  /* Row menu. A native popover, so Escape, a click outside and the top layer come with the browser. items: [{label, run, bad}] */
  let owner = null,
    wasOpen = false;
  document.addEventListener(
    'pointerdown',
    e => {
      const button = e.target.closest('[aria-haspopup=menu]');
      wasOpen = Boolean(button && button === owner);
    },
    true,
  );
  HS.menu = (button, items) => {
    if (wasOpen) return void (wasOpen = false);
    document.querySelector('.st-menu')?.remove();
    const m = Object.assign(document.createElement('div'), { className: 'st-menu', popover: 'auto' });
    m.setAttribute('role', 'menu');
    m.setAttribute('aria-label', button.getAttribute('aria-label') || button.textContent.trim());
    m.append(
      ...items.map(item => {
        const b = Object.assign(document.createElement('button'), {
          type: 'button',
          tabIndex: -1,
          textContent: item.label,
          className: item.bad ? 'bad' : '',
        });
        b.setAttribute('role', 'menuitem');
        b.onclick = () => {
          m.hidePopover();
          item.run();
        };
        return b;
      }),
    );
    document.body.append(m);
    m.addEventListener('toggle', e => {
      if (e.newState !== 'closed') return;
      button.setAttribute('aria-expanded', 'false');
      if (owner === button) owner = null;
      m.remove();
    });
    m.addEventListener('keydown', e => {
      const all = [...m.children],
        i = all.indexOf(document.activeElement);
      const next = { ArrowDown: (i + 1) % all.length, ArrowUp: (i - 1 + all.length) % all.length, Home: 0, End: all.length - 1 }[e.key];
      if (next !== undefined) {
        e.preventDefault();
        all[next].focus();
      }
      if (e.key === 'Tab') m.hidePopover();
    });
    m.showPopover();
    owner = button;
    button.setAttribute('aria-expanded', 'true');
    const b = button.getBoundingClientRect(),
      w = m.offsetWidth,
      h = m.offsetHeight,
      below = b.bottom + 6 + h <= innerHeight - 12 || b.top <= h + 18;
    m.style.left = Math.max(12, Math.min(b.right - w, innerWidth - w - 12)) + 'px';
    m.style.top = (below ? b.bottom + 6 : b.top - h - 6) + 'px';
    m.firstChild.focus({ preventScroll: true });
    addEventListener('scroll', () => m.isConnected && m.hidePopover(), { once: true, passive: true });
  };
  HS.moreBtn = (act, arg, name) =>
    HS.btn('More actions for ' + name, {
      act,
      arg,
      icon: 'more',
      iconOnly: true,
      plain: true,
      attrs: 'aria-haspopup="menu" aria-expanded="false"',
    });

  /* Search field. Its text lives in HS.drafts[draft]. With a filter it hides the rows of #filter by their data-q, without drawing the page. */
  HS.search = (id, label, draft, filter) =>
    `<div class="st-find"><label class="sr" for="${id}">${label}</label>${HS.icon('search', 18)}${HS.input(id, D[draft] || '', `type="search" placeholder="${label}" autocomplete="off" spellcheck="false" data-draft="${esc(draft)}"${filter ? ` data-filter="${filter}"` : ''}`)}</div>`;
  HS.noMatch = (id, what) => `<p class="muted" id="${id}-none" role="status" hidden>No ${what} matches "<b></b>".</p>`;
  const filter = el => {
    const box = document.getElementById(el.dataset.filter),
      none = document.getElementById(el.dataset.filter + '-none'),
      q = el.value.trim();
    if (!box) return;
    const rows = [...box.children].filter(r => r.dataset.q);
    for (const r of rows) r.hidden = !r.dataset.q.includes(q.toLowerCase());
    if (!none) return;
    none.hidden = rows.some(r => !r.hidden);
    none.querySelector('b').textContent = q;
  };
  HS.refilter = root => root.querySelectorAll('[data-filter]').forEach(filter);
  document.addEventListener('input', e => {
    const { draft, filter: target } = e.target.dataset || {};
    if (draft) D[draft] = e.target.value;
    if (target) filter(e.target);
  });

  /* One bar at the bottom for both: unsaved changes, and saved changes that wait for a restart. */
  HS.saveBar = (hidden, text) =>
    `<div class="savebar" id="savebar" role="region" aria-label="Unsaved changes"${hidden ? ' hidden' : ''}><p class="grow" id="savebar-t">${text}</p><div class="cluster">${HS.btn('Discard', { act: 'discard', plain: true })}${HS.btn('Save', { act: 'save', main: true, attrs: 'aria-keyshortcuts="Control+s Meta+s"' })}</div></div>`;
  A.save = () => HS.dirty?.save();
  A.discard = () => HS.dirty?.discard();
  const waiting = new Map(); // server name -> labels of saved changes a running server does not know yet
  HS.needsRestart = (name, labels) => {
    const s = HS.find(name);
    if (!s || s.state !== 'RUNNING' || !labels?.length) return;
    waiting.set(name, [...new Set([...(waiting.get(name) || []), ...labels])]);
  };
  HS.restarted = name => waiting.delete(name);
  HS.restartBar = s => {
    const list = s.state === 'RUNNING' && waiting.get(s.name);
    return list
      ? `<div class="savebar" id="restartbar" role="region" aria-label="Restart needed"><p class="grow">Restart the server to apply: ${esc(HS.names(list))}</p><div class="cluster">${HS.btn('Later', { act: 'restart-later', arg: s.name, plain: true })}${HS.btn('Restart now', { act: 'restart', arg: s.name, main: true })}</div></div>`
      : '';
  };
  A['restart-later'] = name => {
    waiting.delete(name);
    HS.update();
    HS.toast('The changes apply at the next restart');
  };
})(window.HS);
