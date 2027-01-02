"""Compatibility dependency name backed exclusively by owner sessions."""
from app.identity import owner_required

# Existing business and AI routes import this dependency. It no longer accepts
# browser-embedded API keys; every protected dashboard request requires the
# HttpOnly owner session and the origin guard implemented by owner_required.
require_api_key = owner_required
