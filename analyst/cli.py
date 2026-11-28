"""python -m analyst.cli "What was net revenue by region last quarter?" """
import sys

from analyst import agent, usage
from analyst.config import load_env, model_name
from analyst.llm import ModelError, OpenAIModel


def main() -> None:
    load_env()
    if len(sys.argv) < 2:
        sys.exit('usage: python -m analyst.cli "your question"')
    try:
        model = OpenAIModel(model_name())
        a = agent.ask(" ".join(sys.argv[1:]), model)
    except (ModelError, FileNotFoundError) as exc:
        sys.exit(str(exc))
    usage.record(a, "cli", "cli", model.model)
    print(f"[{a.status}] {a.message}")
    if a.sql:
        print("\n" + a.sql + "\n")
    if a.rows:
        print(" | ".join(a.columns))
        for row in a.rows[:20]:
            print(" | ".join(str(v) for v in row))
    print(f"\n{a.attempts} attempt(s), {a.seconds}s, {a.input_tokens} in / {a.output_tokens} out tokens")


if __name__ == "__main__":
    main()
