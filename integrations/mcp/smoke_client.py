"""Run only against the isolated regression desktop launched by test_mcp_bridge."""
import asyncio
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run():
    params = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).with_name("server.py")),
                                                               "--test-session", sys.argv[1]])
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        assert {tool.name for tool in (await client.list_tools()).tools} == {
            "check_alignment", "simulate_beam", "solve_stage", "compare_paths", "get_diagram",
            "get_project", "list_models", "check_project", "propose_changes", "proposal_status"}

        async def call(name, **kwargs):
            reply = await client.call_tool(name, kwargs)
            assert not reply.isError, reply.content
            return reply.structuredContent

        state = await call("get_project")
        assert not state["components"]
        models = {model["symbol"]: model["model_id"] for model in (await call("list_models"))["models"]}
        preview = await call("propose_changes", revision=state["revision"],
                             add=[dict(model_id=models["source"], label="IN", x=0, y=0),
                                  dict(model_id=models["detector"], label="D", x=200, y=0)],
                             connect=[dict(source="IN", target="D", wavelength_nm=532)],
                             place=[dict(component="IN", x_mm=100, y_mm=100),
                                    dict(component="D", x_mm=200, y_mm=100)])
        assert preview["status"] == "pending"
        for _ in range(15):
            status = await call("proposal_status", proposal_id=preview["proposal_id"])
            if status["status"] != "pending":
                break
            await asyncio.sleep(.1)
        assert status["status"] == "applied"
        updated = await call("get_project")
        assert len(updated["components"]) == 2 and updated["beams"][0]["wavelength_nm"] == 532
        assert "issues" in await call("check_project")
        assert "optics" in await call("check_alignment")
        visits = [updated["beams"][0][k] for k in ("source", "target")]
        assert (await call("compare_paths", visits=visits))["path"]["geometric_mm"] > 0
        for view in ("layout", "schematic"):
            png = await client.call_tool("get_diagram", {"view": view})
            assert png.content[0].type == "image", png.content[0].type
        stale = await client.call_tool("propose_changes", dict(revision=state["revision"], place=[]))
        assert stale.isError


if __name__ == "__main__":
    asyncio.run(run())
