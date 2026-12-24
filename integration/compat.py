"""Kompatibilitas Python untuk versi awal algoritma. Tidak menulis ke berkas tim."""
import importlib.util
import sys
from pathlib import Path


def load_scheduler():
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    name = "algorithms.multi_server_scheduler"
    try:
        __import__(name)
    except SyntaxError as exc:
        path = root / "algorithms" / "multi_server_scheduler.py"
        source = path.read_text(encoding="utf-8")
        broken = "if not only_enabled or (agent := self._agents[code]).enabled"
        if Path(exc.filename).resolve() != path or source.count(broken) != 1:
            raise
        corrected = source.replace(broken, "if not only_enabled or self._agents[code].enabled")
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            exec(compile(corrected, str(path), "exec"), module.__dict__)
            setattr(sys.modules["algorithms"], "multi_server_scheduler", module)
        except BaseException:
            sys.modules.pop(name, None)
            raise


load_scheduler()
