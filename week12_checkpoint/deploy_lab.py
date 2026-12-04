"""CSC 5930/9010  Week 12  Deployment checkpoint: the GROUP file.  Edit this file and REPORT.md (and deploy/).

Run  python selfcheck.py  any time. Unfinished TODOs show as 'not yet', never as a crash.
Do NOT edit toyserve.py, shop.py or selfcheck.py: the TA re-runs your files next to pristine copies of those.
"""
import shop as _shop                      # provided; used by TODO 6

# ---- WHO YOU ARE (4 or 5 members). Roles: Serving lead, Cost and cloud lead, Model lead, Reliability lead,
#      Demo and integration lead. With 4 members, one person holds both Reliability and Demo.
GROUP_NAME = "ResearchRoots"
GROUP = [("Xiangqi Wan", "Serving lead"), ("Hairui Yin", "Cost and cloud lead"),
         ("Mingsheng Zheng", "Model lead; Demo and integration lead"), ("Ruihao Zhang", "Reliability lead")]

# ---- PART B: your serving configuration for the toy server (see toyserve.py). Change it, run
#      `python toyserve.py`, and look for a config that meets the targets at 10 and 100 users on as few GPUs as you can.
# Tuning log (python toyserve.py; full table in REPORT.md section 5):
#   static/8/no cache/bf16      -> 10 users: 20 tasks, p95 TTFT 6.18 s; 100 users: 0 tasks           (misses)
#   continuous/128/no cache     -> 100 users: KV pool full, p95 TPOT 466 ms, 0 tasks                 (misses)
#   + prefix cache, bf16        -> 100 users: p95 TTFT 1.98 s, 137 tasks                             (misses)
#   + 8-bit weights             -> 10 users: 103 tasks; 100 users: p95 TTFT 1.11 s, TPOT 54 ms, 164 tasks (MEETS)
#   + 8-bit KV as well          -> 100 users: p95 TPOT 60.5 ms                                       (misses by 0.5 ms)
CONFIG = {"batching": "continuous", "max_batch": 128, "prefix_cache": True, "weight_bits": 8, "kv_bits": 16, "replicas": 1}

# ---- PART D/B: your decision, as numbers. The self-check recomputes your claimed cost from these.
CHOICE = {
    "model_class": "hosted",
    "model_name": "Gemini 3.5 Flash-Lite (gemini-3.5-flash-lite) primary, conditional on free-tier access; fallback qwen3:1.7b Q4_K_M via Ollama on the laptop",
    # Our Week 11 harness (w11_checkpoint_c, 24 tasks x 8 trials, guarded agent): pass@1 0.917, 95% CI 0.869-0.948.
    # That harness drives a scripted simulated bookstore model, not Gemini; see REPORT.md section 3 for the real-model evidence.
    "harness_pass_rate": 0.917,
    "environment": "hosted_api",
    "fallback_environment": "laptop",
    "gpu_price_hr": None,                 # not renting GPUs; Lambda H100 SXM $4.89/h is used only for the break-even in REPORT.md
    "api_price_in_per_m": 0.30,           # Gemini 3.5 Flash-Lite paid-tier input price (we use the free tier; $0 spent)
    "api_price_out_per_m": 2.50,          # output price; cached input $0.03/M = 10% of input (storage $1/M-token-hour excluded)
    "price_date_checked": "2026-12-01",
    "price_source": "https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite",
    "expected_tasks_per_month": 100,      # planning assumption from ResearchRoots experiments/deployment_costs.json
    "expected_gpu_utilization": None,
    # Course workload 62,400 in / 1,800 out per task with 55,000 cached (hypothetical; no caching achieved in our app):
    # (7,400 x 0.30 + 55,000 x 0.03 + 1,800 x 2.50) / 1e6 x 1000 = $8.37. Uncached it would be $23.22.
    "claimed_cost_per_1k_tasks": 8.37,
}

# ======================= PART A: serving math (20 points) =======================
def kv_bytes_per_token(layers=32, kv_heads=8, head_dim=128, nbytes=2):
    """TODO 1. Bytes of KV cache for ONE token: 2 (K and V) x layers x KV heads x head size x bytes per number.
    Hint: Llama-3-8B-like defaults give 131,072 (128 KiB)."""
    return 2 * layers * kv_heads * head_dim * nbytes

def max_users(ctx, hbm_gb=80, weights_gb=16, reserve=0.10, kv_bytes=131072):
    """TODO 2. How many requests, each holding `ctx` tokens of KV cache, fit on the GPU?
    free memory = hbm_gb x 1e9 x (1 - reserve) - weights_gb x 1e9;  answer = whole requests (round down).
    Hint: ctx=8192 on the defaults gives 52 (slide 13)."""
    free = hbm_gb * 1e9 * (1 - reserve) - weights_gb * 1e9
    if free <= 0:
        return 0
    return int(free // (ctx * kv_bytes))

def api_cost_per_1k_tasks(prompt_tokens, cached_tokens, out_tokens, price_in, price_out, cache_discount=0.10):
    """TODO 3. Dollars for 1,000 tasks on a hosted API. Prices are $ per MILLION tokens. Per task:
    (prompt_tokens - cached_tokens) at price_in, plus cached_tokens at price_in x cache_discount, plus out_tokens at price_out.
    Hint: (62400, 55000, 1800, 3, 15) gives 65.70; with cached_tokens=0 it gives 214.20."""
    fresh = (prompt_tokens - cached_tokens) * price_in
    cached = cached_tokens * price_in * cache_discount
    out = out_tokens * price_out
    return (fresh + cached + out) / 1e6 * 1000

def gpu_cost_per_1k_tasks(price_per_hr, replicas, tasks_per_hour_capacity, utilization):
    """TODO 4. Dollars for 1,000 tasks on GPUs you rent: you pay for every GPU-hour whether or not it is busy.
    cost per hour = price_per_hr x replicas;  tasks served per hour = tasks_per_hour_capacity x utilization (0 to 1).
    Hint: (3.99, 1, 9000, 0.5) gives about 0.89."""
    served_per_hour = tasks_per_hour_capacity * utilization
    if served_per_hour <= 0:
        raise ValueError("utilization and capacity must be positive")
    return price_per_hr * replicas / served_per_hour * 1000

def breakeven_tasks_per_month(gpu_price_hr, replicas, api_cost_per_1k, hours=720):
    """TODO 5. Tasks per month above which an always-on GPU deployment is cheaper than the API.
    GPU bill = gpu_price_hr x replicas x hours;  API cost per task = api_cost_per_1k / 1000.  Hint: (3.99, 1, 65.70) is about 43,700."""
    gpu_bill = gpu_price_hr * replicas * hours
    api_per_task = api_cost_per_1k / 1000.0
    return gpu_bill / api_per_task

# ======================= PART C: reliability (idempotency) =======================
def make_key(run_id, step):
    """TODO 6a. A key that names the INTENDED action, not the attempt: built from the run and the step.
    The same run and step must always give the same key; a different step must give a different key; never use the clock."""
    return f"{run_id}:step-{int(step)}"

def place_order(shop, book, qty, idem_key=None):
    """TODO 6b. The server side of an idempotent order. If idem_key is given and shop.results already holds it,
    return the stored order id and charge nothing. Otherwise charge (shop.charge), store the result under the key
    (if there is one) and return the order id. Without a key, behave like a plain charge."""
    if idem_key is not None and idem_key in shop.results:
        return shop.results[idem_key]          # seen before: same order, no second charge
    oid = shop.charge(book, qty)
    if idem_key is not None:
        shop.results[idem_key] = oid
    return oid
