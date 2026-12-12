"""Password hashing and role helpers for Aeron's multi-user access."""
import base64, hashlib, hmac, os
from fastapi import Depends, HTTPException
from .auth import require_auth

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 240_000)
    return 'pbkdf2_sha256$240000$%s$%s' % (base64.urlsafe_b64encode(salt).decode(), base64.urlsafe_b64encode(digest).decode())

def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt_b64, digest_b64 = encoded.split('$')
        if scheme != 'pbkdf2_sha256': return False
        salt = base64.urlsafe_b64decode(salt_b64.encode())
        expected = base64.urlsafe_b64decode(digest_b64.encode())
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, int(rounds))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False

async def current_user(username: str = Depends(require_auth)):
    from . import db
    async with db.pool.connection() as conn:
        row = await (await conn.execute('SELECT id, username, role, active FROM app_users WHERE username=%s', (username,))).fetchone()
    if not row or not row['active']:
        raise HTTPException(401, 'User is inactive or no longer exists.')
    return row

async def admin_user(user=Depends(current_user)):
    if user['role'] != 'admin': raise HTTPException(403, 'Administrator permission required.')
    return user

async def control_user(user=Depends(current_user)):
    if user['role'] not in ('admin','teacher'): raise HTTPException(403, 'Teacher or administrator permission required.')
    return user
