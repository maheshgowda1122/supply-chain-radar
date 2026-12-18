import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))                       # so `import src...` works
os.environ.setdefault("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
