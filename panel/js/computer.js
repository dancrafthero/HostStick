/* This computer: processor and memory over the last minutes, memory by server, the drive. */
(function (HS) {
  const { db, esc } = HS;
  const N = 90,
    STEP = 2; // 90 points, one every 2 seconds: 3 minutes
  const series = { cpu: [], mem: [] };
  const charts = {
    cpu: { name: 'Processor', max: () => 100, value: v => Math.round(v) + '%', of: () => `of ${HS.plural(db.host.cores, 'core')}` },
    mem: {
      name: 'Memory',
      max: () => db.host.memTotal || 1,
      value: v => v.toFixed(1) + ' GB',
      of: () => `of ${db.host.memTotal.toFixed(1)} GB`,
    },
  };
  const X = (k, i) => ((N - series[k].length + i) / (N - 1)) * 100;
  const Y = (k, v) => 100 - (v / charts[k].max()) * 100;
  const path = (k, area) => {
    const p = series[k].map((v, i) => `${X(k, i).toFixed(2)} ${Y(k, v).toFixed(2)}`);
    return p.length ? `M${p.join('L')}${area ? `L100 100L${X(k, 0).toFixed(2)} 100Z` : ''}` : '';
  };
  const ago = (k, i) => {
    const s = (series[k].length - 1 - i) * STEP;
    return s ? (s >= 60 ? `${Math.floor(s / 60)} min ${s % 60 ? (s % 60) + ' s ' : ''}ago` : s + ' s ago') : 'Now';
  };
  const stats = k => {
    const v = series[k];
    return v.length
      ? `Average ${charts[k].value(v.reduce((a, b) => a + b, 0) / v.length)}, highest ${charts[k].value(Math.max(...v))}`
      : '';
  };
  const chart = k => {
    const c = charts[k],
      max = c.max();
    return `<section class="chart" data-chart="${k}"><div class="bar"><h2>${c.name}</h2><p><b data-now></b> <span class="muted">${c.of()}</span></p></div><div class="plot"><div class="ticks small muted" aria-hidden="true">${[max, max / 2, 0].map(v => `<span>${k === 'cpu' ? v + '%' : +v.toFixed(1) + ' GB'}</span>`).join('')}</div><div class="area" role="slider" tabindex="0" aria-label="${c.name}, last 3 minutes" aria-valuemin="0"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="fill"/><path class="line"/></svg><i class="dot"></i><i class="cross" hidden></i><div class="tip small" hidden></div></div></div><div class="xt small muted" aria-hidden="true"><span>3 min ago</span><span>Now</span></div><p class="muted" data-stats></p></section>`;
  };
  const wire = el => {
    const k = el.dataset.chart,
      c = charts[k],
      $ = s => el.querySelector(s),
      area = $('.area'),
      tip = $('.tip'),
      cross = $('.cross'),
      dot = $('.dot');
    let at = null; // the point under the pointer or chosen with the arrow keys
    const show = i => {
      const last = series[k].length - 1;
      at = i == null ? null : Math.max(0, Math.min(last, i));
      cross.hidden = tip.hidden = at == null;
      dot.hidden = last < 0;
      if (last < 0) return;
      const j = at ?? last,
        v = series[k][j];
      dot.style.left = cross.style.left = X(k, j) + '%';
      dot.style.top = Y(k, v) + '%';
      area.setAttribute('aria-valuemax', last);
      area.setAttribute('aria-valuenow', j);
      area.setAttribute('aria-valuetext', `${c.value(v)}, ${ago(k, j).toLowerCase()}`);
      if (at == null) return;
      tip.replaceChildren(Object.assign(document.createElement('b'), { textContent: c.value(v) }), ' ' + ago(k, j));
      tip.style.left = `clamp(0px, calc(${X(k, j)}% - ${tip.offsetWidth / 2}px), calc(100% - ${tip.offsetWidth}px))`;
    };
    area.addEventListener('pointermove', e => {
      const r = area.getBoundingClientRect();
      show(Math.round(((e.clientX - r.left) / r.width) * (N - 1)) - (N - series[k].length));
    });
    area.addEventListener('pointerleave', () => show(null));
    area.addEventListener('blur', () => show(null));
    area.addEventListener('keydown', e => {
      const last = series[k].length - 1,
        step = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageUp: 15, PageDown: -15 }[e.key];
      if (e.key === 'Escape') return show(null);
      const next = e.key === 'Home' ? 0 : e.key === 'End' ? last : step ? (at ?? last) + step : null;
      if (next == null) return;
      e.preventDefault();
      show(next);
    });
    return () => {
      $('.fill').setAttribute('d', path(k, true));
      $('.line').setAttribute('d', path(k));
      $('[data-now]').textContent = series[k].length ? c.value(series[k].at(-1)) : '';
      $('[data-stats]').textContent = stats(k);
      show(at);
    };
  };

  HS.screens.computer = {
    render() {
      const h = db.host,
        open = !['', '127.0.0.1', 'localhost', '::1'].includes(HS.res('/api/hoststick').data?.host ?? ''),
        run = db.servers.filter(s => s.memUsed > 0),
        off = db.servers.length - run.length,
        all = db.servers.reduce((n, s) => n + s.memMax, 0),
        url = `http://${open ? h.ip || location.hostname : '127.0.0.1'}:${location.port || 80}`;
      const idle = !db.servers.length
        ? 'There are no servers yet.'
        : `${off ? `${HS.plural(off, run.length ? 'other server' : 'server')} ${off === 1 ? 'is' : 'are'} not running and ${off === 1 ? 'uses' : 'use'} no memory. ` : ''}${all > h.memTotal ? `All servers together may take ${HS.gb(all)}, more than this computer has. Do not run them all at once.` : ''}`;
      return `${HS.pageHead('This computer', 'HostStick and all servers run on this machine right now.')}<div class="charts">${chart('cpu')}${chart('mem')}</div>
<div class="cols"><section class="stack"><h2>Memory by server</h2>${run.length ? `<ul class="rows">${run.map(s => `<li class="memrow"><span class="clip"><a href="${HS.url(s.name)}">${esc(s.name)}</a></span><span>${HS.live('mem', s)} of ${HS.gb(s.memMax)}</span>${HS.meter(s.memUsed, s.memMax, `${s.name} uses ${HS.gb(s.memUsed)} of ${HS.gb(s.memMax)}`)}</li>`).join('')}</ul>` : ''}<p class="muted">${idle}</p></section>
<section class="stack"><h2>System</h2>${HS.kv([['Name', esc(h.name)], ['Operating system', esc(h.os)], ['Processor', HS.plural(h.cores, 'core')], ['Memory', h.memTotal.toFixed(1) + ' GB'], ['HostStick runs for', HS.dur(h.uptime)], ...(h.ip ? [['Network address', `<code>${esc(h.ip)}</code>`]] : []), ...(h.raw?.wifi_ssid ? [['Wi-Fi', esc(h.raw.wifi_ssid)]] : [])])}</section></div>
${HS.isRemote() ? '' : `<section class="stack box fit"><h2>Address of this panel</h2>${HS.address_(url)}<p class="muted">${open ? 'Opens HostStick on any phone or computer in the same network.' : 'Works on this computer only. Start HostStick with <code>--lan</code> to open it on other devices in your network too.'}</p></section>`}
<section class="stack"><div class="bar"><h2>Drive</h2><p>${HS.gb(db.drive.used)} <span class="muted">of ${HS.gb(db.drive.total)} used</span></p></div>${HS.stick({ live: HS.running().length > 0 })}</section>`;
    },
    mount(root) {
      const draw = [...root.querySelectorAll('.chart')].map(wire);
      let alive = true,
        timer = 0;
      const read = async () => {
        try {
          const d = await HS.get('/api/system');
          if (!alive) return;
          for (const [k, v] of [
            ['cpu', d.cpu_usage_percent || 0],
            ['mem', (d.memory_used_bytes || 0) / 1024 ** 3],
          ])
            series[k] = [...series[k], v].slice(-N);
          draw.forEach(f => f());
        } catch {}
        if (alive) timer = setTimeout(read, STEP * 1000);
      };
      draw.forEach(f => f());
      read();
      return () => {
        alive = false;
        clearTimeout(timer);
      };
    },
  };
})(window.HS);
