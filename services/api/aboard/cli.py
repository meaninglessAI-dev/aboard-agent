"""The `aboard` CLI: setup and administration for Aboard Agent."""
import typer

from aboard import __version__
from aboard.channels import CHANNELS
from aboard.providers import KNOWN_PROVIDERS
from aboard.scheduler import DEFAULT_JOBS

app = typer.Typer(help="Aboard Agent — get your life aboard.")
jobs_app = typer.Typer(help="Manage scheduled jobs.")
app.add_typer(jobs_app, name="jobs")


@app.command()
def init() -> None:
    """First-time setup: choose an AI provider and store your API key."""
    typer.echo("Welcome aboard. Choose a provider: " + ", ".join(KNOWN_PROVIDERS))
    typer.echo("(Interactive setup lands in v0.1.x — see docs/roadmap.md)")


@app.command()
def run() -> None:
    """Start the always-on daemon (core + scheduler + channels + API)."""
    typer.echo("Starting Aboard daemon… (skeleton — see docs/architecture.md)")


@app.command()
def chat() -> None:
    """Talk to your agent in the terminal."""
    typer.echo("Aboard chat is coming with the local agent loop (v0.2).")


@jobs_app.command("list")
def jobs_list() -> None:
    """List scheduled jobs."""
    for job in DEFAULT_JOBS:
        state = "enabled" if job.enabled else "disabled"
        typer.echo(f"{job.name:20s} {job.schedule:15s} {state:8s} {job.task}")


@app.command()
def doctor() -> None:
    """Check config, providers, connectors, and channels."""
    typer.echo(f"Aboard Agent {__version__}")
    typer.echo("Providers: " + ", ".join(KNOWN_PROVIDERS))
    typer.echo("Channels:  " + ", ".join(CHANNELS))
    typer.echo(f"Jobs:      {len(DEFAULT_JOBS)} default jobs")


if __name__ == "__main__":
    app()
