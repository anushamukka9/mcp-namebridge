"""Map MCP tool identities to stable names for a single model-facing namespace."""

import argparse
import json
import re
import sys
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path


def _identity(server, tool):
    return json.dumps([server, tool], ensure_ascii=True, separators=(",", ":")).encode()


def _alias(server, tool, limit):
    suffix = sha256(_identity(server, tool)).hexdigest()[:16]

    # Retain the operation even for long, generated server IDs.
    def clean(s):
        return re.sub(r"[^a-zA-Z0-9_-]", "_", s)

    room = limit - len(suffix) - 3
    prefix = clean(server)[: room // 3]
    return f"{prefix}__{clean(tool)[: room - len(prefix)]}_{suffix}"


class Registry:
    """One discovery snapshot. Resolve calls against the same instance used for export."""

    def __init__(self, servers, *, reserved=(), limit=64, preserve=False):
        if (
            not isinstance(servers, dict)
            or not isinstance(limit, int)
            or not 24 <= limit <= 256
        ):
            raise ValueError("expected a server map and a name limit of 24 to 256")
        if not isinstance(reserved, (tuple, list, set)) or not all(
            isinstance(n, str) for n in reserved
        ):
            raise ValueError("reserved must contain built-in tool names")
        identities = {}
        for server, listing in servers.items():
            if (
                not isinstance(server, str)
                or not server.strip()
                or not isinstance(listing, dict)
            ):
                raise ValueError(
                    "expected a nonempty server ID and a tools/list result"
                )
            if listing.get("nextCursor") is not None or not isinstance(
                listing.get("tools"), list
            ):
                raise ValueError(
                    "combine all tools/list pages before building a registry"
                )
            for spec in listing["tools"]:
                name = spec.get("name") if isinstance(spec, dict) else None
                if not isinstance(name, str) or not name.strip():
                    raise ValueError("tool names must be nonempty strings")
                if not isinstance(spec.get("inputSchema"), dict):
                    raise ValueError("each tool needs an inputSchema object")
                if (server, name) in identities:
                    raise ValueError(f"repeated identity: {(server, name)!r}")
                identities[server, name] = deepcopy(spec)
        counts = Counter(name for _, name in identities)
        occupied = set(reserved)
        self._routes = {}
        self._names = {}
        self._tools = []
        for server, name in sorted(identities):
            keep = (
                preserve
                and counts[name] == 1
                and name not in reserved
                and len(name) <= limit
                and re.fullmatch(r"[a-zA-Z0-9_-]+", name)
            )
            public = name if keep else _alias(server, name, limit)
            if public in occupied:
                raise ValueError(
                    f"alias already in use: {public!r}; change the server ID"
                )
            occupied.add(public)
            self._routes[public] = (server, name)
            self._names[server, name] = public
            self._tools.append({**identities[server, name], "name": public})

    def resolve(self, public):
        """Return (server, original_name). Unknown aliases raise KeyError."""
        return self._routes[public]

    def alias(self, server, name):
        return self._names[server, name]

    def tools(self):
        return deepcopy(self._tools)

    def routes(self):
        return {key: {"server": s, "name": t} for key, (s, t) in self._routes.items()}


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key in JSON input")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--limit", type=int, default=64)
    parser.add_argument("--reserve", action="append", default=[])
    parser.add_argument("--preserve", action="store_true")
    parser.add_argument("--routes-only", action="store_true")
    args = parser.parse_args(argv)
    try:
        data = json.loads(
            args.manifest.read_text(encoding="utf8"), object_pairs_hook=_unique
        )
        reg = Registry(
            data, reserved=args.reserve, limit=args.limit, preserve=args.preserve
        )
        output = {"routes": reg.routes()}
        if not args.routes_only:
            output["tools"] = reg.tools()
        print(json.dumps(output, indent=2, sort_keys=True, allow_nan=False))
    except (OSError, ValueError, RecursionError) as exc:
        print(f"invalid manifest: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
