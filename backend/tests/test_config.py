"""Configuration and browser access checks that need no external services."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import config
from app.main import app, configure_cors


class ConfigTests(unittest.TestCase):
    def test_aliases_and_storage_paths(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            env = Path(tmp) / ".env"
            env.write_text("MONGODB_URL=from-file\nJWT_SECRET=example\nLLM_API_KEY=example\n", encoding="utf8")
            with patch.object(config, "ENV_FILE", env):
                self.assertEqual(config.setting("MONGO_URI"), "from-file")
                self.assertEqual(config.setting("JWT_SECRET_KEY"), "example")
                self.assertEqual(config.setting("GROQ_API_KEY"), "example")
                os.environ["MONGO_URI"] = "from-process"
                self.assertEqual(config.setting("MONGO_URI"), "from-process")
                self.assertEqual(config.storage_path("CHROMA_PERSIST_DIR", "./chroma_db"),
                                 config.BACKEND_DIR / "chroma_db")
                os.environ["CHROMA_PERSIST_DIR"] = tmp
                self.assertEqual(config.storage_path("CHROMA_PERSIST_DIR", "./chroma_db"), Path(tmp).resolve())

    def test_cors_preflight(self):
        api = FastAPI()
        origin = "https://campus.example.edu"
        with patch.dict(os.environ, CORS_ORIGINS=origin):
            configure_cors(api)
        client = TestClient(api)
        headers = {"Access-Control-Request-Method": "POST",
                   "Access-Control-Request-Headers": "authorization, content-type"}
        response = client.options("/api/student/query", headers={**headers, "Origin": origin})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], origin)
        denied = client.options("/api/student/query", headers={**headers, "Origin": "https://denied.invalid"})
        self.assertNotIn("access-control-allow-origin", denied.headers)

    def test_same_origin_default_and_health(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(config, "ENV_FILE", Path("missing.env")):
            self.assertEqual(config.cors_origins(), [])
        self.assertEqual(TestClient(app).get("/health").json(), {"status": "ok"})
