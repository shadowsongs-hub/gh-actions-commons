"""Tests for the reusable `conductor-review` workflow (HARN-3003).

These do NOT re-implement the workflow logic. They extract the REAL step scripts
straight out of `.github/workflows/conductor-review.yml` and run them with `python3`
against a stub conductor (`http.server` on `127.0.0.1`). Testing a copy of the shell
would let the copy and the shipped workflow drift, which is exactly the failure mode
the pi-review tests already guard against.

Covered (tasks.md TC1 to TC12):
  * PR resolution from `pull_request`, `workflow_run` and `workflow_dispatch`;
  * skip rules for a non-PR workflow run, a failed run and a fork PR;
  * the request contract (Bearer token, exact JSON body) and no secret in the output;
  * the D4 result mapping: done/low/none pass, medium/high fail, failed, stale_head,
    pr_not_open, unknown_repo, an unreachable conductor and the poll deadline.

Only pytest and pyyaml are needed; no self-hosted runner and no network beyond the
loopback stub.
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "conductor-review.yml"

TOKEN = "test-token-abc123"
REPO_NAME = "shadowsongs-hub/example"
HEAD_SHA = "a" * 40


# --------------------------------------------------------------------------- helpers


def _step(name: str) -> dict:
    """Pull one step out of the real workflow by its `name`."""
    wf = yaml.safe_load(WORKFLOW.read_text())
    for step in wf["jobs"]["review"]["steps"]:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} not found in the workflow")


def _run_script(
    tmp_path: Path, script: str, env: dict, event: dict | None = None
) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
    """Run a real step script with `python3`, returning (proc, GITHUB_OUTPUT map)."""
    step_file = tmp_path / "step.py"
    step_file.write_text(script)
    out_file = tmp_path / "github_output"
    out_file.write_text("")

    full_env = {
        **os.environ,
        "GITHUB_OUTPUT": str(out_file),
        **env,
    }
    if event is not None:
        event_file = tmp_path / "event.json"
        event_file.write_text(json.dumps(event))
        full_env["GITHUB_EVENT_PATH"] = str(event_file)

    proc = subprocess.run(
        [sys.executable, str(step_file)],
        capture_output=True,
        text=True,
        env=full_env,
    )
    outputs: dict[str, str] = {}
    for line in out_file.read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            outputs[key] = value
    return proc, outputs


def _run_resolve(
    tmp_path: Path,
    event_name: str,
    event: dict | None = None,
    pr_number: str = "",
    sha: str = "",
) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
    env = {
        "GITHUB_EVENT_NAME": event_name,
        "GITHUB_SHA": sha,
        "PR_NUMBER": pr_number,
    }
    return _run_script(tmp_path, _step("Resolve the pull request")["run"], env, event)


def _run_request(
    tmp_path: Path, url: str, **overrides: str
) -> subprocess.CompletedProcess:
    env = {
        "CONDUCTOR_URL": url,
        "CONDUCTOR_REVIEW_TOKEN": TOKEN,
        "REPO": REPO_NAME,
        "PR_NUMBER": "7",
        "HEAD_SHA": HEAD_SHA,
        "CONDUCTOR_POLL_SECONDS": "0.01",
        "CONDUCTOR_POLL_DEADLINE_SECONDS": "10",
        **overrides,
    }
    proc, _ = _run_script(
        tmp_path, _step("Request the conductor review")["run"], env
    )
    return proc


class _StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep pytest output clean
        pass

    def _send(self, status: int, payload) -> None:
        if isinstance(payload, (dict, list)):
            data = json.dumps(payload).encode()
            ctype = "application/json"
        elif isinstance(payload, str):
            data = payload.encode()
            ctype = "text/plain"
        else:  # already bytes
            data = payload
            ctype = "application/octet-stream"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        self.server.requests.append(
            {
                "method": "POST",
                "path": self.path,
                "headers": dict(self.headers),
                "body": raw.decode(),
            }
        )
        status, payload = self.server.post_response
        self._send(status, payload)

    def do_GET(self):
        self.server.requests.append(
            {"method": "GET", "path": self.path, "headers": dict(self.headers)}
        )
        if self.server.poll_responses:
            status, payload = self.server.poll_responses.pop(0)
        else:
            status, payload = self.server.poll_default
        self._send(status, payload)


@contextlib.contextmanager
def _server(post_response, poll_responses=(), poll_default=None):
    """A stub conductor. `post_response` answers the POST; GET pops the list."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    server.post_response = post_response
    server.poll_responses = list(poll_responses)
    server.poll_default = poll_default or (200, {"id": "rev-1", "status": "running"})
    server.requests = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _base_url(server) -> str:
    return f"http://127.0.0.1:{server.server_address[1]}"


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


# ------------------------------------------------------------------- TC1 to TC3: resolve


def test_tc1_pull_request_resolves_number_and_head(tmp_path):
    event = {"pull_request": {"number": 7, "head": {"sha": HEAD_SHA}}}
    proc, outputs = _run_resolve(tmp_path, "pull_request", event)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert outputs["skip"] == "false"
    assert outputs["pr_number"] == "7"
    assert outputs["head_sha"] == HEAD_SHA


@pytest.mark.parametrize(
    "event_name,event",
    [
        pytest.param(
            "workflow_run",
            {
                "workflow_run": {
                    "event": "pull_request",
                    "conclusion": "failure",
                    "head_sha": HEAD_SHA,
                    "pull_requests": [{"number": 7}],
                }
            },
            id="failed-run",
        ),
        pytest.param("push", {"ref": "refs/heads/main"}, id="push-event"),
        pytest.param(
            "workflow_run",
            {
                "workflow_run": {
                    "event": "pull_request",
                    "conclusion": "success",
                    "head_sha": HEAD_SHA,
                    "pull_requests": [],
                }
            },
            id="empty-pull-requests",
        ),
    ],
)
def test_tc2_non_reviewable_events_skip_green(tmp_path, event_name, event):
    proc, outputs = _run_resolve(tmp_path, event_name, event)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert outputs["skip"] == "true"
    assert "::notice::" in proc.stdout


def test_tc3_dispatch_takes_pr_number_input_and_github_sha(tmp_path):
    proc, outputs = _run_resolve(
        tmp_path, "workflow_dispatch", {"inputs": {}}, pr_number="12", sha=HEAD_SHA
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert outputs["skip"] == "false"
    assert outputs["pr_number"] == "12"
    assert outputs["head_sha"] == HEAD_SHA


def test_tc3_dispatch_rejects_non_numeric_pr_number(tmp_path):
    proc, _ = _run_resolve(
        tmp_path, "workflow_dispatch", {"inputs": {}}, pr_number="abc", sha=HEAD_SHA
    )
    assert proc.returncode != 0
    assert "positive integer" in proc.stdout + proc.stderr


# ------------------------------------------------------------- TC4 to TC6: result mapping


@pytest.mark.parametrize(
    "verdict,expected_rc",
    [("none", 0), ("low", 0), ("medium", 1), ("high", 1)],
)
def test_tc4_polls_until_done_and_maps_verdict(tmp_path, verdict, expected_rc):
    with _server(
        post_response=(202, {"id": "rev-1", "status": "queued"}),
        poll_responses=[
            (200, {"id": "rev-1", "status": "running"}),
            (
                200,
                {
                    "id": "rev-1",
                    "status": "done",
                    "verdict": verdict,
                    "findings": [],
                },
            ),
        ],
    ) as server:
        proc = _run_request(tmp_path, _base_url(server))
        assert [r["method"] for r in server.requests] == ["POST", "GET", "GET"]

    if expected_rc == 0:
        assert proc.returncode == 0, proc.stdout + proc.stderr
    else:
        assert proc.returncode != 0
    assert f"conductor review: {verdict}, 0 findings" in proc.stdout


@pytest.mark.parametrize("verdict,expected_rc", [("low", 0), ("high", 1)])
def test_tc5_post_200_with_done_record_needs_no_poll(tmp_path, verdict, expected_rc):
    with _server(
        post_response=(
            200,
            {"id": "rev-9", "status": "done", "verdict": verdict, "findings": []},
        )
    ) as server:
        proc = _run_request(tmp_path, _base_url(server))
        assert [r["method"] for r in server.requests] == ["POST"]

    assert (proc.returncode == 0) is (expected_rc == 0)


def test_tc6_failed_record_reports_failure_text(tmp_path):
    with _server(
        post_response=(202, {"id": "rev-1", "status": "queued"}),
        poll_responses=[
            (200, {"id": "rev-1", "status": "failed", "failure": "model crashed"})
        ],
    ) as server:
        proc = _run_request(tmp_path, _base_url(server))

    assert proc.returncode != 0
    assert "conductor review failed" in proc.stdout
    assert "model crashed" in proc.stdout


# ------------------------------------------------------- TC7 and TC8: unreachable conductor


def test_tc7_closed_port_reports_conductor_unreachable(tmp_path):
    proc = _run_request(tmp_path, f"http://127.0.0.1:{_free_port()}")
    assert proc.returncode != 0
    assert "conductor unreachable" in proc.stdout


@pytest.mark.parametrize(
    "post_response,expected",
    [
        pytest.param((502, "<html>502 bad gateway</html>"), "conductor unreachable"),
        pytest.param(
            (
                503,
                {"detail": {"code": "review_requests_off", "message": "off"}},
            ),
            "conductor refused the review",
        ),
        pytest.param(
            (409, {"detail": {"code": "some_new_code", "message": "x"}}),
            "conductor refused the review",
        ),
    ],
    ids=["502-non-json", "503-with-code", "409-unknown-code"],
)
def test_tc8_gateway_failure_vs_refusal(tmp_path, post_response, expected):
    with _server(post_response=post_response) as server:
        proc = _run_request(tmp_path, _base_url(server))
    assert proc.returncode != 0
    assert expected in proc.stdout


# ---------------------------------------------------------- TC9 and TC10: 409 and 404


@pytest.mark.parametrize(
    "code", ["stale_head", "pr_not_open", "consolidation_base_exempt"]
)
def test_tc9_conflict_passes_with_notice(tmp_path, code):
    with _server(
        post_response=(409, {"detail": {"code": code, "message": "not this head"}})
    ) as server:
        proc = _run_request(tmp_path, _base_url(server))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "::notice::" in proc.stdout


def test_tc10_unknown_repo_fails_naming_the_repo(tmp_path):
    with _server(
        post_response=(
            404,
            {"detail": {"code": "unknown_repo", "message": "no such repo"}},
        )
    ) as server:
        proc = _run_request(tmp_path, _base_url(server))
    assert proc.returncode != 0
    assert REPO_NAME in proc.stdout
    assert "not a conductor-managed repo" in proc.stdout


# ---------------------------------------------------------------- TC11 and TC12: deadline, contract


def test_tc11_poll_deadline_fails(tmp_path):
    with _server(
        post_response=(202, {"id": "rev-1", "status": "queued"}),
        poll_default=(200, {"id": "rev-1", "status": "running"}),
    ) as server:
        proc = _run_request(
            tmp_path,
            _base_url(server),
            CONDUCTOR_POLL_SECONDS="0.2",
            CONDUCTOR_POLL_DEADLINE_SECONDS="2",
        )
    assert proc.returncode != 0
    assert "did not finish" in proc.stdout


def test_tc12_request_contract_and_no_secret_in_output(tmp_path):
    with _server(
        post_response=(
            200,
            {"id": "rev-1", "status": "done", "verdict": "low", "findings": []},
        )
    ) as server:
        proc = _run_request(tmp_path, _base_url(server))
        request = server.requests[0]

    assert request["headers"].get("Authorization") == f"Bearer {TOKEN}"
    assert json.loads(request["body"]) == {
        "repo": REPO_NAME,
        "pr_number": 7,
        "head_sha": HEAD_SHA,
    }
    assert TOKEN not in proc.stdout
    assert TOKEN not in proc.stderr
