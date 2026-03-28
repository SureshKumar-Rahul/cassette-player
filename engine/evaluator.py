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
        
        api_key = os.getenv("OPENAI_API_KEY", "dummy_key") if self.provider != "ollama" else "ollama"
        
        # Configure the Judge LLM
        self.judge_llm = ChatOpenAI(
            model=model_name,
            api_key=api_key,
            base_url=api_base,
            temperature=0.0
        )
        
        # Configure the Judge Embeddings (for context precision scoring)
        # Note: Ragas heavily relies on embeddings for math. We try to use the provider's embedding model.
        # If using Ollama, we default to nomic-embed-text as the judge.
        embed_model = "text-embedding-3-small" if self.provider == "openai" else "nomic-embed-text"
        try:
            self.judge_embeddings = OpenAIEmbeddings(
                model=embed_model,
                api_key=api_key,
                base_url=api_base
            )
        except Exception:
            logger.warning(f"Could not initialize custom embeddings for {provider}. Falling back to default.")
            self.judge_embeddings = OpenAIEmbeddings()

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

        scores = result.copy()

        table.add_row(
            "Context Precision", 
            f"{scores.get('context_precision', 0):.4f}", 
            "Did we fetch the right chunks (Signal vs Noise)?"
        )
        table.add_row(
            "Context Recall", 
            f"{scores.get('context_recall', 0):.4f}", 
            "Did we find all the chunks needed to answer the question?"
        )
        table.add_row(
            "Faithfulness", 
            f"{scores.get('faithfulness', 0):.4f}", 
            "Did the LLM hallucinate, or stick strictly to the context?"
        )
        table.add_row(
            "Answer Relevancy", 
            f"{scores.get('answer_relevancy', 0):.4f}", 
            "Did the LLM actually answer the user's specific question?"
        )

        console.print("\n")
        console.print(table)
        console.print("[dim]Scores closer to 1.0 are better. Use these metrics to scientifically tune --chunk-size and --top-k![/dim]\n")
