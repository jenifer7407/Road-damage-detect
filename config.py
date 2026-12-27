import os
BASE = os.path.dirname(os.path.abspath(__file__))
SECRET_KEY = os.environ.get("SECRET_KEY") or os.urandom(32)
DATABASE = os.path.join(BASE, "road.db")
MODEL_PATH = os.path.join(BASE, "models", "best.pt")
VIDEO_DIR = os.path.join(BASE, "videos")
CONF = 0.35
COOLDOWN = 5  # seconds before the same damage type is logged again
