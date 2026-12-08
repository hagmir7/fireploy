"""Create a local .env with a random secret; preserve existing configuration."""
from pathlib import Path
import secrets


def main():
    base_dir = Path(__file__).resolve().parent
    env_path = base_dir / ".env"
    if env_path.exists():
        print("Existing backend/.env preserved.")
        return
    template = (base_dir / ".env.example").read_text(encoding="utf-8")
    env_path.write_text(
        template.replace("replace-with-a-generated-secret", secrets.token_urlsafe(64)),
        encoding="utf-8",
    )
    print("Created backend/.env with a random SECRET_KEY.")


if __name__ == "__main__":
    main()
