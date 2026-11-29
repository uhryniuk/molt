# Type stub for molt. Type checkers read this instead of __init__.py, so it
# must declare the full public API. Keep it in sync with __init__.py.
#
# Not expressible here: molt["name"]. Neither mypy nor pyright allow indexing
# a module, even when the stub declares __getitem__.

from molt import _builtins as __builtin__
from molt._builtins import cd as cd, export as export
from molt.command import Command as Command, CommandNotFound as CommandNotFound
from molt.result import Result as Result

__version__: str
__all__ = ["Command", "CommandNotFound", "Result", "__builtin__"]

def __getattr__(name: str) -> Command: ...
def __dir__() -> list[str]: ...
