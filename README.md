# product-parser

A production-grade Python script that extracts structured product data from raw, unstructured text using the OpenAI API.

Given messy input like:

```
"Nike Air Max 90 – great for running, just ₹4,500 only!"
```

It returns clean, validated JSON:

```json
{ "name": "Nike Air Max 90", "price": 4500.0, "category": "Footwear" }
```

---

## Project Structure

```
product-parser/
├── product_parser.py       # Core extraction logic (both approaches)
├── test_inputs.py          # 8 test cases + results writer
├── requirements.txt        # Python dependencies
├── .env.example            # API key template (safe to commit)
├── sample_outputs/
│   └── results.json        # Output from a real test run
└── README.md               # This file
```

---

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/product-parser.git
cd product-parser
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv
source venv/bin/activate        # macOS/Linux
venv\Scripts\activate           # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure your API key

Create a `.env` file in the project root:

```
OPENAI_API_KEY=sk-...your-key-here...
```

> **Never commit your `.env` file.** It is already listed in `.gitignore`.

---

## Running the Parser

### Quick demo (5 built-in samples, both approaches)

```bash
python product_parser.py
```

### Full test suite (8 cases → saves results to `sample_outputs/results.json`)

```bash
python test_inputs.py
```

### Use it as a module in your own code

```python
from product_parser import parse_product

result = parse_product(
    "ASUS ROG Strix laptop, gaming, 16GB RAM, priced at 1,20,000 INR",
    approach="function_calling"   # or "json_mode"
)
print(result)
# {'name': 'ASUS ROG Strix Laptop', 'price': 120000.0, 'category': 'Gaming Laptops'}
```

---

## Real Test Results

Both approaches were tested against 8 diverse inputs using `gpt-5.4-mini`. All passed.

### Function Calling — 8/8 ✅

| # | Input | name | price | category |
|---|---|---|---|---|
| 1 | Nike Air Max 90 – just ₹4,500 only! | Nike Air Max 90 | 4500.0 | Footwear |
| 2 | Sony WH-1000XM5 \| Electronics \| $349.99 | Sony WH-1000XM5 Wireless Headphones | 349.99 | Electronics |
| 3 | Handmade brown leather wallet, approx 850 rupees | Handmade Brown Leather Wallet | 850.0 | Accessories |
| 4 | Organic green tea powder — no price listed | Organic Green Tea Powder | null | Health & Wellness |
| 5 | ASUS ROG Strix laptop, priced at 1,20,000 INR | ASUS ROG Strix Laptop | 120000.0 | Gaming Laptops |
| 6 | Vintage ceramic coffee mug, €24.50 | Vintage Ceramic Coffee Mug | 24.5 | Kitchenware |
| 7 | Some item, really nice, you should buy it | Some item | null | General Merchandise |
| 8 | Apple MacBook Air M3 13-inch — £1,099 | Apple MacBook Air M3 13-inch | 1099.0 | Laptops & Computers |

### JSON Mode — 8/8 ✅

| # | Input | name | price | category |
|---|---|---|---|---|
| 1 | Nike Air Max 90 – just ₹4,500 only! | Nike Air Max 90 | 4500.0 | running shoes |
| 2 | Sony WH-1000XM5 \| Electronics \| $349.99 | Sony WH-1000XM5 | 349.99 | Electronics |
| 3 | Handmade brown leather wallet, approx 850 rupees | Handmade brown leather wallet | 850.0 | accessories |
| 4 | Organic green tea powder — no price listed | Organic green tea powder | null | health & wellness |
| 5 | ASUS ROG Strix laptop, priced at 1,20,000 INR | ASUS ROG Strix laptop | 120000.0 | gaming |
| 6 | Vintage ceramic coffee mug, €24.50 | Vintage ceramic coffee mug | 24.5 | kitchenware |
| 7 | Some item, really nice, you should buy it | Some item | null | unspecified |
| 8 | Apple MacBook Air M3 13-inch — £1,099 | Apple MacBook Air M3 13-inch | 1099.0 | laptops & computers |

---

## Output Schema

Every successful parse returns a dict with these keys:

```json
{
  "name":     "string  — cleaned product name",
  "price":    "float   — numeric price, OR null if not found",
  "category": "string  — inferred or stated category"
}
```

**Key rule:** `price` is `null` when missing, never `0`. Zero could mean "free"; `null` means "unknown".

---

## Design Decisions

### Why two approaches?

Both **Function Calling** and **JSON Mode** solve the same problem but with different trade-offs. Implementing both lets you switch strategies depending on your model tier, latency budget, or reliability requirements.

### Validation is separate from parsing

`validate_product()` is deliberately decoupled from the API calls. This makes it easy to unit-test the validation logic in isolation, and ensures both approaches go through identical post-processing.

### Retry with exponential backoff

`call_with_retry()` handles `RateLimitError`, `APITimeoutError`, and server errors with configurable retries and doubling wait times (1s → 2s → 4s). Non-retryable 4xx errors are re-raised immediately.

### Model choice: `gpt-5.4-mini`

Chosen as the latest efficient model from OpenAI, offering improved accuracy and a larger context window (400,000 tokens) while remaining cost-effective for high-volume product extraction tasks. Average response time in real tests was under 1 second per call.

### Currency normalisation

Prices are stored as raw numeric values in the original currency (e.g. `4500.0` for ₹4,500, `120000.0` for ₹1,20,000 lakh format). Currency conversion is out of scope — downstream systems handle FX if needed.

---

## Approach Comparison: Function Calling vs JSON Mode

| Dimension | Function Calling | JSON Mode |
|---|---|---|
| **Schema enforcement** | ✅ Hard — model *must* match the defined schema | ⚠️ Soft — relies on prompt wording |
| **Field type safety** | ✅ Guaranteed (types defined in tool schema) | ⚠️ Model may return wrong types |
| **Null handling** | ✅ Explicit `null` in schema | ⚠️ Model may omit field or return `0` |
| **Category consistency** | ✅ Properly capitalised (e.g. "Footwear", "Gaming Laptops") | ⚠️ Inconsistent casing (e.g. "running shoes", "gaming") |
| **Name cleanliness** | ✅ Cleaner, consistently capitalised | ⚠️ Sometimes lowercase or inconsistent |
| **Prompt complexity** | ✅ Shorter system prompt needed | ⚠️ Requires precise prompt to stay on-schema |
| **Debuggability** | ✅ Tool call + arguments clearly separated | ⚠️ Errors mixed into free-form text |
| **Model support** | ⚠️ Requires tool-use capable models | ✅ Available on all chat models |
| **Latency** | 0.6–1.7s per call | 0.6–2.0s per call |

### Verdict: Function Calling is more reliable

This was clearly demonstrated in the real test run:

- **Category casing** — Function Calling returned `"Footwear"`, `"Health & Wellness"`, `"Gaming Laptops"`, `"General Merchandise"`. JSON Mode returned `"running shoes"`, `"gaming"`, `"health & wellness"`, `"unspecified"` — inconsistent and harder to use in downstream systems.
- **Name cleanliness** — Function Calling consistently capitalised names (`"Handmade Brown Leather Wallet"`, `"ASUS ROG Strix Laptop"`). JSON Mode returned lowercase (`"Handmade brown leather wallet"`, `"ASUS ROG Strix laptop"`).
- **Schema is enforced at the API level** — the model cannot deviate from field types or add commentary.
- **Null is explicit** — both handled null correctly here, but JSON Mode is more likely to return `0` or `"N/A"` in edge cases without the schema constraint.

JSON Mode is a viable fallback for simpler use cases or when using models without tool-use support.

---

## Error Handling

| Scenario | Behaviour |
|---|---|
| API key missing | `openai.AuthenticationError` raised immediately |
| Rate limit hit | Retried up to 3 times with exponential backoff |
| Server error (5xx) | Retried up to 3 times with exponential backoff |
| Malformed JSON response | `ValueError` logged; `parse_product()` returns `None` |
| Empty name or category | `ValueError` logged; `parse_product()` returns `None` |
| Non-positive price | Treated as `null`, warning logged |

---

## Dependencies

| Package | Version | Purpose |
|---|---|---|
| `openai` | ≥ 1.14.0 | OpenAI Python SDK (v1 client) |
| `python-dotenv` | ≥ 1.0.0 | Load `OPENAI_API_KEY` from `.env` |

---

## License

MIT
