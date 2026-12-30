/* Shared building blocks. Every function returns an HTML string. Screens never write their own buttons, states or rows. */
(function (HS) {
  const esc = (HS.esc = v =>
    String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]));
  const STATES = {
    RUNNING: ['on', 'Running'],
    STOPPED: ['', 'Stopped'],
    STARTING: ['busy', 'Starting'],
    STOPPING: ['busy', 'Stopping'],
    CRASHED: ['crashed', 'Crashed'],
  };
  HS.led = st => `<i class="led ${(STATES[st] || STATES.STOPPED)[0]}"></i>`;
  /* Takes a server. A server that runs but does not let players in yet is still starting. */
  const look = s => (s.state === 'RUNNING' && !s.ready ? 'STARTING' : s.state);
  HS.stateWord = s => STATES[look(s)][1];
  HS.state = s => `<span class="state">${HS.led(look(s))}${HS.stateWord(s)}</span>`;
  /* btn('Start', {act:'start', arg:name, main:true, icon:'play'}) */
  HS.btn = (label, o = {}) => {
    const c = ['btn', o.main && 'main-act', o.bad && 'bad', o.plain && 'plain', o.iconOnly && 'icon'].filter(Boolean).join(' ');
    const a = `class="${c}"${o.act ? ` data-act="${o.act}"` : ''}${o.arg != null ? ` data-arg="${esc(o.arg)}"` : ''}${o.iconOnly || o.aria ? ` aria-label="${esc(o.aria || label)}"${o.iconOnly ? ` title="${esc(label)}"` : ''}` : ''}${o.busy ? ' aria-busy="true" aria-disabled="true"' : ''}${o.off ? ` disabled title="${esc(o.off)}"` : ''}${o.attrs ? ' ' + o.attrs : ''}`;
    const i = o.busy ? '<i class="spin"></i>' : o.icon ? HS.icon(o.icon, 18) : '';
    const t = o.iconOnly ? '' : `<span>${esc(label)}</span>`;
    return o.href ? `<a href="${o.href}" ${a}>${i}${t}</a>` : `<button type="${o.submit ? 'submit' : 'button'}" ${a}>${i}${t}</button>`;
  };
  HS.power = (s, main) =>
    s.state === 'RUNNING'
      ? HS.btn('Stop', { act: 'stop', arg: s.name, icon: 'stop', attrs: 'data-power', aria: 'Stop ' + s.name })
      : s.state === 'STARTING' || s.state === 'STOPPING'
        ? HS.btn(s.state === 'STARTING' ? 'Starting' : 'Stopping', { busy: true, act: 'none', arg: s.name, attrs: 'data-power' })
        : HS.btn(s.state === 'CRASHED' ? 'Start again' : 'Start', {
            act: 'start',
            arg: s.name,
            icon: 'play',
            main,
            attrs: 'data-power',
            aria: 'Start ' + s.name,
          });
  /* The icon players see in Minecraft. Without one the panel draws one of its own, always the same for the same name. */
  const ART = ['sunset', 'blocks', 'island', 'pine'];
  HS.iconVersion = {};
  HS.srvImg = (s, size = 48) =>
    s.hasIcon
      ? `<img class="px" src="${HS.srv(s.name, 'icon')}?v=${HS.iconVersion[s.name] || 0}" width="${size}" height="${size}" alt="">`
      : HS.srvIcon(ART[[...s.name].reduce((h, c) => (h * 31 + c.codePointAt(0)) >>> 0, 7) % 4], size);
  HS.copy = (text, o = {}) =>
    `<button type="button" class="copy" data-act="copy" data-arg="${esc(text)}" aria-label="Copy ${esc(text)}" title="${esc(text)}"><code class="${o.wrap ? '' : 'clip'}">${esc(text)}</code>${HS.icon('copy', 18)}</button>`;
  HS.address_ = text => `<div class="address"><code>${esc(text)}</code>${HS.btn('Copy', { act: 'copy', arg: text, icon: 'copy' })}</div>`;
  HS.seg = (name, val, opts, label) =>
    `<div class="seg" role="radiogroup" aria-label="${esc(label || name)}">${opts.map(([v, t]) => `<button type="button" role="radio" aria-checked="${v === val}" tabindex="${v === val ? 0 : -1}" data-act="seg" data-name="${name}" data-arg="${esc(v)}">${esc(t)}</button>`).join('')}</div>`;
  HS.switch_ = (id, on, o = {}) =>
    `<input type="checkbox" role="switch" class="switch" id="${id}"${on ? ' checked' : ''}${o.off ? ' disabled' : ''}${o.act ? ` data-change="${o.act}" data-arg="${esc(o.arg)}"` : ''}${o.aria ? ` aria-label="${esc(o.aria)}"` : ''}>`;
  HS.setting = (id, label, hint, ctl, bool) =>
    `<div class="setting${bool ? ' bool' : ''}"><div><label for="${id}" class="strong">${label}</label>${hint ? `<p class="hint" id="${id}-h">${hint}</p>` : ''}</div><div class="ctl">${ctl}</div></div>`;
  HS.field = (id, label, ctl, hint) =>
    `<div class="field"><label for="${id}">${label}</label>${ctl}${hint ? `<p class="hint" id="${id}-h">${hint}</p>` : ''}</div>`;
  HS.input = (id, v = '', attrs = '') => `<input class="input" id="${id}" name="${id}" value="${esc(v)}" ${attrs}>`;
  HS.select = (id, val, opts, attrs = '') =>
    `<select class="input" id="${id}" name="${id}" ${attrs}>${opts
      .map(o => {
        const [v, t] = Array.isArray(o) ? o : [o, o];
        return `<option value="${esc(v)}"${String(v) === String(val) ? ' selected' : ''}>${esc(t)}</option>`;
      })
      .join('')}</select>`;
  HS.kv = rows => `<dl class="kv">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>`;
  HS.meter = (v, max, label) =>
    `<div class="meter" role="img" aria-label="${esc(label)}"><i style="width:${Math.min(100, (v / max) * 100)}%"></i></div>`;
  HS.note = (html, o = {}) =>
    `<div class="note${o.bad ? ' bad' : ''}" ${o.bad ? 'role="alert"' : ''}>${HS.icon('alert')}<div class="grow">${html}</div>${o.end || ''}</div>`;
  HS.empty = (title, text, action = '') =>
    `<div class="empty"><div class="stack" style="gap:var(--caption)"><h3>${title}</h3><p>${text}</p></div>${action}</div>`;
  /* Page head: the name of the page appears here and nowhere else on it. */
  HS.pageHead = (title, sub, actions = '') =>
    `<header class="head"><div class="grow"><h1>${title}</h1>${sub ? `<p>${sub}</p>` : ''}</div><div class="cluster">${actions}</div></header>`;
  HS.heads = (players, max = 6) =>
    `<span class="heads" aria-hidden="true">${players
      .slice(0, max)
      .map(p => HS.head(p))
      .join('')}</span>`;

  /* The stick. Cell widths are proportional to what is really on the drive. */
  /* Until the folders are measured the drive shows used and free, which HostStick always knows. */
  HS.stick = o => {
    const d = HS.db.drive,
      parts = d.parts ? d.parts.filter(p => p.gb > 0) : [{ id: 'other', label: 'Used', gb: d.used }];
    const cell = p => {
      const attrs = `style="flex:${(p.gb / (d.total || 1)) * 100} 1 0;--c:var(--d-${p.id})" title="${p.label}, ${HS.gb(p.gb)}"`;
      return p.to
        ? `<a class="cell" href="${p.to}" ${attrs} aria-label="${p.label}, ${HS.gb(p.gb)}"></a>`
        : `<span class="cell" ${attrs}></span>`;
    };
    const key = p => {
      const inner = `<i style="--c:var(--d-${p.id})"></i><span>${p.label}</span> <b>${HS.gb(p.gb)}</b>`;
      return p.to ? `<a href="${p.to}">${inner}</a>` : `<span>${inner}</span>`;
    };
    return `<div class="stick ${o.live && !HS.db.lost ? 'is-live' : ''} ${o.out ? 'is-out' : ''}"><div class="stick-art"><span class="port"></span><div class="stick-body">
<svg class="plug" width="66" height="60" viewBox="0 0 66 60" aria-hidden="true"><path fill="var(--metal)" d="M0 3h66v54H0z"/><path fill="var(--metal-dark)" d="M0 51h66v6H0zM30 13h13v11H30zM30 34h13v11H30z"/></svg>
<div class="case"><div class="cells">${parts.map(cell).join('')}<span class="cell" style="flex:${(d.free / (d.total || 1)) * 100} 1 0;--c:var(--free)" title="Free, ${HS.gb(d.free)}"></span></div></div>
<svg class="stick-end" width="84" height="88" viewBox="0 0 84 88" aria-hidden="true"><path fill="var(--shell)" fill-rule="evenodd" d="M0 0h62l22 22v44L62 88H0zM52 30v28h14V30z"/><path class="lamp" d="M20 38h12v12H20z"/></svg></div></div>
<div class="stick-key">${parts.map(key).join('')}<span class="free"><i></i><span>Free</span> <b>${HS.gb(d.free)}</b></span></div></div>`;
  };

  HS.toast = (msg, bad) => {
    const t = document.createElement('div');
    t.className = 'toast' + (bad ? ' bad' : '');
    t.setAttribute('role', bad ? 'alert' : 'status');
    t.textContent = msg;
    document.querySelector('.toasts').append(t);
    setTimeout(() => t.remove(), bad ? 9000 : 4000);
  };
  /* dialog({title, body, ok, bad, onSubmit, mount}) uses the native dialog element: focus trap, Escape and focus return come with it.
     onSubmit(d) may return a promise. The button is busy until it settles, an error is shown inside the dialog and nothing typed is lost.
     Return false to stay open. */
  HS.dialog = o => {
    const from = HS.focusKey(document.activeElement),
      d = document.createElement('dialog');
    d.setAttribute('aria-labelledby', 'dlg-t');
    d.innerHTML = `<form method="dialog" novalidate><div class="dlg-head"><h2 id="dlg-t">${o.title}</h2>${HS.btn('Close', { icon: 'x', iconOnly: true, plain: true, act: 'dlg-close' })}</div><div class="dlg-body">${o.body}<p class="bad-text" data-error role="alert" hidden></p></div><div class="dlg-foot">${HS.btn(o.ok ? 'Cancel' : 'Close', { act: 'dlg-close' })}${o.ok ? HS.btn(o.ok, { main: true, bad: o.bad, submit: true, attrs: 'data-ok' }) : ''}</div></form>`;
    document.body.append(d);
    const ok = d.querySelector('[data-ok]'),
      note = d.querySelector('[data-error]');
    let busy = false;
    d.say = text => {
      note.hidden = !text;
      note.textContent = text || '';
      if (text) note.scrollIntoView({ block: 'nearest' });
    };
    d.busy = label => {
      busy = Boolean(label);
      if (!ok) return;
      ok.toggleAttribute('aria-disabled', busy);
      ok.innerHTML = busy ? `<i class="spin"></i><span>${esc(label)}</span>` : `<span>${esc(o.ok)}</span>`;
    };
    d.addEventListener('cancel', e => busy && e.preventDefault());
    d.addEventListener('close', () => {
      d.remove();
      HS.refresh();
      if (from && document.activeElement === document.body && !HS.db.gone && !document.querySelector('dialog[open]')) HS.refocus(from);
    });
    d.addEventListener('mousedown', e => {
      if (e.target === d && !busy) d.close();
    });
    d.querySelector('form').addEventListener('submit', async e => {
      e.preventDefault();
      if (busy || !o.onSubmit) return;
      d.say('');
      const result = o.onSubmit(d);
      if (!(result instanceof Promise)) {
        if (result !== false) d.close();
        return;
      }
      d.busy(o.working || o.ok);
      try {
        const done = await result;
        d.busy('');
        if (done !== false) d.close();
      } catch (error) {
        d.busy('');
        d.say(error.message);
      }
    });
    d.isBusy = () => busy;
    d.showModal();
    o.mount && o.mount(d);
    if (document.activeElement === d.querySelector('.dlg-head .btn'))
      (
        d.querySelector('.dlg-body :is(input, select, textarea):not(:disabled)') || (o.bad || !ok ? d.querySelector('.dlg-foot .btn') : ok)
      ).focus();
    return d;
  };
  /* A dialog with typed input asks before Escape, the backdrop or the X throws it away. Cancel is an explicit no. */
  HS.guard = d => {
    const form = d.querySelector('form'),
      foot = d.querySelector('.dlg-foot'),
      close = d.querySelector('.dlg-head .btn');
    let touched = false;
    const mark = () => (touched = true);
    form.addEventListener('input', mark);
    form.addEventListener('change', mark);
    form.addEventListener('click', e => e.target.closest('[role=radio], [data-touch]') && mark());
    const ask = () => {
      if (d.isBusy()) return;
      if (!touched) return d.close();
      const open = d.querySelector('.ask [data-keep]');
      if (open) return open.focus();
      const back = d.contains(document.activeElement) ? document.activeElement : null;
      foot.hidden = true;
      foot.insertAdjacentHTML(
        'afterend',
        `<div class="dlg-foot ask" role="alertdialog" aria-label="Discard what you entered?"><p>Discard what you entered?</p>${HS.btn('Keep editing', { act: 'none', attrs: 'data-keep' })}${HS.btn('Discard', { act: 'dlg-close', bad: true })}</div>`,
      );
      const keep = d.querySelector('.ask [data-keep]');
      keep.onclick = () => {
        keep.closest('.ask').remove();
        foot.hidden = false;
        (back || d.querySelector('input'))?.focus();
      };
      keep.focus();
    };
    d.addEventListener('cancel', e => {
      if (e.target !== d) return;
      e.preventDefault();
      ask();
    });
    d.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      e.preventDefault();
      const keep = d.querySelector('.ask [data-keep]');
      keep ? keep.click() : ask();
    });
    d.addEventListener(
      'mousedown',
      e => {
        if (e.target !== d) return;
        e.stopImmediatePropagation();
        e.preventDefault();
        ask();
      },
      true,
    );
    close.dataset.act = 'none';
    close.addEventListener('click', ask);
  };
  HS.fieldError = (root, id, text) => {
    const input = root.querySelector('#' + CSS.escape(id)),
      box = input.closest('.field, .setting');
    let p = box.querySelector('.field-error');
    if (text && !p)
      (box.querySelector('.ctl') || box).insertAdjacentElement(
        box.querySelector('.ctl') ? 'afterend' : 'beforeend',
        (p = Object.assign(document.createElement('p'), { className: 'field-error bad-text small', id: id + '-e' })),
      );
    if (p) text ? (p.textContent = text) : p.remove();
    text
      ? (input.setAttribute('aria-invalid', 'true'), input.setAttribute('aria-describedby', id + '-e'))
      : (input.removeAttribute('aria-invalid'), input.removeAttribute('aria-describedby'));
    return !text;
  };
  /* Moves the mark of a HS.seg without drawing the page again. */
  HS.segSet = (root, name, value) =>
    root.querySelectorAll(`[data-act="seg"][data-name="${name}"]`).forEach(b => {
      const on = b.dataset.arg === value;
      b.setAttribute('aria-checked', on);
      b.tabIndex = on ? 0 : -1;
    });
  /* Waiting for the first answer, or an answer that is an error. Use as: HS.wait(res) || html */
  HS.wait = res =>
    res.data
      ? ''
      : res.error
        ? HS.note(`<p class="strong">This could not be loaded</p><p>${esc(res.error)}</p>`, {
            bad: true,
            end: HS.btn('Try again', { act: 'refetch' }),
          })
        : '<p class="muted waiting"><i class="spin"></i>Loading</p>';
  HS.names = (list, max = 3) =>
    list.length <= max
      ? list.join(', ').replace(/, ([^,]*)$/, ' and $1')
      : `${list.slice(0, max).join(', ')} and ${list.length - max} more`;
  /* Data loss asks for the name. Everything reversible just happens. */
  HS.confirmName = o =>
    HS.dialog({
      title: o.title,
      body: `<p>${o.text}</p>${HS.field('cf', `Type <code>${esc(o.name)}</code> to confirm`, HS.input('cf', '', 'autocomplete="off" spellcheck="false"'))}`,
      ok: o.ok,
      bad: true,
      mount: d => {
        const b = d.querySelector('[data-ok]'),
          i = d.querySelector('#cf');
        b.disabled = true;
        i.oninput = () => (b.disabled = i.value !== o.name);
        i.focus();
      },
      working: o.working,
      onSubmit: d => (d.querySelector('#cf').value === o.name ? o.done(d) : false),
    });
})(window.HS);
