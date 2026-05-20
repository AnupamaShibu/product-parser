"""
test_inputs.py
--------------
Runs all test cases through both parsing approaches and writes results to
sample_outputs/results.json.

Usage:
    python test_inputs.py
"""

import json
import os
import time
import logging
from pathlib import Path

from product_parser import parse_product

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------

TEST_INPUTS = [
    {
        "id": 1,
        "description": "Indian currency with informal phrasing",
        "text": "Nike Air Max 90 – great for running, just ₹4,500 only!",
        "notes": "Tests rupee symbol extraction and informal text handling"
    },
    {
        "id": 2,
        "description": "Pipe-delimited with USD price and explicit category",
        "text": "Sony WH-1000XM5 | Wireless Headphones | Electronics | $349.99",
        "notes": "Tests clean structured-ish text and dollar amount"
    },
    {
        "id": 3,
        "description": "Approximate price in words with rupees",
        "text": "Handmade brown leather wallet, costs approx 850 rupees, accessories",
        "notes": "Tests 'approx' qualifier and category inference"
    },
    {
        "id": 4,
        "description": "No price given — should return null",
        "text": "Organic green tea powder — no price listed, health & wellness",
        "notes": "Tests null price handling when explicitly absent"
    },
    {
        "id": 5,
        "description": "Indian lakh format price with specs",
        "text": "ASUS ROG Strix laptop, gaming, 16GB RAM, priced at 1,20,000 INR",
        "notes": "Tests lakh-formatted number and filtering irrelevant specs"
    },
    {
        "id": 6,
        "description": "Euro price with mixed language cues",
        "text": "Vintage ceramic coffee mug, handcrafted in Portugal, €24.50, kitchenware",
        "notes": "Tests euro currency and niche category"
    },
    {
        "id": 7,
        "description": "Completely vague input with no price or clear category",
        "text": "Some item, really nice, you should buy it",
        "notes": "Tests graceful degradation on ambiguous input"
    },
    {
        "id": 8,
        "description": "GBP price and compound product name",
        "text": "Apple MacBook Air M3 13-inch — £1,099 — laptops & computers",
        "notes": "Tests GBP and compound product name extraction"
    },
]


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def run_tests(approaches: list[str] = ("function_calling", "json_mode")) -> dict:
    """
    Run all TEST_INPUTS through each approach and return a combined results dict.

    Parameters
    ----------
    approaches : list[str]
        Approaches to test. Defaults to both available approaches.

    Returns
    -------
    dict
        Structured results keyed by approach name.
    """
    all_results = {
        "meta": {
            "total_inputs": len(TEST_INPUTS),
            "approaches_tested": list(approaches),
            "model": "gpt-5.4-mini"
        },
        "results": {}
    }

    for approach in approaches:
        logger.info("=" * 55)
        logger.info("Running approach: %s", approach)
        logger.info("=" * 55)

        approach_results = []

        for case in TEST_INPUTS:
            logger.info("[%d/%d] %s", case["id"], len(TEST_INPUTS), case["description"])

            start = time.perf_counter()
            output = parse_product(case["text"], approach=approach)
            elapsed = round(time.perf_counter() - start, 3)

            result = {
                "id": case["id"],
                "description": case["description"],
                "notes": case["notes"],
                "input": case["text"],
                "output": output,
                "success": output is not None,
                "elapsed_seconds": elapsed
            }

            approach_results.append(result)
            status = "✓" if output is not None else "✗"
            logger.info("  %s  →  %s  (%.3fs)", status, json.dumps(output, ensure_ascii=False), elapsed)

        success_count = sum(1 for r in approach_results if r["success"])
        all_results["results"][approach] = {
            "summary": {
                "total": len(TEST_INPUTS),
                "success": success_count,
                "failed": len(TEST_INPUTS) - success_count,
                "success_rate": f"{success_count / len(TEST_INPUTS) * 100:.1f}%"
            },
            "cases": approach_results
        }

        logger.info(
            "Approach '%s' done: %d/%d succeeded.",
            approach, success_count, len(TEST_INPUTS)
        )

    return all_results


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    output_dir = Path("sample_outputs")
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / "results.json"

    logger.info("Starting product parser test suite…")
    results = run_tests(approaches=["function_calling", "json_mode"])

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    logger.info("Results saved to %s", output_path)

    # Print summary table
    print("\n" + "=" * 55)
    print("  SUMMARY")
    print("=" * 55)
    for approach, data in results["results"].items():
        s = data["summary"]
        print(
            f"  {approach:<20}  "
            f"{s['success']}/{s['total']} passed  ({s['success_rate']})"
        )
    print("=" * 55)
    print(f"\nFull results → {output_path}\n")
