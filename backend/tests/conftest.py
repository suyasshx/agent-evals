"""Test settings, applied before the app is imported.

Tests run against a throwaway SQLite file (not backend/data/platform.db) with known
account passwords and a fixed signing key.
"""
import os
import tempfile

_tmp_dir = tempfile.mkdtemp(prefix="agent-evals-tests-")
os.environ["SQLITE_URL"] = "sqlite:///" + os.path.join(_tmp_dir, "test.db").replace("\\", "/")
os.environ["AUTH_SECRET_KEY"] = "test-signing-key-" + "x" * 32
os.environ["ADMIN_PASSWORD"] = "Test-Admin-Password-1"
os.environ["REVIEWER_PASSWORD"] = "Test-Reviewer-Password-1"
os.environ["DEMO_USER_PASSWORD"] = "Test-Viewer-Password-1"

ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]
