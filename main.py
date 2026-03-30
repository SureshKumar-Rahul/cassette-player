import os
import sys
import argparse
import logging
from pathlib import Path
from collections import Counter

from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.prompt import Prompt
from rich.table import Table
from rich.logging import RichHandler
import warnings
import chromadb
import sqlite3
from engine.config import config
from engine.player import CassettePlayer
from engine.synthesizer import CassetteSynthesizer
from engine.recoder import CassetteRecorder

console = Console()

def setup_logging(verbose: bool):
    # Suppress annoying ML library warnings (e.g., NVML, huggingface unauthenticated)
    warnings.filterwarnings("ignore", category=UserWarning)
    os.environ["TRANSFORMERS_VERBOSITY"] = "error"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    
    level = logging.DEBUG if verbose else logging.INFO
    
    # Configure the handler
    handler = RichHandler(console=console, show_path=False)
    handler.setFormatter(logging.Formatter("%(message)s", datefmt="[%X]"))
    
    # Set root logger to WARNING to silence noisy third-party libraries (httpx, transformers)
    logging.getLogger().setLevel(logging.WARNING)
    logging.getLogger().addHandler(handler)
    
    # Explicitly set our application logger to the requested level
    cassette_logger = logging.getLogger("CassetteAI")
    cassette_logger.setLevel(level)
    cassette_logger.propagate = False
    cassette_logger.addHandler(handler)
    
    # Silence extremely noisy specific loggers even on debug
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("sentence_transformers").setLevel(logging.WARNING)

def handle_list_tapes(cassette_dir: Path):
    logger = logging.getLogger("CassetteAI")
    if not cassette_dir.exists():
        logger.warning("No cassettes directory found. Tape library is empty.")
        return
        
    try:
        os.environ["ANONYMIZED_TELEMETRY"] = "False"
        client = chromadb.PersistentClient(path=str(cassette_dir))
        
        try:
            collection = client.get_collection("cassette_master")
        except Exception:
            logger.warning("Tape library is empty.")
            return

        data = collection.get(include=["metadatas"])
        if not data or not data.get("metadatas"):
            logger.warning("Tape library is empty.")
            return
            
        tape_counts = Counter()
        for meta in data["metadatas"]:
            if meta and "tape" in meta:
                tape_counts[meta["tape"]] += 1
                
        if not tape_counts:
            logger.warning("No valid tapes found in library.")
            return

        table = Table(title="📼 Available Tapes in Omni-Library")
        table.add_column("Tape Name", style="cyan", no_wrap=True)
        table.add_column("Total Chunks", justify="right", style="green")

        for tape_name, count in sorted(tape_counts.items()):
            table.add_row(tape_name, str(count))
            
        console.print(table)
    except OSError as e:
        logger.error(f"Disk or IO Error reading tape library: {e}")
    except Exception as e:
        logger.error(f"Unexpected error reading tape library: {e}", exc_info=True)

def handle_inspect_tape(tape_name: str, cassette_dir: Path):
    logger = logging.getLogger("CassetteAI")
    if not cassette_dir.exists():
        logger.error("Cassette directory not found.")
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
            logger.warning(f"Tape '{tape_name}' is empty or does not exist.")
            return

        table = Table(title=f"📄 Indexed Files in '{tape_name}'")
        table.add_column("Source Document", style="magenta")
        
        for source in sorted(sources):
            table.add_row(source)
            
        console.print(table)
        console.print(f"[dim]Total Chunks in Tape: {len(data['metadatas'])}[/dim]")
        
    except ValueError:
        logger.error("Omni-Collection does not exist yet.")
    except Exception as e:
        logger.error(f"Error inspecting tape: {e}")

def handle_vacuum(cassette_dir: Path):
    """Physically purges deleted chunks from the underlying SQLite database."""
    logger = logging.getLogger("CassetteAI")
    
    db_path = cassette_dir / "chroma.sqlite3"
    if not db_path.exists():
        logger.warning("No database found to vacuum.")
        return
        
    try:
        initial_size = db_path.stat().st_size
        logger.info(f"Starting database vacuum... Initial size: {initial_size / (1024*1024):.2f} MB")
        
        with console.status("[bold blue]Vacuuming database to recover SSD space...[/bold blue]", spinner="aesthetic"):
            conn = sqlite3.connect(str(db_path))
            conn.execute("VACUUM")
            conn.close()
            
        final_size = db_path.stat().st_size
        recovered = initial_size - final_size
        
        logger.info(f"✔ Vacuum complete! Final size: {final_size / (1024*1024):.2f} MB")
        if recovered > 0:
            logger.info(f"[+] Recovered {recovered / (1024*1024):.2f} MB of wasted space from tombstoned chunks.")
        else:
            logger.info("Database was already highly optimized. No ghost data found.")
            
    except Exception as e:
        logger.error(f"Failed to vacuum database: {e}", exc_info=True)

def main():
    parser = argparse.ArgumentParser(description="📼 Cassette AI: Modular Local RAG System (V3 Omni-Engine)")
    parser.add_argument("--record", action="store_true", help="Record a new cassette from the data directory")
    parser.add_argument("--retry-failed", action="store_true", help="Retry indexing files that previously failed (from the Dead Letter Queue)")
    parser.add_argument("--play", action="store_true", help="Play (chat with) an existing cassette")
    parser.add_argument("--tape", type=str, default="master_tape", help="Name of the cassette tape to use")
    parser.add_argument("--data-dir", type=str, default="raw_data", help="Directory containing raw documents to index")
    
    # Advanced Retrieval
    parser.add_argument("--omni", action="store_true", help="Omni-Search: Search across ALL tapes simultaneously")
    parser.add_argument("--fast", action="store_true", help="Disable Neural Re-Ranker for instant retrieval on CPU")
    parser.add_argument("--hyde", action="store_true", help="Enable HyDE (Hypothetical Document Embeddings) for smarter semantic retrieval")
    parser.add_argument("--top-k", type=int, default=config.get("retrieval", "top_k", 5), help="Number of context chunks to retrieve and send to the LLM")
    parser.add_argument("--max-tokens", type=int, default=config.get("synthesis", "max_tokens", 8192), help="Maximum prompt token window")
    parser.add_argument("--chunk-size", type=int, default=config.get("ingestion", "chunk_size", 1000), help="Chunk size for document parsing")
    parser.add_argument("--chunk-overlap", type=int, default=config.get("ingestion", "chunk_overlap", 100), help="Chunk overlap for document parsing")

    # Visibility commands
    parser.add_argument("--list", action="store_true", help="List all available tapes in the library")
    parser.add_argument("--inspect", action="store_true", help="Inspect a specific tape to see which files are indexed")
    parser.add_argument("--vacuum", action="store_true", help="Perform database maintenance: Physically purge deleted 'ghost' chunks and recover SSD space")

    # Evaluation
    parser.add_argument("--evaluate", type=str, metavar="FILE.json", help="Run a scientific RAGAS evaluation using the specified JSON test set")

    # Universal Engine configuration arguments
    default_provider = config.get("synthesis", "provider", "ollama")
    parser.add_argument("--provider", type=str, default=default_provider, help=f"Provider (ollama, openai, anthropic, groq, gemini) [Default: {default_provider}]")
    parser.add_argument("--model", type=str, help="Specific model to use (defaults depend on provider)")
    parser.add_argument("--api-base", type=str, help="Custom API Base URL (e.g., https://api.groq.com/openai/v1)")
    
    # Observability
    parser.add_argument("--verbose", action="store_true", help="Enable verbose debug logging")
    
    args = parser.parse_args()

    setup_logging(args.verbose)
    logger = logging.getLogger("CassetteAI")

    os.environ["ANONYMIZED_TELEMETRY"] = "False"

    base_dir = Path.cwd()
    data_path = base_dir / args.data_dir
    
    # Custom cassette storage path via config
    config_cassette_dir = config.get("storage", "cassette_dir", "cassettes")
    if Path(config_cassette_dir).is_absolute():
        cassette_dir = Path(config_cassette_dir)
    else:
        cassette_dir = base_dir / config_cassette_dir
        
    tape_name = args.tape

    if args.list:
        handle_list_tapes(cassette_dir)
        return
    
    if args.inspect:
        handle_inspect_tape(tape_name, cassette_dir)
        return
        
    if args.vacuum:
        handle_vacuum(cassette_dir)
        return

    console.print(Panel.fit("[bold cyan]📼 Cassette AI Initialized[/bold cyan]", border_style="cyan"))

    provider = args.provider.lower()
    
    model_name = args.model
    if not model_name:
        model_name = config.get("models", provider, "gpt-4o-mini")
    
    api_base = args.api_base
    if not api_base:
        if provider == "ollama":
            api_base = "http://localhost:11434/v1"
        elif provider == "groq":
            api_base = "https://api.groq.com/openai/v1"
        elif provider == "gemini":
            api_base = "https://generativelanguage.googleapis.com/v1beta/openai/"

    is_auto_mode = not args.record and not args.retry_failed and not args.play and not args.list and not args.inspect and not args.evaluate and not args.vacuum
    if is_auto_mode:
        args.record = True
        args.play = True

    # Initialize the synthesizer early so it can be used for hierarchical RAG during recording
    # or for chat during playback.
    synthesizer = None
    if args.record or args.retry_failed or args.play or args.evaluate:
        # Don't show the warming up message for silent evaluations unless verbose
        if not args.evaluate or args.verbose:
            console.print(f"[bold blue]Warming up {provider.capitalize()} engine...[/bold blue]")
        
        synthesizer = CassetteSynthesizer(provider=provider, model_name=model_name, api_base=api_base)
        
        # If synthesizer failed to initialize (e.g., user chose to exit or switch providers), we MUST stop immediately.
        if synthesizer.client is None:
            return

    if args.evaluate:
        try:
            from engine.evaluator import CassetteEvaluator
        except ImportError:
            logger.error("Evaluation dependencies are missing. Run: 'uv sync --all-extras' to install them.")
            console.print("[bold red]Evaluation framework not installed![/bold red]")
            return

        eval_file = Path(args.evaluate)
        
        with console.status("[bold blue]Loading Retrieval and Synthesis Engines for Evaluation...[/bold blue]"):
            player = CassettePlayer(use_reranker=not args.fast)
            player.insert_cassette(tape_name, cassette_dir)
            evaluator = CassetteEvaluator(provider=provider, model_name=model_name, api_base=api_base)
            
        evaluator.run_evaluation(eval_file, player, synthesizer)
        return

    if args.record or args.retry_failed:
        # Lazy load engine modules
        action_msg = "Retrying failed documents" if args.retry_failed else "Checking documents"
        with console.status(f"[bold yellow]{action_msg} for tape: '{tape_name}'...[/bold yellow]", spinner="dots"):
            recorder = CassetteRecorder(chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap)
            try:
                # Pass synthesizer to enable Hierarchical Summarization
                recorder.record_directory(tape_name, data_path, cassette_dir, retry_failed=args.retry_failed, synthesizer=synthesizer)
                logger.info(f"Recording complete! Tape '{tape_name}' is ready.")
            except FileNotFoundError as e:
                logger.error(f"Data directory not found: {e}")
                if not is_auto_mode:
                    return
            except ValueError as e:
                logger.error(f"Invalid Configuration: {e}")
                if not is_auto_mode:
                    return
            except OSError as e:
                logger.error(f"Disk or IO Error during recording: {e}")
                if not is_auto_mode:
                    return
            except Exception as e:
                logger.error(f"Unexpected error during recording: {e}", exc_info=True)
                if not is_auto_mode:
                    return

    if args.play:
        with console.status("[bold blue]Initializing Playback Engine (loading Re-Ranker)...[/bold blue]", spinner="dots"):
            player = CassettePlayer(use_reranker=not args.fast)
        try:
            player.insert_cassette(tape_name, cassette_dir)
            
            if args.omni:
                logger.info("🌍 Omni-Search Enabled! Searching across ALL tapes.")
            else:
                logger.info(f"✔ Loaded '{tape_name}' into Player.")
        except FileNotFoundError as e:
            logger.error(f"Tape not found: {e}\nHint: Try running with --record to create it first.")
            return
        except ValueError as e:
            logger.error(f"Invalid configuration: {e}")
            return
        except Exception as e:
            logger.error(f"Unexpected error loading database: {e}", exc_info=True)
            return
        
        if synthesizer is None or synthesizer.client is None:
            return

        chat_history = []

        console.print(f"\n[bold cyan]Chat session started via {provider.capitalize()} ({synthesizer.model_name}). Type 'exit' to quit.[/bold cyan]")
        while True:
            target_str = "[magenta]Omni-Search[/magenta]" if args.omni else f"[yellow]{tape_name}[/yellow]"
            query = Prompt.ask(f"\n[bold magenta]Ask Cassette AI[/bold magenta] (Tape: {target_str})")
            if query.lower() in ('exit', 'quit'):
                logger.info("Ejecting tape. Goodbye!")
                break

            try:
                search_query = query
                if chat_history:
                    with console.status(f"[bold blue]Rewriting query for context...[/bold blue]", spinner="aesthetic"):
                        search_query = synthesizer.rewrite_query(query, chat_history)
                        if search_query != query:
                            logger.debug(f"Search Query Rewritten: {search_query}")

                # Enterprise Intent Classification
                with console.status(f"[bold blue]Analyzing query intent...[/bold blue]", spinner="aesthetic"):
                    intent = synthesizer.classify_intent(search_query)

                if intent != "SPECIFIC":
                    logger.info(f"🧠 Detected Query Intent: {intent}")

                results = player.play(search_query, top_k=args.top_k, omni=args.omni, intent=intent)

                with console.status(f"[bold blue]Synthesizing answer via {provider.capitalize()}...[/bold blue]", spinner="aesthetic"):
                    answer = synthesizer.generate_answer(query, results, chat_history, max_tokens=args.max_tokens)
                
                console.print(Panel(Markdown(answer), title="[bold green]Cassette AI Response[/bold green]", border_style="green", expand=False))
                
                chat_history.append({"role": "user", "content": query})
                chat_history.append({"role": "assistant", "content": answer})
                
            except ValueError as e:
                logger.error(f"Configuration or input error: {e}")
            except Exception as e:
                logger.error(f"Unexpected error during operation: {e}", exc_info=True)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[dim]Ejecting tape. Goodbye![/dim]")
        sys.exit(0)
