/* Talking to HostStick: requests, sign-in over the relay, and a small cache for page data. */
(function (HS) {
  const TOKEN = 'sbx_remote_token';

  HS.isRemote = () => Boolean(window.__SBX_REMOTE__);
  const token = () => {
    try {
      return sessionStorage.getItem(TOKEN) || '';
    } catch {
      return '';
    }
  };
  HS.setToken = value => {
    try {
      value ? sessionStorage.setItem(TOKEN, value) : sessionStorage.removeItem(TOKEN);
    } catch {}
  };

  /* Thrown when HostStick does not answer at all, as opposed to answering with an error. */
  class Offline extends Error {}
  HS.Offline = Offline;

  async function request(method, path, body, type) {
    const headers = { Accept: 'application/json' };
    if (token()) headers['X-HostStick-Token'] = token();
    if (type) headers['Content-Type'] = type;
    let response;
    try {
      response = await fetch(path, { method, headers, body, cache: 'no-store' });
    } catch {
      throw new Offline('HostStick does not answer.');
    }
    let data = {};
    try {
      data = await response.json();
    } catch {}
    if (response.status === 401 && HS.isRemote() && path !== '/api/remote/login') {
      HS.signIn('Sign in to continue.');
      throw new Error('You are signed out.');
    }
    if (!response.ok || (data && data.success === false)) {
      const error = new Error((data && data.error) || `HostStick answered with error ${response.status}.`);
      error.status = response.status;
      error.data = data;
      throw error;
    }
    return data;
  }

  HS.get = path => request('GET', path);
  HS.del = path => request('DELETE', path);
  /* Without data no body is sent. HostStick does not read the body on some routes and would trip over it on the next request. */
  HS.post = (path, body) => (body ? request('POST', path, JSON.stringify(body), 'application/json') : request('POST', path));
  HS.upload = (path, file, type = 'application/octet-stream') => request('POST', path, file, type);
  /* /api/servers/<name>/<suffix> */
  HS.srv = (name, suffix = '') => `/api/servers/${encodeURIComponent(name)}${suffix ? '/' + suffix : ''}`;

  /* Page data. HS.res(path) can be called while rendering: it returns what is known right now, {data, error, loading},
     and draws the page again when the answer arrives. HS.reload(path) asks again, HS.forget(prefix) drops old answers. */
  const cache = new Map();
  HS.res = path => {
    let entry = cache.get(path);
    if (!entry) {
      entry = { data: null, error: '', loading: false };
      cache.set(path, entry);
      HS.reload(path);
    }
    return entry;
  };
  HS.peek = path => cache.get(path)?.data ?? null;
  HS.reload = path => {
    const entry = cache.get(path) || { data: null, error: '', loading: false };
    cache.set(path, entry);
    return (entry.answer = ask(path, entry));
  };
  /* Resolves when the answer is there, without asking a second time if a question is already on its way. */
  HS.load = path => {
    const entry = HS.res(path);
    return entry.loading ? entry.answer : HS.reload(path);
  };
  const ask = async (path, entry) => {
    entry.loading = true;
    const run = (entry.run = (entry.run || 0) + 1);
    const before = JSON.stringify([entry.data, entry.error]);
    try {
      const data = await HS.get(path);
      if (entry.run !== run) return entry;
      Object.assign(entry, { data, error: '' });
    } catch (error) {
      if (entry.run !== run) return entry;
      entry.error = error.message;
    }
    const first = !entry.at;
    Object.assign(entry, { loading: false, at: Date.now() });
    if (cache.get(path) === entry && (first || JSON.stringify([entry.data, entry.error]) !== before)) HS.refresh();
    return entry;
  };
  HS.forget = prefix => {
    for (const key of [...cache.keys()]) if (key.startsWith(prefix)) cache.delete(key);
  };

  /* Over the relay the panel asks for the admin password once per browser tab. */
  HS.signIn = message => {
    if (HS.signedOut) return;
    HS.signedOut = true;
    HS.stopPolling();
    document.querySelectorAll('dialog').forEach(d => d.remove());
    document.body.className = '';
    document.body.innerHTML = `<main class="gone"><form class="signin stack roomy2">${HS.mark(44)}
<div class="stack tight"><h1>Sign in to HostStick</h1><p class="muted">You are opening this panel over the internet. Enter the admin password that was set on the Relay page.</p></div>
${HS.field('pw', 'Admin password', HS.input('pw', '', 'type="password" autocomplete="current-password" required'))}
<p class="bad-text" role="alert">${HS.esc(message || '')}</p>${HS.btn('Sign in', { submit: true, main: true })}</form></main>`;
    const form = document.querySelector('.signin'),
      note = form.querySelector('[role=alert]'),
      button = form.querySelector('.btn');
    form.pw.focus();
    form.addEventListener('submit', async e => {
      e.preventDefault();
      button.disabled = true;
      note.textContent = '';
      try {
        const data = await HS.post('/api/remote/login', { password: form.pw.value });
        HS.setToken(data.token);
        location.reload();
      } catch (error) {
        note.textContent = error.message;
        button.disabled = false;
        form.pw.select();
      }
    });
  };
  HS.actions['sign-out'] = async () => {
    await HS.post('/api/remote/logout').catch(() => {});
    HS.setToken('');
    location.href = '/';
  };
})(window.HS);
