"""Streamlit Community Cloud. Один каталог на сеанс."""
from pathlib import Path
import runpy

root = Path(__file__).parent
entry = root / "frontend" / "app.py" if (root / "backend" / "pipeline.py").is_file() else root / "app.py"
runpy.run_path(str(entry),
               init_globals={"cloud": True}, run_name="__main__")
