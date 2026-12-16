"""Set/reset the local analyst password without putting it in arguments or files."""
import argparse
import sys
import getpass
import os
from app.domain.definitions import ROOT
from app.persistence.store import Store
from app.persistence.auth import Auth

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stdin', action='store_true', help='Read one password from a private pipe.')
    if parser.parse_args().stdin:
        if sys.stdin.isatty():
            parser.error('Omit --stdin for hidden interactive input.')
        password = sys.stdin.readline(258).rstrip('\r\n')
        if sys.stdin.read(1):
            parser.error('Expected a single password line.')
    else:
        if not sys.stdin.isatty():
            parser.error('Use an interactive terminal or supply a private pipe with --stdin.')
        password = getpass.getpass('New analyst password (12–256 characters): ')
        if password != getpass.getpass('Repeat password: '):
            raise SystemExit('Passwords did not match. No change made.')
    if not 12 <= len(password) <= 256:
        parser.error('Use a password of 12–256 characters.')
    Auth(Store(os.environ.get('DESK_DATABASE', str(ROOT / '.runtime/desk.sqlite')))).configure(password)
    print('Analyst password updated. Existing analyst sessions revoked.')
