"""CINEX360 API entrypoint.

Run from the backend directory:

    uvicorn server:app --reload --port 8000

The previous file opened MongoDB at import time and crashed when MONGO_URL
was missing. The app now uses JSON files unless MONGO_URL is set. Lead
capture for the marketing site is unchanged: POST /api/leads and GET /api/leads.
"""

from app.main import create_app

app = create_app()
