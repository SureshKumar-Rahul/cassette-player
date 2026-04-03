import os
import json
import logging
from pathlib import Path
from rich.console import Console
from rich.table import Table
from datasets import Dataset

# Ragas imports
from ragas import evaluate
from ragas.metrics import (
    faithfulness,
    answer_relevancy,
    context_precision,
    context_recall
)

# Ragas currently requires LangChain wrappers to pass models into the evaluation pipeline
from langchain_openai import ChatOpenAI
from langchain_openai import OpenAIEmbeddings
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_community.embeddings import HuggingFaceEmbeddings
from collections import defaultdict

logger = logging.getLogger("CassetteAI")
console = Console()

class CassetteEvaluator:
    """
    Handles the scientific evaluation of the RAG pipeline using Ragas.
    Measures Context Precision, Context Recall, Faithfulness, and Answer Relevance.
    """
    def __init__(self, provider: str, model_name: str, api_base: str):
        self.provider = provider.lower()
        self.model_name = model_name
        self.api_base = api_base
        
        # Ragas requires a "Judge" LLM and Embedding Model to score the outputs.
        # We wrap our configured provider into LangChain interfaces for Ragas.
        
        
        # Determine the correct API key from environment
        key_name = f"{self.provider.upper()}_API_KEY" if self.provider != "openai" else "OPENAI_API_KEY"
        if self.provider == "ollama":
            api_key = "ollama"
        else:
            api_key = os.getenv(key_name)
            if not api_key:
                logger.error(f"Missing {key_name}. The Evaluator requires the API key to be set in the environment.")
                raise ValueError(f"Missing {key_name}")

        # Configure the Judge LLM
        if self.provider == "anthropic":
            self.judge_llm = ChatAnthropic(
                model_name=model_name,
                anthropic_api_key=api_key,
                temperature=0.0
            )
        elif self.provider == "gemini":
            self.judge_llm = ChatGoogleGenerativeAI(
                model=model_name,
                google_api_key=api_key,
                temperature=0.0
            )
        else:
            # Universal fallback for OpenAI, Groq, Ollama, etc.
            self.judge_llm = ChatOpenAI(
                model=model_name,
                api_key=api_key,
                base_url=api_base,
                temperature=0.0
            )
        
        # Configure the Judge Embeddings (for context precision scoring)
        try:
            if self.provider == "openai":
                self.judge_embeddings = OpenAIEmbeddings(
                    model="text-embedding-3-small",
                    api_key=api_key,
                    base_url=api_base
                )
            elif self.provider == "gemini":
                # Gemini embedding model name often needs 'models/' prefix depending on the library version
                self.judge_embeddings = GoogleGenerativeAIEmbeddings(
                    model="models/text-embedding-004",
                    google_api_key=api_key
                )
            else:
                # Default fallback for Ollama, Groq, etc. 
                # Local generation models (like gemma, llama) often don't support embeddings.
                # We use HuggingFace sentence-transformers since it's already a dependency.
                self.judge_embeddings = HuggingFaceEmbeddings(
                    model_name="all-MiniLM-L6-v2"
                )
        except Exception:
            logger.warning(f"Could not initialize custom embeddings for {self.provider}. Falling back to HuggingFace default.")
            self.judge_embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

    def run_evaluation(self, eval_file: Path, player, synthesizer) -> None:
        """
        Reads a JSON file of test questions, runs them through Cassette AI, 
        and uses Ragas to mathematically score the pipeline.
        """
        if not eval_file.exists():
            logger.error(f"Evaluation file not found: {eval_file}")
            logger.info("Hint: Create a JSON file like: [{\"question\": \"...\", \"ground_truth\": \"...\"}]")
            return

        try:
            with open(eval_file, 'r', encoding='utf-8') as f:
                test_cases = json.load(f)
        except Exception as e:
            logger.error(f"Failed to parse evaluation JSON: {e}")
            return

        questions = []
        ground_truths = []
        answers = []
        contexts = []

        console.print(f"[bold blue]Running {len(test_cases)} test cases through the pipeline...[/bold blue]")

        for i, test in enumerate(test_cases):
            q = test.get("question")
            gt = test.get("ground_truth")
            
            if not q or not gt:
                logger.warning(f"Skipping invalid test case #{i+1} (Missing question or ground_truth)")
                continue
                
            # 1. Retrieve Context
            results = player.play(q, top_k=5, omni=False) # Evaluate local tape retrieval
            retrieved_chunks = [res["text"] for res in results]
            
            # 2. Synthesize Answer
            ans = synthesizer.generate_answer(q, results, max_tokens=2048)
            
            questions.append(q)
            ground_truths.append(gt)
            answers.append(ans)
            contexts.append(retrieved_chunks)
            
            console.print(f"[dim]Processed test {i+1}/{len(test_cases)}...[/dim]")

        if not questions:
            logger.error("No valid test cases were processed.")
            return

        # Build HuggingFace Dataset required by Ragas
        data = {
            "question": questions,
            "answer": answers,
            "contexts": contexts,
            "ground_truth": ground_truths
        }
        dataset = Dataset.from_dict(data)

        console.print("[bold yellow]Initializing Ragas Evaluation (This may take a while)...[/bold yellow]")
        
        try:
            # Run the math
            result = evaluate(
                dataset=dataset,
                metrics=[
                    context_precision,
                    context_recall,
                    faithfulness,
                    answer_relevancy,
                ],
                llm=self.judge_llm,
                embeddings=self.judge_embeddings,
                raise_exceptions=False
            )
            
            # Print beautiful results table
            self._print_results_table(result)
            
        except Exception as e:
            logger.error(f"Ragas evaluation failed: {e}")

    def _print_results_table(self, result):
        """Formats the Ragas scores into a beautiful rich table."""
        table = Table(title="🧪 Cassette AI Evaluation Results (RAGAS)")
        
        table.add_column("Metric", style="cyan")
        table.add_column("Score (0.0 - 1.0)", justify="right")
        table.add_column("Meaning", style="dim")

        # In modern Ragas, the result is an EvaluationResult object with a .scores attribute
        try:
            # Try to get scores as a dict
            scores = result.scores if hasattr(result, 'scores') else result
            
            # If scores is a list of dicts (per-question), average them
            if isinstance(scores, list):
                avg_scores = defaultdict(float)
                for entry in scores:
                    for k, v in entry.items():
                        avg_scores[k] += v
                for k in avg_scores:
                    avg_scores[k] /= len(scores)
                scores = avg_scores

            metrics_map = {
                "context_precision": "Did we fetch the right chunks (Signal vs Noise)?",
                "context_recall": "Did we find all the chunks needed to answer the question?",
                "faithfulness": "Did the LLM hallucinate, or stick strictly to the context?",
                "answer_relevancy": "Did the LLM actually answer the user's specific question?"
            }

            for metric_id, meaning in metrics_map.items():
                score = scores.get(metric_id, 0)
                table.add_row(
                    metric_id.replace("_", " ").title(),
                    f"{float(score):.4f}",
                    meaning
                )
        except Exception as e:
            logger.error(f"Error formatting results table: {e}")
            # Final fallback: just print what we have
            console.print(result)

        console.print("\n")
        console.print(table)
        console.print("[dim]Scores closer to 1.0 are better. Use these metrics to scientifically tune --chunk-size and --top-k![/dim]\n")
