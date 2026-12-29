# BogoPulse Creative Agent

BuildSprint 2026 — Category 2 (Merchant Growth) AI Agent for Peshawar merchants sharing a campaign budget.

> Project scaffold placeholder. Agent logic and UI will be added in subsequent steps.

# BogoPulse Creative Agent

BuildSprint 2026 — Category 2 (Merchant Growth) submission for multi-merchant campaign planning with margin guardrails, mid-flow constraint revisions, creative brief generation, and human-in-the-loop approval.

- **Live App URL:** https://my-agent-654270447080.asia-south1.run.app
- **GitHub Repository:** https://github.com/SAM66R-GIT/buildsprint-merchant-agent
- **Google Cloud Project ID:** `gdp-event-eg3h2a`
- **Cloud Run Region & Service:** `asia-south1`, `my-agent`

## Overview

BogoPulse Creative Agent is a FastAPI web application deployed on Google Cloud Run that joins merchant, sales, and customer datasets to recommend growth campaigns across Peshawar merchants while enforcing discount caps and minimum margin floors. Before finalizing any plan, it surfaces an auditable step trace, option comparisons, merchant-level creative briefs, and an explicit approval step.

## Agent Architecture & Tools

The agent executes a four-step pipeline before pausing for human sign-off:

1. `query_linked_metrics` — Joins merchant, sales, and customer records (90 sales across 40 customers and 3 merchants: Qissa Brew Café, Aura Studio, and Khyber Threads) to compute historical revenue and margin baselines.
2. `segment_customers` — Evaluates customer segments (`budget_students`, `weekend_regulars`, `high_value_dormant`) and selects the primary target segment.
3. `compare_campaigns` — Evaluates Option A vs. Option B against each merchant's discount cap and minimum margin floor, rejecting non-compliant options and recalculating under mid-flow revisions.
4. `gemini_synthesis` — Produces executive rationale and creative keywords (lighting, framing, typography, offer hooks), then waits for explicit `Approve Campaign` confirmation.

## Google Cloud Services Used

- **Cloud Run** — Hosts and serves the live `my-agent` container service in `asia-south1`.
- **Agent Platform (Vertex AI)** — Enabled in `gdp-event-eg3h2a` (`aiplatform.googleapis.com`) with GenAI environment configuration; `gemini_synthesis` currently falls back to `local_fallback` when live Vertex AI synthesis is unavailable.
- **Cloud Build** — Builds the container image from `Dockerfile` and source.
- **Artifact Registry** — Stores built images (`cloud-run-source-deploy`).
- **Cloud Storage** — Stages source archives during builds.
- **Cloud Shell** — Used for IAM bindings and `gcloud` deployment commands.

## Repository Structure

- `app.py` — FastAPI application, agent pipeline, revision simulator, and approval flow.
- `Dockerfile` — Container build definition for Cloud Run.
- `requirements.txt` — Python dependencies.
- `data/merchants.json` — Merchant profiles, caps, and margin floors.
- `data/customers.json` — Customer segments and activity records.
- `data/sales.json` — Historical transaction records.
- `README.md` — Project documentation and test results.
- `.gitignore` — Git ignore rules.

## Test Scenario Results (Including Failures)

| Scenario | Expected Outcome | Result | Notes |
| --- | --- | --- | --- |
| Rs 50,000 Initial Plan | Reject non-compliant option; select compliant plan with margin badges | **Passed** | Rejected Option A (Qissa Brew Café at 34.06% margin below 35% floor; Aura Studio exceeded 15% discount cap); selected Option B (Rs 203,200 projected revenue, Rs 78,690 profit, 4.06x ROAS, all cards `MARGIN OK`). |
| Mid-Flow Revision (Rs 40k + Salon 15% Cap) | Recalculate allocations, show diff, preserve margins | **Passed** | Updated budget shares and kept all three merchants compliant under the tighter budget and cap. |
| Human-in-the-Loop Approval | Require confirmation before marking approved | **Passed** | `Approve Campaign` triggered a confirmation prompt and recorded an approved state with timestamp. |
| Cloud Run Initial Deploy | Container build and service rollout succeed | **Failed, then Fixed** | Initial deploy hit `PERMISSION_DENIED` on the default compute service account; resolved by granting `roles/cloudbuild.builds.builder` (`cloudbuild.builds.builder`), `roles/storage.objectViewer` (`storage.objectViewer`), and `roles/artifactregistry.writer` (`artifactregistry.writer`). |
| Live `gemini_synthesis` Call | Return live Vertex AI synthesis output | **Fallback / Partial** | Executed in `local_fallback` mode during verification runs rather than returning a live Vertex AI generation response. |