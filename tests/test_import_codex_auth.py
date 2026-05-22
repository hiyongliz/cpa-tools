import base64
import json
import stat
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import import_codex_auth


def fake_jwt(payload):
    def enc(obj):
        raw = json.dumps(obj, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    return ".".join([
        enc({"alg": "none", "typ": "JWT"}),
        enc(payload),
        "signature",
    ])


class ImportCodexAuthTest(unittest.TestCase):
    def test_converts_chatgpt_auth_to_codex_file(self):
        token = fake_jwt({"exp": 1780294165})
        source = {
            "user": {
                "id": "user-123",
                "email": "user@example.com",
            },
            "account": {
                "id": "acct-123",
                "planType": "free",
                "structure": "personal",
            },
            "accessToken": token,
            "sessionToken": "not-a-refresh-token",
        }

        with tempfile.TemporaryDirectory() as tmp:
            path = import_codex_auth.import_auth(source, Path(tmp))
            saved = json.loads(path.read_text())

            self.assertEqual(path.name, "codex-user@example.com-free.json")
            self.assertEqual(saved["type"], "codex")
            self.assertEqual(saved["email"], "user@example.com")
            self.assertEqual(saved["account_id"], "acct-123")
            self.assertEqual(saved["account_structure"], "personal")
            self.assertEqual(saved["plan_type"], "free")
            self.assertEqual(saved["user_id"], "user-123")
            self.assertEqual(saved["access_token"], token)
            self.assertEqual(saved["id_token"], token)
            self.assertEqual(saved["expired"], "2026-06-01T06:09:25Z")
            self.assertFalse(saved["disabled"])
            self.assertNotIn("refresh_token", saved)

            mode = stat.S_IMODE(path.stat().st_mode)
            self.assertEqual(mode, 0o600)

    def test_uses_expires_field_before_jwt_exp(self):
        token = fake_jwt({"exp": 1780294165})
        source = {
            "user": {"email": "user@example.com"},
            "account": {"id": "acct-123", "planType": "plus"},
            "accessToken": token,
            "expires": "2026-08-20T06:21:05.763Z",
        }

        with tempfile.TemporaryDirectory() as tmp:
            path = import_codex_auth.import_auth(source, Path(tmp))
            saved = json.loads(path.read_text())

            self.assertEqual(path.name, "codex-user@example.com-plus.json")
            self.assertEqual(saved["expired"], "2026-08-20T06:21:05Z")

    def test_refuses_to_overwrite_without_force(self):
        token = fake_jwt({"exp": 1780294165})
        source = {
            "user": {"email": "user@example.com"},
            "account": {"id": "acct-123", "planType": "free"},
            "accessToken": token,
        }

        with tempfile.TemporaryDirectory() as tmp:
            auth_dir = Path(tmp)
            import_codex_auth.import_auth(source, auth_dir)

            with self.assertRaises(FileExistsError):
                import_codex_auth.import_auth(source, auth_dir)

            path = import_codex_auth.import_auth(source, auth_dir, force=True)
            self.assertTrue(path.exists())

    def test_requires_access_token_and_email(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                import_codex_auth.import_auth({"user": {"email": "user@example.com"}}, Path(tmp))

            with self.assertRaises(ValueError):
                import_codex_auth.import_auth({"accessToken": "a.b.c"}, Path(tmp))


if __name__ == "__main__":
    unittest.main()
