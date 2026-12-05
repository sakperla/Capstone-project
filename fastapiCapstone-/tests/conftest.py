"""Pytest configuration and fixtures for all tests."""

import logging
import os
import secrets
import pytest

os.environ.setdefault("JWT_SECRET_KEY", secrets.token_urlsafe(48))







