/* Files tab: folders, a text editor, upload, rename and delete. */
(function (HS) {
  const { db, esc } = HS,
    A = HS.actions,
    D = HS.drafts;
  const TEXT = /\.(properties|json5?|ya?ml|toml|txt|md|log|cfg|conf|ini|csv|sh|bat|mcmeta|mcfunction|lang|secret)$/i,
    EDIT_MAX = 4 * 1024 ** 2,
    UPLOAD_MAX = 512 * 1024 ** 2,
    PAGE = 100;
  const view = {}; // server name -> {path: [folders], file, shown}
  const at = s => (view[s.name] ||= { path: [], file: null, shown: PAGE });
  const join = (...parts) => parts.flat().filter(Boolean).join('/');
  const list = (s, dir) => HS.srv(s.name, 'files?path=' + encodeURIComponent(join(dir)));
  const text = (s, file) => HS.srv(s.name, 'file?path=' + encodeURIComponent(file));
  const reload = s => HS.reload(list(s, at(s).path));
  const entries = s => HS.peek(list(s, at(s).path))?.entries || [];

  /* Same question as when leaving the page, for steps inside this tab. */
  const guard = go => {
    if (!HS.dirty) return go();
    const d = HS.dialog({
      title: 'Save your changes?',
      body: '<p>You changed this file and have not saved it.</p>',
      ok: 'Save and continue',
      async onSubmit() {
        if ((await HS.dirty.save()) !== false) setTimeout(go);
      },
    });
    d.querySelector('.dlg-foot').insertAdjacentHTML(
      'afterbegin',
      HS.btn('Discard changes', { act: 'none', bad: true, attrs: 'data-discard' }),
    );
    d.querySelector('[data-discard]').onclick = () => {
      HS.dirty.discard();
      d.close();
      go();
    };
  };

  const crumbs = (s, v) => {
    const all = [s.name, ...v.path],
      last = v.file ? -1 : all.length - 1;
    return `<nav class="st-crumbs" aria-label="Folder"><ol>${all.map((p, i) => `<li>${i === last ? `<span aria-current="true">${esc(p)}</span>` : `<button type="button" class="link" data-act="f-go" data-arg="${i}">${esc(p)}</button>`}</li>`).join('')}${v.file ? `<li><span aria-current="true">${esc(v.file)}</span></li>` : ''}</ol></nav>`;
  };
  const editor = (s, v) => {
    const file = join(v.path, v.file),
      res = HS.res(text(s, file)),
      draft = D['file:' + s.name + ':' + file];
    const head = `<div class="bar">${crumbs(s, v)}${HS.btn('Close file', { act: 'f-go', arg: v.path.length })}</div>`;
    if (!res.data)
      return `<section class="stack">${head}${res.error ? HS.note(`<p class="strong">This file cannot be opened here</p><p>${esc(res.error)}</p>`, { end: HS.btn('Download', { href: HS.srv(s.name, 'download?path=' + encodeURIComponent(file)), attrs: 'download' }) }) : HS.wait(res)}</section>`;
    return `<section class="stack">${head}<label class="sr" for="ed">Contents of ${esc(v.file)}</label><textarea class="input st-editor" id="ed" spellcheck="false" autocapitalize="off" aria-describedby="ed-e">\n${esc(draft ?? res.data.content)}</textarea><p class="err st-err" id="ed-e" role="alert"></p></section>${HS.saveBar(draft == null, 'Unsaved changes in ' + esc(v.file))}${draft == null ? HS.restartBar(s) : ''}`;
  };
  const row = e => {
    const dir = e.type === 'directory',
      opens = dir || (TEXT.test(e.name) && e.size_bytes <= EDIT_MAX);
    return `<li class="st-file">${HS.icon(dir ? 'folder' : 'file')}<div class="st-f-name">${opens ? `<button type="button" class="link" data-act="f-open" data-arg="${esc(e.name)}">${esc(e.name)}</button>` : `<span>${esc(e.name)}</span>`}</div><span class="st-f-size">${dir ? 'Folder' : HS.bytes(e.size_bytes)}</span><span class="st-f-when">${HS.when(e.modified_at)}</span>${HS.moreBtn('f-menu', e.name, e.name)}</li>`;
  };

  HS.tabs.files = {
    label: 'Files',
    render(s) {
      const v = at(s);
      if (v.file) return editor(s, v);
      const res = HS.res(list(s, v.path)),
        all = entries(s);
      const body =
        !res.data || res.error
          ? HS.wait({ ...res, data: null })
          : all.length
            ? `<ul class="rows">${all.slice(0, v.shown).map(row).join('')}</ul>${all.length > v.shown ? `<div>${HS.btn(`Show ${Math.min(200, all.length - v.shown)} more of ${all.length}`, { act: 'f-more' })}</div>` : ''}`
            : HS.empty('This folder is empty', 'Upload files or create a folder in it.');
      return `<section class="stack"><div class="bar">${crumbs(s, v)}<div class="cluster">${HS.btn('New', { act: 'f-new', icon: 'plus', attrs: 'aria-haspopup="menu" aria-expanded="false"' })}${HS.btn('Upload files', { act: 'f-pick', icon: 'up', main: HS.leads(s) && !HS.restartBar(s) })}<input type="file" id="f-up" multiple hidden data-change="f-upload" aria-label="Files to upload"></div></div>${body}</section>${HS.restartBar(s)}`;
    },
    mount(root, s, fresh) {
      const v = at(s),
        ed = root.querySelector('#ed');
      if (fresh && !v.file) reload(s);
      if (!ed) return;
      const file = join(v.path, v.file),
        key = 'file:' + s.name + ':' + file,
        base = HS.peek(text(s, file)).content,
        note = root.querySelector('#ed-e');
      const api = {
        async save() {
          const content = D[key];
          if (/\.json$/i.test(file)) {
            try {
              JSON.parse(content);
            } catch {
              note.textContent = 'Not saved. This is not valid JSON. Check for a missing comma or bracket.';
              ed.setAttribute('aria-invalid', 'true');
              ed.focus();
              return false;
            }
          }
          try {
            await HS.work('saving ' + v.file, HS.post(HS.srv(s.name, 'file'), { path: file, content }));
          } catch (error) {
            note.textContent = 'Not saved. ' + error.message;
            return false;
          }
          HS.peek(text(s, file)).content = content;
          delete D[key];
          HS.dirty = null;
          HS.needsRestart(s.name, [v.file]);
          HS.forget(HS.srv(s.name, 'settings'));
          HS.forget(HS.srv(s.name, 'files'));
          HS.update();
          HS.toast(v.file + ' is saved');
        },
        discard() {
          delete D[key];
          HS.dirty = null;
          HS.update();
          document.getElementById('ed')?.focus({ preventScroll: true });
        },
      };
      const paint = () => {
        const dirty = D[key] != null,
          restart = root.querySelector('#restartbar');
        root.querySelector('#savebar').hidden = !dirty;
        if (restart) restart.hidden = dirty;
        HS.dirty = dirty ? api : null;
      };
      ed.oninput = () => {
        if (ed.value === base.replace(/\r\n/g, '\n')) delete D[key];
        else D[key] = ed.value;
        note.textContent = '';
        ed.removeAttribute('aria-invalid');
        paint();
      };
      paint();
      return () => (HS.dirty = null);
    },
  };

  const nameError = (s, self) => v =>
    !v
      ? 'Enter a name.'
      : /[\\/:*?"<>|]/.test(v) || v === '.' || v === '..'
        ? 'A name cannot contain \\ / : * ? " < > |'
        : entries(s).some(e => e.name !== self && e.name.toLowerCase() === v.toLowerCase())
          ? `${v} already exists here.`
          : '';
  /* Plugins and settings live in these folders too, so the other tabs ask again after a change. */
  const changed = async s => {
    HS.forget(HS.srv(s.name, 'mods'));
    HS.forget(HS.srv(s.name, 'settings'));
    await reload(s);
  };
  const upload = async (s, dir, files) => {
    let done = 0;
    for (const f of files) {
      const to = join(dir, f.name);
      try {
        /* HostStick refuses empty uploads, so an empty file is written as an empty text. */
        await (f.size
          ? HS.upload(HS.srv(s.name, 'upload?path=' + encodeURIComponent(to)), f)
          : HS.post(HS.srv(s.name, 'file'), { path: to, content: '' }));
        done++;
      } catch (error) {
        HS.toast(`${f.name}: ${error.message}`, true);
      }
    }
    await changed(s);
    if (done) HS.toast(`${HS.plural(done, 'file')} uploaded`);
  };

  Object.assign(A, {
    'f-go'(i) {
      const v = at(HS.current());
      guard(() => {
        Object.assign(v, { path: v.path.slice(0, +i), file: null, shown: PAGE });
        HS.update();
        reload(HS.current());
      });
    },
    'f-open'(name) {
      const s = HS.current(),
        v = at(s),
        e = entries(s).find(x => x.name === name);
      if (e.type === 'directory') {
        v.path.push(name);
        v.shown = PAGE;
        HS.forget(list(s, v.path));
      } else {
        v.file = name;
        HS.forget(text(s, join(v.path, name)));
      }
      HS.update();
      scrollTo(0, 0);
      document.querySelector('.st-crumbs button:last-of-type')?.focus({ preventScroll: true });
    },
    'f-more'() {
      at(HS.current()).shown += 200;
      HS.update();
    },
    'f-new'(_, el) {
      const s = HS.current(),
        dir = at(s).path,
        make = (title, ok, route, extra) => () =>
          HS.ask({
            title,
            label: 'Name',
            ok,
            check: nameError(s),
            done: name =>
              HS.post(HS.srv(s.name, route), { path: join(dir, name), ...extra })
                .then(() => changed(s))
                .then(() => {}),
          });
      HS.menu(el, [
        { label: 'New folder', run: make('New folder', 'Create folder', 'create-directory') },
        { label: 'New text file', run: make('New text file', 'Create file', 'create-file', { content: '' }) },
      ]);
    },
    'f-pick': () => document.getElementById('f-up').click(),
    'f-upload'(_, el) {
      const s = HS.current(),
        dir = [...at(s).path],
        files = [...el.files],
        here = new Map(entries(s).map(e => [e.name, e]));
      el.value = '';
      if (!files.length) return;
      const clash = files.filter(f => here.has(f.name)),
        folder = clash.find(f => here.get(f.name).type === 'directory'),
        big = files.find(f => f.size > UPLOAD_MAX),
        size = files.reduce((n, f) => n + f.size, 0);
      if (folder) return HS.toast(`There is already a folder named ${folder.name}`, true);
      if (big) return HS.toast(`${big.name} is larger than 512 MB. Copy it into servers/${s.name} on the drive yourself.`, true);
      if (size > db.drive.free * 1024 ** 3) return HS.toast(`Not enough space. ${HS.gb(db.drive.free)} is free on the drive.`, true);
      const start = () => {
        HS.toast(`Uploading ${files.length === 1 ? files[0].name : HS.plural(files.length, 'file')}`);
        HS.work('an upload', upload(s, dir, files));
      };
      if (!clash.length) return start();
      const one = clash.length === 1;
      HS.confirm({
        title: one ? 'Replace the file?' : `Replace ${clash.length} files?`,
        body: `<p>${esc(HS.names(clash.map(f => f.name)))} already ${one ? 'exists' : 'exist'} in this folder.</p>`,
        ok: one ? 'Replace file' : 'Replace files',
        bad: true,
        done() {
          start();
        },
      });
    },
    'f-menu'(name, el) {
      const s = HS.current(),
        dir = [...at(s).path],
        e = entries(s).find(x => x.name === name),
        folder = e.type === 'directory',
        full = join(dir, name);
      const live = HS.isUp(s) && /^world/.test(full) ? '<p>The server is running and saves into this folder. Stop it first.</p>' : '';
      const remove = async () => {
        await HS.del(HS.srv(s.name, 'file?path=' + encodeURIComponent(full)));
        await changed(s);
        HS.poll();
      };
      HS.menu(el, [
        ...(folder || (TEXT.test(name) && e.size_bytes <= EDIT_MAX)
          ? [{ label: folder ? 'Open' : 'Edit', run: () => A['f-open'](name) }]
          : []),
        ...(folder
          ? []
          : [
              {
                label: 'Download',
                run() {
                  const a = Object.assign(document.createElement('a'), {
                    href: HS.srv(s.name, 'download?path=' + encodeURIComponent(full)),
                    download: name,
                  });
                  document.body.append(a);
                  a.click();
                  a.remove();
                },
              },
            ]),
        {
          label: 'Rename',
          run: () =>
            HS.ask({
              title: folder ? 'Rename folder' : 'Rename file',
              label: 'New name',
              value: name,
              stem: !folder,
              ok: 'Rename',
              check: nameError(s, name),
              done: to =>
                to !== name &&
                HS.post(HS.srv(s.name, 'rename'), { path: full, new_name: to })
                  .then(() => changed(s))
                  .then(() => {}),
            }),
        },
        {
          label: 'Delete',
          bad: true,
          run: () =>
            folder
              ? HS.confirmName({
                  title: 'Delete this folder?',
                  name,
                  text: `This deletes the folder and everything in it. You can only get it back from a backup.${live && '</p>' + live.slice(0, -4)}`,
                  ok: 'Delete folder',
                  working: 'Deleting',
                  done: remove,
                })
              : HS.confirm({
                  title: 'Delete this file?',
                  body: `<p><code>${esc(name)}</code> will be gone. You can only get it back from a backup.</p>${live}`,
                  ok: 'Delete file',
                  bad: true,
                  working: 'Deleting',
                  done: remove,
                }),
        },
      ]);
    },
  });
})(window.HS);
