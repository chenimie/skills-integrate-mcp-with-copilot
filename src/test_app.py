import os
import unittest
from http.cookies import SimpleCookie
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.routing import APIRoute
from starlette.requests import Request
from starlette.responses import Response

import app


class TeacherAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.username = "teacher"
        self.password = "a-long-test-password"
        self.environment = patch.dict(
            os.environ,
            {
                "TEACHER_USERNAME": self.username,
                "TEACHER_PASSWORD_HASH": app.hash_teacher_password(self.password),
                "SESSION_SECRET": "test-session-secret-that-is-at-least-32-bytes",
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

    @staticmethod
    def make_request(cookie=None, scheme="http"):
        headers = []
        if cookie is not None:
            headers.append((b"cookie", f"teacher_session={cookie}".encode("ascii")))
        return Request(
            {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "POST",
                "scheme": scheme,
                "path": "/",
                "raw_path": b"/",
                "query_string": b"",
                "headers": headers,
                "server": ("testserver", 443 if scheme == "https" else 80),
                "client": ("testclient", 1234),
            }
        )

    def login(self, password=None, username=None):
        response = Response()
        result = app.login(
            app.TeacherLogin(
                username=username or self.username,
                password=password or self.password,
            ),
            response,
        )
        return result, response

    def test_valid_login_sets_secure_http_only_session_cookie(self):
        result, response = self.login()

        self.assertTrue(result["authenticated"])
        cookie = SimpleCookie()
        cookie.load(response.headers["set-cookie"])
        session_cookie = cookie[app.SESSION_COOKIE]
        self.assertTrue(session_cookie["httponly"])
        self.assertTrue(session_cookie["secure"])
        self.assertEqual(session_cookie["samesite"], "strict")
        self.assertEqual(
            app.auth_status(self.make_request(session_cookie.value)),
            {"authenticated": True},
        )

    def test_invalid_credentials_are_rejected(self):
        with self.assertRaises(HTTPException) as error:
            self.login(password="incorrect")

        self.assertEqual(error.exception.status_code, 401)

    def test_invalid_or_missing_session_is_rejected(self):
        for token in (None, "invalid.session.token"):
            with self.subTest(token=token):
                with self.assertRaises(HTTPException) as error:
                    app.require_teacher(self.make_request(token))
                self.assertEqual(error.exception.status_code, 401)

    def test_signup_and_unregister_routes_require_teacher(self):
        guarded_routes = {
            (route.path, method): route
            for route in app.app.routes
            if isinstance(route, APIRoute)
            for method in route.methods
            if route.path in {
                "/activities/{activity_name}/signup",
                "/activities/{activity_name}/unregister",
            }
        }

        self.assertEqual(
            set(guarded_routes),
            {
                ("/activities/{activity_name}/signup", "POST"),
                ("/activities/{activity_name}/unregister", "DELETE"),
            },
        )
        for route in guarded_routes.values():
            with self.subTest(path=route.path):
                self.assertIn(
                    app.require_teacher,
                    [dependency.call for dependency in route.dependant.dependencies],
                )

    def test_login_fails_closed_when_authentication_is_not_configured(self):
        with patch.dict(os.environ, {"TEACHER_PASSWORD_HASH": ""}):
            with self.assertRaises(HTTPException) as error:
                self.login()

        self.assertEqual(error.exception.status_code, 503)

    def test_login_fails_closed_when_password_hash_is_malformed(self):
        with patch.dict(
            os.environ,
            {"TEACHER_PASSWORD_HASH": "pbkdf2_sha256$600000$invalid$invalid"},
        ):
            with self.assertRaises(HTTPException) as error:
                self.login()

        self.assertEqual(error.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
