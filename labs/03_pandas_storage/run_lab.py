"""Запуск ячеек обеих частей без браузера и сервера Jupyter."""
from pathlib import Path
import os
import nbformat
from IPython.core.interactiveshell import InteractiveShell
from IPython.utils.capture import capture_output

base = Path(__file__).resolve().parent
os.chdir(base)
for filename in ('01_orders.ipynb', '02_storage.ipynb'):
    print(f'Выполняется {filename}...', flush=True)
    notebook = nbformat.read(base / filename, as_version=4)
    InteractiveShell.clear_instance()
    shell = InteractiveShell.instance()
    count = 0
    for cell in notebook.cells:
        if cell.cell_type != 'code':
            continue
        count += 1
        with capture_output() as captured:
            result = shell.run_cell(cell.source, store_history=True)
        error = result.error_before_exec or result.error_in_exec
        if error:
            print(captured.stdout)
            print(captured.stderr)
            raise RuntimeError(f'{filename}, ячейка {count}: {error}') from error
        cell.execution_count = count
        cell.outputs = []
        if captured.stdout:
            cell.outputs.append(nbformat.v4.new_output('stream', name='stdout', text=captured.stdout))
        if captured.stderr:
            cell.outputs.append(nbformat.v4.new_output('stream', name='stderr', text=captured.stderr))
        for output in captured.outputs:
            cell.outputs.append(nbformat.v4.new_output('display_data', data=output.data, metadata=output.metadata))
    nbformat.validate(notebook)
    output = base / 'results' / filename
    nbformat.write(notebook, output)
    print(f'Готово: {output}', flush=True)
print('Обе части выполнены. Итоговые CSV и блокноты с результатами находятся в results.')
