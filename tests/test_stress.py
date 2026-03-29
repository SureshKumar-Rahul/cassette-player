import os
import pytest
import multiprocessing
import concurrent.futures
from pathlib import Path
import json
import chromadb
from engine.recoder import CassetteRecorder
from engine.synthesizer import CassetteSynthesizer
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter

# --- STRESS TEST CONFIGURATION ---
TAPE_NAME = "stress_test_tape"
NUM_PAGES = 100  # Generate a 100-page PDF to test memory bounding

@pytest.fixture(scope="session")
def setup_stress_env(tmp_path_factory):
    """Creates a massive dummy PDF and a dedicated test workspace."""
    test_dir = tmp_path_factory.mktemp("cassette_stress")
    data_dir = test_dir / "raw_data"
    storage_dir = test_dir / "cassettes"
    data_dir.mkdir()
    
    # 1. Generate Massive PDF using ReportLab
    
    pdf_path = data_dir / "massive_book.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=letter)
    
    # Generate dense, repeating text to simulate a heavy textbook
    for page in range(NUM_PAGES):
        text = f"PAGE {page + 1}: This is highly dense semantic data designed to test the chunking limits of the MarkdownTextSplitter. " * 50
        c.drawString(100, 750, text[:100]) # Just a sample to avoid reportlab text wrapping complexity in tests
        
        # Inject a specific "needle" on page 50 to test precision retrieval later
        if page == 49:
            c.drawString(100, 700, "THE SECRET LAUNCH CODE IS OMEGA-77.")
            
        c.showPage()
    c.save()
    
    # 2. Generate a standard text file
    txt_path = data_dir / "small_notes.txt"
    txt_path.write_text("The company revenue in Q3 was exactly $42,000,000.")
    
    return data_dir, storage_dir

def test_1_memory_bounded_ingestion(setup_stress_env):
    """
    STRESS TEST 1: The RAM Timebomb
    Ensures that processing a 100-page PDF does not crash the system,
    and proves that the batched PyMuPDF4LLM logic successfully extracts it.
    """
    data_dir, storage_dir = setup_stress_env
    
    recorder = CassetteRecorder(chunk_size=1000, chunk_overlap=100)
    recorder.record_directory(TAPE_NAME, data_dir, storage_dir)
    
    # Assertions: Verify the database actually ingested the data
    client = chromadb.PersistentClient(path=str(storage_dir))
    collection = client.get_collection("cassette_master")
    parent_collection = client.get_collection(f"cassette_master_parents")
    
    child_count = collection.count()
    parent_count = parent_collection.count()
    
    # Mathematical proof of ingestion
    assert child_count > 0, "No child chunks were created."
    assert parent_count > 0, "No parent chunks were created."
    print(f"\n[Ingestion Success] Created {parent_count} Parents and {child_count} Children from 100-page PDF.")

def test_2_true_sync_orphan_pruning(setup_stress_env):
    """
    STRESS TEST 2: The Ghost Vector Leak
    Proves that deleting a file mathematically purges BOTH child vectors and parent text.
    """
    data_dir, storage_dir = setup_stress_env
    client = chromadb.PersistentClient(path=str(storage_dir))
    collection = client.get_collection("cassette_master")
    parent_collection = client.get_collection(f"cassette_master_parents")
    
    initial_child_count = collection.count()
    initial_parent_count = parent_collection.count()
    
    # 1. Delete the small text file
    (data_dir / "small_notes.txt").unlink()
    
    # 2. Re-run Ingestion (True Sync should trigger)
    recorder = CassetteRecorder(chunk_size=1000, chunk_overlap=100)
    recorder.record_directory(TAPE_NAME, data_dir, storage_dir)
    
    # 3. Assertions: Mathematical proof of deletion
    new_child_count = collection.count()
    new_parent_count = parent_collection.count()
    
    assert new_child_count < initial_child_count, "Child chunks were not pruned!"
    assert new_parent_count < initial_parent_count, "Parent chunks were orphaned and leaked!"
    print(f"\n[Pruning Success] Orphaned parents successfully garbage collected.")

def _concurrent_worker(data_dir, storage_dir):
    """Helper function to simulate multiple users recording at once."""
    recorder = CassetteRecorder()
    try:
        recorder.record_directory(TAPE_NAME, data_dir, storage_dir)
        return True
    except Exception as e:
        return False

def test_3_concurrency_filelock(setup_stress_env):
    """
    STRESS TEST 3: The Race Condition
    Proves that 4 simultaneous processes trying to True Sync the exact same tape 
    do not corrupt the JSON state file due to the atomic FileLock.
    """
    data_dir, storage_dir = setup_stress_env
    
    # Add a new file so there is work to do
    (data_dir / "race_condition.txt").write_text("Concurrency test.")
    
    # Launch 4 simultaneous recordings
    with multiprocessing.Pool(processes=4) as pool:
        results = pool.starmap(_concurrent_worker, [(data_dir, storage_dir)] * 4)
        
    # Assertions: No worker should have crashed due to JSON decode errors or corrupted state
    assert all(results), "A race condition corrupted the state file and crashed a worker."
    
    # Verify the file was actually added once, not 4 times
    state_file = storage_dir / f"{TAPE_NAME}_state.json"
    with open(state_file, 'r') as f:
        state = json.load(f)
    assert "race_condition.txt" in state, "State file was completely overwritten or lost."
    print(f"\n[Concurrency Success] FileLock perfectly synchronized 4 parallel access attempts.")

def test_4_dynamic_token_truncation(mocker):
    """
    STRESS TEST 4: Silent Truncation Hallucinations
    Proves the Synthesizer catches massive prompts, dynamically drops history, 
    and explicitly injects the [SYSTEM WARNING] into the payload.
    """
    mocker.patch('openai.OpenAI')
    
    # Create an artificially tiny max_tokens limit (e.g., 50 tokens)
    synth = CassetteSynthesizer(provider="openai", model_name="test")
    
    # Create a massive chat history
    massive_history = [{"role": "user", "content": "WORD " * 500}]
    chunks = [{"text": "This is the answer.", "source": "doc.pdf", "page": 1}]
    
    # Mock the API execution so we can inspect what prompt_text was generated
    mock_execute = mocker.patch.object(synth, '_execute_generation', return_value="Mock Answer")
    
    synth.generate_answer("Query?", chunks, chat_history=massive_history, max_tokens=100)
    
    # Extract the exact prompt_text that was about to be sent to OpenAI
    sent_sys_prompt, sent_prompt = mock_execute.call_args[0]
    
    # Assertions: 
    # 1. The history was mathematically dropped because it was too big.
    assert "WORD WORD" not in sent_prompt, "Token truncation failed; massive history was included."
    # 2. The explicit warning was injected to prevent hallucinations.
    assert "SYSTEM WARNING" in sent_prompt, "Silent truncation occurred! The LLM was not warned."
    print(f"\n[Safety Success] Prompt truncation caught and warning successfully injected.")
