import typer
import uvicorn

app = typer.Typer(no_args_is_help=True)


@app.command()
def serve(port: int = 8044, host: str = '127.0.0.1'):
    """Start the local Prompt Ledger workbench."""
    uvicorn.run('prompt_ledger.iface.web:create_app', factory=True, host=host, port=port)


@app.command()
def doctor():
    """Show the local startup contract; does not call a model."""
    typer.echo('Prompt Ledger · localhost port 8044 · configure BYOK in /app/settings/ai')
