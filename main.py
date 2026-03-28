import os
import sys
import argparse
import chromadb
from pathlib import Path
from collections import Counter
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.prompt import Prompt
from rich.table import Table

from engine.recoder import CassetteRecorder
from engine.player import CassettePlayer
from engine.synthesizer import CassetteSynthesizer

console = Console()

def handle_list_tapes(cassette_dir: Path):
    """Lists all available tapes inside the Unified Omni-Collection."""
    if not cassette_dir.exists():
        console.print("[bold yellow]No cassettes directory found. Tape library is empty.[/bold yellow]")
        return
        
    try:
        # Disable telemetry explicitly before ChromaDB boots
        os.environ["ANONYMIZED_TELEMETRY"] = "False"
        client = chromadb.PersistentClient(path=str(cassette_dir))
        
        try:
            collection = client.get_collection("cassette_master")
        except Exception:
            console.print("[bold yellow]Tape library is empty.[/bold yellow]")
            return

        data = collection.get(include=["metadatas"])
        if not data or not data.get("metadatas"):
            console.print("[bold yellow]Tape library is empty.[/bold yellow]")
            return
            
        tape_counts = Counter()
        for meta in data["metadatas"]:
            if meta and "tape" in meta:
                tape_counts[meta["tape"]] += 1
                
        if not tape_counts:
            console.print("[bold yellow]No valid tapes found in library.[/bold yellow]")
            return

        table = Table(title="📼 Available Tapes in Omni-Library")
        table.add_column("Tape Name", style="cyan", no_wrap=True)
        table.add_column("Total Chunks", justify="right", style="green")

        for tape_name, count in sorted(tape_counts.items()):
            table.add_row(tape_name, str(count))
            
        console.print(table)
    except Exception as e:
        console.print(f"[bold red]Error reading tape library: {e}[/bold red]")

def handle_inspect_tape(tape_name: str, cassette_dir: Path):
    """Inspects a specific tape to show which files are indexed inside it."""
    if not cassette_dir.exists():
        console.print("[bold red]Cassette directory not found.[/bold red]")
        return

    try:
        os.environ["ANONYMIZED_TELEMETRY"] = "False"
        client = chromadb.PersistentClient(path=str(cassette_dir))
        collection = client.get_collection(name="cassette_master")
        
        data = collection.get(where={"tape": tape_name}, include=["metadatas"])
        sources = set()
        
        if data and "metadatas" in data and data["metadatas"]:
            for meta in data["metadatas"]:
                if meta and "source" in meta:
                    sources.add(meta["source"])
        
        if not sources:
            console.print(f"[bold yellow]Tape '{tape_name}' is empty or does not exist.[/bold yellow]")
            return

        table = Table(title=f"📄 Indexed Files in '{tape_name}'")
        table.add_column("Source Document", style="magenta")
        
        for source in sorted(sources):
            table.add_row(source)
            
        console.print(table)
        console.print(f"[dim]Total Chunks in Tape: {len(data['metadatas'])}[/dim]")
        
    except ValueError:
        console.print(f"[bold red]Omni-Collection does not exist yet.[/bold red]")
    except Exception as e:
        console.print(f"[bold red]Error inspecting tape: {e}[/bold red]")


def main():
    parser = argparse.ArgumentParser(description="📼 Cassette AI: Modular Local RAG System (V3 Omni-Engine)")
    parser.add_argument("--record", action="store_true", help="Record a new cassette from the data directory")
    parser.add_argument("--play", action="store_true", help="Play (chat with) an existing cassette")
    parser.add_argument("--tape", type=str, default="master_tape", help="Name of the cassette tape to use")
    parser.add_argument("--data-dir", type=str, default="raw_data", help="Directory containing raw documents to index")
    
    # Advanced Retrieval
    parser.add_argument("--omni", action="store_true", help="Omni-Search: Search across ALL tapes simultaneously")
    parser.add_argument("--top-k", type=int, default=5, help="Number of context chunks to retrieve and send to the LLM")
    parser.add_argument("--max-tokens", type=int, default=8192, help="Maximum prompt token window (default 8192)")
    parser.add_argument("--chunk-size", type=int, default=1000, help="Chunk size for document parsing")
    parser.add_argument("--chunk-overlap", type=int, default=100, help="Chunk overlap for document parsing")

    # Visibility commands
    parser.add_argument("--list", action="store_true", help="List all available tapes in the library")
    parser.add_argument("--inspect", action="store_true", help="Inspect a specific tape to see which files are indexed")

    # Universal Engine configuration arguments
    parser.add_argument("--provider", type=str, default="ollama", help="Provider (ollama, openai, anthropic, groq, gemini) [Default: ollama]")
    parser.add_argument("--model", type=str, help="Specific model to use (defaults depend on provider)")
    parser.add_argument("--api-base", type=str, help="Custom API Base URL (e.g., https://api.groq.com/openai/v1)")
    
    args = parser.parse_args()

    # Disable ChromaDB Telemetry explicitly to guarantee privacy
    os.environ["ANONYMIZED_TELEMETRY"] = "False"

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

    provider = args.provider.lower()
    
    # Set default models if none is provided
    model_name = args.model
    if not model_name:
        if provider == "ollama":
            model_name = "llama3"
        elif provider == "gemini":
            model_name = "gemini-2.5-flash"
        elif provider == "groq":
            model_name = "llama3-8b-8192"
        elif provider == "anthropic":
            model_name = "claude-3-haiku-20240307"
        else:
            model_name = "gpt-4o-mini"
    
    # Set default API bases if none is provided
    api_base = args.api_base
    if not api_base:
        if provider == "ollama":
            api_base = "http://localhost:11434/v1"
        elif provider == "groq":
            api_base = "https://api.groq.com/openai/v1"
        elif provider == "gemini":
            api_base = "https://generativelanguage.googleapis.com/v1beta/openai/"
        # OpenAI and Anthropic SDKs will use their default base URLs natively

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
            
            if args.omni:
                console.print(f"[bold magenta]🌍 Omni-Search Enabled![/bold magenta] Searching across ALL tapes.")
            else:
                console.print(f"[bold green]✔ Loaded '{tape_name}' into Player.[/bold green]")
        except Exception as e:
            console.print(Panel(f"[bold red]Failed to load unified database:[/bold red] {e}\n\nHint: Try running with [bold]--record[/bold] to create it first.", border_style="red"))
            return
        
        # Initialize the synthesizer with the chosen provider
        with console.status(f"[bold blue]Warming up {provider.capitalize()} engine...[/bold blue]"):
            synthesizer = CassetteSynthesizer(provider=provider, model_name=args.model, api_base=api_base)

        chat_history = []

        # User loop
        console.print(f"\n[bold cyan]Chat session started via {provider.capitalize()} ({args.model}). Type 'exit' to quit.[/bold cyan]")
        while True:
            target_str = "[magenta]Omni-Search[/magenta]" if args.omni else f"[yellow]{tape_name}[/yellow]"
            query = Prompt.ask(f"\n[bold magenta]Ask Cassette AI[/bold magenta] (Tape: {target_str})")
            if query.lower() in ('exit', 'quit'):
                console.print("[dim]Ejecting tape. Goodbye![/dim]")
                break

            try:
                # Step 1: Conversational Query Rewriting
                search_query = query
                if chat_history:
                    with console.status(f"[bold blue]Rewriting query for context...[/bold blue]", spinner="aesthetic"):
                        search_query = synthesizer.rewrite_query(query, chat_history)
                        if search_query != query:
                            console.print(f"[dim]Search Query: {search_query}[/dim]")

                # Step 2: Retrieval (Now includes Omni-Search and Re-Ranking)
                results = player.play(search_query, top_k=args.top_k, omni=args.omni)
                
                # Step 3: Generation (With conversational memory and dynamic token limits)
                with console.status(f"[bold blue]Synthesizing answer...[/bold blue]", spinner="aesthetic"):
                    answer = synthesizer.generate_answer(query, results, chat_history, max_tokens=args.max_tokens)
                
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
