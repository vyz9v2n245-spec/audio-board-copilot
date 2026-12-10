from pathlib import Path

from audioboard_copilot.mcp_server import handle_request

FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def test_mcp_initialize() -> None:
    response = handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    )
    assert response is not None
    result = response["result"]
    assert result["protocolVersion"] == "2024-11-05"
    assert result["serverInfo"]["name"] == "audioboard-copilot"


def test_mcp_initialized_notification_has_no_response() -> None:
    assert (
        handle_request(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}
        )
        is None
    )


def test_mcp_tools_list() -> None:
    response = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert response is not None
    names = {tool["name"] for tool in response["result"]["tools"]}
    assert {"check_project", "project_summary", "bom", "drc_check"} <= names


def test_mcp_check_project_returns_fix_plan() -> None:
    response = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "check_project",
                "arguments": {"path": str(FIXTURE)},
            },
        }
    )
    assert response is not None
    result = response["result"]
    assert result["isError"] is False
    text = result["content"][0]["text"]
    assert '"P02"' in text
    assert '"fix_plan"' in text


def test_mcp_unknown_tool_returns_error() -> None:
    response = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "nope", "arguments": {}},
        }
    )
    assert response is not None
    assert response["error"]["code"] == -32602


def test_mcp_bad_path_returns_tool_error() -> None:
    response = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "project_summary",
                "arguments": {"path": "definitely-not-exists"},
            },
        }
    )
    assert response is not None
    assert response["result"]["isError"] is True
