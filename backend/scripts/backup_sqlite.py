#!/usr/bin/env python3
"""Create a consistent SQLite backup using the online backup API."""
import argparse
import os
import sqlite3
from pathlib import Path

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default=os.environ.get('DATABASE', 'instance/skillgrah.db'))
    parser.add_argument('--destination', required=True)
    args = parser.parse_args()
    source = Path(args.source).expanduser().resolve()
    destination = Path(args.destination).expanduser().resolve()
    if not source.is_file():
        parser.error(f'Source database does not exist: {source}')
    if source == destination:
        parser.error('Backup destination must differ from source.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        parser.error(f'Destination already exists: {destination}')
    src = sqlite3.connect(f'file:{source}?mode=ro', uri=True)
    dst = sqlite3.connect(destination)
    try:
        src.backup(dst)
        result = dst.execute('PRAGMA integrity_check').fetchone()[0]
        if result != 'ok':
            raise RuntimeError(f'Backup integrity check failed: {result}')
    except Exception:
        dst.close(); src.close(); destination.unlink(missing_ok=True); raise
    dst.close(); src.close()
    print(f'Backup created and integrity-checked: {destination}')

if __name__ == '__main__':
    main()
