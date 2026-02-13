"""Utils package shim.

This package file proxies common helpers defined in the top-level `utils.py` module
so code that imports `from utils import NullEngine` continues to work even when a
`utils` package directory exists.
"""
import importlib.util
import os
from typing import Any

# Load the top-level utils.py by file path (package shim). Keep runtime fallback
# but provide callable/class shims so static type-checkers don't treat exports
# as possibly None.
_root_utils_path = os.path.join(os.path.dirname(__file__), '..', 'utils.py')
_root_utils_path = os.path.normpath(_root_utils_path)
try:
	spec = importlib.util.spec_from_file_location('root_utils', _root_utils_path)
	_root = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(_root)
	# re-export commonly used names
	NullEngine: Any = getattr(_root, 'NullEngine')
	NullDatabase: Any = getattr(_root, 'NullDatabase')
	TehranFormatter: Any = getattr(_root, 'TehranFormatter')
except Exception:
	# Provide simple callable/class shims so imports like `from utils import NullEngine`
	# remain callable for static checkers and at runtime behave as no-ops.
	class _ShimNullEngine:  # type: ignore
		def __init__(self, *args, **kwargs):
			pass

	class _ShimNullDatabase:  # type: ignore
		def __init__(self, *args, **kwargs):
			pass

	class _ShimTehranFormatter:  # type: ignore
		def __init__(self, *args, **kwargs):
			pass

	NullEngine = _ShimNullEngine
	NullDatabase = _ShimNullDatabase
	TehranFormatter = _ShimTehranFormatter

__all__ = ["NullEngine", "NullDatabase", "TehranFormatter"]
