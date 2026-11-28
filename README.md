# What VLMs Still Can't See

**Failure modes of vision-language models on everyday photos and spoken questions**

Wenxi Zhang · Independent Researcher · November 2026
Report: [`report/what-vlms-cant-see.pdf`](report/what-vlms-cant-see.pdf)

Vision-language models can name the objects in a photograph yet fail at the
spatial understanding everyday interaction requires: *which* object, *where*,
*how far*, *how many*. This repository is the open case library behind the
report: 40 real first-person photographs, each paired with a natural
spoken-style question and a human ground truth, run on two flagship VLMs under
one fixed protocol, judged by a human, and coded with a six-class failure
taxonomy.

## Headline finding

Failures are stage-specific, not random:

- **Occlusion breaks perception first** — all five T2 failures are F1 (the
  occluded target was never located).
- **Metric estimation fails as measurement** — all four T4 failures are F3.
- **Viewpoint change flips relational judgments** — objects are recognized in
  both views while the spatial relation silently reverses.

| | T1 | T2 | T3 | T4 | Overall |
|---|---|---|---|---|---|
| Model 1 (`openai/gpt-6-sol`) | 6/10 | 5/10 | 8/10 | 3/10 | 22/40 (55.0%) |
| Model 2 (`gemini/gemini-4-argon`) | 9/10 | 7/10 | 9/10 | 10/10 | 35/40 (87.5%) |
| Human baseline | 10/10 | 10/10 | 10/10 | 10/10 | 40/40 |

Full-credit Correct counts. Partially correct and Incorrect counts, the failure
matrix, and all limitations are in the report.

## Task types and failure codes

| Task | What it tests |
|---|---|
| T1 Spatial referring | Locating a target by ordinal position, hierarchy, or containment |
| T2 Occlusion reasoning | Identifying a partially hidden object |
| T3 Viewpoint change | Same question across two viewpoints (5 pairs) |
| T4 Spatial measurement | Distance, size, or count from a single photo (25% / 50% tolerance rule) |

F1 Perception · F2 Relational reasoning · F3 Metric estimation ·
F4 Reference frame · F5 Viewpoint invariance · F6 Deixis/memory.
The primary code marks the earliest broken stage. Only Incorrect rows are coded.

## What's here

| Path | Contents |
|---|---|
| `Spatial-VLM-Case-Log-EN.xlsx` | The case log: scene descriptions, questions verbatim, ground truths, human baseline, verbatim model outputs, judgments, F-codes, notes, codebook, dashboard |
| `case-images/` | The 40 photographs, `<CaseID>.jpg` |
| `run_cases.py` | Batch runner: direct provider APIs, one fixed prompt, stateless calls |
| `METHODS.md` | The full model-run protocol |
| `provenance/` | Frozen runner from the pilot run, dated terminal run logs, MD5 checksums |
| `report/` | The technical report (PDF) |

**About the images.** The released photographs are resized to a 1568 px long
edge — the same size the runner sends to each model — and all EXIF metadata
(including location) has been removed. The checksums in `provenance/` are of
the original full-resolution files and therefore will not match these copies.

## Reproducing a run

```bash
pip install openpyxl requests pillow
export OPENAI_API_KEY="..."
export GEMINI_API_KEY="..."

# check the plumbing first: no API keys needed, no network calls
python run_cases.py --xlsx Spatial-VLM-Case-Log-EN.xlsx --images ./case-images --dry-run
```

The runner only fills rows whose status is `To run`; judgment and coding are
always manual. Model IDs are provider pointers, and outputs from a later run
are not expected to match the recorded ones exactly.

## Citation

```bibtex
@techreport{zhang2026vlmscantsee,
  author      = {Wenxi Zhang},
  title       = {What {VLMs} Still Can't See: Failure Modes of Vision-Language
                 Models on Everyday Photos and Spoken Questions},
  institution = {Independent},
  year        = {2026},
  month       = nov,
  url         = {https://github.com/kiarazhang-spec/what-vlms-cant-see}
}
```

## License

Code (`run_cases.py`, `provenance/*.py`): MIT — see [`LICENSE`](LICENSE).
Data (photographs, case log, report): CC BY 4.0 — see [`LICENSE-DATA.md`](LICENSE-DATA.md).
