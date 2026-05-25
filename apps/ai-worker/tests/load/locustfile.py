"""Locust load-test for the chatbot REST endpoint.

Usage:

    cd apps/ai-worker
    locust -f tests/load/locustfile.py \
        --host http://localhost:8001 \
        --users 50 --spawn-rate 5 --run-time 5m \
        --headless

The script targets ``POST /api/v1/chat/message`` because Locust's stock HTTP
user is the simplest way to drive 50 concurrent virtual users; for raw WS
soak tests use ``locust-plugins`` ``WebsocketUser``. Each virtual user sends
roughly **10 messages/minute** (``wait_time = between(6, 10)``) which matches
the steady-state target in the implementation plan.

Set ``CHATBOT_BEARER_TOKEN`` in the environment to a valid JWT before
starting the run; otherwise every request will be rejected with 401.
"""
from __future__ import annotations

import os
import random
import uuid

from locust import HttpUser, between, events, task

DEFAULT_PROMPTS = (
    "Cho tôi xem các đơn xác nhận sinh viên gần nhất",
    "Tôi cần biết quy trình xin học bổng",
    "Hồ sơ của tôi đang ở trạng thái nào?",
    "Còn bao nhiêu ngày để nộp đơn miễn giảm học phí?",
    "Hello, what can you do for me?",
)


class ChatUser(HttpUser):
    """One virtual user emitting ~10 chat messages per minute."""

    wait_time = between(6, 10)
    # Most chats stay inside one logical session; new users get a fresh one.

    def on_start(self) -> None:
        token = os.environ.get("CHATBOT_BEARER_TOKEN", "").strip()
        if not token:
            # Locust fires events.user_error so the run fails loudly.
            events.user_error.fire(
                user_instance=self,
                exception=RuntimeError("CHATBOT_BEARER_TOKEN env var is required"),
                tb=None,
            )
        self.client.headers.update({"Authorization": f"Bearer {token}"})
        self.session_id = str(uuid.uuid4())

    @task
    def send_message(self) -> None:
        body = {
            "message": random.choice(DEFAULT_PROMPTS),
            "session_id": self.session_id,
            "locale": "vi",
        }
        with self.client.post(
            "/api/v1/chat/message",
            json=body,
            name="POST /api/v1/chat/message",
            catch_response=True,
        ) as response:
            if response.status_code == 429:
                # Rate-limit hits are expected under burst — don't count as failures.
                response.success()
                return
            if response.status_code >= 500:
                response.failure(f"server error {response.status_code}: {response.text[:200]}")
                return
            if response.status_code != 200:
                response.failure(f"unexpected status {response.status_code}")
                return
            data = response.json()
            if not data.get("answer"):
                response.failure("empty answer payload")
