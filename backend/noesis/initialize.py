"""Initialize and migrate without starting a web server or making network calls."""
import os
from pathlib import Path
from .seed import seed
from .store import Store


def main():
    folder = Path(os.environ.get("NOESIS_DATA_DIR",Path(__file__).resolve().parents[2] / "data"))
    store = Store(folder / "noesis.sqlite3")
    seed(store)
    store.close()
    print("Local database schema and default configurations are ready.")


if __name__ == "__main__":
    main()
