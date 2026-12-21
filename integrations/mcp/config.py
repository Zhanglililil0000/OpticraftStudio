"""Print a client configuration for this checkout. Do not modify user settings."""
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    command = str(Path(sys.executable).absolute())
    args = [str(Path(__file__).resolve().with_name("server.py"))]
    if "--toml" in sys.argv:
        print("[mcp_servers.opticraft]")
        print("command =", json.dumps(command, ensure_ascii=False))
        print("args =", json.dumps(args, ensure_ascii=False))
    else:
        print(json.dumps({"mcpServers": {"opticraft": {"command": command, "args": args}}},
                         indent=2, ensure_ascii=False))
