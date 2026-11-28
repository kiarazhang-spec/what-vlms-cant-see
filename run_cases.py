#!/usr/bin/env python3
"""
run_cases.py -- batch runner for the Spatial VLM case log.

Reads rows with Status == "To run" from the Case Log sheet, sends each
(image(s), instruction) pair DIRECTLY to the provider's own API
(no aggregator in the middle) with a FIXED prompt template
(temperature 0, no chat history -- every call is stateless,
like opening a brand-new chat each time), and writes back
model name/version/date + verbatim output, then marks the row "Ran".

Judgment (Correct / Partially correct / Incorrect) and F-coding stay
MANUAL -- this script never judges.

Supported providers (prefix selects the provider):
    openai/gpt-4o                 -> OPENAI_API_KEY
    gemini/gemini-2.0-flash       -> GEMINI_API_KEY

Get keys:
    OpenAI : https://platform.openai.com/api-keys   (needs billing enabled)
    Gemini : https://aistudio.google.com/app/apikey (free tier available)
Keys stay in YOUR environment. Never paste them into chat.

Setup:
    pip install openpyxl requests pillow
    export OPENAI_API_KEY="sk-..."
    export GEMINI_API_KEY="AIza..."

Usage:
    # 1. In Google Sheets: File -> Download -> .xlsx, put it next to your
    #    case-images/ folder, then:
    python run_cases.py --xlsx Spatial-VLM-Case-Log-EN.xlsx --images ./case-images

    # 2. Check the plumbing without spending money or touching any API:
    #    (dry-run needs NO api keys and makes NO network calls)
    python run_cases.py --xlsx Spatial-VLM-Case-Log-EN.xlsx --images ./case-images --dry-run

    # 3. Re-upload the xlsx to Google Sheets when done.

Column contract (Case Log sheet, header row 3):
    A=Case ID, F=image file(s, comma-separated), G=instruction,
    L/M=model1 name/output, O/P=model2 name/output,
    R/S=open-model name/output, Z=status.
"""

import argparse
import base64
import datetime
import io
import json
import os
import sys
import time

import openpyxl
import requests

try:
    from PIL import Image
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

MAX_EDGE = 1568  # downscale long edge; keeps API cost sane

DEFAULT_PROMPT = ("Look at this image and answer the question. "
                  "Give only the answer, no explanation: {question}")
DEFAULT_PROMPT_MULTI = ("Look at these images and answer the question. "
                        "Give only the answer, no explanation: {question}")

HEADER_ROW = 3
COL = {"case_id": 1, "images": 6, "instruction": 7, "status": 26}
MODEL_SLOTS = [
    {"name": 12, "output": 13},  # Model 1
    {"name": 15, "output": 16},  # Model 2
    {"name": 18, "output": 19},  # Open model
]
PROVIDERS = {"openai", "gemini"}


def load_image_raw(path):
    with open(path, "rb") as f:
        raw = f.read()
    if HAVE_PIL:
        try:
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            img.thumbnail((MAX_EDGE, MAX_EDGE), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=88)
            raw = buf.getvalue()
        except Exception as e:  # noqa: BLE001
            print(f"    [warn] PIL resize failed for {path}: {e}; sending original")
    return raw


def post_with_retry(url, headers, payload, timeout=120):
    last_err = None
    for attempt in range(3):
        try:
            r = requests.post(url, headers=headers,
                              data=json.dumps(payload), timeout=timeout)
            if r.status_code == 429 or 500 <= r.status_code < 600:
                last_err = f"HTTP {r.status_code}: {r.text[:300]}"
                time.sleep(2 ** attempt * 2)
                continue
            if not r.ok:
                # 4xx: fail fast with the API's message -- retrying is pointless
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
            return r.json()
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            last_err = str(e)
            time.sleep(2 ** attempt * 2)
    raise RuntimeError(f"API call failed after 3 attempts: {last_err}")


def call_openai(api_key, model_id, image_paths, prompt_text, max_tokens):
    parts = [{"type": "text", "text": prompt_text}]
    for p in image_paths:
        b64 = base64.b64encode(load_image_raw(p)).decode()
        parts.append({"type": "image_url",
                      "image_url": {"url": "data:image/jpeg;base64," + b64}})
    # Reasoning models (e.g. gpt-6-sol) reject `temperature` and expect
    # `max_completion_tokens` instead of `max_tokens`.
    data = post_with_retry(
        "https://api.openai.com/v1/chat/completions",
        {"Authorization": f"Bearer {api_key}",
         "Content-Type": "application/json"},
        {"model": model_id,
         "messages": [{"role": "user", "content": parts}],
         "max_completion_tokens": max_tokens})
    return data["choices"][0]["message"]["content"].strip()


def call_gemini(api_key, model_id, image_paths, prompt_text, max_tokens):
    parts = [{"text": prompt_text}]
    for p in image_paths:
        b64 = base64.b64encode(load_image_raw(p)).decode()
        parts.append({"inline_data": {"mime_type": "image/jpeg",
                                      "data": b64}})
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model_id}:generateContent")
    # key via header (never in the URL, so it can't leak into error messages)
    data = post_with_retry(
        url,
        {"Content-Type": "application/json", "x-goog-api-key": api_key},
        {"contents": [{"parts": parts}],
         "generationConfig": {"temperature": 0,
                              "maxOutputTokens": max_tokens}})
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()


CALLERS = {"openai": call_openai, "gemini": call_gemini}
KEY_ENV = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}


def parse_models(spec):
    out = []
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        if "/" not in item:
            sys.exit(f"error: model {item!r} needs a provider prefix, "
                     f"e.g. openai/gpt-4o or gemini/gemini-2.0-flash")
        provider, model_id = item.split("/", 1)
        if provider not in PROVIDERS:
            sys.exit(f"error: unknown provider {provider!r} "
                     f"(use: {sorted(PROVIDERS)})")
        out.append((provider, model_id))
    if len(out) > 3:
        sys.exit("error: the sheet has 3 model slots; pass at most 3 --models")
    if not out:
        sys.exit("error: no models given")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", required=True)
    ap.add_argument("--images", required=True,
                    help="folder with <CaseID>_<view>.jpg files")
    ap.add_argument("--models",
                    default="openai/gpt-4o,gemini/gemini-2.0-flash",
                    help="comma-separated provider/model-id pairs (max 3)")
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--max-tokens", type=int, default=2000,
                    help="token budget per call; reasoning models burn part of "
                         "it on thinking tokens, so keep this generous")
    ap.add_argument("--sheet", default="Case Log")
    ap.add_argument("--dry-run", action="store_true",
                    help="no API keys needed, no network calls, no cost; "
                         "writes [DRY RUN] placeholders -- use a COPY of the xlsx")
    args = ap.parse_args()

    models = parse_models(args.models)
    keys = {}
    if not args.dry_run:
        missing = []
        for provider, _ in models:
            key = os.environ.get(KEY_ENV[provider])
            if not key:
                missing.append(KEY_ENV[provider])
            keys[provider] = key
        if missing:
            sys.exit(f"error: missing env vars: {', '.join(sorted(set(missing)))} "
                     f"(or use --dry-run)")

    wb = openpyxl.load_workbook(args.xlsx)
    if args.sheet not in wb.sheetnames:
        sys.exit(f"error: sheet {args.sheet!r} not found")
    ws = wb[args.sheet]
    today = datetime.date.today().isoformat()

    ran, skipped = 0, 0
    for r in range(HEADER_ROW + 1, ws.max_row + 1):
        case_id = ws.cell(r, COL["case_id"]).value
        status = ws.cell(r, COL["status"]).value
        if not case_id or not str(case_id).startswith("T"):
            continue  # skip EX- examples and empty rows
        status = (ws.cell(r, COL["status"]).value or "").strip()
        if status == "To run":
            pass  # fresh row
        elif status == "Ran":
            # resume: re-enter only if some requested model output is empty
            if not any(ws.cell(r, slot["output"]).value in (None, "")
                       for (_, _), slot in zip(models, MODEL_SLOTS)):
                continue
            print(f"[{case_id}] resuming: filling empty outputs...")
        else:
            continue
        instruction = (ws.cell(r, COL["instruction"]).value or "").strip()
        img_cell = (ws.cell(r, COL["images"]).value or "").strip()
        if not instruction or not img_cell:
            print(f"  [skip] {case_id}: missing instruction or image filename")
            skipped += 1
            continue
        img_names = [s.strip() for s in img_cell.replace(";", ",").split(",")
                     if s.strip()]
        img_paths = [os.path.join(args.images, n) for n in img_names]
        missing = [p for p in img_paths if not os.path.exists(p)]
        if missing:
            print(f"  [skip] {case_id}: image not found: {missing}")
            skipped += 1
            continue

        tmpl = args.prompt or (DEFAULT_PROMPT_MULTI if len(img_paths) > 1
                               else DEFAULT_PROMPT)
        prompt_text = tmpl.format(question=instruction)
        print(f"[{case_id}] {len(img_paths)} image(s), {len(models)} model(s)...")
        ok = True
        for (provider, model_id), slot in zip(models, MODEL_SLOTS):
            out_cell = ws.cell(r, slot["output"])
            if out_cell.value not in (None, ""):
                print(f"    [skip] {provider}/{model_id}: output cell already filled")
                continue
            if args.dry_run:
                text = f"[DRY RUN] {provider}/{model_id} would answer here."
            else:
                try:
                    text = CALLERS[provider](keys[provider], model_id,
                                             img_paths, prompt_text,
                                             args.max_tokens)
                except Exception as e:  # noqa: BLE001
                    print(f"    [ERROR] {provider}/{model_id}: {e}")
                    ok = False
                    continue
            ws.cell(r, slot["name"]).value = f"{provider}/{model_id} / {today}"
            out_cell.value = text
            print(f"    [ok] {provider}/{model_id}: {text[:60]!r}...")
            time.sleep(1)  # be polite to the APIs
        if ok:
            ws.cell(r, COL["status"]).value = "Ran"
            ran += 1
        wb.save(args.xlsx)  # save after every row: crash-safe
        print(f"  -> saved ({case_id})")

    print(f"\ndone: {ran} case(s) ran, {skipped} skipped.")


if __name__ == "__main__":
    main()
