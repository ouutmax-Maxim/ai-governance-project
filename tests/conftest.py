import os
import sys

# Make the "app" package importable when running pytest from the repo root.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Tests always use the offline mock model.
os.environ.pop("OPENAI_API_KEY", None)
