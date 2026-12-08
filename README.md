# Язык Python для анализа данных

Михайлов Яков Витальевич, группа 1521741.

## Лабораторная работа №1 — Продвинутый NumPy

В работе рассмотрены:

- Точность чисел `float32` и `float64`, машинное эпсилон.
- Индексация, срезы и broadcasting.
- Memory-mapped файлы и скорость обхода массива.
- Разреженные матрицы CSR, COO и CSC.
- Сравнение скорости Python и Cython.

[Открыть лабораторную работу](labs/01_numpy/01_numpy.ipynb)

## Лабораторная работа №2 — NumPy и Pandas

- [Продолжение NumPy: задачи 6–8](labs/02_numpy_pandas/01_numpy_continued.ipynb)
- [Основы Pandas: задачи 1–6](labs/02_numpy_pandas/02_pandas_basics.ipynb)

Срезы и маски, большие массивы, сравнение производительности, разреженные матрицы. Работа с таблицами сотрудников: фильтрация, пропуски, группировка и объединение.

## Лабораторная работа №3 — Обработка заказов и хранение данных

- [Pandas: задачи 7–12, обработка orders.csv](labs/03_pandas_storage/01_orders.ipynb)
- [CSV, JSON, Parquet и HDF5: задачи 1–6](labs/03_pandas_storage/02_storage.ipynb)
- [Итоговая таблица заказов](labs/03_pandas_storage/results/orders_final.csv)
- [Сравнение форматов](labs/03_pandas_storage/results/formats_comparison.csv)

Оба блокнота независимы. Исходный `orders.csv` находится рядом с ними. Таблица сотрудников для сравнения форматов генерируется программно.

## Лабораторная работа №4 — Pandas и базы данных

[Блокнот: задания 1–9](labs/04_databases/01_databases.ipynb) · [Скрипт запуска](labs/04_databases/run_lab.py).

Учебные исходные файлы содержат обезличенные записи. Базы и таблицы результатов создаются в `labs/04_databases/results/` при запуске.

## Как запустить

Установить зависимости и открыть JupyterLab:

```bash
python -m pip install -r requirements.txt
python -m jupyterlab
```

Открыть нужный блокнот в папке `labs` и выполнить все ячейки по порядку.
Во второй лабораторной два независимых блокнота. Замеры NumPy используют до нескольких гигабайт памяти; дождитесь завершения всех ячеек.
Cython собирается из блокнота; для сборки нужен компилятор C.
Можно запустить работу в GitHub Codespaces — настройка окружения уже добавлена.

### Лабораторная №3 без редактора блокнотов

Из корня репозитория:

```bash
python -m pip install -r requirements.txt
python labs/03_pandas_storage/run_lab.py
```

Скрипт выполнит обе части и сохранит результаты в `labs/03_pandas_storage/results/`, включая копии блокнотов с выводом. Работает из терминала Codespaces, даже если браузер не открывает блокноты. Замеры времени зависят от компьютера и кэша файлов; отчёт обновляется при запуске.

### Лабораторная №4 из терминала Codespaces

```bash
git pull --ff-only
python -m pip install -r requirements.txt
python labs/04_databases/run_lab.py
```

Для запуска из Jupyter откройте `labs/04_databases/01_databases.ipynb` и выполните ячейки последовательно. Задания 5–6 обрабатывают 2 млн и 200 тыс. строк и могут выполняться несколько минут.

Задание 2 ЛР4 дополняет `labs/04_databases/Students.db` на месте: существующие записи сохраняются, добавляются три студента и их автомобили. Повторный запуск не создаёт дубли. До первого изменения создаётся резервная копия `results/Students_before_lab4.db`. Excel: `results/task2.xlsx`. Замеры памяти выполняются в отдельных процессах Linux/Codespaces; в задаче 8 учитывается полная цепочка Parquet → pandas → SQLite → pandas.

## Лабораторная работа №5 — Apache Arrow и большие данные

[Ноутбук с выполненными ячейками](labs/05_arrow/01_arrow.ipynb) · [Код запуска](labs/05_arrow/run_lab.py) · [Описание всех 9 заданий](labs/05_arrow/README.md).

```bash
git pull --ff-only
python -m pip install -r labs/05_arrow/requirements.txt
python labs/05_arrow/run_lab.py
```

Полные объёмы: 1 млн, 200 тыс., 300 тыс. и 5 млн строк. CSV/Parquet создаются автоматически. Modin работает через локальный Dask; Docker не требуется. Результаты измерений находятся в `labs/05_arrow/results/`. Режим `--quick` предназначен только для отладки. Проверено на Python 3.12; замеры на вашем ПК будут отличаться.
