from datetime import timedelta
from time import time

from jose import jwt


def test_authenticate_user_valid(auth_module):
    user = auth_module.authenticate_user("admin", "password")
    assert user is not None
    assert user.username == "admin"


def test_authenticate_user_invalid(auth_module):
    assert auth_module.authenticate_user("invaliduser", "invalidpassword") is None
    assert auth_module.authenticate_user("admin", "invalidpassword") is None


def test_create_access_token(auth_module):
    token = auth_module.create_access_token({"sub": "admin"})
    assert token is not None

    decoded_token = jwt.decode(token, auth_module.SECRET_KEY, algorithms=["HS256"])
    assert decoded_token["sub"] == "admin"
    assert "exp" in decoded_token


def assert_token_lifetime(auth_module, seconds, **options):
    earliest = int(time()) + seconds
    token = auth_module.create_access_token({"sub": "admin"}, **options)
    latest = int(time()) + seconds

    decoded_token = jwt.decode(token, auth_module.SECRET_KEY, algorithms=["HS256"])
    assert decoded_token["sub"] == "admin"
    assert earliest <= decoded_token["exp"] <= latest


def test_create_access_token_with_expiration(auth_module):
    assert_token_lifetime(auth_module, 300, expires_delta=timedelta(minutes=5))


def test_create_access_token_default_expiration(auth_module):
    assert_token_lifetime(auth_module, 900)


def test_create_access_token_custom_expiration(auth_module):
    assert_token_lifetime(auth_module, 1800, expires_delta=timedelta(minutes=30))


def test_create_access_token_with_additional_data(auth_module):
    token = auth_module.create_access_token({"sub": "admin", "role": "admin"})

    decoded_token = jwt.decode(token, auth_module.SECRET_KEY, algorithms=["HS256"])
    assert decoded_token["sub"] == "admin"
    assert decoded_token["role"] == "admin"
    assert "exp" in decoded_token
