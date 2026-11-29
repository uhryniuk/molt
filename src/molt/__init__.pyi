# Type stub for molt. Type checkers read this instead of __init__.py, so it
# must declare the full public API. Keep it in sync with __init__.py.
#
# Not expressible here: molt["name"]. Neither mypy nor pyright allow indexing
# a module, even when the stub declares __getitem__. molt.cmd("name") is the
# typed spelling.

from molt import _builtins as __builtin__
from molt._builtins import cd as cd
from molt._builtins import export as export
from molt._helpers import MissingToolError as MissingToolError
from molt._helpers import NoMatchError as NoMatchError
from molt._helpers import glob as glob
from molt._helpers import require as require
from molt._options import options as options
from molt._secrets import Secret as Secret
from molt._secrets import secret as secret
from molt.command import STDOUT as STDOUT
from molt.command import Command as Command
from molt.command import CommandError as CommandError
from molt.command import CommandNotFoundError as CommandNotFoundError
from molt.command import Job as Job
from molt.command import Pipeline as Pipeline
from molt.command import Retry as Retry
from molt.command import bake as bake
from molt.command import parallel as parallel
from molt.command import pipe as pipe
from molt.command import spawn as spawn
from molt.command import stream as stream
from molt.remote import Group as Group
from molt.remote import GroupError as GroupError
from molt.remote import GroupResult as GroupResult
from molt.remote import Host as Host
from molt.remote import host as host
from molt.remote import hosts as hosts
from molt.remote import remote as remote
from molt.result import Result as Result

__version__: str
__all__ = [
    "STDOUT",
    "Command",
    "CommandError",
    "CommandNotFoundError",
    "Group",
    "GroupError",
    "GroupResult",
    "Host",
    "Job",
    "MissingToolError",
    "NoMatchError",
    "Pipeline",
    "Result",
    "Retry",
    "Secret",
    "__builtin__",
    "bake",
    "cmd",
    "glob",
    "host",
    "hosts",
    "options",
    "parallel",
    "pipe",
    "remote",
    "require",
    "secret",
    "spawn",
    "stream",
]

def cmd(name: str) -> Command: ...
def __getattr__(name: str) -> Command: ...
def __dir__() -> list[str]: ...
