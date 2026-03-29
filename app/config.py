"""Application configuration."""

import os


class Config:
    SECRET_KEY = os.environ.get("SCR_SECRET_KEY", "dev-key-change-me")
    SCR_FOLDER = os.environ.get("SCR_FOLDER", "")
    # Maximum file size to attempt text diff (10 MB)
    MAX_DIFF_SIZE = int(os.environ.get("SCR_MAX_DIFF_SIZE", 10 * 1024 * 1024))
