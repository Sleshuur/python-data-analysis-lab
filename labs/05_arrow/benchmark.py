"""Изолированные замеры: не импортируйте этот файл для запуска кластера."""
import os
os.environ.setdefault('OMP_NUM_THREADS', '2')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')
os.environ.setdefault('MODIN_ENGINE', 'Dask')
os.environ.setdefault('MODIN_CPUS', '2')
os.environ.setdefault('MODIN_NPARTITIONS', '40')
from pathlib import Path
from time import perf_counter
import argparse
import json
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

COLUMNS = ['id', 'category', 'value']


def operation(df):
    return df[(df.value > 0) & (df.category != 'D')].groupby('category').value.agg(['sum', 'mean', 'count'])


def spill_info(dask_worker):
    spilled = dask_worker.data.spilled_total
    return {'memory': int(spilled.memory), 'disk': int(spilled.disk)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['pandas', 'arrow', 'dask', 'dask_arrow', 'modin', 'outcore'])
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    cluster = client = None
    extra = {}
    if args.mode in ['modin', 'outcore']:
        import dask
        from distributed import LocalCluster, Client, wait
        # Spill при заполнении 15% управляемого кэша; обычные пороги защиты процесса остаются.
        dask.config.set({'distributed.worker.memory.target': .15 if args.mode == 'outcore' else .6})
        limit = 768 * 1024**2 if args.mode == 'outcore' else 1024**3
        cluster = LocalCluster(n_workers=1 if args.mode == 'outcore' else 2,
                               threads_per_worker=1, processes=True, memory_limit=limit,
                               local_directory=str(args.output.parent / 'spill'), dashboard_address=None, host='127.0.0.1',
                               silence_logs=40)
        client = Client(cluster)
        import modin.pandas as mpd
        from modin.distributed.dataframe.pandas import unwrap_partitions
    elif args.mode.startswith('dask'):
        import dask
        # Не заменять pd.ArrowDtype(pa.string()) на pandas StringDtype.
        dask.config.set({'dataframe.convert-string': False})
        import dask.dataframe as dd
    try:
        start = perf_counter()
        if args.mode == 'pandas':
            df = pd.read_parquet(args.input, columns=COLUMNS)
            assert df.category.dtype == object
            result = operation(df)
            extra['data_memory_MB'] = float(df.memory_usage(deep=True).sum() / 1e6)
        elif args.mode == 'arrow':
            df = pd.read_parquet(args.input, columns=COLUMNS, dtype_backend='pyarrow')
            assert all(isinstance(x, pd.ArrowDtype) for x in df.dtypes)
            result = operation(df)
            extra['data_memory_MB'] = float(df.memory_usage(deep=True).sum() / 1e6)
        elif args.mode in ['dask', 'dask_arrow']:
            options = {'dtype_backend': 'pyarrow'} if args.mode == 'dask_arrow' else {}
            df = dd.read_parquet(args.input, columns=COLUMNS, split_row_groups=True, **options)
            if args.mode == 'dask_arrow':
                # Dask 2024.12 возвращает StringDtype для строк даже с dtype_backend.
                df = df.astype({'category': pd.ArrowDtype(pa.string())})
                assert all(isinstance(x, pd.ArrowDtype) for x in df.dtypes)
            lazy = operation(df)
            extra['partitions'] = df.npartitions
            assert df.npartitions > 1
            extra['lazy_plan_tasks'] = len(lazy.__dask_graph__())
            result = lazy.compute(scheduler='threads', num_workers=2)
        elif args.mode == 'modin':
            df = mpd.read_parquet(args.input, columns=COLUMNS)
            result = operation(df)._to_pandas()
        else:
            # Полная широкая таблица, без проекции payload: это важно для опыта с памятью.
            df = mpd.read_parquet(args.input)
            futures = unwrap_partitions(df)
            wait([f for row in futures for f in row])
            # Размер всех распакованных Arrow-буферов, измеренный пакетами.
            logical = sum(batch.nbytes for batch in pq.ParquetFile(args.input).iter_batches(batch_size=100_000))
            snapshot = client.run(spill_info)
            extra.update(logical_bytes=logical, worker_limit_bytes=limit,
                         spilled_disk_bytes=sum(x['disk'] for x in snapshot.values()),
                         spilled_memory_bytes=sum(x['memory'] for x in snapshot.values()),
                         worker_count=1)
            result = operation(df)._to_pandas()
        elapsed = perf_counter() - start
        result = result.reset_index()
        result['category'] = result.category.astype(str)
        result = result.sort_values('category').reset_index(drop=True)
        record = {'mode': args.mode, 'seconds_read_and_compute': elapsed,
                  'rows': pq.ParquetFile(args.input).metadata.num_rows, **extra,
                  'result': json.loads(result.to_json(orient='records', double_precision=15))}
        args.output.write_text(json.dumps(record, ensure_ascii=False, indent=2))
        print(f'{args.mode}: {elapsed:.3f} с', flush=True)
    finally:
        if client is not None:
            client.close()
        if cluster is not None:
            cluster.close()


if __name__ == '__main__':
    main()
