# Integration proposals

ptmweave depends on none of the ecosystem's repositories, and none of them imports it. They share only network
format v1 ([reference](format.md)). This page proposes how each tool could read it. **Nothing here has been applied**:
each proposal is for the owner of that repository to accept, change or refuse.

The input formats quoted below were read from each repository's own documentation on 2026-12-20:

- KinOpt `input2`: `GeneID`, `Psite`, `Kinase` (`{KIN1,KIN2}`) (KinOpt `docs/Documentation/configuration.md`);
- TFOpt `input4`: `Source` TF, `Target` mRNA (TFOpt `README.md`);
- phoskintime mechanism format 2: `[[edges]]` sets with CSV columns `source`, `target`, `weight` or `source`,
  `protein`, `site`, `weight`, and `[[crosstalk]]` rules (phoskintime `docs/Documentation/mechanisms.md`).

## Common to all: a small reader, no dependency

Every adapter below needs the same few lines. Format v1 is parquet plus JSON (or CSV with `write(csv=True)`), so a
reader needs pandas only:

```python
import json, pandas as pd

def read_network(d):
    m = json.load(open(f"{d}/manifest.json"))
    assert m["format"] == "ptmweave-network/1", m["format"]
    return pd.read_parquet(f"{d}/nodes.parquet"), pd.read_parquet(f"{d}/edges.parquet"), m
```

A site id is `UNIPROT-RESIDUE-POSITION-PTM`. The tools use gene symbols and `S_15`-style sites, so an adapter joins
`edges.parquet` to `nodes.parquet` and writes `gene` and `f"{residue}_{position}"`. A node whose `gene` is empty has no
symbol in UniProt; the adapter should say so rather than drop it.

Every adapter should copy the network's `manifest.json` (or at least its `licences` block and `input.sha256`) next to
what it writes. Then the licence summary travels with the result.

## phoskintime

**P-1. Format v1 → format-2 edge sets.** This would be an adapter in phoskintime, or a script in
phoskintime-models, that writes one CSV per edge type:

| format v1 `edge_type` | phoskintime edge set | CSV columns |
|---|---|---|
| `enzyme->site` (`ptm = phospho`, `sign = +1`) | `site_kinases` (kinase → site) | `source` (kinase gene), `protein`, `site`, `weight` |
| `tf->gene` | `regulators` (TF → protein) | `source`, `target`, `weight` |
| `protein-protein` | a declared set, `source = "protein"`, `target = "protein"` | `source`, `target`, `weight` |

- The weight is not ptmweave's job. The adapter writes `weight = 1` (or the sign) as a prior, and KinOpt/TFOpt or
  phoskintime's own fitting gives the real weight.
- An `enzyme->site` edge with `sign = -1` (a phosphatase) has no place in `site_kinases`. It could become its own set
  with target `site` for the demodification rate, and is reported until such a set exists.
- phoskintime's rule that a skipped edge is counted in the SBML notes covers entities that are not in the model.

**P-2. PTMcode associations as optional crosstalk rules.** `ptm<->ptm` edges (from PTMcode 2, opt-in, CC BY-NC-SA 3.0)
are *associations*, not mechanisms: they do not say which site primes or blocks which. An adapter can list them as
**candidate** `[[crosstalk]]` rules, written commented out, with their evidence class. The modeller then chooses
`requires` or `forbid` and the direction. ptmweave must not choose them.

**P-3. The licence summary goes into the run bundle.** When a model is built from a ptmweave network, the bundle should
carry the manifest's `licences` block and `input.sha256`, under a key such as `network_provenance`. A run built on
non-commercial data then says so wherever the bundle goes.

## KinOpt and TFOpt

**K-1. KinOpt `input2` from format v1.** Take the `enzyme->site` edges whose site is phospho. Group them by target site
and write `GeneID` (the site's gene), `Psite` (`S_15`) and `Kinase` (`{KIN1,KIN2}` with the sources' genes).
`ptmweave.build(..., expand="upstream:1")` adds the kinases one step upstream of the measured sites, which is what
KinOpt fits.

**T-1. TFOpt `input4` from format v1.** Take the `tf->gene` edges and write `Source` (the TF gene) and `Target` (the
target gene). `sign` can be kept in an extra column for a prior, if TFOpt wants one.

**KT-2.** Both tools record the sha256 of `edges.parquet` and the manifest's licence summary in their results, beside
the input tables. Then a weighted network can be traced to the prior network it came from.

Both conversions are ten lines of pandas and could live as `tools/from_ptmweave.py` in each repository. That keeps
them free of a dependency on ptmweave.

## phoskintime-models

**M-1. A script pattern per study:**

```bash
ptmweave fetch uniprot && ptmweave fetch omnipath
ptmweave build private/<study>/entities.csv -o private/<study>/network --expand upstream:1 --min-evidence curated
ptmweave check private/<study>/network && ptmweave licences private/<study>/network
python tools/from_ptmweave.py private/<study>/network   # edge sets / input2 / input4 for the run
```

Then `pkt-models build` and the fit, as now. The network directory stays under `private/`: it contains the sources'
data.

**M-2. Refuse public registration when the network forbids it.** `pkt-models register --public` should read the
network's `manifest.json` and refuse in two cases:

- `licences.no_redistribution` is true (terms forbid redistribution or are unknown);
- `licences.non_commercial` is true, unless the study's licence record explicitly accepts non-commercial
  share-alike data.

This mirrors the existing `redistribute_data` gate for study data. The network is a second input with its own terms.

## chronosptm and phoskintime-vis

No change is proposed.

- chronosptm stores series, not networks. Its site keys can be matched to ptmweave ids by gene, residue and position.
- phoskintime-vis shows bundles. If P-3 is taken up, it could display the network's licence summary from the bundle.
