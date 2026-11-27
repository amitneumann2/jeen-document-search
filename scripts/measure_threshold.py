"""Measure similarity scores to choose the default --min-score and compare strategies.

Runs relevant queries (answer is in the sample docs) and irrelevant queries (off-topic)
against the indexed chunks. For each strategy it prints the top-1 score and whether
the top-1 chunk contains the expected answer.

Usage (from the project root, after indexing both sample docs with all 3 strategies):
    python -m scripts.measure_threshold
"""

from src.chunking import STRATEGIES
from src.db import get_connection, search_chunks
from src.embeddings import embed_query

# (query, texts of which at least one must appear in the correct chunk).
# "login issue" is broad: any chunk from the login section counts.
RELEVANT = [
    ("login issue", ("Login Issue", "sign-in", "sign in")),
    ("the password reset email never arrived", ("reset link",)),
    ("my account is locked after too many wrong passwords", ("5 failed sign-in attempts",)),
    ("I lost my phone and cannot get the 2FA code", ("recovery code",)),
    ("can I get a refund on my annual plan", ("refunded in full within 14 days",)),
    ("what happens if my card payment fails", ("retries the charge",)),
]
IRRELEVANT = [
    "best pasta recipe with tomatoes",
    "weather forecast for the weekend",
    "how to change a flat car tire",
    "history of the Roman Empire",
    "who won the football world cup",
]


def top1(conn, vector, strategy):
    """Return (score, chunk_text) of the best chunk for one strategy."""
    score, _, _, _, text = search_chunks(conn, vector, 1, strategy)[0]
    return score, text


def main() -> None:
    """Run all queries and print per-strategy scores, hit/miss, and a suggested threshold."""
    conn = get_connection()
    strategies = list(STRATEGIES)
    header = f"{'query':55}" + "".join(f"{s:>16}" for s in strategies)
    scores = {s: {"rel": [], "irr": [], "hits": 0} for s in strategies}

    print("RELEVANT (top-1 score, ✓ = top-1 chunk contains the expected answer)")
    print(header)
    for query, expected in RELEVANT:
        vec = embed_query(query)
        cells = []
        for s in strategies:
            score, text = top1(conn, vec, s)
            hit = any(e.lower() in text.lower() for e in expected)
            scores[s]["rel"].append(score)
            scores[s]["hits"] += hit
            cells.append(f"{score:.4f} {'✓' if hit else '✗'}")
        print(f"{query:55}" + "".join(f"{c:>16}" for c in cells))

    print("\nIRRELEVANT (top-1 score)")
    print(header)
    for query in IRRELEVANT:
        vec = embed_query(query)
        cells = []
        for s in strategies:
            score, _ = top1(conn, vec, s)
            scores[s]["irr"].append(score)
            cells.append(f"{score:.4f}")
        print(f"{query:55}" + "".join(f"{c:>16}" for c in cells))
    conn.close()

    print("\nSUMMARY")
    for s in strategies:
        rel, irr = scores[s]["rel"], scores[s]["irr"]
        print(f"{s:10} hits {scores[s]['hits']}/{len(RELEVANT)} | relevant min {min(rel):.4f} "
              f"avg {sum(rel)/len(rel):.4f} | irrelevant max {max(irr):.4f} avg {sum(irr)/len(irr):.4f} | "
              f"gap {min(rel) - max(irr):+.4f} | midpoint {(min(rel) + max(irr)) / 2:.4f}")
    all_rel = [x for s in strategies for x in scores[s]["rel"]]
    all_irr = [x for s in strategies for x in scores[s]["irr"]]
    print(f"\nALL STRATEGIES: lowest relevant {min(all_rel):.4f}, highest irrelevant {max(all_irr):.4f}, "
          f"midpoint {(min(all_rel) + max(all_irr)) / 2:.4f}")


if __name__ == "__main__":
    main()
