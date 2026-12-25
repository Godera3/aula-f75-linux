# _legacy/ — retired pre-`aula_f75_gui` implementation

These seven modules (`aula_f75.py`, `backend.py`, `main_window.py`, `widgets.py`,
`theme.py`, `workers.py`, `effects.py`) are the original subprocess-based GUI,
kept for historical reference only. Nothing imports them, and they are not on
any runtime path: the live GUI is the `aula_f75_gui` package one directory up,
launched via `../run.sh` or `python3 -m aula_f75_gui` (from `frontend/gui/`).
They sit here deliberately isolated so a stale `import backend` / `import
aula_f75` from this directory cannot shadow the library package the way the
old top-level layout did.
