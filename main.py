from pathlib import Path
from engine.recoder import CassetteRecorder
from engine.player import CassettePlayer

def main():
    print("[*] Initializing Cassette AI System")
    
    raw_data_dir = Path.cwd() / 'raw_data'
    cassette_dir = Path.cwd() / 'cassettes'
    cassette_name = "master_tape"
    
    # 1. Recording Phase (Ingestion)
    # Check if a cassette already exists; if not, record it.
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
    
    # Interactive loop or sample queries
    sample_queries = [
        "What is the main topic of the provided text?"
    ]
    
    for query in sample_queries:
        try:
            results = player.play(query, top_k=2)
            print(f"\n--- Search Results for: '{query}' ---")
            for i, (chunk, score) in enumerate(results, 1):
                print(f"Track {i} (Distance: {score:.4f}):\n{chunk}\n")
        except Exception as e:
            print(f"[!] Playback failed: {e}")

if __name__ == "__main__":
    main()
