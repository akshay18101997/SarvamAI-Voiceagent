"""Run Lakshmi: uv run -m agent dev."""

from livekit.agents import cli

from agent.main import server

if __name__ == "__main__":
    cli.run_app(server)
