"""Vercel entry point: every request is routed here (vercel.json) and served by the rAInism Flask app.

Hosted settings come from environment variables set in the Vercel project (see docs/DEPLOY.md):
DATABASE_URL (Supabase Postgres), SECRET_KEY, and the model keys GEMINI_API_KEY / GROQ_API_KEY."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # project root: rwh_server, rwh_proto, experiments

from rwh_server import create_app  # noqa: E402

app = create_app()
