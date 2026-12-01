"""Изолированный замер процесса чтения таблицы, Linux/Codespaces."""
import sys, json, resource, sqlite3, time
import pandas as pd
mode=sys.argv[2]
base=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
start=time.perf_counter()
with sqlite3.connect(sys.argv[1]) as conn:
    if mode=='full':
        data=pd.read_sql_query('SELECT * FROM events',conn)
        result=data.groupby('category').agg(total=('amount','sum'),count=('id','size'))
    else:
        result=None
        for chunk in pd.read_sql_query('SELECT * FROM events',conn,chunksize=100000):
            part=chunk.groupby('category').agg(total=('amount','sum'),count=('id','size'))
            result=part if result is None else result.add(part,fill_value=0)
peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(json.dumps({'mode':mode,'seconds':time.perf_counter()-start,'baseline_peak_MiB':base,'peak_RSS_MiB':peak,'aggregation':result.reset_index().to_dict('records')}))
