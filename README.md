# shopfloor

A self-contained, multi-language coding benchmark derived from real-world Python, C++17, TypeScript, and Rust projects, built to compare local and frontier LLMs side-by-side in both **agentic tool-calling** and **one-shot** modes.

Zero Python third-party dependencies — stdlib only.

## Tasks (12 total)

| Task ID | Language | Difficulty | Source Repo | Focus |
| --- | --- | --- | --- | --- |
| `py_sapwood_retrieval` | Python | medium | `Sapwood-kv` | Generator exhaustion, `max_tokens` greedy skip, `min_relevance` filter |
| `py_sapwood_protocol` | Python | medium | `Sapwood-kv` | Short-read loop, clean vs partial EOF, frame limits, UTF-8/JSON chunk budgeting |
| `py_vllm_triton_patcher` | Python | hard | `vllm-gfx1030` | AST-safe `tl.dot` rewriter preserving decorator stacks, idempotency, fp32/fp16 |
| `cpp_kotorgl_mat4` | C++17 | easy | `kotor-gl` | Column-major `Mat4` multiply, right-handed rotation, singular inverse, `look_at` |
| `cpp_kotorgl_atifs` | C++17 | medium | `kotor-gl` | `ATI_fragment_shader` → GLSL modifier order, alpha rep, partial masks, `DOT4` |
| `cpp_gfx1030_quant_dot` | C++17 | hard | `vllm-gfx1030` | `dot2c_bf16`, W4A8 `sdot4` group-32 dot, symmetric INT8 group-32 quantization |
| `ts_burl_format_kv` | TypeScript | easy | `BurlIDE` | `KEY=VALUE` quote/CRLF parsing, shell-quoted CLI arg tokenizer, token formatting |
| `ts_burl_diff_parser` | TypeScript | medium | `BurlIDE` | Unified diff `/dev/null` & CRLF fixes, split rows, dynamic markdown backtick fences |
| `ts_burl_template_store` | TypeScript | medium | `BurlIDE` | Strict template validation, immutable defaults, `skip`/`overwrite`/`rename` merge |
| `rs_paddock_ratelimit` | Rust | medium | `Paddock` | Bounded `max_keys` eviction, monotonic clock safety, post-lockout reset, pruning |
| `rs_capybara_svg_chart` | Rust | medium | `capybara` | XML escaping without double-escape, `NaN`/`Inf` resilience, bar goal classes |
| `rs_burl_ssrf_security` | Rust | hard | `BurlIDE` | IPv4/IPv6 SSRF bypasses (IPv4-mapped, NAT64, 6to4, Teredo, IMDS), git-ref & env guards |

Each task has:
- `starter/`: starting buggy/incomplete files + public smoke tests (`run_tests` in agent mode)
- `grade/`: hidden grading tests overlaid only at grading time (prevents test tampering)
- `reference/`: verified reference solution

## Verification Toolchains

- **Python**: native `python3 -m unittest`
- **C++17**: native `g++ -std=c++17 -O2 -Wall -Wextra`
- **TypeScript**: native Node 24 `node --test` (built-in TypeScript stripping)
- **Rust**: `docker run --rm --network=none rust:slim` (`rustc --edition 2021 --test`, zero crates.io fetches)

## Quick Start

```bash
# List all tasks
python3 bench.py list

# Sanity-check every task (starter fails grading, reference passes public + grading)
python3 bench.py validate
```

### Benchmark a model

```bash
# Run a local OpenAI-compatible model in both agentic tool-use and one-shot modes
python3 bench.py run \
  --base-url http://localhost:8000/v1 \
  --model qwen4-35b-a3b \
  --mode both \
  --max-turns 12

# Run against another host or hosted API endpoint
python3 bench.py run \
  --base-url http://<host>:8000/v1 \
  --model inkling-2-mini \
  --mode both

# Compare thinking levels (auto-labeled on the leaderboard)
python3 bench.py run \
  --base-url http://localhost:8000/v1 \
  --model inkling-2-mini \
  --thinking low \
  --mode both

# Disable thinking or cap reasoning tokens (vLLM thinking_token_budget)
python3 bench.py run --base-url http://localhost:8000/v1 --model qwen4-35b-a3b --thinking off --mode both
python3 bench.py run --base-url http://localhost:8000/v1 --model inkling-2-mini --thinking-budget 4096 --mode both

# Filter to specific languages or tasks
python3 bench.py run \
  --base-url http://localhost:8000/v1 \
  --model qwen4-35b-a3b \
  --mode agent \
  --lang python,cpp
```

### Compare models

```bash
# Compare all saved runs in results/
python3 bench.py compare

# Markdown output (ready for a blog post or README)
python3 bench.py compare --markdown

# Compare specific run files
python3 bench.py compare results/*_qwen4_*_agent.json results/*_inkling_*_agent.json

# Inspect failed tasks and failure modes in detail
python3 bench.py inspect results/<run>.json
```

### Generate leaderboard graphics

Render high-DPI dark-mode PNG leaderboards from all schema v2 runs in `results/` into `charts/` (`01_overall_suite_leaderboard.png`, `02_per_task_oneshot_leaderboard.png`, `03_per_task_agent_leaderboard.png`):

```bash
uv run --with matplotlib --with pillow python3 charts/generate_charts.py
```

## Scoring

- **`Pass` / `Pass%`**: Strict binary `pass@1` across all hidden grading assertions.
- **`Weighted`**: Difficulty-weighted score (`easy=1`, `medium=2`, `hard=3`; 25 max points across the 12 tasks).
- **`Subtest%`**: Mean per-task subtest pass rate parsed from `unittest`, `node --test`, `rustc --test`, and C++ `SUBTESTS: P/N` (compile/extract errors score `0%`).
- **`E/M/H` & `Py/C++/TS/Rs`**: Pass ratios broken down by difficulty and language.
- **`Tok/Pass`**: Total completion tokens divided by solved tasks (compares verbose thinking vs concise models).
- **Failure Modes**: Classifies every failure into `hidden_fail`, `public_fail`, `compile_error`, `truncated`, `max_turns`, `extract_error`, `timeout`, or `api_error`.

## Thinking Controls (`--thinking` & `--thinking-budget`)

- **`--thinking {off,none,minimal,low,medium,high,xhigh,max}`**: Sends `reasoning_effort` (a soft chat-template hint for models trained to follow reasoning effort levels). `--thinking off` sends both `reasoning_effort: "none"` and `chat_template_kwargs: {"enable_thinking": false}` so it disables thinking on both `reasoning_effort`-based models and `enable_thinking`-based models (Qwen/DeepSeek).
- **`--thinking-budget <N>` (`thinking_token_budget`)**: Enforces a **hard GPU-side cap on reasoning tokens** inside vLLM's sampler. Once a request generates `N` tokens inside a reasoning block (after `<think>` / reasoning start marker), vLLM forces the closing reasoning token (`</think>`) so the model immediately transitions to emitting the final code/answer instead of burning its output budget or hanging in a thought loop.
  - **Server requirement**: vLLM requires the server to be launched with `--reasoning-parser` (and/or `--reasoning-config`) so it knows the model's start/end reasoning tokens — otherwise vLLM rejects requests with `thinking_token_budget` with HTTP 400.
  - **Mistral tokenizer caveat**: with `--tokenizer-mode=mistral`, unpatched vLLM may accept `thinking_token_budget` without enforcing it if `[THINK]`/`[/THINK]` are tokenized as plain text instead of their special control token IDs.
- **Truncation diagnostics**: results record `finish_reason`, `peak_request_tokens` (prompt + completion of the largest single request; equal to the server's `max_model_len` when the context runs out), and `reasoning_chars`. Agent mode also records `finish_reasons` and `truncated_turns`, and no longer counts a length-truncated turn without tool calls as a normal finish. Failed oneshot transcripts keep a `reasoning_tail` to help spot loops.

## Notes

- All endpoints use standard OpenAI `/v1/chat/completions` (`--api-key` or `$OPENAI_API_KEY`, defaulting to `EMPTY` for local OpenAI-compatible servers such as vLLM, llama.cpp, or Ollama).
- Both `--max-tokens` and `--timeout` default to `0` (uncapped / no HTTP timeout) so reasoning models aren't prematurely cut off; pass explicit values if needed. Note that reverse proxies or API gateways may still enforce their own upstream timeouts, so hit your inference endpoint directly for very long uncapped runs.
- Full transcripts and failing grading outputs are saved under `results/*.json` (use `--no-transcript` for compact files).

## Security & Sandboxing

- Rust tasks compile and run inside `--network=none` Docker containers (`rust:slim`).
- Python, C++17, and TypeScript tasks compile and execute model-generated code directly on the host in temporary directories. If you are evaluating untrusted models or endpoints, run the harness inside an isolated container or VM.

## License

MIT — see [LICENSE](LICENSE).
