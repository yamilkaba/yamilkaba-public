#settings of this computer, kept outside the skill folder: an update of the skill replaces its folder, so nothing a person sets or makes is kept there
#the settings folder is $WRDS_DOWNLOAD_HOME if set, else ~/.wrds-download. it holds config.json (data folder and download settings) and lists/ (the person's own lists of tables)
#the downloaded tables go to the data folder named in config.json, never into the skill or settings folder
import os
import json
from pathlib import Path

p_skill = Path(__file__).resolve().parent.parent
p_home = Path(os.environ.get('WRDS_DOWNLOAD_HOME') or Path.home() / '.wrds-download')


def wrds_username():
    #the WRDS username, never written in a program. first hit wins: $WRDS_USER, ~/.wrds (a WRDS_USER=<id> line or a bare username line), the pgpass file the wrds package saves (field 4 of the line whose host has wrds)
    v_user = os.environ.get('WRDS_USER', '').strip()
    if v_user:
        return v_user
    p_wrds = Path.home() / '.wrds'
    if p_wrds.exists():
        for v_line in p_wrds.read_text(encoding='utf-8-sig').splitlines():
            v_line = v_line.strip()
            if v_line and not v_line.startswith('#'):
                return v_line.split('=', 1)[1].strip() if v_line.upper().startswith('WRDS_USER') else v_line
    #~/.pgpass on Mac and Linux; on Windows the wrds package saves %APPDATA%\postgresql\pgpass.conf (and some setups ~/.pgpass)
    l_pgpass = [Path.home() / '.pgpass'] + ([Path(os.environ['APPDATA']) / 'postgresql' / 'pgpass.conf'] if os.environ.get('APPDATA') else [])
    for p_pg in l_pgpass:
        if p_pg.exists():
            for v_line in p_pg.read_text(encoding='utf-8-sig').splitlines():
                l_parts = v_line.split(':')
                if len(l_parts) >= 5 and 'wrds' in l_parts[0].lower():
                    return l_parts[3]
    raise SystemExit(f"WRDS username not found. Set the environment variable WRDS_USER to your WRDS username, or write it in {Path.home() / '.wrds'}. "
                     "The first connection asks for your password and offers to save it in a pgpass file: say yes, and later runs need neither.")


def load_config():
    #config.json of the settings folder: data_root, path_pattern, max_workers, spare_connections
    p_config = p_home / 'config.json'
    if not p_config.exists():
        raise SystemExit(f"no settings yet: copy {p_skill / 'config_example.json'} to {p_config} and fill in data_root (the folder your WRDS tables go to)")
    d_config = json.load(open(p_config, encoding='utf-8-sig'))
    assert d_config.get('data_root'), f"fill in data_root in {p_config}"
    return d_config


def list_file(v_list):
    #a list of tables: the person's own in <settings folder>/lists, else the example shipped in the skill's lists folder
    for p_list in [p_home / 'lists' / f"{v_list}.txt", p_skill / 'lists' / f"{v_list}.txt"]:
        if p_list.exists():
            return p_list
    raise SystemExit(f"list {v_list}.txt not found in {p_home / 'lists'} or {p_skill / 'lists'}")
