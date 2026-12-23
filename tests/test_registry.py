import json
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp_namebridge import Registry, main


def listing(*names):
    return {"tools": [{"name": n, "inputSchema": {"type": "object"}} for n in names]}


class Names(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path("examples/servers.json").read_text())
        self.reg = Registry(self.data)

    def test_roundtrip(self):
        for s, row in self.data.items():
            for t in row["tools"]:
                self.assertEqual(
                    self.reg.resolve(self.reg.alias(s, t["name"])), (s, t["name"])
                )

    def test_stable_across_order_and_growth(self):
        base = Registry({"docs": listing("search")})
        self.assertEqual(base.alias("docs", "search"), self.reg.alias("docs", "search"))
        self.assertEqual(
            self.reg.tools(), Registry(dict(reversed(self.data.items()))).tools()
        )

    def test_preserve(self):
        reg = Registry(self.data, preserve=True)
        self.assertEqual(reg.resolve("help"), ("tickets", "help"))
        for name in ["search", "issue.open", "missing"]:
            with self.assertRaises(KeyError):
                reg.resolve(name)

    def test_builtin(self):
        reg = Registry(self.data, reserved=["help"], preserve=True)
        self.assertNotIn("help", reg.routes())

    def test_collision_refused(self):
        with patch("mcp_namebridge._alias", return_value="same"):
            with self.assertRaises(ValueError):
                Registry(self.data)

    def test_duplicate_and_pagination(self):
        for listing_data in (listing("x", "x"), dict(listing("x"), nextCursor="more")):
            with self.assertRaises(ValueError):
                Registry({"s": listing_data})

    def test_copy(self):
        self.data["docs"]["tools"][0].clear()
        self.reg.tools()[0]["inputSchema"].clear()
        self.assertEqual(self.reg.tools()[0]["inputSchema"]["required"], ["q"])

    def test_long_and_lossy(self):
        for limit in (24, 32, 64):
            names = ["a.b", "a_b", "a b", "Å", "x" * 512, "x" * 511 + "z"]
            reg = Registry({"s" * 100: listing(*names)}, limit=limit)
            self.assertEqual(len(reg.routes()), len(names))
            for alias in reg.routes():
                self.assertRegex(alias, r"^[a-zA-Z0-9_-]+$")
                self.assertLessEqual(len(alias), limit)

    def test_cli(self):
        with patch("builtins.print") as output:
            self.assertEqual(main(["examples/servers.json", "--routes-only"]), 0)
            self.assertEqual(
                json.loads(output.call_args.args[0]), {"routes": self.reg.routes()}
            )

    def test_preserved_identity_cannot_overwrite_alias(self):
        alias = self.reg.alias("tickets", "issue.open")
        with self.assertRaises(ValueError):
            Registry({"tickets": listing("issue.open", alias)}, preserve=True)

    def test_export_dispatch_and_policy(self):
        reg = Registry(self.data, preserve=True, reserved=["help"])
        allow = {("docs", "search")}
        visible = [
            spec["name"] for spec in reg.tools() if reg.resolve(spec["name"]) in allow
        ]
        self.assertEqual(visible, [reg.alias("docs", "search")])
        self.assertNotIn(reg.alias("tickets", "search"), visible)
        self.assertEqual(reg.resolve(visible[0]), ("docs", "search"))

    def test_missing_schema(self):
        with self.assertRaises(ValueError):
            Registry({"s": {"tools": [{"name": "search"}]}})
