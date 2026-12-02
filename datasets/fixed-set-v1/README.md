# Fixed image set v1

This directory contains a deterministic synthetic image set for L4
pipeline evaluation. It is not a satisfaction benchmark and it is not
the single 64x64 image used in stage 1.

- Dataset id: `feline-muse-fixed-set-v1`
- License: CC0-1.0 (synthetic images generated for this repository)
- Generator: `tools/generate_fixed_set.py`
- Manifest: `manifest.json` (image hashes and known ground truth)
- Manual review: `manual-review.csv`

Regenerate with:

```bash
python tools/generate_fixed_set.py
```

Run the L4 evaluation with:

```bash
feline-muse evaluate \
  --dataset datasets/fixed-set-v1/manifest.json \
  --method <method_id> \
  --recipe recipes/deepseek-default.json
```

The manual hit rate stays `N/A` until a claim-level review file is
provided with `--review`.
