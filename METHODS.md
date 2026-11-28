# Model-run protocol (Spatial VLM case log)

This documents exactly how model outputs in the case log were produced.
Intended for the technical report's Methods section and the open case-library repo.

## Models

| Slot | Provider | Model ID | Accessed | Tier |
|------|----------|----------|----------|------|
| Model 1 | OpenAI | `openai/gpt-6-sol` | 2026-10-14 | flagship reasoning |
| Model 2 | Google | `gemini/gemini-4-argon` | 2026-10-14 | flagship reasoning |

Model IDs are provider-assigned pointers; the access date (recorded per row in
the log's name/version/date columns) serves as the version pin.

## Prompt

One fixed template for every case and every model (substituting the case's
verbatim English question from the log's Instruction column):

> Look at this image and answer the question. Give only the answer, no explanation: {question}

For multi-image cases (e.g. T3 viewpoint pairs): "Look at these images and ...".

## Call protocol

- One fresh, stateless API call per (case, model). No chat history, no system
  prompt beyond the provider default — equivalent to opening a brand-new chat
  for each case.
- Run once, record once. Outputs are never re-rolled or cherry-picked.
- Direct provider APIs only (no aggregator): `api.openai.com/v1/chat/completions`
  and `generativelanguage.googleapis.com/v1beta/models/...:generateContent`.

## Parameters

- `temperature`: 0 for Gemini (sent in `generationConfig`); provider default
  for OpenAI, whose reasoning-tier API rejects the temperature parameter.
- `max_completion_tokens` (OpenAI) / `maxOutputTokens` (Gemini): 2000.
  Reasoning models consume part of this budget on thinking tokens; 2000 leaves
  comfortable headroom for short answers.
- `reasoning_effort` / thinking level: provider default (not overridden).

## Image preprocessing

Images are downscaled client-side before upload (PIL thumbnail, long edge
1568 px, JPEG quality 88) to keep API cost predictable. Originals are archived
with MD5 checksums (`provenance/checksums_<date>.txt`).

## Judgment and coding (human, not automated)

- Correctness: judged manually against the Ground Truth column
  (`Correct` / `Partially correct` / `Incorrect`). No LLM-as-judge.
- T4 tolerance rule: relative error ≤25% Correct, >25–50% Partially, >50%
  Incorrect; counts exact = Correct, ±1 = Partially, ±2+ = Incorrect. One
  judgment is stricter than the rule: T4-009 Model 1 (24% error) was judged
  Partially as a conservative borderline call (report Section 2.3).
- Failure codes (F1–F6): assigned manually after judgment; primary code marks
  the earliest broken stage. First five codes co-calibrated with a second rater.

## Provenance per formal run

- Dated snapshot of the runner script (`run_cases_<date>.py`)
- MD5 checksums of the exact images sent
- Terminal run log (`run-log_<date>.txt`, via `tee`)
- The `.xlsx` itself: model name/version/date + verbatim outputs + judgments
