//save the sdc item catalogues from the sdc app's local cache to the browser's download folder
//how to use: open SDC in Workspace (web), open an equity and an M&A session once so both catalogues are cached,
//then run this in the browser console of the Workspace tab. It sends nothing to LSEG; it reads indexeddb only.
//each universe is saved as sdc_<universe>_catalog.json; move them to the raw folder next to sdc_catalog_items.py with the date tag
//(e.g. sdc_dealseq_catalog_20261113.json) and run sdc_catalog_items.py
(async () => {
  const l_universes = ['DEALSEQ', 'DEALSMNA'];
  //the sdc app sits several frames deep; find the frame whose address contains SDCPlatinum/<version>
  function findSdcWindow(doc) {
    for (const f of doc.querySelectorAll('iframe')) {
      let d = null;
      try { d = f.contentDocument; } catch (e) { continue; }
      if (!d) continue;
      if (/SDCPlatinum\/\d/.test(f.src || '')) return f.contentWindow;
      const w = findSdcWindow(d);
      if (w) return w;
    }
    return null;
  }
  const w = /SDCPlatinum\/\d/.test(location.href) ? window : findSdcWindow(document);
  if (!w) { console.log('sdc frame not found: open SDC first'); return; }
  const rows = await new Promise((res, rej) => {
    const r = w.indexedDB.open('SDCPlatinum');
    r.onerror = () => rej(r.error);
    r.onsuccess = () => {
      const db = r.result;
      const st = db.transaction('APIResponse', 'readonly').objectStore('APIResponse');
      const ks = st.getAllKeys();
      ks.onsuccess = () => {
        const vs = st.getAll();
        vs.onsuccess = () => { db.close(); res(ks.result.map((k, i) => ({ k: String(k), v: vs.result[i] }))); };
      };
    };
  });
  for (const u of l_universes) {
    //the full catalogue of a universe is the cache entry whose request names that universe and no single category
    const r = rows.find(x => x.k.includes(`"${u}"`) && !x.k.includes('"categories"'));
    if (!r) { console.log(u, 'not in the cache: open a session of that type in SDC first'); continue; }
    const txt = JSON.stringify({ cache_key: r.k, record: r.v });
    const url = URL.createObjectURL(new Blob([txt], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url; a.download = `sdc_${u.toLowerCase()}_catalog.json`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    console.log(u, 'saved,', txt.length, 'characters');
  }
})();
