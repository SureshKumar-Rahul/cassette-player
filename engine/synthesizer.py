import os
import getpass
import requests
from typing import List, Optional, Dict
from dotenv import load_dotenv, set_key
from pathlib import Path
from google import genai

class CassetteSynthesizer:
    """
    Handles the 'Generation' part of the RAG pipeline.
    Supports Gemini (Cloud) and Ollama (Local) for inference.
    """
    def __init__(self, engine: str = "gemini", model_name: str = "gemini-2.5-flash", ollama_url: str = "http://localhost:11434"):
        self.engine = engine.lower()
        self.model_name = model_name
        self.ollama_url = ollama_url
        self.client: Optional[genai.Client] = None
        
        # Define configuration paths
        self.local_env = Path('.env')
        self.global_config_dir = Path.home() / '.config' / 'cassette-ai'
        self.global_config_file = self.global_config_dir / 'config'
        
        if self.engine == "ollama":
            print(f"[*] Initializing local Ollama synthesis (Model: {self.model_name})")
            if not self._check_ollama():
                print("\n[!] Ollama is not running or unreachable.")
                print("[*] Automatically falling back to Google Gemini (Cloud API)...\n")
                self.engine = "gemini"
                self.model_name = "gemini-2.5-flash"

        if self.engine == "gemini":
            self._ensure_api_key()

    def _check_ollama(self) -> bool:
        """Validates that Ollama is running and the model is installed. Returns True if ready."""
        try:
            # 1. Check if daemon is running
            response = requests.get(self.ollama_url)
            if response.status_code != 200:
                print(f"[!] Warning: Ollama returned status {response.status_code} at {self.ollama_url}")
                return False
                
            # 2. Check if the specific model is downloaded
            tags_response = requests.get(f"{self.ollama_url}/api/tags")
            if tags_response.status_code == 200:
                models = [model.get("name", "") for model in tags_response.json().get("models", [])]
                # Ollama tags often append ':latest' (e.g., 'llama3:latest')
                model_exists = any(m == self.model_name or m.startswith(f"{self.model_name}:") for m in models)
                
                if not model_exists:
                    print(f"\n[!] Local model '{self.model_name}' is not installed in Ollama.")
                    print(f"    Please open a terminal and run:  ollama run {self.model_name}")
                    return False
            
            return True
        except requests.exceptions.ConnectionError:
            print("\n[!] Ollama daemon is not running on your machine.")
            print("    Install it from https://ollama.com to enable 100% private, local generation.")
            return False

    def _ensure_api_key(self):
        """
        Tiered lookup for API Key:
        1. Environment Variable (Runtime override)
        2. Local .env file (Development)
        3. Global ~/.config/cassette-ai/config (End-user)
        """
        # 1. Check Environment
        api_key = os.getenv("GEMINI_API_KEY")
        
        # 2. Check Local .env
        if not api_key and self.local_env.exists():
            load_dotenv(dotenv_path=self.local_env)
            api_key = os.getenv("GEMINI_API_KEY")

        # 3. Check Global Config
        if not api_key and self.global_config_file.exists():
            load_dotenv(dotenv_path=self.global_config_file)
            api_key = os.getenv("GEMINI_API_KEY")

        # 4. Prompt if missing
        if not api_key:
            api_key = self._secure_setup()
            
        self.client = genai.Client(api_key=api_key)

    def _secure_setup(self) -> str:
        """
        Guide the user through a secure first-time setup.
        """
        print("[!] Cassette AI: First-time Setup (Gemini)")
        print("    No API key found in Environment, .env, or ~/.config/cassette-ai/config")
        print("    ----------------------------------------------------------------------")
        print("    [Privacy Note]: Text retrieved from your local data will be sent to ")
        print("    Google's servers for processing. Ensure you trust the data you index.\n")
        
        key = getpass.getpass("Enter your Gemini API Key (hidden): ").strip()
        if not key:
            raise ValueError("An API key is required to use the Gemini Synthesizer.")
        
        # Default to Global Config for better UX
        self.global_config_dir.mkdir(parents=True, exist_ok=True)
        self.global_config_dir.chmod(0o700) # Only the user can enter this dir
        
        if not self.global_config_file.exists():
            self.global_config_file.touch(mode=0o600) # Only user can read/write
            
        set_key(str(self.global_config_file), "GEMINI_API_KEY", key)
        print(f"[+] Securely saved to {self.global_config_file}")
        return key

    def _build_prompt(self, query: str, context_chunks: List[dict], chat_history: List[Dict[str, str]]) -> str:
        # Format context chunks with their metadata
        formatted_chunks = []
        for chunk in context_chunks:
            source_info = f"[Source: {chunk.get('source', 'Unknown')} | Page: {chunk.get('page', 1)}]"
            formatted_chunks.append(f"{source_info}\n{chunk.get('text', '')}")

        context_text = "\n\n---\n\n".join(formatted_chunks)
        
        # Build Chat History String
        history_text = ""
        if chat_history:
            history_text = "\n--- RECENT CONVERSATION HISTORY ---\n"
            for msg in chat_history:
                role = "User" if msg["role"] == "user" else "Cassette AI"
                history_text += f"{role}: {msg['content']}\n"

        return f"""
You are an AI assistant for the Cassette AI system. 
Use the following pieces of retrieved context to answer the user's question.
If the answer is not in the context, say that you don't know based on the provided data.
Keep your answer concise and helpful. 
ALWAYS cite the source and page number in your answer using the provided tags (e.g., [Source: file.pdf | Page: 1]).
{history_text}
--- RETRIEVED CONTEXT ---
{context_text}

--- CURRENT USER QUESTION ---
{query}

--- ANSWER ---
"""

    def generate_answer(self, query: str, context_chunks: List[dict], chat_history: Optional[List[Dict[str, str]]] = None) -> str:
        """
        Generates a response using the provided query and retrieved context via the chosen engine.
        Now includes Dynamic Context Window management using tiktoken.
        """
        if self.engine == "gemini" and not self.client:
            return "[!] Synthesizer not properly initialized for Gemini."
            
        if not context_chunks:
            return "No relevant context found to answer the query."

        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        # Define safe token limits depending on the engine
        max_tokens = 6000 if self.engine == "gemini" else 4000
        
        current_history = []
        if chat_history:
            current_history = chat_history[-3:] # Keep at most last 3 turns
            
        current_chunks = list(context_chunks)

        # Iteratively truncate context to fit within token limit
        prompt = ""
        while True:
            prompt = self._build_prompt(query, current_chunks, current_history)
            token_count = len(enc.encode(prompt))
            
            if token_count <= max_tokens:
                break
                
            # If too large, drop oldest chat history first
            if current_history:
                print(f"[-] Prompt too large ({token_count} tokens). Dropping oldest chat history turn...")
                current_history.pop(0)
            # If no chat history left, drop the lowest-ranked context chunk
            elif len(current_chunks) > 1:
                print(f"[-] Prompt too large ({token_count} tokens). Dropping lowest-ranked context chunk...")
                current_chunks.pop()
            else:
                print(f"[!] Warning: Single chunk exceeds token limit ({token_count} tokens). Truncation may occur.")
                break
        
        if self.engine == "gemini":
            try:
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=prompt
                )
                return response.text.strip()
            except Exception as e:
                return f"[!] Error during Gemini synthesis: {str(e)}"
                
        elif self.engine == "ollama":
            try:
                response = requests.post(
                    f"{self.ollama_url}/api/generate",
                    json={
                        "model": self.model_name,
                        "prompt": prompt,
                        "stream": False
                    }
                )
                response.raise_for_status()
                return response.json().get("response", "").strip()
            except Exception as e:
                return f"[!] Error during Ollama synthesis: {str(e)}"
