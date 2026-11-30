"""Crea claves locales independientes sin modificar claves existentes."""
from pathlib import Path
from os import open as open_fd, O_CREAT, O_EXCL, O_WRONLY
from secrets import token_bytes

root = Path.home() / ".local/share/ausubel-edu/keys"
root.mkdir(parents=True, exist_ok=True, mode=0o700)
root.chmod(0o700)
for profile in ("demo", "institutional"):
    for usage, mode in (("fields", 0o444), ("backup", 0o400)):
        try:
            fd = open_fd(root / f"{profile}-{usage}.key", O_CREAT | O_EXCL | O_WRONLY, mode)
        except FileExistsError:
            continue
        with open(fd, "wb") as key:
            key.write(token_bytes(32))
print("Claves locales preparadas.")
