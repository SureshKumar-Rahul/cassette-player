import os
from pathlib import Path
from engine.recoder import CassetteRecorder
from engine.player import CassettePlayer
from engine.synthesizer import CassetteSynthesizer

def main():
    print("[*] Initializing Cassette AI System")
    
    raw_data_dir = Path.cwd() / 'raw_data'
    cassette_dir = Path.cwd() / 'cassettes'
    cassette_name = "master_tape"
    
    # 1. Recording Phase (Ingestion)
    if not (cassette_dir / f"{cassette_name}.faiss").exists():
        print("[!] Cassette not found. Starting recording session...")
        recorder = CassetteRecorder()
        recorder.record_directory(raw_data_dir)
        recorder.save_cassette(cassette_name, cassette_dir)
    else:
        print(f"[*] Cassette '{cassette_name}' already exists. Skipping recording.")

    # 2. Playback Phase (Retrieval)
    player = CassettePlayer()
    player.insert_cassette(cassette_name, cassette_dir)
    
    # 3. Synthesis Phase (Generation)
    synthesizer = CassetteSynthesizer()

    # User loop
    while True:
        query = input("\n[?] Ask Cassette AI (or 'exit' to quit): ")
        if query.lower() == 'exit':
            break

        try:
            # Step 1: Retrieval
            results = player.play(query, top_k=3)
            context_chunks = [chunk for chunk, score in results]
            
            # Step 2: Generation
            print("[*] Synthesizing answer...")
            answer = synthesizer.generate_answer(query, context_chunks)
            
            print("\n--- CASSETTE AI ANSWER ---")
            print(answer)
            print("--------------------------")
        except Exception as e:
            print(f"[!] Operation failed: {e}")

if __name__ == "__main__":
    main()
