/* Draws the design system with the panel's own parts. Contrast numbers are computed in the page, not typed in. */
(function (HS) {
  const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const lum = h => {
    const c = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(x => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  };
  const ratio = (a, b) => {
    const [x, y] = [lum(css(a)), lum(css(b))].sort((p, q) => q - p);
    return (x + 0.05) / (y + 0.05);
  };
  const sw = (t, name, use) => `<li><i style="--c:var(${t})"></i><p class="strong">${name}</p><p class="small muted">${use}</p></li>`;
  const spec = (n, h) => `<div class="spec"><span class="muted">${n}</span><div class="cluster">${h}</div></div>`;
  const PAIRS = [
    ['--ink', '--canvas'],
    ['--ink', '--surface'],
    ['--soft', '--canvas'],
    ['--soft', '--well'],
    ['--muted', '--canvas'],
    ['--muted', '--surface'],
    ['--act-ink', '--act'],
    ['--ink', '--tonal'],
    ['--ink', '--tonal-hover'],
    ['--bad-ink', '--tonal'],
    ['--bad-ink', '--canvas'],
    ['--bad-ink', '--bad-fill'],
    ['--ink', '--bad-fill'],
    ['--ink', '--warn-fill'],
    ['--warn-ink', '--warn-fill'],
    ['--term-ink', '--term'],
    ['--term-dim', '--term'],
    ['--term-warn', '--term'],
    ['--term-bad', '--term'],
    ['--live', '--canvas', 3],
    ['--live', '--surface', 3],
    ['--bad', '--canvas', 3],
    ['--warn', '--canvas', 3],
    ['--focus', '--canvas', 3],
    ['--muted', '--raised', 3],
  ];
  const contrast = () => PAIRS.map(([a, b, min = 4.5]) => ({ a, b, min, r: ratio(a, b) }));
  let sample = 'a';
  const page = () => {
    const c = contrast();
    return `${HS.pageHead('Design system', 'Every screen of the panel is made from these parts. This page is for whoever works on the panel and is not part of it.', HS.btn('Other theme', { act: 'theme' }))}
<section class="stack"><h2>One idea</h2><p class="measure">HostStick lives on a drive. So the drive is on the screen, to scale, with what is really on it. Its lamp, and the small ones beside running servers, are the only green in the interface. Green on means a server is running and the drive must stay plugged in. Everything else is quiet plastic and ink.</p></section>
<section class="stack"><h2>Color</h2><ul class="sw">${sw('--canvas', 'Canvas', 'The page')}${sw('--surface', 'Surface', 'Sidebar, one unit')}${sw('--tonal', 'Tonal', 'Every normal button')}${sw('--act', 'Ink', 'Text and the one main action')}${sw('--live', 'Live', 'Running. Nothing else.')}${sw('--warn', 'Warning', 'Starting, stopping, caution')}${sw('--bad', 'Broken', 'Crashed, data loss')}</ul>
<h3>On the drive</h3><ul class="sw">${sw('--d-worlds', 'Worlds', 'Earth')}${sw('--d-backups', 'Backups', 'Only in the stick')}${sw('--d-mods', 'Mods', 'Always with a label')}${sw('--d-software', 'Versions and Java', 'Always with a label')}${sw('--d-other', 'Other files', 'Always with a label')}</ul>
<details><summary>${c.filter(x => x.r >= x.min).length} of ${c.length} color pairs pass WCAG AA in this theme</summary><div class="scroll-x"><table class="table" style="margin-top:12px"><thead><tr><th>Text or mark</th><th>On</th><th class="num">Contrast</th><th class="num">Needs</th></tr></thead><tbody>${c.map(x => `<tr><td><code>${x.a}</code></td><td><code>${x.b}</code></td><td class="num strong">${x.r.toFixed(1)}</td><td class="num muted">${x.min}</td></tr>`).join('')}</tbody></table></div></details></section>
<section class="stack"><h2>Type</h2><p class="measure soft">Atkinson Hyperlegible Next and Mono, open source, 50 KB together, stored on the drive. The Braille Institute drew them so that similar characters stay apart. That matters here, because people read server addresses to each other: <code>0O 1lI 5S 8B</code></p><div>${spec('Address, 24/32', '<code style="font:500 var(--t-address) var(--mono)">192.168.1.20:25565</code>')}${spec('Page title, 26/32', '<span style="font:700 var(--t-title) var(--font)">friday-survival</span>')}${spec('Section, 18/24', '<span style="font:650 var(--t-section) var(--font)">Address for friends</span>')}${spec('Text, 15/22', 'Works for everyone on the same network as this computer.')}${spec('Small, 13/20', '<span class="small">The smallest size. Nothing goes below it.</span>')}</div></section>
<section class="stack"><h2>Distance</h2><p class="measure soft">Space grows with the boundary it crosses. Things that belong together sit closer than things that do not.</p><ul class="ladder">${[
      ['caption', 'Title to its description'],
      ['control', 'Button to button'],
      ['tile', 'Heading to its content'],
      ['panel', 'Padding inside a unit'],
      ['group', 'Field to field, head to tabs'],
      ['section', 'Section to section'],
    ]
      .map(
        ([t, u]) => `<li><code>${t}</code><span class="muted">${css('--' + t)}</span><i style="--w:var(--${t})"></i><span>${u}</span></li>`,
      )
      .join('')}</ul></section>
<section class="stack"><h2>Parts</h2><div>${spec('Buttons', HS.btn('Create server', { main: true, act: 'none' }) + HS.btn('Restart', { icon: 'restart', act: 'none' }) + HS.btn('Delete server', { bad: true, act: 'none' }) + HS.btn('Cancel', { plain: true, act: 'none' }) + HS.btn('Starting', { busy: true }) + HS.btn('Start', { off: 'Install a version first' }))}${spec('State', `<span class="cluster facts">${['RUNNING', 'STARTING', 'STOPPED', 'CRASHED'].map(state => HS.state({ state, ready: true })).join('')}</span>`)}${spec(
      'Choice',
      HS.seg(
        'sample',
        sample,
        [
          ['a', 'Over the internet'],
          ['b', 'Same network'],
        ],
        'Sample',
      ),
    )}${spec('Switch', HS.switch_('sys-a', true, { aria: 'Sample on' }) + HS.switch_('sys-b', false, { aria: 'Sample off' }))}${spec('Input', `<div style="width:260px">${HS.input('sys-i', '', 'placeholder="friday-survival" aria-label="Sample"')}</div>`)}${spec('Address', HS.copy('play.example.net:25565'))}${spec('Message', `<div style="flex:1">${HS.note('<p>The drive is almost full. 80 MB left.</p>')}</div>`)}${spec('Icons', ['home', 'cube', 'backup', 'clock', 'relay', 'chip', 'copy', 'play', 'stop', 'restart', 'eject', 'users', 'folder', 'file', 'trash', 'search', 'shield', 'globe', 'wifi', 'edit'].map(i => HS.icon(i)).join(''))}</div></section>
<section class="stack"><h2>Rules</h2><ul class="rows">${['Green means running. Never a button, a link or a decoration.', 'At most one ink button per view. Everything else is tonal.', 'A page says its name once.', 'State is a shape and a word. Color only helps.', 'No size below 13 px. No capitals for style.', 'Rows with a line between them. A box only for something that acts as one unit.', 'Nothing moves unless you did something.', 'Text says what is true. If HostStick does not answer, the page says so.'].map(t => `<li class="row">${t}</li>`).join('')}</ul></section>`;
  };
  const main = document.getElementById('main'),
    root = document.documentElement;
  const draw = focus => {
    main.innerHTML = page();
    if (focus) main.querySelector(focus)?.focus({ preventScroll: true });
  };
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    if (b.dataset.act === 'theme') {
      root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
      draw('[data-act=theme]');
    }
    if (b.dataset.act === 'seg') {
      sample = b.dataset.arg;
      draw(`[data-act=seg][data-arg=${sample}]`);
    }
  });
  root.dataset.theme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  draw();
})(window.HS);
