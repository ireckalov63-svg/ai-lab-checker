import runpy
from pathlib import Path

runpy.run_path(
    str(Path(__file__).resolve().parent / "frontend" / "app.py"),
    init_globals={"cloud": True},
    run_name="__main__",
)
