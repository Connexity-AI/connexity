import pytest
from connexity_mcp_server.app import build_application
from connexity_mcp_server.config import Settings
from connexity_mcp_server.guides import GUIDES


def _server():
    settings = Settings(
        mcp_public_base_url="https://mcp.example.com",
        mcp_oauth_issuer_url="https://tenant.example.com",
    )
    return build_application(settings).state.mcp_server


@pytest.mark.asyncio
async def test_server_lists_only_the_workspace_tools() -> None:
    tools = await _server().list_tools()

    assert sorted(tool.name for tool in tools) == [
        "add_agents",
        "answer_clarifications",
        "archive_issue",
        "connect_voice_platform",
        "create_workspace",
        "get_agent",
        "get_call",
        "get_dashboard",
        "get_issue",
        "get_next_task",
        "get_readiness",
        "get_spec",
        "get_test_runs",
        "get_usage",
        "invite_people",
        "list_agents",
        "list_alerts",
        "list_calls",
        "list_categories",
        "list_clarifications",
        "list_destinations",
        "list_issues",
        "list_people",
        "list_scenarios",
        "list_tasks",
        "list_workspaces",
        "mark_critical_rules",
        "mark_false_positives",
        "mark_issue_fixed",
        "move_task",
        "mute_issue",
        "prepare_workspace_deletion",
        "raise_clarifications",
        "read_calls",
        "remove_person",
        "run_scenarios",
        "scan_calls",
        "send_feedback",
        "send_test_message",
        "unarchive_issue",
        "undo_mark_false_positives",
        "update_person",
        "write_alert",
        "write_scenario_set",
        "write_scenarios",
        "write_spec",
    ]
    list_agents = next(tool for tool in tools if tool.name == "list_agents")
    assert list_agents.inputSchema["required"] == ["workspace_id"]


def test_server_sends_connect_instructions() -> None:
    instructions = _server().instructions

    assert instructions is not None
    assert "list_workspaces" in instructions
    assert "workspace_id" in instructions
    assert "raise_clarifications" in instructions
    assert "get_next_task" in instructions


@pytest.mark.asyncio
async def test_every_guide_is_served_as_a_resource() -> None:
    server = _server()

    resources = await server.list_resources()

    assert sorted(str(r.uri) for r in resources) == sorted(
        f"connexity://guides/{name}" for name in GUIDES
    )
    for name in GUIDES:
        contents = list(await server.read_resource(f"connexity://guides/{name}"))
        assert contents[0].content.startswith("# ")
        assert contents[0].mime_type == "text/markdown"


@pytest.mark.asyncio
async def test_tools_say_whether_they_change_anything() -> None:
    tools = {tool.name: tool.annotations for tool in await _server().list_tools()}

    for name in ("list_workspaces", "get_call", "list_agents", "list_calls", "list_categories", "list_issues", "get_issue", "get_readiness", "get_spec", "get_agent", "list_clarifications"):
        assert tools[name] is not None
        assert tools[name].readOnlyHint is True
        assert tools[name].openWorldHint is False
    assert tools["create_workspace"] is not None
    assert tools["create_workspace"].readOnlyHint is False
    assert tools["create_workspace"].destructiveHint is False
    assert tools["connect_voice_platform"] is not None
    assert tools["connect_voice_platform"].readOnlyHint is False
    assert tools["connect_voice_platform"].destructiveHint is False
    assert tools["scan_calls"] is not None
    assert tools["scan_calls"].readOnlyHint is False
    assert tools["scan_calls"].destructiveHint is False
    assert tools["scan_calls"].idempotentHint is True
    assert tools["write_spec"] is not None
    assert tools["write_spec"].readOnlyHint is False
    assert tools["write_spec"].destructiveHint is False
    assert tools["raise_clarifications"] is not None
    assert tools["raise_clarifications"].readOnlyHint is False
    assert tools["raise_clarifications"].destructiveHint is False
    for name in (
        "archive_issue",
        "unarchive_issue",
        "answer_clarifications",
        "mark_false_positives",
        "undo_mark_false_positives",
    ):
        assert tools[name] is not None
        assert tools[name].readOnlyHint is False
        assert tools[name].destructiveHint is False
        assert tools[name].openWorldHint is False


def test_every_guide_file_is_served_or_waiting_for_its_tools() -> None:
    from importlib import resources

    from connexity_mcp_server.guides import NOT_YET_SERVED

    files = {
        path.name.removesuffix(".md")
        for path in resources.files("connexity_mcp_server").joinpath("guides").iterdir()
        if path.name.endswith(".md")
    }
    assert files == set(GUIDES) | NOT_YET_SERVED
    assert not set(GUIDES) & NOT_YET_SERVED


def test_the_approval_pages_are_not_proxied_any_more() -> None:
    """A person approves an assistant in the web app; only `/oauth/authorize` is left."""
    settings = Settings(
        mcp_public_base_url="https://mcp.example.com",
        mcp_oauth_issuer_url="https://tenant.example.com",
    )
    paths = {
        getattr(route, "path", "") for route in build_application(settings).routes
    }

    assert "/oauth/authorize" in paths
    assert not {p for p in paths if p.startswith("/oauth/authorize/")}
