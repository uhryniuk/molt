"""sudo: run a command as root (_sudo=True) or as another user (_sudo="deploy").

molt runs `sudo -n -- ...`, so it never hangs waiting for a password (with
_tty=True sudo may prompt). _env travels inside sudo, and it works on remote
hosts too. Shown here under dry run, so nothing needs root.

Covers: _sudo, options(sudo)
Run:    python -m molt.examples sudo --run
"""

import molt as m

with m.options(dry_run=True):
    m.systemctl.restart("nginx", _sudo=True)
    m.whoami(_sudo="deploy")
    m.env(_sudo=True, _env={"APP_ENV": "prod"})  # env is set inside sudo
    with m.options(sudo=True):  # every command in the block
        m.apt_get.install("-y", "nginx")
        m.ls("/root", _sudo=False)  # except this one

# Output:
# [dry-run] sudo -n -- systemctl restart nginx
# [dry-run] sudo -n -u deploy -- whoami
# [dry-run] sudo -n -- env APP_ENV=prod env
# [dry-run] sudo -n -- apt-get install -y nginx
# [dry-run] ls /root
