"""Entry for the trusted synthetic A08 fixture."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stateful import main

if __name__ == "__main__":
    main("A08")
