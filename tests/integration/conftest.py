import os
import sys

import pytest
import requests

sys.path.insert(0, os.path.dirname(__file__))
from helpers import BASE_URL, MAIL_API, admin  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def stack_is_up():
    try:
        r = requests.get(BASE_URL + "/health", timeout=5)
        requests.get(MAIL_API + "/api/v1/messages", timeout=5)
    except requests.RequestException as e:
        pytest.exit(f"Hệ thống chưa chạy tại {BASE_URL} / {MAIL_API}: {e}", returncode=2)
    if r.status_code != 200:
        pytest.exit(f"Có service chưa sẵn sàng: {r.text}", returncode=2)


@pytest.fixture(scope="session")
def adm():
    return admin()
