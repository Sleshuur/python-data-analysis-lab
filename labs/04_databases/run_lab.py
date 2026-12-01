"""ЛР 4: Pandas и базы данных. Запуск: python labs/04_databases/run_lab.py"""
from pathlib import Path
from datetime import date
from time import perf_counter
import sqlite3
import shutil
import gc
import resource
import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
import duckdb

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'results'
OUT.mkdir(exist_ok=True)

def show(title, data):
    print(f'\n{title}\n{data}', flush=True)

def timed(action):
    start = perf_counter()
    result = action()
    return perf_counter() - start, result

# 1. SQLite: создаём тестовую БД из предоставленного SQL.txt.
test_path = OUT / 'test.db'
test_path.unlink(missing_ok=True)
with sqlite3.connect(test_path) as conn:
    conn.executescript((ROOT / 'SQL.txt').read_text(encoding='utf-8'))
    show('1. SQLite version', conn.execute('SELECT sqlite_version()').fetchone()[0])
    # Даты в SQL.txt неоднородны (2021-2-10); нормализуем средствами Python.
    teachers = conn.execute('SELECT Teacher_Id, Joining_Date FROM Teacher').fetchall()
    for ident, joined in teachers:
        year, month, day = map(int, joined.split('-'))
        years = date.today().year - year - ((date.today().month, date.today().day) < (month, day))
        conn.execute('UPDATE Teacher SET Experience=? WHERE Teacher_Id=?', (years, ident))
    schools = pd.read_sql_query('SELECT * FROM School ORDER BY School_Id', conn)
    teachers = pd.read_sql_query('SELECT * FROM Teacher ORDER BY Teacher_Id', conn)
    school_names = pd.read_sql_query('SELECT Teacher_Id, Teacher_Name, Teacher.School_Id, School_Name, Joining_Date, Speciality, Salary, Experience FROM Teacher JOIN School USING (School_Id) ORDER BY Teacher_Id', conn)
    for row in schools.itertuples(index=False):
        print(f'ID школы: {row.School_Id}; Название школы: {row.School_Name}; Количество мест: {row.Place_Count}')
    for row in teachers.itertuples(index=False):
        print(f'ID учителя: {row.Teacher_Id}; Имя: {row.Teacher_Name}; ID школы: {row.School_Id}; Дата: {row.Joining_Date}; Специализация: {row.Speciality}; Зарплата: {row.Salary}; Опыт: {row.Experience}')
    show('1.4Б Учитель и название школы', school_names.to_string(index=False))
assert teachers.Experience.notna().all()

# 2. Копируем выданный Students.db, исходный файл не меняем.
student_path = OUT / 'Students_work.db'
shutil.copy2(ROOT / 'Students.db', student_path)
with sqlite3.connect(student_path) as conn:
    original = pd.read_sql_query('SELECT * FROM Students ORDER BY Student_id', conn)
    show('2. Исходные студенты', original.to_string(index=False))
    new_ids = [int(original.Student_id.max()) + i for i in range(1, 4)]
    new = pd.DataFrame({'Student_id': new_ids, 'Student_name': ['Студент 5', 'Студент 6', 'Студент 7'], 'School_id': [1, 2, 3]})
    new.to_sql('Students', conn, if_exists='append', index=False)
    cars = pd.DataFrame({'Car': ['Лада', 'Киа', 'Тойота'], 'Student_Id': new_ids})
    cars.to_sql('Cars', conn, if_exists='fail', index=False)
    student_cars = pd.read_sql_query('SELECT s.Student_name, c.Car FROM Students AS s JOIN Cars AS c ON s.Student_id=c.Student_Id ORDER BY s.Student_id', conn)
    student_cars.to_excel(OUT / 'task2.xlsx', index=False)
    show('2. Студенты и автомобили', student_cars.to_string(index=False))
assert len(student_cars) == 3

# 3. SQLAlchemy: создание, запись и два вида чтения.
lab_path = OUT / 'lab.db'
lab_path.unlink(missing_ok=True)
engine = create_engine(f'sqlite:///{lab_path}')
rng = np.random.default_rng(13)
n = 20_000
employees = pd.DataFrame({'id': np.arange(1, n + 1), 'name': ['Сотрудник ' + str(i) for i in range(1, n + 1)],
                          'department': rng.choice(['IT', 'HR', 'Sales', 'Finance'], n),
                          'salary': rng.integers(35000, 150001, n),
                          'hire_date': pd.Timestamp('2015-01-01') + pd.to_timedelta(rng.integers(0, 3500, n), unit='D')})
employees.to_sql('employees', engine, if_exists='fail', index=False)
by_table = pd.read_sql_table('employees', engine, parse_dates=['hire_date'])
by_query = pd.read_sql_query(text('SELECT * FROM employees'), engine, parse_dates=['hire_date'])
pd.testing.assert_frame_equal(by_table, by_query)
show('3. SQLAlchemy: чтение таблицы и запроса', by_query.head().to_string(index=False))

# 4. Безопасный параметр и сравнение полной/выборочной загрузки.
limit = 100_000
query = text('SELECT * FROM employees WHERE salary >= :limit').bindparams(limit=limit)
t_all, all_data = timed(lambda: pd.read_sql_table('employees', engine, parse_dates=['hire_date']))
t_sql, filtered_sql = timed(lambda: pd.read_sql_query(query, engine, parse_dates=['hire_date']))
t_python, filtered_python = timed(lambda: all_data.loc[all_data.salary >= limit])
pd.testing.assert_frame_equal(filtered_sql.reset_index(drop=True), filtered_python.reset_index(drop=True))
show('4. Загрузка и фильтрация', pd.DataFrame([
    {'метод': 'вся таблица + фильтр pandas', 'сек': t_all + t_python, 'загружено строк': len(all_data), 'память результата, байт': int(all_data.memory_usage(deep=True).sum())},
    {'метод': 'WHERE в SQL', 'сек': t_sql, 'загружено строк': len(filtered_sql), 'память результата, байт': int(filtered_sql.memory_usage(deep=True).sum())}]).to_string(index=False))

# 5. Большая таблица создаётся пакетами без большого массива в памяти.
big_path = OUT / 'events.db'
big_path.unlink(missing_ok=True)
rows_total = 2_000_000
batch_size = 100_000
with sqlite3.connect(big_path) as conn:
    conn.execute('CREATE TABLE events (id INTEGER PRIMARY KEY, category INTEGER NOT NULL, amount INTEGER NOT NULL)')
    for start in range(0, rows_total, batch_size):
        conn.executemany('INSERT INTO events VALUES (?, ?, ?)', ((i + 1, i % 10, i % 101) for i in range(start, start + batch_size)))
    before_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    t_full, full = timed(lambda: pd.read_sql_query('SELECT * FROM events', conn))
    after_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    full_agg = full.groupby('category').agg(total=('amount', 'sum'), count=('id', 'size')).sort_index()
    full_mem = int(full.memory_usage(deep=True).sum())
    del full
    gc.collect()
    t_chunk_start = perf_counter()
    pieces = []
    biggest_chunk = 0
    for chunk in pd.read_sql_query('SELECT * FROM events', conn, chunksize=100_000):
        biggest_chunk = max(biggest_chunk, int(chunk.memory_usage(deep=True).sum()))
        pieces.append(chunk.groupby('category').agg(total=('amount', 'sum'), count=('id', 'size')))
    chunk_agg = pd.concat(pieces).groupby(level=0).sum().sort_index()
    t_chunk = perf_counter() - t_chunk_start
    sql_agg = pd.read_sql_query('SELECT category, SUM(amount) AS total, COUNT(*) AS count FROM events GROUP BY category ORDER BY category', conn).set_index('category')
    pd.testing.assert_frame_equal(full_agg, chunk_agg)
    pd.testing.assert_frame_equal(full_agg, sql_agg)
    show('5. Память / время', f'целая таблица: {t_full:.3f} c, память DataFrame {full_mem:,} байт, пик RSS процесса {after_peak:,} (до {before_peak:,}); чанки: {t_chunk:.3f} c, максимум одного чанка {biggest_chunk:,} байт')
    show('5. Все три агрегации совпали', sql_agg.to_string())

# 6. Три способа записи 200 000 строк; равные условия, отдельные SQLite-файлы.
bulk = pd.DataFrame({'id': np.arange(200_000, dtype=np.int64), 'category': np.arange(200_000) % 10, 'amount': np.arange(200_000) % 101})
write_results = []
for method in ['default', 'multi', 'executemany']:
    path = OUT / f'insert_{method}.db'
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as conn:
        if method == 'executemany':
            conn.execute('CREATE TABLE records (id INTEGER, category INTEGER, amount INTEGER)')
            duration, _ = timed(lambda: conn.executemany('INSERT INTO records VALUES (?, ?, ?)', bulk.itertuples(index=False, name=None)))
        else:
            args = {'name': 'records', 'con': conn, 'if_exists': 'fail', 'index': False}
            if method == 'multi': args.update(method='multi', chunksize=300)
            duration, _ = timed(lambda: bulk.to_sql(**args))
        assert conn.execute('SELECT COUNT(*) FROM records').fetchone()[0] == 200_000
        write_results.append({'метод': method, 'сек': duration})
show('6. Вставка 200 000 строк', pd.DataFrame(write_results).to_string(index=False))
with sqlite3.connect(OUT / 'append_replace.db') as conn:
    bulk.head(20_000).to_sql('records', conn, index=False, if_exists='replace')
    t_append, _ = timed(lambda: bulk.head(20_000).to_sql('records', conn, index=False, if_exists='append'))
    assert conn.execute('SELECT count(*) FROM records').fetchone()[0] == 40_000
    t_replace, _ = timed(lambda: bulk.head(20_000).to_sql('records', conn, index=False, if_exists='replace'))
    assert conn.execute('SELECT count(*) FROM records').fetchone()[0] == 20_000
show('6. append vs replace (по 20 000 строк)', f'append {t_append:.3f} c; replace {t_replace:.3f} c; операции различаются: append дописывает, replace пересоздаёт таблицу')

# 7. Индекс на колонку фильтрации, явная схема.
with sqlite3.connect(OUT / 'schema.db') as conn:
    conn.execute('DROP TABLE IF EXISTS measurements')
    conn.execute('CREATE TABLE measurements (id INTEGER PRIMARY KEY, category INTEGER NOT NULL, amount REAL NOT NULL, label TEXT NOT NULL, recorded_at TEXT NOT NULL)')
    conn.executemany('INSERT INTO measurements VALUES (?, ?, ?, ?, ?)', ((i, i % 1000, float(i % 101), 'событие', '2024-01-01') for i in range(200_000)))
    sql = 'SELECT count(*), sum(amount) FROM measurements WHERE category=?'
    def benchmark():
        return min(timed(lambda: conn.execute(sql, (743,)).fetchone())[0] for _ in range(5))
    before = benchmark()
    conn.execute('CREATE INDEX idx_measurements_category ON measurements(category)')
    after = benchmark()
    plan = conn.execute('EXPLAIN QUERY PLAN ' + sql, (743,)).fetchall()
    show('7. Индекс и схема', f'до {before:.6f} c; после {after:.6f} c; план {plan}; схема {conn.execute("PRAGMA table_info(measurements)").fetchall()}')
show('7. Типы', 'pandas int64/Int64 -> SQLite INTEGER; float64 -> REAL; bool -> INTEGER 0/1; str/category -> TEXT; datetime64 -> TEXT ISO при записи в SQLite. SQLAlchemy позволяет указать dtype явно.')

# 8. DuckDB читает Parquet без загрузки исходной таблицы в pandas.
parquet = OUT / 'bulk.parquet'
bulk.to_parquet(parquet, index=False)
with duckdb.connect() as con:
    t_duck, duck = timed(lambda: con.execute('SELECT category, COUNT(*) AS count, SUM(amount) AS total FROM read_parquet(?) GROUP BY category ORDER BY category', [str(parquet)]).df())
with sqlite3.connect(OUT / 'insert_executemany.db') as conn:
    t_chain_start = perf_counter()
    chain = pd.read_sql_query('SELECT * FROM records', conn).groupby('category').agg(count=('id', 'size'), total=('amount', 'sum')).reset_index()
    t_chain = perf_counter() - t_chain_start
pd.testing.assert_frame_equal(duck, chain, check_dtype=False)
show('8. Parquet/DuckDB и SQLite/pandas', f'DuckDB {t_duck:.4f} c; SQLite -> pandas {t_chain:.4f} c\n{duck.to_string(index=False)}')

# 9. ETL: фильтрация и выборка в SQL, обогащение в pandas, загрузка обратно.
source = pd.read_sql_query(text('SELECT id, name, department, salary, hire_date FROM employees WHERE department = :department').bindparams(department='IT'), engine, parse_dates=['hire_date'])
source['salary_category'] = pd.cut(source.salary, bins=[-np.inf, 60_000, 100_000, np.inf], labels=['низкая', 'средняя', 'высокая'], right=False)
source['tenure_years'] = ((pd.Timestamp.today().normalize() - source.hire_date).dt.days / 365.2425).round(2)
source.to_sql('employees_enriched', engine, if_exists='replace', index=False)
with engine.connect() as conn:
    total = pd.read_sql_query(text('SELECT department, salary_category, COUNT(*) AS employees_count, ROUND(AVG(salary), 2) AS avg_salary FROM employees_enriched GROUP BY department, salary_category ORDER BY salary_category'), conn)
    assert conn.execute(text('SELECT count(*) FROM employees_enriched')).scalar() == len(source)
show('9. ETL результат', total.to_string(index=False))
total.to_csv(OUT / 'etl_summary.csv', index=False, encoding='utf-8-sig')
print('\nВсе 9 заданий выполнены. Результаты в', OUT)
