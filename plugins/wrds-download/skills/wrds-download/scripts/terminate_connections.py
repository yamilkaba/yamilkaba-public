# %%
import sys
import json
import pandas as pd
from pathlib import Path

# %%
#settings of this computer, kept outside the skill folder so an update of the skill does not remove them (wrds_settings.py, in this program's folder):
#the username from $WRDS_USER, ~/.wrds or the pgpass file; the data folder and download settings from config.json in ~/.wrds-download
p_skill=Path(__file__).resolve().parent.parent if '__file__' in globals() else Path.cwd().parent #the skill folder: this program is in its scripts folder
sys.path.append(str(p_skill / 'scripts'))
import wrds_settings
v_username=wrds_settings.wrds_username()
#an idle connection is terminated if it has been idle longer than this many minutes (your own pooled connections are much younger)
v_idle_minutes=10
#True = only list what would be terminated, False = terminate
v_dry_run=True

# %%
#connect, list your connections, terminate the idle ones (or only list them in a dry run), close the connection
#the queries run inside try and the close inside finally, so the connection is closed even when a query fails
import wrds       #if you don't have it: !pip install --no-deps wrds
conn = wrds.Connection(wrds_username=v_username) #say yes to pgpass file and it will remember your password if you pass the username
try:
    #all connections of your user. is_self = True is the connection that ran this query, it is never terminated
    df_conn1 = conn.raw_sql(r"""
        SELECT pid, (pid = pg_backend_pid()) AS is_self, state, backend_start, state_change,
               ROUND(EXTRACT(EPOCH FROM (now() - state_change)) / 60) AS idle_min,
               substring(regexp_replace(query, '\s+', ' ', 'g'), 1, 60) AS short_query
        FROM pg_stat_activity
        WHERE usename = CURRENT_USER
        ORDER BY backend_start
    """)

    #idle for more than v_idle_minutes and not the connection running this query. the self check is inside the same statement
    #because the pool can hand out a different connection on every call
    v_where = f"usename = CURRENT_USER AND pid <> pg_backend_pid() AND state = 'idle' AND state_change < now() - interval '{v_idle_minutes} minutes'"
    if v_dry_run:
        df_term1 = conn.raw_sql(f"SELECT pid, state, state_change FROM pg_stat_activity WHERE {v_where}")
    else:
        df_term1 = conn.raw_sql(f"SELECT pid, pg_terminate_backend(pid) AS terminated FROM pg_stat_activity WHERE {v_where}")
finally:
    conn.close()
print(f"{len(df_conn1)} connection(s) for your user")
if v_dry_run:
    print(f"dry run: {len(df_term1)} idle connection(s) would be terminated")
else:
    print(f"terminated: {int(df_term1['terminated'].sum())} of {len(df_term1)} idle connection(s)")

# %%
df_conn1.head(20)

# %%
df_term1.head(20)
