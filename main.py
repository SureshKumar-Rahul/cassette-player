import os
import sys
import argparse
import chromadb
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.prompt import Prompt
from rich.text import Text
from rich.table import Table

from engine.recoder import CassetteRecorder
from engine.player import CassettePlayer
from engine.synthesizer import CassetteSynthesizer

console = Console()

def handle_list_tapes(cassette_dir: Path):
    """Lists all available tapes in the ChromaDB storage."""
    if not cassette_dir.exists():
        console.print("[bold yellow]No cassettes directory found. Tape library is empty.[/bold yellow]")
        return
        
    try:
        client = chromadb.PersistentClient(path=str(cassette_dir))
        collections = client.list_collections()
        
        if not collections:
            console.print("[bold yellow]Tape library is empty.[/bold yellow]")
            return

        table = Table(title="📼 Available Tapes in Library")
        table.add_column("Tape Name", style="cyan", no_wrap=True)
        table.add_column("Total Chunks", justify="right", style="green")

        for collection_name in collections:
            col = client.get_collection(collection_name)
            table.add_row(collection_name, str(col.count()))
            
        console.print(table)
    except Exception as e:
        console.print(f"[bold red]Error reading tape library: {e}[/bold red]")

def handle_inspect_tape(tape_name: str, cassette_dir: Path):
    """Inspects a specific tape to show which files are indexed."""
    if not cassette_dir.exists():
        console.print("[bold red]Cassette directory not found.[/bold red]")
        return

    try:
        client = chromadb.PersistentClient(path=str(cassette_dir))
        collection = client.get_collection(name=tape_name)
        
        # Fetch all metadata to find unique sources
        data = collection.get(include=["metadatas"])
        sources = set()
        if data and "metadatas" in data and data["metadatas"]:
            for meta in data["metadatas"]:
                if meta and "source" in meta:
                    sources.add(meta["source"])
        
        if not sources:
            console.print(f"[bold yellow]Tape '{tape_name}' is empty.[/bold yellow]")
            return

        table = Table(title=f"📄 Indexed Files in '{tape_name}'")
        table.add_column("Source Document", style="magenta")
        
        for source in sorted(sources):
            table.add_row(source)
            
        console.print(table)
        console.print(f"[dim]Total Chunks: {collection.count()}[/dim]")
        
    except ValueError:
        console.print(f"[bold red]Tape '{tape_name}' does not exist.[/bold red]")
    except Exception as e:
        console.print(f"[bold red]Error inspecting tape: {e}[/bold red]")


def main():
    parser = argparse.ArgumentParser(description="📼 Cassette AI: Modular Local RAG System")
    parser.add_argument("--record", action="store_true", help="Record a new cassette from the data directory")
    parser.add_argument("--play", action="store_true", help="Play (chat with) an existing cassette")
    parser.add_argument("--tape", type=str, default="master_tape", help="Name of the cassette tape to use")
    parser.add_argument("--data-dir", type=str, default="raw_data", help="Directory containing raw documents to index")
    
    # Visibility commands
    parser.add_argument("--list", action="store_true", help="List all available tapes in the library")
    parser.add_argument("--inspect", action="store_true", help="Inspect a specific tape to see which files are indexed")

    # Engine configuration arguments
    parser.add_argument("--cloud", action="store_true", help="Use cloud-based Google Gemini for synthesis instead of local Ollama")
    parser.add_argument("--model", type=str, help="Specific model to use (default: llama3 for local, gemini-2.5-flash for cloud)")
    parser.add_argument("--top-k", type=int, default=5, help="Number of context chunks to retrieve and send to the LLM")
    
    args = parser.parse_args()

    base_dir = Path.cwd()
    data_path = base_dir / args.data_dir
    cassette_dir = base_dir / 'cassettes'
    tape_name = args.tape

    # Handle visibility commands first
    if args.list:
        handle_list_tapes(cassette_dir)
        return
    
    if args.inspect:
        handle_inspect_tape(tape_name, cassette_dir)
        return

    console.print(Panel.fit("[bold cyan]📼 Cassette AI Initialized[/bold cyan]", border_style="cyan"))

    # Determine Engine and Model (Privacy-First Default: Local Ollama)
    engine = "gemini" if args.cloud else "ollama"
    default_model = "gemini-2.5-flash" if args.cloud else "llama3"
    model_name = args.model if args.model else default_model

    # Legacy auto-behavior
    is_auto_mode = not args.record and not args.play and not args.list and not args.inspect
    if is_auto_mode:
        args.record = True
        args.play = True

    # 1. Recording Phase (Ingestion)
    if args.record:
        with console.status(f"[bold yellow]Checking documents for tape: '{tape_name}'...[/bold yellow]", spinner="dots"):
            recorder = CassetteRecorder()
            try:
                recorder.record_directory(tape_name, data_path, cassette_dir)
                console.print(f"[bold green]✔ Recording complete![/bold green] Tape '{tape_name}' is ready.")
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

        # Initialize conversational memory
        chat_history = []

        # User loop
        console.print("\n[bold cyan]Chat session started. Type 'exit' to quit.[/bold cyan]")
        while True:
            query = Prompt.ask(f"\n[bold magenta]Ask Cassette AI[/bold magenta] (Tape: [yellow]{tape_name}[/yellow])")
            if query.lower() in ('exit', 'quit'):
                console.print("[dim]Ejecting tape. Goodbye![/dim]")
                break

            try:
                # Step 1: Retrieval (Now includes metadata and uses dynamic top-k)
                results = player.play(query, top_k=args.top_k)
                
                # Step 2: Generation (With conversational memory)
                with console.status(f"[bold blue]Synthesizing answer via {engine.capitalize()}...[/bold blue]", spinner="aesthetic"):
                    answer = synthesizer.generate_answer(query, results, chat_history)
                
                # Render the answer as beautiful Markdown
                console.print(Panel(Markdown(answer), title="[bold green]Cassette AI Response[/bold green]", border_style="green", expand=False))
                
                # Step 3: Update Conversational Memory
                chat_history.append({"role": "user", "content": query})
                chat_history.append({"role": "assistant", "content": answer})
                
            except Exception as e:
                console.print(f"[bold red]✘ Operation failed: {e}[/bold red]")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[dim]Ejecting tape. Goodbye![/dim]")
        sys.exit(0)
