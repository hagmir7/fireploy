import base64
import hashlib
import os
import tempfile

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from dotenv.parser import parse_stream


def _cipher():
    keys = [settings.SECRET_KEY, *settings.SECRET_KEY_FALLBACKS]
    return MultiFernet([
        Fernet(base64.urlsafe_b64encode(hashlib.sha256(f"fireploy:mysql:v1:{key}".encode()).digest()))
        for key in keys
    ])


def encrypt_password(password):
    return _cipher().encrypt(password.encode()).decode("ascii")


def connection_environment(database):
    try:
        password = _cipher().decrypt(database.encrypted_password.encode("ascii")).decode()
    except (InvalidToken, UnicodeError) as exc:
        raise ValueError("The saved database password could not be decrypted.") from exc
    return {
        "DB_CONNECTION": "mysql",
        "DB_HOST": database.host,
        "DB_PORT": str(database.port),
        "DB_DATABASE": database.name,
        "DB_USERNAME": database.username,
        "DB_PASSWORD": password,
        "DB_SOCKET": "",
        "DB_URL": "",
        "DATABASE_URL": "",
    }


def dotenv_value(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'


def write_database_environment(root, values):
    target = root / ".env"
    example = root / ".env.example"
    if target.is_symlink() or (not target.exists() and example.is_symlink()):
        raise ValueError("The application's environment file must be a regular file inside the project.")
    source = target if target.exists() else example
    content = ""
    if source.is_file():
        with source.open(encoding="utf-8") as stream:
            content = "".join(binding.original.string for binding in parse_stream(stream) if binding.key not in values)
    content = content.rstrip("\n")
    if content:
        content += "\n\n"
    content += "\n".join(f"{key}={dotenv_value(value)}" for key, value in values.items()) + "\n"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, prefix=".env-fireploy-", delete=False) as stream:
        scratch = stream.name
        try:
            stream.write(content)
            stream.close()
            os.replace(scratch, target)
        finally:
            if os.path.exists(scratch):
                os.unlink(scratch)
