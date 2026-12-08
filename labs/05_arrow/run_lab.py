"""ЛР5. Запуск из любой папки: python /путь/к/run_lab.py.
Полный режим соответствует размерам методички; --quick служит только для проверки.
"""
from pathlib import Path
from time import perf_counter
from datetime import datetime
import argparse
import gc
import json
import subprocess
import sys
import shutil
import string
import platform
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'results'


def show(title, value):
    if isinstance(value, (pd.DataFrame, pd.Series)):
        value = value.to_string(index=isinstance(value, pd.Series))
    print(f'\n{title}\n{value}', flush=True)


def memory(df):
    return int(df.memory_usage(deep=True).sum()) / 1_000_000


def canonical(df):
    df = df.copy()
    if 'category' in df.columns:
        df['category'] = df.category.astype(str)
        df = df.sort_values('category').reset_index(drop=True)
    return df


def equal(a, b):
    pd.testing.assert_frame_equal(canonical(a), canonical(b), check_dtype=False,
                                  check_exact=False, rtol=1e-10, atol=1e-10)


def arrow_types(df):
    assert all(isinstance(t, pd.ArrowDtype) for t in df.dtypes), df.dtypes


def task1(quick=False):
    n = 10_000 if quick else 1_000_000
    rng = np.random.default_rng(13)
    df = pd.DataFrame({name: rng.choice(values, n).astype(object) for name, values in
                       {'city': ['Tula', 'Moscow', 'Kazan'], 'product': ['book', 'pen', 'bag'],
                        'status': ['new', 'paid', 'sent']}.items()})
    ar = df.convert_dtypes(dtype_backend='pyarrow')
    rows = []
    results = []
    for name, data in [('NumPy object', df), ('Arrow', ar)]:
        times = []
        for _ in range(3):
            start = perf_counter()
            grouped = data.groupby('city').size()
            times.append(perf_counter() - start)
        results.append({str(k): int(v) for k, v in grouped.items()})
        rows.append({'backend': name, 'rows': n, 'memory_MB': memory(data),
                     'groupby_seconds_median_3': float(np.median(times))})
    assert results[0] == results[1]
    report = pd.DataFrame(rows)
    report.to_csv(OUT / 'task1_memory.csv', index=False)
    show('1. Память (МБ = 10^6 байт) и groupby; медиана трёх повторов', report)
    show('Экономия памяти, %', round(100 * (1 - memory(ar) / memory(df)), 2))


def task2():
    numbers = pd.Series([1, None, 3], dtype='int64[pyarrow]')
    explicit = pd.Series(['alpha', None, 'beta'], dtype=pd.ArrowDtype(pa.string()))
    shorthand = pd.Series(['alpha', None, 'beta'], dtype='string[pyarrow]')
    show('2.1 Целые числа с пропусками', numbers)
    show('2.2 Классы типов: ArrowDtype и StringDtype(storage=pyarrow)',
         [(str(x.dtype), type(x.dtype).__name__, getattr(x.dtype, 'storage', None))
          for x in [explicit, shorthand]])
    assert isinstance(explicit.dtype, pd.ArrowDtype)
    assert isinstance(shorthand.dtype, pd.StringDtype)
    df = pd.DataFrame({'id': numbers, 'text': explicit})
    df.to_parquet(OUT / 'types.parquet', index=False)
    restored = pd.read_parquet(OUT / 'types.parquet', dtype_backend='pyarrow')
    arrow_types(restored)
    pd.testing.assert_frame_equal(df, restored)
    show('2.3–2.4 Round-trip: значения, пропуски и Arrow-типы сохранены', restored.dtypes)


def task3():
    table = pa.table({'id': pa.array([1, None, 3], type=pa.int64()),
                      'name': pa.array(['Иван', None, 'Анна'], type=pa.string()),
                      'created': pa.array([datetime(2024, 1, 1), None, datetime(2024, 2, 1)], type=pa.timestamp('ns')),
                      'active': pa.array([True, None, False], type=pa.bool_())})
    usual = table.to_pandas()
    ar = table.to_pandas(types_mapper=pd.ArrowDtype)
    arrow_types(ar)
    show('3. Обычная конвертация и ArrowDtype', pd.DataFrame({'default': usual.dtypes.astype(str), 'Arrow': ar.dtypes.astype(str)}))
    show('Память default / Arrow, МБ', [memory(usual), memory(ar)])
    # Имитация внешнего сервиса: Arrow IPC stream передаётся как байты.
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)
    received = pa.ipc.open_stream(sink.getvalue()).read_all().to_pandas(types_mapper=pd.ArrowDtype)
    pd.testing.assert_frame_equal(ar, received)
    show('3.4 Внешний Arrow IPC → pandas без потери типов', received)


def task4(quick=False):
    n = 2_000 if quick else 200_000
    rng = np.random.default_rng(14)
    lengths = rng.integers(20, 51, n)
    letters = np.array(list(string.ascii_letters))
    descriptions = [''.join(rng.choice(letters, int(k))) for k in lengths]
    missing = rng.choice(n, int(n * .15), replace=False)
    for i in missing:
        descriptions[i] = None
    df = pd.DataFrame({'id': np.arange(1, n + 1), 'category': rng.choice(list('ABCD'), n),
                       'description': descriptions, 'value': rng.normal(0, 100, n)})
    df.to_csv(OUT / 'lab_data.csv', index=False)
    normal = pd.read_csv(OUT / 'lab_data.csv')
    ar = pd.read_csv(OUT / 'lab_data.csv', dtype_backend='pyarrow')
    arrow_types(ar)
    assert ar.description.isna().sum() == len(missing)
    assert ar.description.dropna().str.len().between(20, 50).all()
    pd.testing.assert_frame_equal(normal.convert_dtypes(dtype_backend='pyarrow'), ar)
    show('4. Типы после чтения CSV', pd.DataFrame({'default': normal.dtypes.astype(str), 'Arrow': ar.dtypes.astype(str)}))
    report = pd.DataFrame({'backend': ['default', 'Arrow'], 'memory_MB': [memory(normal), memory(ar)]})
    report.to_csv(OUT / 'task4_memory.csv', index=False)
    show('4. Глубокая память в МБ; ровно 15% пропусков description', report)


def task5():
    df = pd.read_csv(OUT / 'lab_data.csv', dtype_backend='pyarrow')
    table = pa.Table.from_pandas(df, preserve_index=False)
    show('5.1–5.2 Схема и количество строк', f'{table.schema}\nСтрок: {table.num_rows}')
    mask = pc.and_(pc.greater(table['value'], 0), pc.not_equal(table['category'], 'D'))
    filtered = table.filter(mask)
    agg = filtered.group_by('category').aggregate([('value', 'mean')])
    back = filtered.to_pandas(types_mapper=pd.ArrowDtype)
    arrow_types(back)
    expected = df[(df.value > 0) & (df.category != 'D')]
    pd.testing.assert_frame_equal(back.reset_index(drop=True), expected.reset_index(drop=True))
    actual = agg.to_pandas(types_mapper=pd.ArrowDtype).rename(columns={'value_mean': 'value'})
    equal(actual, expected.groupby('category', as_index=False).value.mean())
    actual.to_csv(OUT / 'task5_means.csv', index=False)
    show('5.3–5.6 Среднее после фильтрации; все типы результата — ArrowDtype', actual)


def task6(quick=False):
    n = 3_000 if quick else 300_000
    rng = np.random.default_rng(16)
    df = pd.DataFrame({'order_id': np.arange(n), 'region': rng.choice(['North', 'South', 'West', 'East'], n),
                       'order_date': pd.Timestamp('2023-01-01') + pd.to_timedelta(rng.integers(0, 731, n), unit='D'),
                       'amount': rng.uniform(1, 1000, n), 'customer': ['cust_' + str(i) for i in rng.integers(1, 10001, n)]})
    df['year'] = df.order_date.dt.year
    path = OUT / 'sales_parquet'
    # Пересоздаём только собственный сгенерированный датасет: запуск без дублей.
    if path.exists():
        shutil.rmtree(path)
    pq.write_to_dataset(pa.Table.from_pandas(df, preserve_index=False), root_path=str(path), partition_cols=['region', 'year'])
    pandas_result = pd.read_parquet(path, filters=[('region', '==', 'North'), ('amount', '>', 500)], dtype_backend='pyarrow')
    dataset = ds.dataset(path, format='parquet', partitioning='hive')
    region_filter = ds.field('region') == 'North'
    before = len(list(dataset.get_fragments()))
    after = len(list(dataset.get_fragments(filter=region_filter)))
    ar = dataset.to_table(filter=region_filter & (ds.field('amount') > 500)).to_pandas(types_mapper=pd.ArrowDtype)
    arrow_types(ar)
    def normalize(data):
        data = data.sort_values('order_id').reset_index(drop=True).copy()
        data['region'] = data.region.astype(str)
        return data[df.columns]
    pd.testing.assert_frame_equal(normalize(pandas_result), normalize(ar), check_dtype=False)
    pd.testing.assert_frame_equal(normalize(ar), normalize(df[(df.region == 'North') & (df.amount > 500)]), check_dtype=False)
    report = {'fragments_before': before, 'fragments_North': after, 'pandas_rows': len(pandas_result), 'arrow_rows': len(ar)}
    assert after < before
    (OUT / 'task6_pushdown.json').write_text(json.dumps(report, indent=2))
    show('6. Одинаковые строки pandas/Arrow; pruning по region', report)
    show('Примечание', 'amount > 500 фильтрует строки; статистики row group не обязаны исключать фрагменты для случайных сумм.')


def create_large(quick=False):
    n = 100_000 if quick else 5_000_000
    path = OUT / 'large.parquet'
    schema = pa.schema([('id', pa.int64()), ('category', pa.string()), ('value', pa.float64()), ('payload', pa.string())])
    batch_size = 10_000 if quick else 100_000
    with pq.ParquetWriter(path, schema, compression='snappy') as writer:
        for start in range(0, n, batch_size):
            ids = np.arange(start, min(start + batch_size, n))
            # Пакеты по 100 тысяч: весь набор не создаётся в памяти генератора.
            table = pa.table({'id': ids, 'category': np.array(list('ABCD'))[ids % 4],
                              'value': (ids % 2001 - 1000).astype(float),
                              'payload': [('record_%010d_' % i).ljust(160, 'x') for i in ids]}, schema=schema)
            writer.write_table(table, row_group_size=batch_size)
    show('7.1 / 9.1 Большой Parquet с явной Arrow-схемой', f'{n:,} строк; {pq.ParquetFile(path).num_row_groups} row groups\n{schema}')


def benchmark(mode):
    output = OUT / f'benchmark_{mode}.json'
    result = subprocess.run([sys.executable, str(ROOT / 'benchmark.py'), mode, str(OUT / 'large.parquet'), str(output)], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f'{mode}: {result.stdout}\n{result.stderr}')
    print(result.stdout, end='', flush=True)
    if result.stderr:
        print(result.stderr, file=sys.stderr, end='')
    return json.loads(output.read_text())


def task7():
    reports = [benchmark(mode) for mode in ['pandas', 'dask']]
    equal(pd.DataFrame(reports[0]['result']), pd.DataFrame(reports[1]['result']))
    show('7. Ленивый Dask: план без чтения всех строк; compute внутри замера', pd.DataFrame([{k:v for k,v in r.items() if k != 'result'} for r in reports]))


def task8(quick=False):
    normal = benchmark('pandas')
    modin = benchmark('modin')
    equal(pd.DataFrame(normal['result']), pd.DataFrame(modin['result']))
    show('8.1–8.2 Одинаковая операция pandas / Modin (чтение + фильтр + groupby)', pd.DataFrame([{k:v for k,v in r.items() if k != 'result'} for r in [normal, modin]]))
    report = benchmark('outcore')
    equal(pd.DataFrame(normal['result']), pd.DataFrame(report['result']))
    if not quick:
        assert report['logical_bytes'] > report['worker_limit_bytes']
        assert report['spilled_disk_bytes'] > 0
    show('8.3 Modin/Dask: данные больше лимита памяти worker; реальный spill', {k:v for k,v in report.items() if k != 'result'})
    show('Граница опыта', 'Ограничена память рабочего процесса, а не RAM всего ПК. Размер Parquet на диске не равен размеру распакованных данных. В quick-режиме превышение памяти не проверяется.')


def task9():
    reports = [benchmark(mode) for mode in ['pandas', 'arrow', 'dask_arrow']]
    for report in reports[1:]:
        equal(pd.DataFrame(reports[0]['result']), pd.DataFrame(report['result']))
    table = pd.DataFrame([{k:v for k,v in r.items() if k != 'result'} for r in reports])
    table.to_csv(OUT / 'task9_comparison.csv', index=False)
    show('9. Три реализации: одинаковые результаты', table)
    show('Вывод', 'Сравниваем измеренное время, не предполагаем победителя. Dask/Modin имеют накладные расходы; Arrow прежде всего уменьшает память строк. Каждый замер включает чтение и материализацию результата, но не импорт и запуск кластера. ОС может кэшировать файлы.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--quick', action='store_true')
    parser.add_argument('--task', type=int, choices=range(1, 10))
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    show('ЛР5 — Михайлов Яков Витальевич, группа 1521741', f'Python {platform.python_version()}, pandas {pd.__version__}, Arrow {pa.__version__}; режим: {"QUICK (не полный объём)" if args.quick else "полный"}')
    selected = range(1, 10) if args.task is None else [args.task]
    for number in selected:
        if number == 5 and not (OUT / 'lab_data.csv').exists():
            task4(args.quick)
        if number >= 7:
            expected_rows = 100_000 if args.quick else 5_000_000
            if not (OUT / 'large.parquet').exists() or pq.ParquetFile(OUT / 'large.parquet').metadata.num_rows != expected_rows:
                create_large(args.quick)
        if number in [1, 4, 6, 8]:
            globals()[f'task{number}'](args.quick)
        else:
            globals()[f'task{number}']()
        gc.collect()
    show('Проверки выбранных заданий пройдены', OUT)


if __name__ == '__main__':
    main()
