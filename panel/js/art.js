/* HostStick icon set (20 px grid, 1.75 stroke, square joints) and pixel art. Drawn for this panel. */
window.HS = { screens: {}, actions: {}, segs: {} };
(function (HS) {
  const I = {
    home: 'M3.500 8.500 10 3l6.500 5.500V17H12v-5H8v5H3.500z',
    cube: 'M10 2.8 16.5 6v7.6L10 17.2 3.5 13.6V6zM3.8 6.2 10 9.6l6.2-3.4M10 9.6v7.4',
    backup: 'M3.5 4h13v4h-13zM5 8v8h10V8M8.5 11.5h3',
    clock: 'M6.5 3h7L17 6.500v7L13.500 17h-7L3 13.500v-7zM10 6.500V10l2.500 2',
    relay: 'M3 7h4v6H3zM13 7h4v6h-4zM7 10h6M10 3v3.500M10 13.500V17',
    chip: 'M5.500 5.500h9v9h-9zM8 2.500v3M12 2.500v3M8 14.500v3M12 14.500v3M2.500 8h3M2.500 12h3M14.500 8h3M14.500 12h3',
    info: 'M6.500 3h7L17 6.500v7L13.500 17h-7L3 13.500v-7zM10 9.500V14M10 6v1.500',
    plus: 'M10 4v12M4 10h12',
    copy: 'M7 7h9.500v9.500H7zM13 7V3.500H3.500V13H7',
    check: 'M4 10.500 8 14.500 16 5.500',
    x: 'M5 5l10 10M15 5 5 15',
    menu: 'M3 5.500h14M3 10h14M3 14.500h14',
    play: 'M6 4l10 6-10 6z',
    stop: 'M5 5h10v10H5z',
    restart: 'M16 10a6 6 0 1 1-1.800-4.300M16 3v4h-4',
    alert: 'M10 3 17.500 16.500h-15zM10 8v4M10 13.500v1.200',
    sun: 'M7 7h6v6H7zM10 2v2.500M10 15.500V18M2 10h2.500M15.500 10H18',
    moon: 'M8 3.500A7 7 0 1 0 16.500 12 6 6 0 0 1 8 3.500z',
    folder: 'M3 5h5l2 2h7v9H3z',
    file: 'M5 3h7l3 3v11H5zM12 3v3h3',
    trash: 'M4 6h12M8 6V3.500h4V6M5.500 6l.8 11h7.400l.8-11',
    search: 'M4 4h8v8H4zM12 12l5 5',
    down: 'M10 3v9M6 8.500l4 4 4-4M4 16.500h12',
    up: 'M10 13V4M6 7.500l4-4 4 4M4 16.500h12',
    more: 'M4 9h2v2H4zM9 9h2v2H9zM14 9h2v2h-2z',
    edit: 'M4 16v-3.500L13 3.500 16.500 7l-9 9z',
    shield: 'M4 4l6-1.500L16 4v6c0 3.500-3 6-6 7.500C7 16 4 13.500 4 10z',
    back: 'M12 4l-6 6 6 6',
    next: 'M8 4l6 6-6 6',
    eject: 'M10 4l6 7H4zM4 15.500h12',
    users: 'M5 5h5v5H5zM3 16v-3h9v3M12.500 5H15v5h-2.500M14.500 13H17v3',
    wifi: 'M3 8c4-4 10-4 14 0M6 11.500c2.500-2.300 5.500-2.300 8 0M9 14h2v2H9z',
    globe: 'M6.500 3h7L17 6.500v7L13.500 17h-7L3 13.500v-7zM3 10h14M10 3c-3 4-3 10 0 14 3-4 3-10 0-14z',
    send: 'M4 10h11M10.500 5.500 15 10l-4.500 4.500',
    eye: 'M2.500 10 6 6h8l3.500 4-3.500 4H6zM9 9h2v2H9z',
  };
  HS.icon = (n, s = 20) =>
    `<svg width="${s}" height="${s}" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="miter" stroke-linecap="square" aria-hidden="true"><path d="${I[n] || I.info}"/></svg>`;
  /* Brand mark: the stick itself, bare, no tile. The lamp is green only while a server runs. */
  HS.mark = (s = 30) =>
    `<svg width="${s}" height="${s * 0.5}" viewBox="0 0 30 15" aria-hidden="true"><path fill="var(--metal-dark)" d="M0 3h8v9H0zM2 5v1.800h2.500V5zM2 8.200V10h2.500V8.200z" fill-rule="evenodd"/><path fill="var(--ink)" d="M8 1h18l4 4v5l-4 4H8z"/><path class="mark-lamp" d="M21.500 5.500h4v4h-4z"/></svg>`;
  const px = (rows, pal) => {
    const h = rows.length,
      w = rows[0].length;
    let r = '';
    rows.forEach((l, y) => {
      for (let x = 0; x < w;) {
        let n = 1;
        while (x + n < w && l[x + n] === l[x]) n++;
        if (pal[l[x]]) r += `<rect x="${x}" y="${y}" width="${n}" height="1" fill="${pal[l[x]]}"/>`;
        x += n;
      }
    });
    return (s, alt = '') =>
      `<svg class="px" width="${s}" height="${s}" viewBox="0 0 ${w} ${h}" shape-rendering="crispEdges" ${alt ? `role="img" aria-label="${alt}"` : 'aria-hidden="true"'}>${r}</svg>`;
  };
  const ICONS = {
    sunset: px(
      [
        'aaaaaaaaaaaa',
        'aaaaaaaaaaaa',
        'aaaaaabbbaaa',
        'aaaaabbbbbaa',
        'aaaaabbbbbaa',
        'ccccgbbbbbcc',
        'cccgggcbbccc',
        'ccgggggccccc',
        'cgggggggcggc',
        'ggggggggggGG',
        'dddgddddddGd',
        'dDdddDdddddd',
      ],
      { a: '#e58a5b', b: '#f7d27a', c: '#c9656a', g: '#5f8f4e', G: '#4b7540', d: '#7a5237', D: '#60402b' },
    ),
    blocks: px(
      [
        'ssssssssssss',
        'ssssssssssss',
        'ssrrrsssssss',
        'ssrrrsssssss',
        'ssrrryyyssss',
        'ssrrryyyssss',
        'ssbbbyyywwws',
        'ssbbbyyywwws',
        'ssbbbrrrwwws',
        'ssbbbrrrwwws',
        'gggggggggggg',
        'GGGGGGGGGGGG',
      ],
      { s: '#9cc7dc', r: '#c4553f', y: '#e2b843', b: '#3f6fa8', w: '#eef0e6', g: '#6d9c57', G: '#517a40' },
    ),
    island: px(
      [
        'nnnnnnnnnnnn',
        'nwnnnnnnnnwn',
        'nnnnnttnnnnn',
        'nnnntttttnnn',
        'nnnnttttnnnn',
        'nnnnnkknnnnn',
        'nngggkkgggnn',
        'nggggggggggn',
        'nnddddddddnn',
        'nnnddDdddnnn',
        'nnnnnDddnnnn',
        'nnnnnndnnnnn',
      ],
      { n: '#3c4a78', w: '#d9def2', t: '#5fa35a', k: '#6b4a33', g: '#83b862', d: '#8b6b4c', D: '#6f543b' },
    ),
    pine: px(
      [
        'vvvvvvvvvvvv',
        'vvvvvwvvvvvv',
        'vvvvwwwvvwvv',
        'vvvvpppvvvvv',
        'vwvwwpwwvvvv',
        'vvvpppppvvvv',
        'vvwwpppwwvvv',
        'vvpppppppvwv',
        'vwwwpppwwwvv',
        'vvvvvkvvvvvv',
        'wwwwwkwwwwww',
        'WWWWWWWWWWWW',
      ],
      { v: '#7fa3b5', w: '#f2f6f5', W: '#d5e2e4', p: '#3d6b58', k: '#5b4031' },
    ),
    none: px(
      [
        '............',
        '.aaaaaaaaaa.',
        '.a........a.',
        '.a.a....a.a.',
        '.a........a.',
        '.aaaaaaaaaa.',
        '.aaaaaaaaaa.',
        '.a........a.',
        '.a.a....a.a.',
        '.a........a.',
        '.aaaaaaaaaa.',
        '............',
      ],
      { a: 'var(--muted)' },
    ),
  };
  HS.srvIcon = (k, s = 48) => (ICONS[k] || ICONS.none)(s);
  const SK = ['#e2b18d', '#b87d55', '#8a5a3c', '#f0c8a6'],
    HA = ['#3b2a20', '#c98d3e', '#7d2f24', '#20242c', '#6d6f76', '#4d7a6c'];
  HS.head = (name, s = 24) => {
    let h = 7;
    for (const c of name) h = (h * 31 + c.codePointAt(0)) >>> 0;
    const v = (h >> 6) & 3;
    const rows = [
      ['hhhhhhhh', 'hhhhhhhh', 'hsssssshh'.slice(0, 8), 'ssssssss', 'swessews', 'sssnnsss', 'ssbbbbss', 'ssssssss'],
      [
        'hhhhhhhh',
        'hhhhhhhh',
        'hhhhhhhh',
        'hssssssh',
        'hweSSewh'.replace(/S/g, 's'),
        'hssnnssh',
        'hssssssh',
        'hhssss hh'.replace(' ', '').slice(0, 8),
      ],
      ['cccccccc', 'cccccccc', 'cCCCCCCc', 'ssssssss', 'swessews', 'sssnnsss', 'sbbbbbbs', 'sbbbbbbs'],
      ['hhhhhhhh', 'hhshhhsh', 'hsssssss', 'ssssssss', 'swessews', 'sssnnsss', 'sssmmsss', 'ssssssss'],
    ][v];
    return px(rows, {
      h: HA[h % 6],
      s: SK[(h >>> 3) % 4],
      w: '#fff',
      e: ['#3b5a9a', '#3f7a4a', '#4a3527'][(h >>> 9) % 3],
      n: 'rgb(0 0 0 / .18)',
      b: HA[(h >>> 4) % 6],
      m: '#8c4a3f',
      c: ['#a8433a', '#3f6fa8', '#5b8a4a'][(h >>> 5) % 3],
      C: 'rgb(0 0 0 / .35)',
    })(s);
  };
})(window.HS);
