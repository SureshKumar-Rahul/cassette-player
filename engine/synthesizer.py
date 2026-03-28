import os
import getpass
from typing import List, Optional, Dict
from dotenv import load_dotenv, set_key
from pathlib import Path
import tiktoken
from openai import OpenAI
from anthropic import Anthropic

class CassetteSynthesizer:
    """
    Handles the 'Generation' part of the RAG pipeline.
    Uses the Universal OpenAI API format (supporting Ollama, Groq, Gemini, etc.)
    and provides explicit support for Anthropic (Claude).
    """
    def __init__(self, provider: str = "ollama", model_name: str = "llama3", api_base: str = "http://localhost:11434/v1"):
        self.provider = provider.lower()
        self.model_name = model_name
        self.api_base = api_base
        
        self.local_env = Path('.env')
        self.global_config_dir = Path.home() / '.config' / 'cassette-ai'
        self.global_config_file = self.global_config_dir / 'config'
        
        self.client = None
        self._initialize_client()

    def _ensure_api_key(self, key_name: str) -> str:
        """Tiered lookup for API Keys (Env -> .env -> ~/.config)"""
        api_key = os.getenv(key_name)
        
        if not api_key and self.local_env.exists():
            load_dotenv(dotenv_path=self.local_env)
            api_key = os.getenv(key_name)

        if not api_key and self.global_config_file.exists():
            load_dotenv(dotenv_path=self.global_config_file)
            api_key = os.getenv(key_name)

        if not api_key:
            api_key = self._secure_setup(key_name)
            
        return api_key

    def _secure_setup(self, key_name: str) -> str:
        """Guide the user through secure first-time key setup."""
        print(f"\n[!] Cassette AI: Setup Required for {self.provider.capitalize()}")
        print(f"    No {key_name} found in Environment, .env, or ~/.config/cassette-ai/config")
        print("    [Privacy Note]: Your local data will be sent to the cloud provider.\n")
        
        key = getpass.getpass(f"Enter your {key_name} (hidden): ").strip()
        if not key:
            raise ValueError(f"An API key is required to use {self.provider}.")
        
        self.global_config_dir.mkdir(parents=True, exist_ok=True)
        self.global_config_dir.chmod(0o700)
        
        if not self.global_config_file.exists():
            self.global_config_file.touch(mode=0o600)
            
        set_key(str(self.global_config_file), key_name, key)
        print(f"[+] Securely saved {key_name} to {self.global_config_file}")
        return key

    def _initialize_client(self):
        """Initializes the correct client based on the provider."""
        if self.provider == "ollama":
            print(f"[*] Initializing local Ollama synthesis (Model: {self.model_name})")
            # Ollama requires no API key, but we must use the OpenAI /v1 endpoint
            self.client = OpenAI(base_url=self.api_base, api_key="ollama")
            
            # Fast check if Ollama is responsive and the model exists
            try:
                available_models = [m.id for m in self.client.models.list().data]
                model_exists = any(m == self.model_name or m.startswith(f"{self.model_name}:") for m in available_models)
                
                if not model_exists:
                    print(f"\n[!] Local model '{self.model_name}' is not installed in Ollama.")
                    print(f"    Please open a terminal and run:  ollama run {self.model_name}")
                    self.client = None # Prevent crashing during synthesis
            except Exception as e:
                print(f"[!] Warning: Could not connect to local Ollama at {self.api_base}. Ensure the daemon is running.")
                self.client = None
                
        elif self.provider == "anthropic":
            api_key = self._ensure_api_key("ANTHROPIC_API_KEY")
            self.client = Anthropic(api_key=api_key)
            
        else:
            # Universal OpenAI-Compatible Cloud Provider (OpenAI, Groq, Gemini, vLLM)
            # Default to checking OPENAI_API_KEY if the provider is generic "openai", otherwise check a specific key
            key_name = f"{self.provider.upper()}_API_KEY" if self.provider != "openai" else "OPENAI_API_KEY"
            api_key = self._ensure_api_key(key_name)
            self.client = OpenAI(base_url=self.api_base, api_key=api_key)

    def rewrite_query(self, query: str, chat_history: List[Dict[str, str]]) -> str:
        """Rewrites a follow-up query to be standalone based on the chat history."""
        if not self.client or not chat_history:
            return query
            
        history_text = ""
        for msg in chat_history[-3:]:
            role = "User" if msg["role"] == "user" else "Assistant"
            history_text += f"{role}: {msg['content']}\n"
            
        sys_prompt = "You are a helpful assistant. Rewrite the user's final question to be a standalone search query, incorporating relevant context from the chat history. Do not answer the question, just provide the rewritten query."
        prompt_text = f"Chat History:\n{history_text}\nFinal Question: {query}\n\nRewritten Query:"
        
        try:
            if self.provider == "anthropic":
                response = self.client.messages.create(
                    model=self.model_name,
                    max_tokens=100,
                    system=sys_prompt,
                    messages=[{"role": "user", "content": prompt_text}]
                )
                return response.content[0].text.strip()
            else:
                response = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=[
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": prompt_text}
                    ],
                    temperature=0.0
                )
                return response.choices[0].message.content.strip()
        except Exception:
            return query

    def _build_prompt(self, query: str, context_chunks: List[dict]) -> str:
        formatted_chunks = []
        for chunk in context_chunks:
            source_info = f"[Source: {chunk.get('source', 'Unknown')} | Page: {chunk.get('page', 1)}]"
            formatted_chunks.append(f"{source_info}\n{chunk.get('text', '')}")

        context_text = "\n\n---\n\n".join(formatted_chunks)
        
        return f"""Use the following pieces of retrieved context to answer the user's question.
If the answer is not in the context, say that you don't know based on the provided data.
Keep your answer concise and helpful. 
ALWAYS cite the source and page number in your answer using the provided tags (e.g., [Source: file.pdf | Page: 1]).

--- RETRIEVED CONTEXT ---
{context_text}

--- CURRENT USER QUESTION ---
{query}
"""

    def generate_answer(self, query: str, context_chunks: List[dict], chat_history: Optional[List[Dict[str, str]]] = None, max_tokens: int = 8192) -> str:
        """
        Generates a response using the Universal API or Anthropic.
        Dynamically truncates context windows using a 15% heuristic safety buffer.
        """
        if not self.client:
            return f"[!] Synthesizer not properly initialized for {self.provider}."
            
        if not context_chunks:
            return "No relevant context found to answer the query."

        enc = tiktoken.get_encoding("cl100k_base")
        
        # Apply 15% safety buffer to account for different model tokenizers (e.g., Llama 3 vs OpenAI)
        safe_max_tokens = int(max_tokens * 0.85)
        
        current_history = []
        if chat_history:
            current_history = chat_history[-3:]
            
        current_chunks = list(context_chunks)

        # Iteratively truncate context to fit within safe token limit
        sys_prompt_text = "You are an AI assistant for the Cassette AI system."
        
        while True:
            prompt_text = self._build_prompt(query, current_chunks)
            
            # Roughly estimate total tokens (System + History + Prompt)
            total_text = sys_prompt_text + prompt_text
            for msg in current_history:
                total_text += msg["content"]
                
            token_count = len(enc.encode(total_text))
            
            if token_count <= safe_max_tokens:
                break
                
            if current_history:
                print(f"[-] Prompt too large (~{token_count} tokens). Dropping oldest chat history turn...")
                current_history.pop(0)
            elif len(current_chunks) > 1:
                print(f"[-] Prompt too large (~{token_count} tokens). Dropping lowest-ranked context chunk...")
                current_chunks.pop()
            else:
                print(f"[!] Warning: Single chunk exceeds safe limit (~{token_count} tokens). LLM truncation may occur.")
                break

        # Execute Generation via the specific provider
        try:
            if self.provider == "anthropic":
                # Anthropic API format
                messages = current_history.copy()
                messages.append({"role": "user", "content": prompt_text})
                
                response = self.client.messages.create(
                    model=self.model_name,
                    max_tokens=1024,
                    system=sys_prompt_text,
                    messages=messages
                )
                return response.content[0].text.strip()
                
            else:
                # Universal OpenAI-Compatible Format (Ollama, Groq, OpenAI, Gemini)
                messages = [{"role": "system", "content": sys_prompt_text}]
                messages.extend(current_history)
                messages.append({"role": "user", "content": prompt_text})
                
                response = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=messages,
                    temperature=0.3
                )
                return response.choices[0].message.content.strip()
                
        except Exception as e:
            return f"[!] Error during {self.provider.capitalize()} synthesis: {str(e)}"
