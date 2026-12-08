# %%
#read the sdc item lists that the workspace desktop app stores on this computer, and save them as json for sdc_catalog_items.py
#how to use: open sdc once in the workspace desktop app (signed in), so the app stores the item lists; then run this script (workspace can be closed)
#it reads local files only and sends nothing to lseg
import sys
import json
import os
import re
import struct
from datetime import datetime
from pathlib import Path

# %%
#catalog folder, in the settings folder ~/.lseg-sdc and not in the skill folder: the item lists are LSEG's, made on each computer, and an update of the skill replaces its folder
#(lseg_settings.py in the scripts folder). the tables go here, the json lists in its raw folder
p_skill = Path(__file__).resolve().parent.parent if '__file__' in globals() else Path.cwd().parent #the skill folder: this program is in its catalog folder
sys.path.append(str(p_skill / 'scripts'))
import lseg_settings
p_path = lseg_settings.p_catalog
p_path.mkdir(parents=True, exist_ok=True)
#where the desktop app keeps its stored data: windows %APPDATA%\Refinitiv\Refinitiv Workspace\Cache\electron\IndexedDB (checked 2026-12-07)
#mac: not tested; the app's code maps %APPDATA% to ~/Library/Preferences on a mac, step 1 guesses ~/Library/Application Support, so both are tried
l_app_roots = [Path(os.environ['APPDATA'])] if os.environ.get('APPDATA') else [Path.home()/'Library'/'Preferences', Path.home()/'Library'/'Application Support']
l_app = [p/'Refinitiv'/'Refinitiv Workspace'/'Cache'/'electron'/'IndexedDB' for p in l_app_roots]
l_app = [p for p in l_app if p.is_dir()]
print('app storage folder:', l_app if l_app else 'not found: is the workspace desktop app installed and was it opened once?')
#sdc lists to save: DEALSEQ = equity new issues, DEALSMNA = m&a (the lists sdc_catalog_items.py reads)
l_universes = ['DEALSEQ', 'DEALSMNA']

# %%
#reader for the stored values: chromium keeps each value in v8's serialized format (a small binary format for js objects)
#only the tags these files use are handled; any other tag stops the script with its name
class V8Reader:
    def __init__(self, b):
        self.b = b
        self.i = 0
        self.l_objects = []

    def varint(self):
        v_result = v_shift = 0
        while True:
            x = self.b[self.i]
            self.i += 1
            v_result |= (x & 0x7f) << v_shift
            v_shift += 7
            if x < 0x80:
                return v_result

    def header(self):
        #blink envelope: ff <blink version>, then fe + 12 bytes (trailer offset and size), then ff <v8 version>
        if self.b[self.i] != 0xff:
            raise ValueError('not a stored value')
        self.i += 1
        self.varint()
        if self.b[self.i] == 0xfe:
            self.i += 13
        if self.b[self.i] != 0xff:
            raise ValueError('no v8 header')
        self.i += 1
        self.varint()

    def tag(self):
        #padding bytes come before two-byte strings
        while self.b[self.i] == 0:
            self.i += 1
        t = chr(self.b[self.i])
        self.i += 1
        return t

    def value(self):
        t = self.tag()
        if t == '"':
            n = self.varint(); s = self.b[self.i:self.i+n].decode('latin-1'); self.i += n; return s
        if t == 'c':
            n = self.varint(); s = self.b[self.i:self.i+n].decode('utf-16-le'); self.i += n; return s
        if t == 'S':
            n = self.varint(); s = self.b[self.i:self.i+n].decode('utf-8'); self.i += n; return s
        if t == 'I':
            n = self.varint(); return (n >> 1) ^ -(n & 1)
        if t == 'U':
            return self.varint()
        if t == 'N':
            x = struct.unpack('<d', self.b[self.i:self.i+8])[0]; self.i += 8; return x
        if t == 'T':
            return True
        if t == 'F':
            return False
        if t in ('0', '_'):
            return None
        if t == '^':
            return self.l_objects[self.varint()]
        if t == 'o':
            d = {}
            self.l_objects.append(d)
            while self.b[self.i] != ord('{'):
                k = self.value()
                d[str(k)] = self.value()
            self.i += 1
            self.varint()
            return d
        if t == 'A':
            n = self.varint()
            l = []
            self.l_objects.append(l)
            for _ in range(n):
                if self.b[self.i] == ord('-'):
                    self.i += 1; l.append(None)
                else:
                    l.append(self.value())
            #extra named properties on the array (none expected)
            while self.b[self.i] != ord('$'):
                self.value(); self.value()
            self.i += 1
            self.varint(); self.varint()
            return l
        if t == 'a':
            n = self.varint()
            l = [None] * n
            self.l_objects.append(l)
            while self.b[self.i] != ord('@'):
                k = self.value()
                x = self.value()
                if isinstance(k, int) and k < n:
                    l[k] = x
            self.i += 1
            self.varint(); self.varint()
            return l
        raise ValueError(f"tag {t!r} at byte {self.i - 1} not handled")

# %%
#find every stored value that is an sdc item list: read only the start of each file (date and Key)
l_found = []
#the folder name holds the lseg server of the user's region (amers2-apps... on this computer), so every server folder is read
for p_file in [f for p_app in l_app for f in p_app.glob('*.indexeddb.blob/*/*/*')]:
    b = p_file.read_bytes()[:20000]
    if b'"\x03Key' not in b:
        continue
    try:
        r = V8Reader(b)
        r.header()
        if r.tag() != 'o':
            continue
        d_head = {}
        while len(d_head) < 2:
            k = r.value()
            d_head[k] = r.value()
    except (ValueError, IndexError):
        continue
    v_key = d_head.get('Key') or ''
    if 'SDC_PLATINUM' not in v_key:
        continue
    #the key is "<sdc version>|<language>|<request json>|<account tag>"
    v_version, v_lang, v_rest = v_key.split('|', 2)
    d_request, _ = json.JSONDecoder().raw_decode(v_rest)
    l_found.append({'file': p_file, 'date': d_head.get('date'), 'version': v_version,
                    'universe': d_request.get('universe') or [], 'categories': d_request.get('categories'), 'size': p_file.stat().st_size})
print('sdc item lists stored by the app:', len(l_found))
for d in sorted(l_found, key=lambda x: str(x['universe'])):
    print(f"  {';'.join(d['universe']):24} version {d['version']:8} stored {d['date']}  {d['size']:>11,} bytes  {d['file'].parent.parent.parent.name}/{d['file'].relative_to(d['file'].parent.parent.parent)}")

# %%
#keep, for each list asked, the full item list (one universe, no category picked); newest if the app stored more than one
d_chosen = {}
for v_u in l_universes:
    l_cand = [d for d in l_found if d['universe'] == [v_u] and not d['categories']]
    if not l_cand:
        print(v_u, 'not stored by the app: open sdc in the workspace desktop app (signed in) and run this again')
        continue
    d_chosen[v_u] = max(l_cand, key=lambda x: x['date'])
    print(v_u, 'chosen:', d_chosen[v_u]['file'], '| stored', d_chosen[v_u]['date'], '| version', d_chosen[v_u]['version'], '| candidates:', len(l_cand))

# %%
#read each chosen list in full and save it in the same layout as save_sdc_catalog.js: {"cache_key": Key, "record": stored value}
#the date tag in the file name is the day the app stored the list
(p_path/'raw').mkdir(exist_ok=True)
for v_u, d in d_chosen.items():
    r = V8Reader(d['file'].read_bytes())
    r.header()
    d_record = r.value()
    v_tag = datetime.fromisoformat(d_record['date'].replace('Z', '+00:00')).strftime('%Y%m%d')
    l_top = d_record['data']['data']['categories']
    p_out = p_path/'raw'/f"sdc_{v_u.lower()}_catalog_{v_tag}.json"
    json.dump({'cache_key': d_record['Key'], 'record': d_record}, open(p_out, 'w', encoding='utf-8'))
    print(v_u, '-> saved', p_out, '| top categories:', len(l_top), '| bytes read:', r.i, 'of', len(r.b))
