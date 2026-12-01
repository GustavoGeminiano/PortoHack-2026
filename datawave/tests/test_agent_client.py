"""Unit tests for the DataWave Agent client (FakeAgent and JSON parsing)."""
import json

from datawave.agent_client import AgentClient, AgentRefusalError, FakeAgent
from datawave.schemas import AttributeSuggestion, ExtractedOperation, NCMMarket


def test_fake_agent_ask_operation():
    client = FakeAgent()
    op = client.ask_json("Analyze the Bill of Lading and Invoice", ExtractedOperation)
    assert isinstance(op, ExtractedOperation)
    assert op.ncm == "8481.80.95"
    assert op.container_count >= 1
    assert len(op.discrepancies) > 0


def test_fake_agent_ask_market():
    client = FakeAgent()
    market = client.ask_json("Query NCMMarket data for Santos", NCMMarket)
    assert isinstance(market, NCMMarket)
    assert market.ncm == "8481.80.95"
    assert "Germany" in market.top_origins


def test_fake_agent_ask_attributes():
    client = FakeAgent()
    suggestion = client.ask_json("Suggest attributes for this NCM", AttributeSuggestion)
    assert isinstance(suggestion, AttributeSuggestion)
    assert "ATT_14200" in suggestion.suggestions


class MockFencedAgent(AgentClient):
    """Simulates an agent that wraps the response in markdown code fences."""
    def ask_agent(self, message, attachments=None, conversation_id=None):
        payload = {
            "ncm": "8481.80.95",
            "description": "Item with markdown",
            "batch_value_usd": 10000.0,
            "container_count": 1,
        }
        return f"```json\n{json.dumps(payload)}\n```"


def test_strip_markdown_fences():
    client = MockFencedAgent()
    op = client.ask_json("Send operation", ExtractedOperation)
    assert op.description == "Item with markdown"
    assert op.batch_value_usd == 10000.0


class MockRefusalAgent(AgentClient):
    """Simulates triggering the Logcomex guardrail."""
    def ask_agent(self, message, attachments=None, conversation_id=None):
        return "I cannot answer that question. Please check trust.logcomex.ai for more details."


def test_guardrail_refusal_handling():
    client = MockRefusalAgent()
    refused = False
    try:
        client.ask_json("Blocked question", ExtractedOperation)
    except AgentRefusalError:
        refused = True
    assert refused, "Should raise AgentRefusalError"


class MockRetryAgent(AgentClient):
    """Simulates an invalid response on the first attempt and corrected on retry."""
    def __init__(self):
        self.attempts = 0

    def ask_agent(self, message, attachments=None, conversation_id=None):
        self.attempts += 1
        if self.attempts == 1:
            return "invalid text that is not json"
        return json.dumps({
            "ncm": "8481.80.95",
            "description": "Fixed on retry",
            "batch_value_usd": 25000.0,
            "container_count": 1,
        })


def test_retry_with_correction():
    client = MockRetryAgent()
    op = client.ask_json("Send operation", ExtractedOperation, max_retries=2)
    assert client.attempts == 2
    assert op.description == "Fixed on retry"


def test_fake_agent_resolve_fixture_u1_wine_market():
    """Validates that FakeAgent resolves the recorded wine market fixture (NCM 2204.21.00)."""
    client = FakeAgent()
    market = client.ask_json("Wine market query NCM 2204.21.00 at Port of Santos", NCMMarket)
    assert market.ncm == "2204.21.00"
    assert "Portugal" in market.top_origins
    assert "Chile" in market.top_origins
    assert market.arrival_to_clearance_days["green_channel"] == 2.8


def test_fake_agent_resolve_fixture_u2_document_check():
    """Validates that FakeAgent resolves the technical document review fixture (NCM 2905.11.00)."""
    client = FakeAgent()
    op = client.ask_json("Run technical document review for import", ExtractedOperation)
    assert op.ncm == "2905.11.00"
    assert op.container_count == 1
    assert any("22,400 kg" in d for d in op.discrepancies)


def test_fake_agent_resolve_fixture_u3_duimp_attributes():
    """Validates that FakeAgent resolves the DUIMP Catalog attribute suggestion fixture."""
    client = FakeAgent()
    suggestion = client.ask_json("DUIMP Catalog regulatory attribute suggestion for Casal Branco Wine", AttributeSuggestion)
    assert suggestion.suggestions.get("ATT_14200") == "07"
    assert "ATT_14186" in suggestion.uncertain


def test_fake_agent_resolve_fixture_u4_executive_justification():
    """Validates that FakeAgent resolves the formal executive opinion fixture."""
    client = FakeAgent()
    resp_text = client.ask_agent("Present the technical justification for the customs broker")
    resp_json = json.loads(resp_text)
    assert resp_json.get("recommended_decision") == "DRY_PORT"
    assert "6,425" in str(resp_json) or "6425" in str(resp_json)


def test_logcomex_mcp_agent_with_caller():
    """Validates synchronous invocation with a custom mcp_caller."""
    from datawave.agent_client import LogcomexMCPAgent

    def mock_mcp(tool_name, arguments, timeout):
        assert tool_name == "chat_with_agent"
        assert arguments["agent_id"] == "c2322f9c-41e2-4bf8-8fe5-3bd93f4063d4"
        return "Mocked agent response via MCP."

    client = LogcomexMCPAgent(mcp_caller=mock_mcp)
    resp = client.ask_agent("Hello agent")
    assert resp == "Mocked agent response via MCP."


def test_logcomex_mcp_agent_async_polling():
    """Validates async response resolution with task_id and get_task_status."""
    from datawave.agent_client import LogcomexMCPAgent

    calls = []

    def mock_mcp_async(tool_name, arguments, timeout):
        calls.append(tool_name)
        if tool_name == "chat_with_agent":
            return 'Response is taking longer than the synchronous limit (18s). Use get_task_status with task_id="task-12345" to retrieve the result.'
        elif tool_name == "get_task_status":
            assert arguments["task_id"] == "task-12345"
            return "Technical opinion completed successfully."
        return ""

    client = LogcomexMCPAgent(mcp_caller=mock_mcp_async, timeout_seconds=10)
    resp = client.ask_agent("Generate long opinion", poll_interval=0.01)
    assert resp == "Technical opinion completed successfully."
    assert "chat_with_agent" in calls
    assert "get_task_status" in calls


if __name__ == "__main__":
    test_fake_agent_ask_operation()
    test_fake_agent_ask_market()
    test_fake_agent_ask_attributes()
    test_strip_markdown_fences()
    test_guardrail_refusal_handling()
    test_retry_with_correction()
    test_fake_agent_resolve_fixture_u1_wine_market()
    test_fake_agent_resolve_fixture_u2_document_check()
    test_fake_agent_resolve_fixture_u3_duimp_attributes()
    test_fake_agent_resolve_fixture_u4_executive_justification()
    test_logcomex_mcp_agent_with_caller()
    test_logcomex_mcp_agent_async_polling()
    print("test_agent_client: all tests passed successfully.")
