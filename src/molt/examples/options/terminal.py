"""Interactive programs: _tty=True hands them your terminal.

By default stdin is /dev/null and output is captured, which is right for
scripts but not for vim, less, top or a password prompt. With _tty=True the
program reads and writes your terminal directly, and nothing is captured.

Covers: _tty
Run:    python -m molt.examples terminal --run
"""

import molt as m

r = m.sh("-c", "echo straight to the terminal", _tty=True)
print(repr(r.stdout), r.captured)  # nothing captured: it went to the terminal

# In a real terminal: m.vim("notes.md", _tty=True), m.less("app.log", _tty=True)

# Output:
# straight to the terminal
# '' False
