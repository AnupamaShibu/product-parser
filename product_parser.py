"""
product_parser.py
-----------------
Extracts structured product data (name, price, category) from raw unstructured text
using the OpenAI API via two approaches:
  1. Function Calling  – strict schema enforcement via tool_choice (primary)
  2. JSON Mode         – response_format json_object (bonus/comparison)

Both approaches include:
  - Input validation
  - Retry with exponential backoff
  - Graceful error handling
"""

import json
import os
import time
import logging
from typing import Optional

from dotenv import load_dotenv
from openai import OpenAI, APIError, RateLimitError, APITimeoutError

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

MODEL = "gpt-5.4-mini"
MAX_RETRIES = 3
BACKOFF_BASE = 2  # seconds


# ---------------------------------------------------------------------------
# Tool / Function Schema  (Approach 1 – Function Calling)
# ---------------------------------------------------------------------------

PRODUCT_TOOL = {
    "type": "function",
    "function": {
        "name": "extract_product",
        "description": (
            "Extract structured product information from unstructured text. "
            "If the price is not mentioned or cannot be determined, set price to null. "
            "Always infer a reasonable category from context."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "The product name, cleaned and properly capitalised."
                },
                "price": {
                    "type": ["number", "null"],
                    "description": (
                        "The numeric price as a positive float in the original currency value "
                        "(e.g. 4500.0 for ₹4,500). Return null if price is absent or unclear."
                    )
                },
                "category": {
                    "type": "string",
                    "description": (
                        "A concise product category (e.g. Footwear, Electronics, Accessories, "
                        "Health & Wellness, Gaming Laptops). Infer from context if not explicit."
                    )
                }
            },
            "required": ["name", "price", "category"]
        }
    }
}


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_product(data: dict) -> dict:
    """
    Validate and normalise a parsed product dictionary.

    Rules:
      - name  : non-empty string
      - price : positive float  OR  None  (never 0)
      - category: non-empty string

    Parameters
    ----------
    data : dict
        Raw parsed product data.

    Returns
    -------
    dict
        Validated product dict with keys: name, price, category.

    Raises
    ------
    ValueError
        If name or category are missing/empty, or if price is malformed.
    """
    # --- name ---
    name = data.get("name", "").strip()
    if not name:
        raise ValueError("Validation failed: 'name' is missing or empty.")

    # --- price ---
    raw_price = data.get("price")
    if raw_price is None:
        price = None
    else:
        try:
            price = float(raw_price)
        except (TypeError, ValueError):
            raise ValueError(f"Validation failed: 'price' is not numeric — got {raw_price!r}")
        if price <= 0:
            # Treat zero or negative as "not found"
            logger.warning("Price was %s (≤ 0); treating as null.", price)
            price = None

    # --- category ---
    category = data.get("category", "").strip()
    if not category:
        raise ValueError("Validation failed: 'category' is missing or empty.")

    return {"name": name, "price": price, "category": category}


# ---------------------------------------------------------------------------
# Retry helper
# ---------------------------------------------------------------------------

def call_with_retry(fn, *args, **kwargs):
    """
    Call `fn(*args, **kwargs)` with exponential backoff on transient API errors.

    Retries on: RateLimitError, APITimeoutError, APIError (5xx).
    Raises immediately on non-retryable errors.

    Parameters
    ----------
    fn : callable
        The API call function to execute.
    *args, **kwargs
        Arguments forwarded to `fn`.

    Returns
    -------
    Any
        Return value of `fn`.

    Raises
    ------
    Exception
        Re-raises the last exception if all retries are exhausted.
    """
    last_exc = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return fn(*args, **kwargs)
        except (RateLimitError, APITimeoutError) as exc:
            last_exc = exc
            wait = BACKOFF_BASE ** attempt
            logger.warning(
                "Transient error on attempt %d/%d: %s. Retrying in %ds…",
                attempt, MAX_RETRIES, exc, wait
            )
            time.sleep(wait)
        except APIError as exc:
            if exc.status_code and exc.status_code >= 500:
                last_exc = exc
                wait = BACKOFF_BASE ** attempt
                logger.warning(
                    "Server error %d on attempt %d/%d. Retrying in %ds…",
                    exc.status_code, attempt, MAX_RETRIES, wait
                )
                time.sleep(wait)
            else:
                raise  # Non-retryable (4xx client errors)
    raise last_exc


# ---------------------------------------------------------------------------
# Approach 1 — Function Calling
# ---------------------------------------------------------------------------

def parse_with_function_calling(text: str) -> dict:
    """
    Extract product data using OpenAI Function Calling (tool_choice forced).

    The model is constrained to always invoke the `extract_product` tool,
    guaranteeing a structured response that matches the defined JSON schema.

    Parameters
    ----------
    text : str
        Raw unstructured product description.

    Returns
    -------
    dict
        Validated dict with keys: name, price, category.

    Raises
    ------
    ValueError
        If the model response is malformed or validation fails.
    """
    logger.info("[Function Calling] Parsing: %s", text[:80])

    def _call():
        return client.chat.completions.create(
            model=MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a product data extraction assistant. "
                        "Extract the product name, price, and category from the user's text. "
                        "Always call the extract_product function. "
                        "If price is not mentioned, pass null for price."
                    )
                },
                {"role": "user", "content": text}
            ],
            tools=[PRODUCT_TOOL],
            tool_choice={"type": "function", "function": {"name": "extract_product"}}
        )

    response = call_with_retry(_call)

    # Parse tool call arguments
    message = response.choices[0].message
    if not message.tool_calls:
        raise ValueError("Model did not return a tool call.")

    tool_call = message.tool_calls[0]
    try:
        raw_data = json.loads(tool_call.function.arguments)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Failed to parse tool call arguments as JSON: {exc}") from exc

    return validate_product(raw_data)


# ---------------------------------------------------------------------------
# Approach 2 — JSON Mode (Bonus)
# ---------------------------------------------------------------------------

def parse_with_json_mode(text: str) -> dict:
    """
    Extract product data using OpenAI JSON Mode (response_format: json_object).

    The model is prompted to return a JSON object directly. Less strict than
    Function Calling — relies on prompt engineering for schema adherence.

    Parameters
    ----------
    text : str
        Raw unstructured product description.

    Returns
    -------
    dict
        Validated dict with keys: name, price, category.

    Raises
    ------
    ValueError
        If the model response is malformed or validation fails.
    """
    logger.info("[JSON Mode] Parsing: %s", text[:80])

    def _call():
        return client.chat.completions.create(
            model=MODEL,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a product data extraction assistant. "
                        "Always respond with a valid JSON object containing exactly these keys:\n"
                        '  "name"     : string  — the product name\n'
                        '  "price"    : number or null  — numeric price (e.g. 4500.0), '
                        "null if not found\n"
                        '  "category" : string  — product category\n'
                        "Do not include any extra keys or commentary."
                    )
                },
                {"role": "user", "content": text}
            ]
        )

    response = call_with_retry(_call)

    raw_text = response.choices[0].message.content
    try:
        raw_data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Failed to parse JSON mode response: {exc}\nRaw: {raw_text}") from exc

    return validate_product(raw_data)


# ---------------------------------------------------------------------------
# Unified entry point
# ---------------------------------------------------------------------------

def parse_product(
    text: str,
    approach: str = "function_calling"
) -> Optional[dict]:
    """
    Parse a product description and return structured data.

    Parameters
    ----------
    text : str
        Raw unstructured product description.
    approach : str
        Either "function_calling" (default) or "json_mode".

    Returns
    -------
    dict or None
        Validated product dict, or None on unrecoverable error.
    """
    try:
        if approach == "json_mode":
            return parse_with_json_mode(text)
        return parse_with_function_calling(text)
    except ValueError as exc:
        logger.error("Validation/parse error: %s", exc)
        return None
    except Exception as exc:
        logger.error("Unexpected error: %s", exc)
        return None


# ---------------------------------------------------------------------------
# CLI demo
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    samples = [
        "Nike Air Max 90 – great for running, just ₹4,500 only!",
        "Sony WH-1000XM5 | Wireless Headphones | Electronics | $349.99",
        "Handmade brown leather wallet, costs approx 850 rupees, accessories",
        "Organic green tea powder — no price listed, health & wellness",
        "ASUS ROG Strix laptop, gaming, 16GB RAM, priced at 1,20,000 INR",
    ]

    print("\n" + "=" * 60)
    print("  PRODUCT PARSER  —  Function Calling Approach")
    print("=" * 60)
    for i, sample in enumerate(samples, 1):
        print(f"\n[{i}] Input : {sample}")
        result = parse_product(sample, approach="function_calling")
        print(f"    Output: {json.dumps(result, indent=None, ensure_ascii=False)}")

    print("\n" + "=" * 60)
    print("  PRODUCT PARSER  —  JSON Mode Approach")
    print("=" * 60)
    for i, sample in enumerate(samples, 1):
        print(f"\n[{i}] Input : {sample}")
        result = parse_product(sample, approach="json_mode")
        print(f"    Output: {json.dumps(result, indent=None, ensure_ascii=False)}")
