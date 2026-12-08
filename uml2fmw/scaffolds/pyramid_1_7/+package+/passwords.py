"""Password hashing (Argon2id) and password rules."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_LENGTH = 10
_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash('dummy password for timing')


def hash_password(password):
    return _hasher.hash(password)


def verify_password(password_hash, password):
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_problems(password, username=''):
    problems = []
    if len(password) < MIN_LENGTH:
        problems.append('The password must have at least %d characters.' % MIN_LENGTH)
    if password.isdigit() or len(set(password)) <= 2:
        problems.append('The password is too simple.')
    if username and username.lower() in password.lower():
        problems.append('The password can\'t contain the username.')
    return problems
