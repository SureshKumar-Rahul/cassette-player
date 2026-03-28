import os
import argparse
from pathlib import Path
from engine.recoder import CassetteRecorder
from engine.player import CassettePlayer
from engine.synthesizer import CassetteSynthesizer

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

    print("[*] Initializing Cassette AI System")
    
    base_dir = Path.cwd()
    data_path = base_dir / args.data_dir
    cassette_dir = base_dir / 'cassettes'
    tape_name = args.tape

    # Determine Engine and Model
    engine = "ollama" if args.local else "gemini"
    default_model = "llama3" if args.local else "gemini-2.5-flash"
    model_name = args.model if args.model else default_model

    # If neither record nor play is explicitly passed, default to both (legacy auto-behavior)
    is_auto_mode = not args.record and not args.play
    if is_auto_mode:
        args.record = True
        args.play = True

    # 1. Recording Phase (Ingestion)
    if args.record:
        tape_exists = (cassette_dir / f"{tape_name}.faiss").exists()
        
        # In auto mode, only record if missing. In explicit --record mode, force overwrite/record.
        if not tape_exists or not is_auto_mode:
            print(f"[*] Starting recording session for tape: '{tape_name}'...")
            recorder = CassetteRecorder()
            try:
                recorder.record_directory(data_path)
                recorder.save_cassette(tape_name, cassette_dir)
            except Exception as e:
                print(f"[!] Recording failed: {e}")
                if not is_auto_mode:
                    return
        else:
            print(f"[*] Cassette '{tape_name}' already exists. Skipping recording.")

    # 2. Playback Phase (Retrieval & Synthesis)
    if args.play:
        player = CassettePlayer()
        try:
            player.insert_cassette(tape_name, cassette_dir)
        except Exception as e:
            print(f"[!] Failed to insert cassette: {e}")
            print("    Hint: Try running with --record to create it first.")
            return
        
        # Initialize the synthesizer with the chosen engine
        synthesizer = CassetteSynthesizer(engine=engine, model_name=model_name)

        # User loop
        while True:
            query = input(f"\n[?] Ask Cassette AI (Tape: {tape_name}) or 'exit' to quit: ")
            if query.lower() in ('exit', 'quit'):
                break

            try:
                # Step 1: Retrieval
                results = player.play(query, top_k=3)
                context_chunks = [chunk for chunk, score in results]
                
                # Step 2: Generation
                print(f"[*] Synthesizing answer via {engine.capitalize()}...")
                answer = synthesizer.generate_answer(query, context_chunks)
                
                print("\n--- CASSETTE AI ANSWER ---")
                print(answer)
                print("--------------------------")
            except Exception as e:
                print(f"[!] Operation failed: {e}")

if __name__ == "__main__":
    main()
