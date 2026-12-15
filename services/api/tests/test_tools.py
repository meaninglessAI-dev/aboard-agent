"""Tests for the provider-agnostic tool registry (issue #6)."""
import os
import unittest
from unittest.mock import patch

from aboard.core import ApprovalRequired
from aboard.core import tools as tool_registry


class ToolRegistryTests(unittest.TestCase):
    def test_schemas_are_neutral_json_schema(self) -> None:
        schemas = tool_registry.tool_schemas()
        names = {schema["name"] for schema in schemas}
        self.assertEqual(names, {
            "calendar.list_today", "calendar.search",
            "gmail.search", "gmail.read_thread",
        })
        for schema in schemas:
            self.assertEqual(schema["parameters"]["type"], "object")
            self.assertFalse(schema["requires_approval"])

    def test_unknown_tool_and_bad_arguments(self) -> None:
        with self.assertRaises(tool_registry.ToolError):
            tool_registry.call_tool("nope.nope")
        with self.assertRaises(tool_registry.ToolError):
            tool_registry.call_tool("gmail.search", {})
        with self.assertRaises(tool_registry.ToolError):
            tool_registry.call_tool("gmail.search",
                                    {"query": "x", "bogus": 1})

    def test_approval_gate(self) -> None:
        gated = tool_registry.Tool(
            name="test.write", description="write", parameters={"type": "object"},
            handler=lambda: "done", requires_approval=True)
        with patch.dict(tool_registry.TOOLS, {"test.write": gated}):
            with self.assertRaises(ApprovalRequired):
                tool_registry.call_tool("test.write")
            self.assertEqual(
                tool_registry.call_tool("test.write", pre_approved=True), "done")

    def test_demo_mode_tools(self) -> None:
        with patch.dict(os.environ, {"ABOARD_DEMO_DATA": "1"}):
            today = tool_registry.call_tool("calendar.list_today")
            self.assertEqual(today["status"], "demo")
            self.assertTrue(today["events"])
            found = tool_registry.call_tool(
                "calendar.search", {"query": "standup"})
            self.assertEqual(len(found["events"]), 1)
            mail = tool_registry.call_tool("gmail.search", {"query": "invoice"})
            self.assertEqual(len(mail["messages"]), 1)
            thread = tool_registry.call_tool(
                "gmail.read_thread",
                {"thread_id": mail["messages"][0]["thread_id"]})
            self.assertIn("Demo body", thread["messages"][0]["body"])


if __name__ == "__main__":
    unittest.main()
