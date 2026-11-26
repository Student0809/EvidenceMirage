"""Read one selected OpenCode V2 API-key credential without loading its profile.

V2 stores credentials in ``opencode.db`` rather than the V1 ``auth.json``.
The table and value schemas are defined by OpenCode's
``packages/core/src/credential/sql.ts`` and
``packages/schema/src/credential.ts``. Only the selected provider's active
``{type: "key", key: ...}`` value is used; OAuth and external credentials need
their own refresh/connection lifecycle and are deliberately unsupported here.
"""
import json
import os
from pathlib import Path
import re
import sqlite3


def _database_path():
    data_home = os.environ.get('XDG_DATA_HOME')
    if data_home:
        root = Path(data_home)
        if not root.is_absolute():
            raise RuntimeError('OpenCode stored authentication requires an absolute XDG_DATA_HOME')
    else:
        root = Path.home() / '.local' / 'share'
    return root / 'opencode' / 'opencode.db'


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate stored credential field')
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError('Invalid stored credential JSON constant')


def load_stored_api_key(provider_id: str) -> str:
    """Return one active key in memory; never write or expose credential data.

    Call this before replacing the child's XDG directories. ``mode=ro`` both
    prevents creating/updating the source database and observes its live WAL;
    ``immutable`` would risk missing a recent login. Do not copy the database,
    run OpenCode, or fall back to another provider/credential when selection is
    missing or ambiguous. Exceptions intentionally omit database diagnostics.
    """
    if not isinstance(provider_id, str) or not re.fullmatch(r'[^\s/#]+', provider_id):
        raise ValueError('OpenCode stored authentication requires a provider ID')
    try:
        database = _database_path()
        connection = sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=5)
        try:
            rows = connection.execute(
                'SELECT value FROM credential WHERE integration_id = ? AND active = 1 LIMIT 2',
                (provider_id,),
            ).fetchall()
        finally:
            connection.close()
    except (OSError, sqlite3.Error):
        raise RuntimeError('Cannot read the OpenCode V2 credential store in read-only mode') from None
    if not rows:
        raise RuntimeError('No active stored OpenCode credential for the selected provider')
    if len(rows) != 1:
        raise RuntimeError('Multiple active OpenCode credentials for the selected provider')
    raw = rows[0][0]
    try:
        if not isinstance(raw, str):
            raise ValueError('Stored credential must be JSON text')
        value = json.loads(raw, object_pairs_hook=_unique_fields, parse_constant=_invalid_constant)
        if not isinstance(value, dict) or not isinstance(value.get('type'), str):
            raise ValueError('Invalid stored credential object')
    except (ValueError, TypeError, RecursionError):
        raise RuntimeError('Invalid stored OpenCode credential') from None
    if value['type'] != 'key':
        raise RuntimeError('OpenCode stored authentication supports API-key credentials only')
    key = value.get('key')
    if (set(value) - {'type', 'key', 'metadata'}
            or ('metadata' in value and not isinstance(value['metadata'], dict))
            or not isinstance(key, str) or not key or key != key.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in key)):
        raise RuntimeError('Invalid stored OpenCode API-key credential')
    return key
