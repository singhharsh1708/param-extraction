# AI-assisted extraction of architectural parameters from RISC-V specifications

Coding-challenge submission: prompts that extract implementation-defined
architectural parameters from snippets of the RISC-V ISA Manual, the extracted
results as YAML, and a reproducible runner.

## Contents

| Path | Purpose |
|---|---|
| `prompts/system_prompt.md` | The extraction prompt (task, parameter definition, anti-hallucination rules, schema, few-shot). |
| `prompts/user_template.md` | The per-request user message; `{{SNIPPETS}}` is filled with the input text. |
| `snippets/` | The two ISA Manual snippets from the challenge, as plain text. |
| `results/parameters.yaml` | Extraction output for both snippets. |
| `extract.py` | Runner: sends the prompt + snippets to the model and prints YAML. |
| `requirements.txt` | Python dependency (`anthropic`). |

## 1. LLM used

| Field | Value |
|---|---|
| Model | Claude Opus 4.8 |
| Model ID | `claude-opus-4-8` |
| Context window | 1,000,000 tokens |
| Max output | 128,000 tokens |
| Reasoning | Adaptive thinking (the model decides depth per request) |
| Access | Anthropic Messages API (`client.messages.create`) |

Opus 4.8 was chosen for two properties that matter for this task: the 1M-token
context window lets a whole chapter of the manual be classified in one request
without chunking (relevant to the mentorship's per-chapter YAML goal), and its
literal instruction-following makes the "quote a verbatim trigger phrase or do
not emit the parameter" rule reliable, which is the core of the
hallucination-control strategy below. The same prompt runs on smaller models
(e.g. `claude-haiku-4-5`) for cheaper bulk passes; the prompt is model-agnostic.

## 2. What counts as a parameter

A parameter is a value, option, field behaviour, or choice the specification
deliberately leaves to the implementation or the platform. In the manual these
are signalled by trigger phrases: **"may / might / can"**, **"should /
recommended"**, **"optional / optionally / if implemented / if present / where
supported"**, **"implementation-defined / implementation-specific"**,
**"platform-specific / platform-defined"**, **"UNSPECIFIED / unspecified"**,
**"configurable"**, **"reserved / custom"** for extension space, and the
field-behaviour markers **WARL / WLRL** (a field with an implementation-defined
legal-value set). **"by convention"** is treated as a soft, deviable signal at
`confidence: low` only. A **"shall / must"** clause is not itself a parameter —
it is a *constraint* on a parameter defined nearby.

This vocabulary is what carries the prompt from these two snippets to the whole
manual: WARL/WLRL fields, optional extensions ("if implemented"), configurable
widths ("configurable"), implementation-defined limits and exceptions
("implementation-defined", "UNSPECIFIED"), and platform-defined behaviour
("platform-specific") are the dominant parameter sources across the ISA, and each
has an explicit trigger above.

### Classification scheme

Each parameter carries two orthogonal classifiers, extending the flat
name/description/type/constraints shape requested by the challenge:

- **`type`** — a JSON-schema-compatible data shape so a row can be exported to
  UDB without translation: `integer`, `boolean`, `string`, `enum`, `array`, or
  `object` (an aggregate to be decomposed later).
- **`category`** — the semantic role:
  - `implementation-defined-value` — a concrete value/size the hardware fixes,
  - `optional-feature` — a feature that may or may not be present,
  - `behavioral-choice` — a permitted behaviour among alternatives,
  - `constraint` — a rule that bounds another parameter.

Parameter names are **UPPER_SNAKE_CASE**, matching the parameter-identifier
convention in the RISC-V Unified Database (UDB) named as a Phase-2 target of this
mentorship.

Core fields (`name`, `description`, `type`, `category`, `constraints`, `source`,
`discoverability`) describe the parameter itself. Extraction **metadata** is
isolated under a `provenance` block — `trigger_phrase` (the verbatim substring
that justified the extraction) and `confidence` (`high`/`medium`/`low`, flagging
borderline readings for human review). Keeping metadata out of the parameter
body means the core object can be merged into a parameter file without carrying
tool-specific fields; `source` and `discoverability` stay top-level because they
are genuine ISA properties, not artefacts of extraction.

## 3. Prompt development and refinement

The prompt was developed in three passes against the two challenge snippets. The
failure mode at each stage drove the next change.

**v1 — naive.** "Extract the architectural parameters from this text as YAML."
This over-extracted badly. It restated fixed facts from the CSR snippet
("registers can be read-only") as parameters, and it invented constraints from
general RISC-V knowledge that were not in the text (e.g. concrete cache-line
sizes like 64 bytes). Precision was the problem, not recall.

**v2 — grounded.** Added two rules: *use only the provided text*, and *a
parameter must be signalled by a trigger phrase*. This removed most invented
constraints and cut the CSR false positives, but the model still sometimes
paraphrased a trigger phrase loosely, and it typed parameters inconsistently.

**v3 — auditable (current).** Three additions closed the remaining gaps:

1. **Mandatory verbatim `trigger_phrase`.** The model must quote the exact
   substring that justifies each parameter. This is the single most effective
   anti-hallucination lever: a fabricated parameter has no phrase to quote, so
   the rule to "not emit it" removes it. It also makes every row checkable by a
   reviewer against the source in seconds.
2. **Explicit negative-control rule.** Fixed architectural facts with no trigger
   phrase must be recorded under `rejected_snippets` with a reason, and the
   `parameters` list must be left empty rather than padded. This is what makes
   the model return *nothing* for the CSR-encoding snippet.
3. **The classification scheme and `confidence` field**, so downstream review
   can rank and filter.

## 4. Handling hallucinations

Three mechanisms, in order of impact:

1. **Verbatim grounding.** Every parameter must quote its trigger phrase from the
   input. Fabrications cannot satisfy this, so they are dropped by construction.
2. **Negative controls.** The prompt is explicit that a mandated encoding or
   layout is *not* a parameter. Snippet 2 (Privileged Spec 2.1) is exactly such
   a case: it defines the fixed CSR-address convention and contains no trigger
   phrase, so the correct output is an empty `parameters` list plus a
   `rejected_snippets` entry — not an invented "CSR accessibility" parameter.
   Including a snippet that *should* yield nothing is the sharpest test of
   precision, and the prompt passes it.
3. **Calibrated confidence.** Implied-but-not-named parameters are marked
   `medium`/`low` rather than asserted as `high`, routing uncertain rows to human
   review instead of silently trusting them.

One borderline candidate was considered and deliberately excluded: *which* CSRs
are implemented within the 4,096-entry space is genuinely implementation-defined
in the broader ISA, but the snippet does not state that with a trigger phrase, so
extracting it from this passage would violate the grounding rule. It is noted in
`rejected_snippets` rather than emitted.

## 5. Results

`results/parameters.yaml` contains the extraction for both snippets:

- **Privileged Spec 19.3.1** → three parameters: `cache_capacity`,
  `cache_organization`, `cache_block_size`, each grounded in the
  "implementation-specific" clause, with the NAPOT and "uniform throughout the
  system" requirements captured as constraints and the discovery mechanism
  recorded.
- **Privileged Spec 2.1** → no parameters (negative control), with a recorded
  reason.

`results/live_run.yaml` is the unedited output of an actual Opus 4.8 run of the
frozen prompt over the two snippets (via the model, not hand-written). It agrees
with `results/parameters.yaml`: same three parameters with the same types,
categories, and confidences, and the same rejection of Privileged Spec 2.1 with
the "by convention" / Table 1 argument — confirming the prompt reproduces the
intended extraction end to end.

## 6. Reproducing

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...        # or: ant auth login
python extract.py snippets/priv_19_3_1.txt snippets/priv_2_1.txt
```

The runner is deterministic in structure: it reads the frozen system prompt and
the named snippet files, so the same inputs produce the same schema every run.
To extend to a full chapter, pass the chapter text as additional snippet files;
the 1M-token context window handles chapter-sized inputs without chunking.
