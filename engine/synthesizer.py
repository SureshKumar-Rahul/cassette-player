import os
import getpass
from typing import List, Optional
from dotenv import load_dotenv, set_key
from pathlib import Path
from google import genai

class CassetteSynthesizer:
    """
    Handles the 'Generation' part of the RAG pipeline.
    Implements secure, tiered configuration management.
    """
    def __init__(self, model_name: str = "gemini-2.5-flash"):
        self.model_name = model_name
        self.client: Optional[genai.Client] = None
        
        # Define configuration paths
        self.local_env = Path('.env')
        # Follow XDG Standard: ~/.config/cassette-ai/config
        self.global_config_dir = Path.home() / '.config' / 'cassette-ai'
        self.global_config_file = self.global_config_dir / 'config'
        
        self._ensure_api_key()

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
        print("[!] Cassette AI: First-time Setup")
        print("    No API key found in Environment, .env, or ~/.config/cassette-ai/config")
        print("    ----------------------------------------------------------------------")
        print("    [Privacy Note]: Text retrieved from your local data will be sent to ")
        print("    Google's servers for processing. Ensure you trust the data you index.\n")
        
        key = getpass.getpass("Enter your Gemini API Key (hidden): ").strip()
        if not key:
            raise ValueError("An API key is required to use the Synthesizer.")
        
        # Default to Global Config for better UX
        self.global_config_dir.mkdir(parents=True, exist_ok=True)
        self.global_config_dir.chmod(0o700) # Only the user can enter this dir
        
        if not self.global_config_file.exists():
            self.global_config_file.touch(mode=0o600) # Only user can read/write
            
        set_key(str(self.global_config_file), "GEMINI_API_KEY", key)
        print(f"[+] Securely saved to {self.global_config_file}")
        return key

    def generate_answer(self, query: str, context_chunks: List[str]) -> str:
        """
        Generates a response using the provided query and retrieved context.
        """
        if not self.client:
            return "[!] Synthesizer not properly initialized."
            
        if not context_chunks:
            return "No relevant context found to answer the query."

        context_text = "\n\n---\n\n".join(context_chunks)
        prompt = f"""
You are an AI assistant for the Cassette AI system. 
Use the following pieces of context to answer the user's question. 
If the answer is not in the context, say that you don't know based on the provided data.
Keep your answer concise and helpful.

--- CONTEXT ---
{context_text}

--- USER QUESTION ---
{query}

--- ANSWER ---
"""
        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt
            )
            return response.text.strip()
        except Exception as e:
            return f"[!] Error during synthesis: {str(e)}"
