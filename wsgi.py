import os

# Vercel sets VERCEL=1. Use production config there unless FLASK_CONFIG is set.
if os.getenv("VERCEL"):
    os.environ.setdefault("FLASK_CONFIG", "production")

from app import create_app

app = create_app()
