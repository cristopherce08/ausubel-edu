"""CLI anfitrión de políticas técnicas de retención (por defecto en vista previa)."""
import argparse
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("demo", "institutional"), required=True)
    args, forward = parser.parse_known_args()

    compose = (
        ["docker", "compose", "--env-file", ".local/institutional.env", "--profile", "institutional"]
        if args.profile == "institutional"
        else ["docker", "compose", "--profile", "demo"]
    )
    cmd = [*compose, "exec", "-T", "backend", "python", "-m", "app.platform.retention", *forward]
    raise SystemExit(subprocess.run(cmd, cwd=ROOT, check=False).returncode)


if __name__ == "__main__":
    main()
