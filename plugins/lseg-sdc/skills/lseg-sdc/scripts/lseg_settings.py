#folders of this computer, kept outside the skill folder: an update of the skill replaces its folder, so nothing a person sets or makes is kept there
#the settings folder is $LSEG_SDC_HOME if set, else ~/.lseg-sdc. it holds config.json (the download folder), catalog/ (the item tables made from the LSEG item lists, with the lists in catalog/raw) and requests/ (the person's own request files)
#the downloads go to the folder named in config.json, never into the skill or settings folder
import os
import json
from pathlib import Path

p_skill = Path(__file__).resolve().parent.parent
p_home = Path(os.environ.get('LSEG_SDC_HOME') or Path.home() / '.lseg-sdc')
p_catalog = p_home / 'catalog'


def data_root():
    #the folder the downloads go to (one subfolder per request), from config.json of the settings folder
    p_config = p_home / 'config.json'
    if not p_config.exists():
        raise SystemExit(f"no settings yet: copy {p_skill / 'config_example.json'} to {p_config} and fill in data_root (the folder your SDC downloads go to)")
    d_config = json.load(open(p_config, encoding='utf-8-sig'))
    assert d_config.get('data_root'), f"fill in data_root in {p_config}"
    return Path(d_config['data_root'])


def request_file(v_request):
    #a request file: the person's own in <settings folder>/requests, else the example shipped in the skill's requests folder
    for p_req in [p_home / 'requests' / f"{v_request}.json", p_skill / 'requests' / f"{v_request}.json"]:
        if p_req.exists():
            return p_req
    raise SystemExit(f"request {v_request}.json not found in {p_home / 'requests'} or {p_skill / 'requests'}")
