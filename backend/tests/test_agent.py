"""Agent mode tests: workspaces, tool safety, the loop and the approval gate."""

from __future__ import annotations

import json

import pytest

from app.services import agent_service, agent_tools, command_sandbox, workspace_service
from app.services.agent_tools import ToolError


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    """Workspaces must live inside $HOME, so point $HOME at tmp_path."""
    from pathlib import Path

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    return tmp_path


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """A trusted workspace directory with a couple of files."""
    root = tmp_path / "proj"
    root.mkdir()
    (root / "main.py").write_text("def greet():\n    return 'hello'\n")
    (root / "notes.md").write_text("# Notes\n\nAlpha\n")
    monkeypatch.setattr(workspace_service, "roots", lambda: [root])
    return root


def _scripted(rounds):
    """A fake model that returns each scripted round in order."""
    calls = list(rounds)
    state = {"i": 0}

    async def fake_round(messages, *, tools, system=None, temperature=None, max_tokens=2048):
        i = state["i"]
        state["i"] += 1
        if i < len(calls):
            return calls[i]
        return {"content": "Done.", "tool_calls": []}

    fake_round.state = state
    return fake_round


# ── Workspaces ──────────────────────────────────────────────
@pytest.mark.asyncio
async def test_workspace_crud(client, tmp_path, fake_home, coverage_tracker):
    coverage_tracker("GET /api/agent/workspaces")
    coverage_tracker("POST /api/agent/workspaces")
    coverage_tracker("DELETE /api/agent/workspaces")
    folder = tmp_path / "ws"
    folder.mkdir()

    resp = await client.post("/api/agent/workspaces", json={"path": str(folder)})
    assert resp.status_code == 201

    resp = await client.get("/api/agent/workspaces")
    paths = [w["path"] for w in resp.json()["workspaces"]]
    assert str(folder) in paths

    # The landing root shows up as an implicit workspace.
    assert any(w["implicit"] for w in resp.json()["workspaces"])

    resp = await client.delete("/api/agent/workspaces", params={"path": str(folder)})
    assert resp.status_code == 200
    resp = await client.delete("/api/agent/workspaces", params={"path": str(folder)})
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_workspace_rejects_unsafe_paths(client, tmp_path, fake_home):
    from pathlib import Path

    for bad in ["relative/path", str(tmp_path / "missing"), str(Path.home())]:
        resp = await client.post("/api/agent/workspaces", json={"path": bad})
        assert resp.status_code == 400, bad


@pytest.mark.asyncio
async def test_duplicate_workspace_rejected(client, tmp_path, fake_home):
    folder = tmp_path / "ws"
    folder.mkdir()
    body = {"path": str(folder)}
    assert (await client.post("/api/agent/workspaces", json=body)).status_code == 201
    assert (await client.post("/api/agent/workspaces", json=body)).status_code == 400


def test_contains_resolves_symlinks(tmp_path, monkeypatch):
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("x")
    link = root / "escape"
    link.symlink_to(outside)
    monkeypatch.setattr(workspace_service, "roots", lambda: [root.resolve()])

    assert workspace_service.contains(root / "a.txt")
    assert not workspace_service.contains(link / "secret.txt")


# ── Tools ───────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_read_file_and_list_dir(workspace):
    text = await agent_tools.call_tool("read_file", {"path": str(workspace / "main.py")})
    assert "def greet" in text
    listing = await agent_tools.call_tool("list_dir", {"path": str(workspace)})
    assert "main.py" in listing and "notes.md" in listing


@pytest.mark.asyncio
async def test_read_missing_file_suggests_neighbour(workspace):
    with pytest.raises(ToolError) as exc:
        await agent_tools.call_tool("read_file", {"path": str(workspace / "man.py")})
    assert "main.py" in str(exc.value)


@pytest.mark.asyncio
async def test_relative_path_rejected(workspace):
    with pytest.raises(ToolError) as exc:
        await agent_tools.call_tool("read_file", {"path": "main.py"})
    assert "absolute" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_edit_file_applies_and_reports(workspace):
    result = await agent_tools.call_tool(
        "edit_file",
        {
            "path": str(workspace / "main.py"),
            "old_text": "return 'hello'",
            "new_text": "return 'hi there'",
        },
    )
    assert "Edited" in result
    assert "hi there" in (workspace / "main.py").read_text()


@pytest.mark.asyncio
async def test_edit_file_miss_echoes_closest_region(workspace):
    """The retry hint is what lets a small model self-correct."""
    with pytest.raises(ToolError) as exc:
        await agent_tools.call_tool(
            "edit_file",
            {
                "path": str(workspace / "main.py"),
                "old_text": "return \"hello\"",  # wrong quote style
                "new_text": "return 'bye'",
            },
        )
    message = str(exc.value)
    assert "not found" in message
    assert "return 'hello'" in message  # the real text is handed back


@pytest.mark.asyncio
async def test_edit_file_ambiguous_match_refused(workspace):
    path = workspace / "dup.py"
    path.write_text("x = 1\nx = 1\n")
    with pytest.raises(ToolError) as exc:
        await agent_tools.call_tool(
            "edit_file", {"path": str(path), "old_text": "x = 1", "new_text": "x = 2"}
        )
    assert "2 times" in str(exc.value)


@pytest.mark.asyncio
async def test_write_file_creates_and_updates(workspace):
    target = workspace / "sub" / "new.txt"
    result = await agent_tools.call_tool(
        "write_file", {"path": str(target), "content": "one\ntwo\n"}
    )
    assert "Created" in result and target.read_text() == "one\ntwo\n"
    result = await agent_tools.call_tool(
        "write_file", {"path": str(target), "content": "three\n"}
    )
    assert "Replaced" in result


@pytest.mark.asyncio
async def test_write_refuses_symlink(workspace, tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("original")
    link = workspace / "link.txt"
    link.symlink_to(victim)
    with pytest.raises(ToolError) as exc:
        await agent_tools.call_tool("write_file", {"path": str(link), "content": "pwned"})
    assert "symlink" in str(exc.value)
    assert victim.read_text() == "original"


@pytest.mark.asyncio
async def test_run_command_allowlist(workspace):
    with pytest.raises(ToolError) as exc:
        await agent_tools.call_tool(
            "run_command", {"command": "rm", "args": ["-rf", "/"], "cwd": str(workspace)}
        )
    assert "never deletes" in str(exc.value)

    with pytest.raises(ToolError) as exc:
        await agent_tools.call_tool(
            "run_command", {"command": "git", "args": ["push"], "cwd": str(workspace)}
        )
    assert "not allowed" in str(exc.value)

    with pytest.raises(ToolError):
        await agent_tools.call_tool(
            "run_command", {"command": "/bin/sh", "args": [], "cwd": str(workspace)}
        )


@pytest.mark.asyncio
async def test_run_command_executes_allowed(workspace):
    # The unsandboxed path; sandboxed execution is covered in test_command_sandbox.py.
    command_sandbox.update_settings(mode="off")
    result = await agent_tools.call_tool(
        "run_command",
        {"command": "python3", "args": ["-c", "print('agent ok')"], "cwd": str(workspace)},
    )
    assert "agent ok" in result and "exit code 0" in result


# ── Approval policy ─────────────────────────────────────────
def test_needs_approval_policy(workspace, tmp_path):
    new_inside = {"path": str(workspace / "brand_new.txt"), "content": "x"}
    existing_inside = {"path": str(workspace / "main.py"), "content": "x"}
    outside = {"path": str(tmp_path / "elsewhere.txt"), "content": "x"}
    # Creating a new file in a workspace is free.
    assert not agent_tools.needs_approval("write_file", new_inside)
    # Overwriting one that already has content always asks.
    assert agent_tools.needs_approval("write_file", existing_inside)
    assert agent_tools.needs_approval("write_file", outside)
    # Shell always asks, even inside a workspace.
    assert agent_tools.needs_approval("run_command", {"cwd": str(workspace), "command": "git"})
    # Knowledge search never touches the filesystem.
    assert not agent_tools.needs_approval("search_knowledge", {"query": "x"})


# ── The loop ────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_agent_runs_tool_then_answers(workspace, monkeypatch):
    fake = _scripted([
        {
            "content": "Reading the file first.",
            "tool_calls": [
                {"name": "read_file", "arguments": {"path": str(workspace / "main.py")}}
            ],
        },
        {"content": "The function returns hello.", "tool_calls": []},
    ])
    monkeypatch.setattr(agent_service, "chat_round_with_tools", fake)

    events = [e async for e in agent_service.run_agent("what does greet do?", use_mcp=False)]
    kinds = [k for e in events for k in e]
    assert kinds[0] == "agent"
    assert "tool_call" in kinds and "tool_result" in kinds
    result = next(e["tool_result"] for e in events if "tool_result" in e)
    assert result["ok"] and "def greet" in result["result"]
    assert events[-1] == {"done": True}


@pytest.mark.asyncio
async def test_agent_denied_approval_blocks_write(workspace, tmp_path, monkeypatch):
    outside = tmp_path / "outside.txt"
    fake = _scripted([
        {
            "content": "Writing.",
            "tool_calls": [
                {"name": "write_file", "arguments": {"path": str(outside), "content": "nope"}}
            ],
        },
        {"content": "I could not write there.", "tool_calls": []},
    ])
    monkeypatch.setattr(agent_service, "chat_round_with_tools", fake)

    events = []
    async for event in agent_service.run_agent("write outside", use_mcp=False):
        events.append(event)
        if "approval_required" in event:
            agent_service.resolve_approval(event["approval_required"]["id"], "deny")

    assert any("approval_required" in e for e in events)
    resolved = next(e["approval_resolved"] for e in events if "approval_resolved" in e)
    assert resolved["decision"] == "deny"
    assert not outside.exists()


@pytest.mark.asyncio
async def test_agent_allow_always_does_not_authorize_different_file(workspace, tmp_path, monkeypatch):
    a, b = tmp_path / "out" / "a.txt", tmp_path / "out" / "b.txt"
    fake = _scripted([
        {
            "content": "",
            "tool_calls": [
                {"name": "write_file", "arguments": {"path": str(a), "content": "1"}}
            ],
        },
        {
            "content": "",
            "tool_calls": [
                {"name": "write_file", "arguments": {"path": str(b), "content": "2"}}
            ],
        },
        {"content": "Both written.", "tool_calls": []},
    ])
    monkeypatch.setattr(agent_service, "chat_round_with_tools", fake)

    prompts = 0
    async for event in agent_service.run_agent("write two files", use_mcp=False):
        if "approval_required" in event:
            prompts += 1
            agent_service.resolve_approval(event["approval_required"]["id"], "allow_always")

    assert prompts == 2  # a different path/content is a different action
    assert a.read_text() == "1" and b.read_text() == "2"


@pytest.mark.asyncio
async def test_agent_allow_always_reuses_only_exact_action(workspace, tmp_path, monkeypatch):
    target = tmp_path / "out" / "same.txt"
    action = {"name": "write_file", "arguments": {"path": str(target), "content": "1"}}
    fake = _scripted([
        {"content": "", "tool_calls": [action]},
        {"content": "", "tool_calls": [action]},
        {"content": "Done.", "tool_calls": []},
    ])
    monkeypatch.setattr(agent_service, "chat_round_with_tools", fake)

    prompts = 0
    async for event in agent_service.run_agent("repeat one exact write", use_mcp=False):
        if "approval_required" in event:
            prompts += 1
            agent_service.resolve_approval(event["approval_required"]["id"], "allow_always")

    assert prompts == 1
    assert target.read_text() == "1"


def test_allow_always_key_includes_all_command_and_mcp_arguments(workspace):
    first = {"command": "python3", "args": ["-c", "print('safe')"], "cwd": str(workspace)}
    changed = {"command": "python3", "args": ["-c", "print('different')"], "cwd": str(workspace)}
    assert agent_service._always_key("run_command", first) != agent_service._always_key(
        "run_command", changed
    )
    assert agent_service._always_key("filesystem__write_file", {"path": "a"}) != (
        agent_service._always_key("filesystem__write_file", {"path": "b"})
    )


@pytest.mark.asyncio
async def test_agent_approval_times_out_to_deny(workspace, tmp_path, monkeypatch):
    monkeypatch.setattr(agent_service, "APPROVAL_TIMEOUT_SECONDS", 0.05)
    outside = tmp_path / "timeout.txt"
    fake = _scripted([
        {
            "content": "",
            "tool_calls": [
                {"name": "write_file", "arguments": {"path": str(outside), "content": "x"}}
            ],
        },
        {"content": "Denied.", "tool_calls": []},
    ])
    monkeypatch.setattr(agent_service, "chat_round_with_tools", fake)

    events = [e async for e in agent_service.run_agent("write", use_mcp=False)]
    resolved = next(e["approval_resolved"] for e in events if "approval_resolved" in e)
    assert resolved["decision"] == "deny"
    assert not outside.exists()


@pytest.mark.asyncio
async def test_agent_stops_at_step_cap(workspace, monkeypatch):
    async def always_calls(messages, *, tools, system=None, temperature=None, max_tokens=2048):
        return {
            "content": "again",
            "tool_calls": [
                {"name": "read_file", "arguments": {"path": str(workspace / "main.py")}}
            ],
        }

    monkeypatch.setattr(agent_service, "chat_round_with_tools", always_calls)
    events = [
        e async for e in agent_service.run_agent("loop forever", use_mcp=False, max_steps=3)
    ]
    steps = [e for e in events if "step" in e]
    assert len(steps) == 3
    assert "Stopped after 3 steps" in next(e["delta"] for e in events if "delta" in e)


@pytest.mark.asyncio
async def test_agent_tool_error_is_fed_back(workspace, monkeypatch):
    """A failed edit must reach the model so it can retry."""
    fake = _scripted([
        {
            "content": "",
            "tool_calls": [
                {
                    "name": "edit_file",
                    "arguments": {
                        "path": str(workspace / "main.py"),
                        "old_text": "nonexistent snippet",
                        "new_text": "x",
                    },
                }
            ],
        },
        {"content": "I will retry.", "tool_calls": []},
    ])
    monkeypatch.setattr(agent_service, "chat_round_with_tools", fake)
    events = [e async for e in agent_service.run_agent("edit it", use_mcp=False)]
    result = next(e["tool_result"] for e in events if "tool_result" in e)
    assert not result["ok"]
    assert "closest text" in result["result"]


@pytest.mark.asyncio
async def test_agent_unknown_tool_is_reported(workspace, monkeypatch):
    fake = _scripted([
        {"content": "", "tool_calls": [{"name": "delete_everything", "arguments": {}}]},
        {"content": "ok", "tool_calls": []},
    ])
    monkeypatch.setattr(agent_service, "chat_round_with_tools", fake)
    events = []
    async for event in agent_service.run_agent("do it", use_mcp=False):
        events.append(event)
        if "approval_required" in event:
            agent_service.resolve_approval(event["approval_required"]["id"], "allow_once")
    result = next(e["tool_result"] for e in events if "tool_result" in e)
    assert "Unknown tool" in result["result"]


# ── Router ──────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_approval_endpoint_validates(client, coverage_tracker):
    coverage_tracker("POST /api/agent/approvals/{approval_id}")
    resp = await client.post("/api/agent/approvals/missing", json={"decision": "allow_once"})
    assert resp.status_code == 404
    resp = await client.post("/api/agent/approvals/missing", json={"decision": "nonsense"})
    assert resp.status_code == 422
    coverage_tracker("GET /api/agent/approvals")
    resp = await client.get("/api/agent/approvals")
    assert resp.status_code == 200 and resp.json() == {"approvals": []}


@pytest.mark.asyncio
async def test_backup_endpoints_restore_over_http(client, workspace, coverage_tracker):
    target = workspace / "main.py"
    original = target.read_text()
    await agent_tools.call_tool("write_file", {"path": str(target), "content": "replaced"})

    coverage_tracker("GET /api/agent/backups")
    listed = await client.get("/api/agent/backups")
    assert listed.status_code == 200
    backup = listed.json()["backups"][0]
    assert backup["path"] == str(target)

    coverage_tracker("POST /api/agent/backups/{backup_id}/restore")
    restored = await client.post(f"/api/agent/backups/{backup['id']}/restore")
    assert restored.status_code == 200
    assert target.read_text() == original
    assert (await client.post("/api/agent/backups/nope/restore")).status_code == 404


@pytest.mark.asyncio
async def test_agent_stream_endpoint(client, workspace, monkeypatch, coverage_tracker):
    coverage_tracker("POST /api/agent/stream")
    monkeypatch.setattr("app.routers.agent.ensure_ai_configured", lambda: None)
    fake = _scripted([{"content": "Nothing to do.", "tool_calls": []}])
    monkeypatch.setattr(agent_service, "chat_round_with_tools", fake)

    resp = await client.post("/api/agent/stream", json={"task": "say hi", "use_mcp": False})
    assert resp.status_code == 200
    events = [json.loads(line) for line in resp.text.strip().splitlines()]
    assert "agent" in events[0]
    assert events[-1] == {"done": True}


# ── Nothing is destroyed without an explicit yes ────────────
@pytest.mark.asyncio
async def test_no_deletion_command_is_reachable(workspace):
    """There is no delete tool, and the shell cannot substitute for one."""
    for command, args in [
        ("rm", ["-rf", str(workspace)]),
        ("rmdir", [str(workspace)]),
        ("unlink", ["main.py"]),
        ("trash", ["main.py"]),
        ("shred", ["main.py"]),
        ("truncate", ["-s", "0", "main.py"]),
        ("dd", ["if=/dev/zero", "of=main.py"]),
    ]:
        with pytest.raises(ToolError) as exc:
            await agent_tools.call_tool(
                "run_command", {"command": command, "args": args, "cwd": str(workspace)}
            )
        assert "never deletes" in str(exc.value) or "not allowed" in str(exc.value)
    assert (workspace / "main.py").exists()


@pytest.mark.asyncio
async def test_destructive_git_and_build_commands_refused(workspace):
    for command, args in [
        ("git", ["stash"]),
        ("git", ["clean", "-fd"]),
        ("git", ["reset", "--hard"]),
        ("npm", ["ci"]),
        ("make", ["clean"]),
    ]:
        with pytest.raises(ToolError):
            await agent_tools.call_tool(
                "run_command", {"command": command, "args": args, "cwd": str(workspace)}
            )


def test_overwriting_an_existing_file_is_destructive(workspace, tmp_path):
    existing = {"path": str(workspace / "main.py"), "content": "new"}
    fresh = {"path": str(workspace / "brand_new.py"), "content": "new"}
    assert agent_tools.is_destructive("write_file", existing)
    assert not agent_tools.is_destructive("write_file", fresh)
    # Destructive writes ask even inside a trusted workspace.
    assert agent_tools.needs_approval("write_file", existing)
    assert not agent_tools.needs_approval("write_file", fresh)
    # And the prompt says plainly what is lost.
    summary, _ = agent_tools.describe("write_file", existing)
    assert "REPLACE" in summary and "overwritten" in summary


@pytest.mark.asyncio
async def test_agent_cannot_overwrite_without_approval(workspace, monkeypatch):
    original = (workspace / "main.py").read_text()
    fake = _scripted([
        {
            "content": "",
            "tool_calls": [
                {
                    "name": "write_file",
                    "arguments": {"path": str(workspace / "main.py"), "content": "WIPED"},
                }
            ],
        },
        {"content": "I was not allowed.", "tool_calls": []},
    ])
    monkeypatch.setattr(agent_service, "chat_round_with_tools", fake)

    prompted = False
    async for event in agent_service.run_agent("wipe it", use_mcp=False):
        if "approval_required" in event:
            prompted = True
            agent_service.resolve_approval(event["approval_required"]["id"], "deny")

    assert prompted, "overwriting a file inside a workspace must still ask"
    assert (workspace / "main.py").read_text() == original


@pytest.mark.asyncio
async def test_overwrite_is_backed_up_and_restorable(workspace, tmp_path, monkeypatch):
    from app.config import settings
    from app.services import agent_backups

    monkeypatch.setattr(settings, "data_dir", str(tmp_path / "data"))
    target = workspace / "main.py"
    original = target.read_text()

    result = await agent_tools.call_tool(
        "write_file", {"path": str(target), "content": "completely different"}
    )
    assert "Replaced" in result and "backup" in result
    assert target.read_text() == "completely different"

    backups = agent_backups.list_backups()
    assert backups and backups[0]["path"] == str(target)

    agent_backups.restore(backups[0]["id"])
    assert target.read_text() == original


@pytest.mark.asyncio
async def test_edit_is_backed_up_too(workspace, tmp_path, monkeypatch):
    from app.config import settings
    from app.services import agent_backups

    monkeypatch.setattr(settings, "data_dir", str(tmp_path / "data"))
    target = workspace / "main.py"
    original = target.read_text()
    await agent_tools.call_tool(
        "edit_file",
        {"path": str(target), "old_text": "return 'hello'", "new_text": "return 'bye'"},
    )
    assert "bye" in target.read_text()
    backups = agent_backups.list_backups()
    assert backups
    agent_backups.restore(backups[0]["id"])
    assert target.read_text() == original


def test_restore_rejects_unknown_id(tmp_path, monkeypatch):
    from app.config import settings
    from app.services import agent_backups

    monkeypatch.setattr(settings, "data_dir", str(tmp_path / "data"))
    with pytest.raises(agent_backups.RestoreError):
        agent_backups.restore("nope")


@pytest.mark.asyncio
async def test_completed_state_failure_warns_without_claiming_edit_failed(workspace, monkeypatch):
    from pathlib import Path

    from app.services import agent_backups as backups

    target = workspace / "main.py"
    original = target.read_text()
    monkeypatch.setattr(backups, "record_completed_edit", lambda *args: False)
    result = await agent_tools.call_tool(
        "write_file", {"path": str(target), "content": "completed agent edit"}
    )
    assert "Replaced" in result and "post-edit state could not be recorded" in result
    assert "force" in result
    assert target.read_text() == "completed agent edit"
    record = backups.list_backups()[0]
    assert Path(record["backup_path"]).read_text() == original
    with pytest.raises(backups.RestoreConflict):
        backups.restore(record["id"])
