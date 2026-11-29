"""Secrets: m.secret(value) passes the real value to commands but shows *** everywhere molt prints it.

That's dry run, trace, logs, error messages and reprs, even when the secret is
inside a larger string such as an f-string header.

Covers: secret, Secret
Run:    python -m molt.examples secret --run
"""

import molt as m

token = m.secret("s3cr3t-t0ken")  # e.g. m.secret(os.environ["DEPLOY_TOKEN"])
print(isinstance(token, str), isinstance(token, m.Secret))

r = m.echo(f"Authorization: Bearer {token}", _trace=True)  # the trace line is redacted...
print(r.stdout.strip() == "Authorization: Bearer s3cr3t-t0ken")  # ...the command got the real value

with m.options(dry_run=True):
    m.curl("https://example.com", H=f"Authorization: Bearer {token}")

try:
    m.sh("-c", f'echo "bad token {token}" >&2; exit 1')
except m.CommandError as e:
    print(str(e).splitlines()[-1])  # stderr in the error is redacted too

# Output:
# True True
# + echo 'Authorization: Bearer ***'  (...s, exit 0)
# True
# [dry-run] curl -H 'Authorization: Bearer ***' https://example.com
#   bad token ***
