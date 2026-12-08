# %%
#step 1: check that LSEG Workspace is installed, open and signed in
#everything is checked on this computer only: nothing is sent to LSEG
import os
import json
import platform
import urllib.request
from pathlib import Path
import psutil

# %%
#names the app can have in the list of installed apps: change accordingly
#'Refinitiv Workspace' checked on windows 2026-12-02 yk; 'LSEG Workspace' not checked (newer installs may use it)
l_app_names = ['Refinitiv Workspace', 'LSEG Workspace']
#port used when the port file is missing (the lseg.data library starts with this one)
v_port_default = '9000'
v_system = platform.system()
print('system:', v_system)

# %%
#check 1, installed
#windows: the list of installed apps is in the registry (checked 2026-12-02 yk)
#mac: the app in /Applications (not tested: no mac available)
f_installed = 0
p_install = None
if v_system == 'Windows':
    import winreg
    l_keys = [(winreg.HKEY_CURRENT_USER, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
              (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
              (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')]
    for v_root, v_key in l_keys:
        try:
            k_list = winreg.OpenKey(v_root, v_key)
        except OSError:
            continue
        for i in range(winreg.QueryInfoKey(k_list)[0]):
            k_app = winreg.OpenKey(k_list, winreg.EnumKey(k_list, i))
            try:
                v_name = winreg.QueryValueEx(k_app, 'DisplayName')[0]
            except OSError:
                continue
            if v_name in l_app_names:
                f_installed = 1
                try:
                    p_install = Path(winreg.QueryValueEx(k_app, 'InstallLocation')[0])
                except OSError:
                    pass
                print('installed:', v_name, '| folder:', p_install)
elif v_system == 'Darwin':
    l_found = [p for p in Path('/Applications').glob('*.app') if p.stem in l_app_names]
    if l_found:
        f_installed = 1
        p_install = l_found[0]
        print('installed:', p_install)
print('check 1 installed:', f_installed)

# %%
#check 2, open: programs running from the install folder
#windows: 5 processes at the sign-in screen, 15 once signed in (2026-12-02 yk)
n_processes = 0
if p_install is not None:
    for proc in psutil.process_iter(['exe']):
        v_exe = proc.info['exe']
        if v_exe and Path(v_exe).is_relative_to(p_install):
            n_processes += 1
f_open = int(n_processes > 0)
print('check 2 open:', f_open, '| processes:', n_processes)

# %%
#check 3, signed in: workspace writes its port to a file and answers on localhost once signed in
#the file stays after workspace is closed and the port can change (9005 on 2026-11-11, 9000 on 2026-12-02 yk):
#read the port every time and never take the file as proof that workspace is open
if v_system == 'Windows':
    p_portfile = Path(os.environ['APPDATA']) / 'Refinitiv' / 'Data API Proxy' / '.portInUse'
else:
    #mac location not tested
    p_portfile = Path.home() / 'Library' / 'Application Support' / 'Refinitiv' / 'Data API Proxy' / '.portInUse'
v_port = p_portfile.read_text().strip() if p_portfile.exists() else v_port_default
v_status = None
try:
    with urllib.request.urlopen(f'http://localhost:{v_port}/api/status', timeout=5) as r:
        v_status = json.loads(r.read()).get('statusCode')
except Exception as e:
    print('no answer on port', v_port, '|', repr(e)[:80])
f_signed_in = int(v_status == 'ST_PROXY_READY')
print('check 3 signed in:', f_signed_in, '| port:', v_port, '| status:', v_status)

# %%
#result: the first check that failed says what the user has to do
if not f_installed:
    v_message = f"Workspace is not installed (looked for: {', '.join(l_app_names)}). Install LSEG Workspace, open it and sign in."
elif p_install is None:
    v_message = 'Workspace is installed but its folder is unknown, so cannot tell if it is open. Open it, sign in and run this again.'
elif not f_open:
    v_message = 'Workspace is installed but not open. Open it, sign in and run this again.'
elif v_status is None:
    v_message = 'Workspace is open but not signed in. Sign in, wait until it has loaded and run this again.'
elif not f_signed_in:
    v_message = f'Workspace answered {v_status} instead of ST_PROXY_READY. Wait until it has loaded and run this again.'
else:
    v_message = f'Workspace is signed in (port {v_port}). Go on to step 2.'
f_step1_ok = int(f_signed_in == 1)
print('STEP 1', 'OK' if f_step1_ok else 'NOT OK', '|', v_message)
