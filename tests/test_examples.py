"""The bundled Shenzhen model starts as an MCP server and answers a matched comparison."""

import asyncio
from pathlib import Path

from fastmcp import Client

from system2planner.server import create_server

HOU = Path(__file__).resolve().parents[1] / "examples" / "hou2023-shenzhen-co2"


async def _session():
    async with Client(create_server(HOU)) as client:
        tools = {tool.name for tool in await client.list_tools()}
        description = (await client.call_tool("describe_model", {})).data
        comparison = (await client.call_tool("compare_scenarios", {
            "policy": {"fuel_tax": 0.3}, "outputs": ["total_co2_emissions"],
            "times": [2035]})).data
        paper_run = (await client.call_tool("reproduce_experiment", {
            "experiment_id": "dd", "outputs": ["total_co2_emissions"], "times": [2035]})).data
        refused = False
        try:
            await client.call_tool("run_scenario", {"overrides": {"total_co2_emissions": 0}})
        except Exception:   # an outcome is not an input a planner may set
            refused = True
        return tools, description, comparison, paper_run, refused


def test_hou_server():
    tools, description, comparison, paper_run, refused = asyncio.run(_session())
    assert {"describe_model", "run_scenario", "compare_scenarios", "reproduce_experiment",
            "fidelity_report", "list_variables"} <= tools
    assert description["fidelity"]["verdict"] == "accept"
    assert comparison["difference"]["total_co2_emissions"][0] < 0   # fuel tax lowers CO2
    assert paper_run["total_co2_emissions"][0] > 0
    assert refused
