# LLM Benchmark Dashboard

A lightweight web dashboard for configuring language model API endpoints, executing concurrent load tests with configurable token budgets, and visualizing performance metrics such as throughput, TPOT, decoding TPS, and prefill TPS.

## Features

- Manage multiple LLM service definitions with custom headers and request body templates.
- Configure benchmark workloads with adjustable prompt/output token targets, concurrency, and request counts.
- Execute benchmarks asynchronously against one or more services and collect latency, throughput, and token processing metrics.
- Compare historical benchmark runs in a visual dashboard.

## Getting Started

### Backend

1. Create a virtual environment and install dependencies:

   ```bash
   cd backend
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Launch the FastAPI server (serves the API and static dashboard):

   ```bash
   uvicorn app.main:app --reload
   ```

   The application will be available at <http://localhost:8000>.

### Frontend

The dashboard is a static bundle served directly by the FastAPI app from the `frontend/` directory. Any changes to `index.html`, `styles.css`, or `app.js` are picked up immediately when you refresh the browser.

## Configuring Services

- **Endpoint** – Provide the base URL for the LLM generation endpoint.
- **Headers** – Optional JSON map of HTTP headers (e.g., authorization tokens).
- **Body Template** – JSON request payload supporting `{{prompt}}`, `{{max_output_tokens}}`, and `{{request_index}}` placeholders.
- **HTTP Method & Timeout** – Choose the verb and timeout used for requests.

## Running Benchmarks

1. Select one or more services to test.
2. Define input and output token budgets, concurrency, and total request count per service.
3. Optionally customize the prompt template and preview the generated prompt text.
4. Launch the benchmark. Progress is tracked in the history table; selecting a row reveals per-service metrics including throughput, latency percentiles, TPOT (time per output token), decoding TPS, and prefill TPS.

## Extending

The benchmarking engine is implemented in `backend/app/benchmark_manager.py`. It can be extended to persist results, integrate with additional telemetry sources, or support alternative payload schemas.
