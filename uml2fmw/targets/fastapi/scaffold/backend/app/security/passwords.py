"""Password hashing (Argon2id) and password rules."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_LENGTH = 10
# A few of the most common passwords; the length rule already excludes most of the others.
COMMON = frozenset('''
1234567890 12345678910 123456789a 1q2w3e4r5t 1qaz2wsx3edc password12 password123 password1234 passw0rd123
qwertyuiop qwerty12345 qwerty123456 iloveyou123 administrator letmein123 welcome123 changeme123 sunshine123
abcdefghij abc1234567 0987654321 1111111111 0000000000 trustno1234 football123 baseball123 superman123
'''.split())

_hasher = PasswordHasher()
# Hash used to spend the same time when the user doesn't exist (no user enumeration by timing).
_DUMMY_HASH = _hasher.hash('dummy password for timing')


def hash_password(password):
    return _hasher.hash(password)


def verify_password(password_hash, password):
    """Whether ``password`` matches ``password_hash`` (a missing hash is compared with a dummy one)."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash):
    return _hasher.check_needs_rehash(password_hash)


def password_problems(password, username=''):
    """List of reasons why ``password`` is not acceptable (empty when it is)."""
    problems = []
    if len(password) < MIN_LENGTH:
        problems.append('The password must have at least %d characters.' % MIN_LENGTH)
    if len(password) > 256:
        problems.append('The password must have at most 256 characters.')
    if password.lower() in COMMON or len(set(password)) <= 2:
        problems.append('The password is too common.')
    if password.isdigit():
        problems.append('The password can\'t be entirely numeric.')
    if username and username.lower() in password.lower():
        problems.append('The password can\'t contain the username.')
    return problems
