import os
import sys
import argparse
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.prompt import Prompt
from rich.text import Text

from engine.recoder import CassetteRecorder
from engine.player import CassettePlayer
from engine.synthesizer import CassetteSynthesizer

console = Console()

def main():
    parser = argparse.ArgumentParser(description="📼 Cassette AI: Modular Local RAG System")
    parser.add_argument("--record", action="store_true", help="Record a new cassette from the data directory")
    parser.add_argument("--play", action="store_true", help="Play (chat with) an existing cassette")
    parser.add_argument("--tape", type=str, default="master_tape", help="Name of the cassette tape to use")
    parser.add_argument("--data-dir", type=str, default="raw_data", help="Directory containing raw documents to index")
    
    # Engine configuration arguments
    parser.add_argument("--local", action="store_true", help="Use local Ollama for synthesis (100% air-gapped)")
    parser.add_argument("--model", type=str, help="Specific model to use (default: gemini-2.5-flash or llama3 for local)")
    
    args = parser.parse_args()

    console.print(Panel.fit("[bold cyan]📼 Cassette AI Initialized[/bold cyan]", border_style="cyan"))
    
    base_dir = Path.cwd()
    data_path = base_dir / args.data_dir
    cassette_dir = base_dir / 'cassettes'
    tape_name = args.tape

    # Determine Engine and Model
    engine = "ollama" if args.local else "gemini"
    default_model = "llama3" if args.local else "gemini-2.5-flash"
    model_name = args.model if args.model else default_model

    # Legacy auto-behavior
    is_auto_mode = not args.record and not args.play
    if is_auto_mode:
        args.record = True
        args.play = True

    # 1. Recording Phase (Ingestion)
    if args.record:
        with console.status(f"[bold yellow]Checking documents for tape: '{tape_name}'...[/bold yellow]", spinner="dots"):
            recorder = CassetteRecorder()
            try:
                # Load existing tape if it exists to prevent duplicate indexing
                recorder.load_tape(tape_name, cassette_dir)
                recorder.record_directory(data_path)
                
                # Only save if new chunks were actually processed
                if recorder.chunks:
                    recorder.save_cassette(tape_name, cassette_dir)
                    console.print(f"[bold green]✔ Recording complete![/bold green] Tape '{tape_name}' updated.")
                else:
                    console.print(f"[dim]Cassette '{tape_name}' is already up-to-date. Skipping write.[/dim]")
            except Exception as e:
                console.print(f"[bold red]✘ Recording failed: {e}[/bold red]")
                if not is_auto_mode:
                    return

    # 2. Playback Phase (Retrieval & Synthesis)
    if args.play:
        player = CassettePlayer()
        try:
            player.insert_cassette(tape_name, cassette_dir)
            console.print(f"[bold green]✔ Loaded '{tape_name}' into Player.[/bold green]")
        except Exception as e:
            console.print(Panel(f"[bold red]Failed to insert cassette:[/bold red] {e}\n\nHint: Try running with [bold]--record[/bold] to create it first.", border_style="red"))
            return
        
        # Initialize the synthesizer with the chosen engine
        with console.status(f"[bold blue]Warming up {engine.capitalize()} engine...[/bold blue]"):
            synthesizer = CassetteSynthesizer(engine=engine, model_name=model_name)

        # User loop
        console.print("\n[bold cyan]Chat session started. Type 'exit' to quit.[/bold cyan]")
        while True:
            query = Prompt.ask(f"\n[bold magenta]Ask Cassette AI[/bold magenta] (Tape: [yellow]{tape_name}[/yellow])")
            if query.lower() in ('exit', 'quit'):
                console.print("[dim]Ejecting tape. Goodbye![/dim]")
                break

            try:
                # Step 1: Retrieval (Now includes metadata)
                results = player.play(query, top_k=3)
                
                # Step 2: Generation
                with console.status(f"[bold blue]Synthesizing answer via {engine.capitalize()}...[/bold blue]", spinner="aesthetic"):
                    answer = synthesizer.generate_answer(query, results)
                
                # Render the answer as beautiful Markdown
                console.print(Panel(Markdown(answer), title="[bold green]Cassette AI Response[/bold green]", border_style="green", expand=False))
            except Exception as e:
                console.print(f"[bold red]✘ Operation failed: {e}[/bold red]")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[dim]Ejecting tape. Goodbye![/dim]")
        sys.exit(0)
