# ai_engine package - expose legacy top-level `AIProbabilityEngine` from existing ai_engine.py
import importlib.util
import pathlib
from types import ModuleType

_src = pathlib.Path(__file__).parent.parent / 'ai_engine.py'
AIProbabilityEngine = None
if _src.exists():
	spec = importlib.util.spec_from_file_location('ai_engine_src', str(_src))
	mod = importlib.util.module_from_spec(spec)
	try:
		spec.loader.exec_module(mod)  # type: ignore
		AIProbabilityEngine = getattr(mod, 'AIProbabilityEngine', None)
	except Exception:
		AIProbabilityEngine = None

__all__ = ['AIProbabilityEngine']
