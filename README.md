# mcp-namebridge

Two servers expose `search`. Your agent also has a built-in `search`. Which one did the user approve?

Namebridge builds a lookup table from complete MCP tool listings. It gives the model distinct names and gives your application the original server and tool for each call. It runs locally on Python 3.10+ with no runtime dependencies.

## Try it

From the repository root, run:

```sh
python -m pip install .
mcp-namebridge examples/servers.json --reserve search --routes-only
```

The two search routes in this example are:

| Model sees | Server | Tool |
| --- | --- | --- |
| `docs__search_43cfeb1326241e6f` | docs | search |
| `tickets__search_34300e857dae56b4` | tickets | search |

Drop `--routes-only` to include the translated tool definitions. Use one stable local ID per server. The input maps each ID to a combined `tools/list` result. Collect all pages first.

## Use the same registry for discovery, policy and dispatch

```python
import json
from pathlib import Path
from mcp_namebridge import Registry

servers = json.loads(Path("examples/servers.json").read_text())
registry = Registry(servers, reserved=["search"])
allowed = {("docs", "search")}

visible = [tool for tool in registry.tools()
           if registry.resolve(tool["name"]) in allowed]

def route(model_name):
    identity = registry.resolve(model_name)  # unknown names raise KeyError
    if identity not in allowed:
        raise PermissionError("tool is outside the allowlist")
    return identity

server_id, original_name = route(visible[0]["name"])
assert (server_id, original_name) == ("docs", "search")
```

Pass the original name and validated arguments to the selected MCP client. Keep this registry with the request until dispatch completes. Recheck current permissions before executing. Never fall back to a bare tool name on a lookup failure.

## What happens when a server joins?

| Mode | Unique, valid name | Another server adds the same name |
| --- | --- | --- |
| Default | Qualified from day one | Existing alias stays the same |
| `--preserve` or `preserve=True` | Keeps the original unless reserved | Both are now qualified |

The default keeps aliases stable for a fixed server ID, tool name and length limit. Preserve mode helps existing installations, but names can change or be reassigned across snapshots. Store policy against the original pair, never a reusable alias.

Aliases use ASCII letters, digits, underscores and hyphens. The default limit is 64 characters. Set `--limit` from 24 to 256. A readable prefix and operation share the space before a 16-hex-character SHA-256 suffix derived from the original pair. Any remaining collision fails registry creation. Matching is case-sensitive.

Names are visible to the model. Use public labels for server IDs. The suffix does not authenticate a tool. The library copies metadata without validating or sanitizing the full schema. It does not connect to servers or implement an authorization system.

## Development

Run `python -m unittest discover -s tests -v`. For a bug report, include a minimal synthetic listing and the expected routes. Keep private server names and credentials out of issues.

MIT licensed. Code and examples developed with AI assistance.
