"""Orchestrator bridging the FastAPI layer to the real RAG engine classes."""

import io
import logging
import os
import subprocess
import sys
import threading
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import chromadb

from database import (
    create_evaluation,
    create_task,
    get_latest_evaluation,
    get_latest_task,
    update_evaluation,
    update_task_status,
)
from engine.config import config
from engine.player import CassettePlayer
from engine.recoder import CassetteRecorder
from engine.synthesizer import CassetteSynthesizer
from settings import settings

logger = logging.getLogger("CassetteAI")

# Provider → (env var for API key, default API base URL or None)
PROVIDER_KEY_MAP: dict[str, tuple[str, str | None]] = {
    "ollama": ("", None),
    "openai": ("OPENAI_API_KEY", None),
    "anthropic": ("ANTHROPIC_API_KEY", None),
    "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1"),
    "gemini": ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/"),
}


def _detect_hardware() -> str:
    """Return GPU name via nvidia-smi, or a CPU fallback string."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            text=True,
            timeout=5,
        ).strip()
        if out:
            return out.splitlines()[0]
    except Exception:
        pass
    return "CPU"


def _has_api_key(provider: str) -> bool:
    """Check whether the API key for a provider is reachable (env, .env, or global config)."""
    if provider == "ollama":
        return True
    key_name = PROVIDER_KEY_MAP.get(provider, (None, None))[0]
    if not key_name:
        return False
    if os.getenv(key_name):
        return True
    # Check .env
    from dotenv import dotenv_values
    local_vals = dotenv_values(".env")
    if local_vals.get(key_name):
        return True
    global_cfg = Path.home() / ".config" / "cassette-ai" / "config"
    if global_cfg.exists():
        global_vals = dotenv_values(str(global_cfg))
        if global_vals.get(key_name):
            return True
    return False


class CassetteEngine:
    def __init__(self) -> None:
        self.hardware = _detect_hardware()

        # Cassette storage directory (from config, resolved relative to cwd)
        config_dir = config.get("storage", "cassette_dir", "cassettes")
        if Path(config_dir).is_absolute():
            self.cassette_dir = Path(config_dir)
        else:
            self.cassette_dir = Path.cwd() / config_dir
        self.cassette_dir.mkdir(parents=True, exist_ok=True)

        self.collection_name = config.get("storage", "collection_name", "cassette_master")

        # Tape toggle state: tape_id -> bool (True = loaded for retrieval)
        self.tape_toggle: dict[str, bool] = {}
        self._tape_lock = threading.Lock()
        # Discover existing tapes from ChromaDB
        self._discover_tapes()

        # Active provider/model
        self.provider: str = config.get("synthesis", "provider", "ollama")
        self.model: str = config.get("models", self.provider, "llama3")

        # Engine sub-components (lazy-ish: synthesizer needs provider)
        self.recorder = CassetteRecorder()
        self.player: CassettePlayer | None = None
        self.synthesizer: CassetteSynthesizer | None = None

        self._init_synthesizer()
        self._init_player()

    # ── Initialisation helpers ──

    def _discover_tapes(self) -> None:
        """Scan ChromaDB for all tape names that have indexed content."""
        try:
            client = chromadb.PersistentClient(path=str(self.cassette_dir))
            collection = client.get_collection(name=self.collection_name)
            data = collection.get(include=["metadatas"])
            tape_names: set[str] = set()
            if data and data.get("metadatas"):
                for meta in data["metadatas"]:
                    if meta and "tape" in meta:
                        tape_names.add(meta["tape"])
            for name in tape_names:
                if name not in self.tape_toggle:
                    self.tape_toggle[name] = True  # newly discovered → loaded by default
        except Exception:
            logger.info("No existing ChromaDB collection found — starting fresh.")

    def _init_player(self) -> None:
        """Initialise the CassettePlayer and connect it to the cassette storage."""
        try:
            self.player = CassettePlayer(use_reranker=True)
            # insert_cassette needs a tape name; we use a sentinel and query via omni mode
            # We just need the collection connection, so pick any tape or a dummy name
            first_tape = next(iter(self.tape_toggle), "default")
            self.player.insert_cassette(first_tape, self.cassette_dir)
        except Exception as e:
            logger.warning(f"Player init deferred (no tapes yet): {e}")
            self.player = None

    def _init_synthesizer(self, retries: int = 3) -> None:
        """Create a CassetteSynthesizer for the active provider/model.

        The CLI synthesizer may call input() when a model isn't found.
        We redirect stdin to prevent that from blocking the server.
        Retries on connection errors (e.g., Ollama slow to start).
        """
        import time

        api_base = self._resolve_api_base(self.provider)
        original_stdin = sys.stdin

        for attempt in range(1, retries + 1):
            try:
                sys.stdin = io.StringIO("")  # EOF any interactive prompts
                self.synthesizer = CassetteSynthesizer(
                    provider=self.provider,
                    model_name=self.model,
                    api_base=api_base,
                )
                if self.synthesizer.client is None:
                    logger.warning(f"Synthesizer client is None for {self.provider}. LLM calls will fail.")
                return  # success
            except (ConnectionError, OSError) as e:
                logger.warning(f"Synthesizer init attempt {attempt}/{retries} failed: {e}")
                self.synthesizer = None
                if attempt < retries:
                    time.sleep(1)
            except Exception as e:
                logger.error(f"Failed to init synthesizer: {e}")
                self.synthesizer = None
                return  # non-retryable
            finally:
                sys.stdin = original_stdin

    @staticmethod
    def _resolve_api_base(provider: str) -> str:
        if provider == "ollama":
            return settings.ollama_url
        _, default_base = PROVIDER_KEY_MAP.get(provider, ("", None))
        return default_base or ""

    # ── Public API ──

    def get_status(self) -> dict:
        synthesizer_ok = self.synthesizer is not None and self.synthesizer.client is not None
        return {
            "status": "Active" if synthesizer_ok else "Offline",
            "hardware": self.hardware,
            "needs_setup": not synthesizer_ok,
            "provider": self.provider if synthesizer_ok else None,
            "model": self.model if synthesizer_ok else None,
        }

    def get_tapes(self) -> list[dict]:
        """Return tape metadata using tape_toggle as the source of truth, enriched with chunk counts."""
        # Fetch chunk counts from ChromaDB for display purposes only
        tape_counts: Counter[str] = Counter()
        try:
            client = chromadb.PersistentClient(path=str(self.cassette_dir))
            collection = client.get_collection(name=self.collection_name)
            data = collection.get(include=["metadatas"])
            if data and data.get("metadatas"):
                for meta in data["metadatas"]:
                    if meta and "tape" in meta and meta.get("type") == "content":
                        tape_counts[meta["tape"]] += 1
        except Exception:
            pass

        # tape_toggle is the authoritative list — only return what's in it
        tapes: list[dict] = []
        for tape_id in sorted(self.tape_toggle):
            count = tape_counts.get(tape_id, 0)
            tapes.append({
                "id": tape_id,
                "name": tape_id.replace("_", " ").replace("-", " ").title(),
                "description": f"{count} chunks indexed",
                "is_loaded": self.tape_toggle.get(tape_id, False),
            })
        return tapes

    def toggle_tape(self, tape_id: str) -> dict | None:
        with self._tape_lock:
            if tape_id not in self.tape_toggle:
                return None
            self.tape_toggle[tape_id] = not self.tape_toggle[tape_id]
            return {"id": tape_id, "is_loaded": self.tape_toggle[tape_id]}

    def get_loaded_tape_ids(self) -> list[str]:
        with self._tape_lock:
            return [tid for tid, loaded in self.tape_toggle.items() if loaded]

    # ── Provider management ──

    def _list_ollama_models(self) -> list[str]:
        """Query Ollama's /v1/models endpoint for installed models."""
        try:
            from openai import OpenAI
            client = OpenAI(base_url=settings.ollama_url, api_key="ollama")
            return [m.id for m in client.models.list().data]
        except Exception:
            return []

    def get_providers(self) -> dict:
        providers = []
        for prov, (key_name, _) in PROVIDER_KEY_MAP.items():
            if prov == "ollama":
                models = self._list_ollama_models()
            else:
                default = config.get("models", prov, "")
                models = [default] if default else []
            providers.append({
                "name": prov,
                "models": models,
                "has_key": _has_api_key(prov),
            })
        return {
            "active_provider": self.provider,
            "active_model": self.model,
            "providers": providers,
        }

    def switch_provider(self, provider: str, model: str | None = None) -> dict:
        self.provider = provider.lower()
        self.model = model or config.get("models", self.provider, "llama3")
        self._init_synthesizer()
        return {"provider": self.provider, "model": self.model}

    # ── Ingestion (called from background thread) ──

    def create_ingestion_task(self, tape_name: str) -> None:
        """Create a pending ingestion task in the database."""
        create_task(tape_name, status="pending")

    def ingest_directory(self, tape_name: str, data_dir: str) -> None:
        """Blocking ingestion — meant to be called via asyncio.to_thread."""
        data_path = Path(data_dir)
        if not data_path.exists():
            update_task_status(tape_name, "failed", f"Directory not found: {data_dir}")
            raise FileNotFoundError(f"Data directory not found: {data_dir}")

        update_task_status(tape_name, "ingesting")
        try:
            self.recorder.record_directory(
                tape_name=tape_name,
                data_path=data_path,
                storage_dir=self.cassette_dir,
                synthesizer=self.synthesizer,
            )
            with self._tape_lock:
                self.tape_toggle[tape_name] = True
            self._init_player()
            update_task_status(tape_name, "ready")
        except Exception as e:
            logger.error(f"Ingestion failed for tape '{tape_name}': {e}")
            update_task_status(tape_name, "failed", str(e))
            raise

    def get_tape_status(self, tape_name: str) -> dict | None:
        """Return ingestion status for a tape. None if tape is unknown."""
        task = get_latest_task(tape_name)
        if task:
            return {"status": task.status, "error": task.error_message}
        if tape_name in self.tape_toggle:
            return {"status": "ready", "error": None}
        return None

    def ingest_files(self, tape_name: str, file_dir: str) -> None:
        """Blocking ingestion from an upload temp dir — meant to be called via asyncio.to_thread."""
        self.ingest_directory(tape_name, file_dir)

    def delete_tape(self, tape_name: str) -> bool:
        """Delete all data for a tape from ChromaDB and remove it from the toggle state."""
        with self._tape_lock:
            if tape_name not in self.tape_toggle:
                return False

        try:
            client = chromadb.PersistentClient(path=str(self.cassette_dir))

            # Purge from all three collections
            for col_name in [self.collection_name,
                             f"{self.collection_name}_parents",
                             f"{self.collection_name}_files"]:
                try:
                    col = client.get_collection(name=col_name)
                    col.delete(where={"tape": tape_name})
                except Exception:
                    pass

            with self._tape_lock:
                self.tape_toggle.pop(tape_name, None)
            self._init_player()
            logger.info(f"Tape '{tape_name}' deleted successfully.")
            return True
        except Exception as e:
            logger.error(f"Failed to delete tape '{tape_name}': {e}")
            raise

    def reingest_tape(self, tape_name: str, data_dir: str) -> None:
        """Delete existing tape data then re-ingest from the given directory."""
        self.delete_tape(tape_name)
        self.create_ingestion_task(tape_name)
        self.ingest_directory(tape_name, data_dir)

    # ── Evaluation (called from background thread) ──

    def start_evaluation(self, tape_name: str) -> None:
        """Create a pending evaluation record in the database."""
        create_evaluation(tape_name)

    def run_evaluation(self, tape_name: str) -> None:
        """Blocking RAGAS evaluation — meant to be called via asyncio.to_thread.

        Generates synthetic test questions from the tape's content,
        runs them through the RAG pipeline, and scores with RAGAS.
        """
        update_evaluation(tape_name, "running")
        try:
            if self.player is None or self.synthesizer is None or self.synthesizer.client is None:
                raise RuntimeError("Player or synthesizer not initialized")

            # Retrieve a sample of chunks from the tape for synthetic question generation
            client = chromadb.PersistentClient(path=str(self.cassette_dir))
            collection = client.get_collection(name=self.collection_name)
            data = collection.get(
                where={"$and": [{"tape": tape_name}, {"type": "content"}]},
                include=["documents"],
                limit=20,
            )
            chunks = data.get("documents", []) if data else []
            if not chunks:
                raise RuntimeError(f"No content chunks found for tape '{tape_name}'")

            # Generate synthetic Q&A pairs from the chunks
            test_pairs = self._generate_test_pairs(chunks[:10])
            if not test_pairs:
                raise RuntimeError("Failed to generate test questions")

            # Run each through the RAG pipeline
            questions, answers, contexts, ground_truths = [], [], [], []
            for pair in test_pairs:
                q = pair["question"]
                gt = pair["ground_truth"]

                results = self.player.play(q, top_k=5, omni=False, intent="SPECIFIC")
                results = [r for r in results if r.get("tape") == tape_name]
                retrieved_chunks = [r["text"] for r in results]

                ans = self.synthesizer.generate_answer(q, results, max_tokens=2048)

                questions.append(q)
                ground_truths.append(gt)
                answers.append(ans)
                contexts.append(retrieved_chunks)

            # Run RAGAS scoring
            from collections import defaultdict

            from datasets import Dataset
            from ragas import evaluate as ragas_evaluate
            from ragas.metrics import answer_relevancy, context_precision, faithfulness

            dataset = Dataset.from_dict({
                "question": questions,
                "answer": answers,
                "contexts": contexts,
                "ground_truth": ground_truths,
            })

            # Build judge LLM + embeddings using the existing evaluator pattern
            api_base = self._resolve_api_base(self.provider)
            from engine.evaluator import CassetteEvaluator
            evaluator = CassetteEvaluator(
                provider=self.provider,
                model_name=self.model,
                api_base=api_base,
            )

            result = ragas_evaluate(
                dataset=dataset,
                metrics=[faithfulness, answer_relevancy, context_precision],
                llm=evaluator.judge_llm,
                embeddings=evaluator.judge_embeddings,
                raise_exceptions=False,
            )

            # Extract scores
            scores = result.scores if hasattr(result, "scores") else result
            if isinstance(scores, list):
                avg = defaultdict(float)
                for entry in scores:
                    for k, v in entry.items():
                        avg[k] += v
                for k in avg:
                    avg[k] /= len(scores)
                scores = avg

            update_evaluation(
                tape_name,
                "complete",
                faithfulness=float(scores.get("faithfulness", 0)),
                answer_relevancy=float(scores.get("answer_relevancy", 0)),
                context_precision=float(scores.get("context_precision", 0)),
            )
            logger.info(f"Evaluation complete for tape '{tape_name}'")

        except Exception as e:
            logger.error(f"Evaluation failed for tape '{tape_name}': {e}")
            update_evaluation(tape_name, "failed", error_message=str(e))

    def _generate_test_pairs(self, chunks: list[str]) -> list[dict]:
        """Use the LLM to generate synthetic Q&A pairs from chunk text."""
        if not self.synthesizer or not self.synthesizer.client:
            return []

        combined = "\n\n---\n\n".join(chunks[:5])
        prompt = (
            "Generate exactly 3 question-answer pairs from the text below. "
            "Return ONLY valid JSON: [{\"question\": \"...\", \"ground_truth\": \"...\"}]\n\n"
            f"TEXT:\n{combined[:4000]}"
        )

        try:
            if self.synthesizer.provider == "anthropic":
                resp = self.synthesizer.client.messages.create(
                    model=self.synthesizer.model_name,
                    max_tokens=1000,
                    messages=[{"role": "user", "content": prompt}],
                )
                raw = resp.content[0].text
            else:
                resp = self.synthesizer.client.chat.completions.create(
                    model=self.synthesizer.model_name,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.0,
                )
                raw = resp.choices[0].message.content

            import json
            # Extract JSON from response (handle markdown code fences)
            raw = raw.strip()
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[1].rsplit("```", 1)[0]
            return json.loads(raw)
        except Exception as e:
            logger.error(f"Failed to generate test pairs: {e}")
            return []

    def get_evaluation(self, tape_name: str) -> dict | None:
        """Return the latest evaluation scores for a tape."""
        ev = get_latest_evaluation(tape_name)
        if not ev:
            return None
        return {
            "status": ev.status,
            "faithfulness": ev.faithfulness,
            "answer_relevancy": ev.answer_relevancy,
            "context_precision": ev.context_precision,
            "error": ev.error_message,
        }

    # ── RAG pipeline (synchronous for now) ──

    def generate_response(
        self,
        query: str,
        tape_ids: list[str] | None = None,
        chat_history: list[dict] | None = None,
        omni_mode: bool = False,
        top_k: int = 5,
        use_hyde: bool = False,
        use_reranker: bool = True,
        max_tokens: int = 8192,
        temperature: float = 0.1,
    ) -> dict:
        """Full RAG: rewrite → HyDE → classify → retrieve → generate."""
        if self.synthesizer is None or self.synthesizer.client is None:
            return {
                "answer": "[!] No LLM provider configured. Go to settings to select a provider.",
                "source_tapes": [],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        if self.player is None:
            return {
                "answer": "[!] No tapes loaded. Ingest documents first.",
                "source_tapes": [],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        # Determine which tapes to search
        loaded = self.get_loaded_tape_ids()
        if not omni_mode and tape_ids:
            loaded = [t for t in tape_ids if t in loaded]

        if not loaded:
            return {
                "answer": "No tapes are currently loaded. Toggle at least one tape on.",
                "source_tapes": [],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        # Query rewriting
        history_dicts = chat_history or []
        search_query = query
        if history_dicts:
            search_query = self.synthesizer.rewrite_query(query, history_dicts)

        # HyDE: generate a hypothetical answer and use it for retrieval
        if use_hyde:
            search_query = self.synthesizer.generate_hyde(search_query)

        # Intent classification
        intent = self.synthesizer.classify_intent(search_query)

        # Toggle reranker on the player if needed
        if self.player.use_reranker != use_reranker:
            self.player.use_reranker = use_reranker

        # Retrieval
        use_omni = omni_mode or len(loaded) > 1
        results = self.player.play(
            search_query,
            top_k=top_k,
            omni=use_omni,
            intent=intent,
        )

        # Filter results to loaded tapes (skip filter in omni mode — search all)
        if not omni_mode:
            results = [r for r in results if r.get("tape") in loaded]

        # Generation
        answer = self.synthesizer.generate_answer(
            query,
            results,
            chat_history=history_dicts,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        source_tapes = list({r.get("tape", "unknown") for r in results})

        return {
            "answer": answer,
            "source_tapes": source_tapes,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
