# Benchmarks

## CSR graph index vs the parquet index (2026-12-20)

Measured with `bench/graph_bench.py` (30 repeats per row, random node sets, seed 0) and the build timings below, on
the dry-run cache: real OmniPath, PTMcode 2 and KiNet data, kept outside git.

**Machine:** AMD EPYC 7451 (24 cores, 96 threads), 504 GiB RAM, Linux 7.0, Python 3.14.4, pyarrow 26.0.1, numpy
2.5.5. **The cache was on tmpfs (RAM).** No disk reads were measured: on an SSD or HDD, a first open and first queries
will be slower. "Open" means the first open in a process with the files already in memory, not a cold disk.

### Whole builds (40 entities, OmniPath + PTMcode + KiNet, `upstream:1`, warm caches)

| | parquet index (`PTMWEAVE_GRAPH=0`) | graph (default) |
|---|---|---|
| `ptmweave build` command, 10 runs each, alternating | median 1,068 ms, p90 1,248 ms | median 1,108 ms, p90 1,248 ms |
| `pw.build` again in one Python session, 15 runs | median 168 ms | median 129 ms |
| network | identical | identical |

A one-off CLI build is **not faster** with the graph: it is about 40 ms slower in the median, at the same p90. The
time to open and verify the graphs outweighs the faster queries. Repeated builds in one session are about 23 %
faster. The first build of a source also builds its graph: +2.75 s for PTMcode, +0.27 s for OmniPath.

### Per source

"Rows only": the CSR lookup alone (`in_rows`, `out_rows_of`: row numbers). "Full rows": a pyarrow Table with every
column (`in_edges`, `out_edges`) against `pq.read_table(filters=[(column, "in", names)])` on the parquet index.
Parity: the full rows of 9 upstream and 9 downstream sets per source were compared after a canonical sort, plus row
counts for all others. 0 mismatches.

#### ptmcode
- rows 2,809,227, nodes 112,195; parquet index 5.4 MB, graph 168.6 MB; graph build 2.75 s
- open: dict, verify=True 76 ms; dict, verify=False 35 ms; searchsorted, verify=True 41 ms; searchsorted, verify=False 10 ms; warm (session) 12.7 µs median
- 1000-name lookup: dict 0.69 ms median; searchsorted 2.18 ms median
- parity: {'upstream': 9, 'downstream': 9, 'mismatches': 0}

| query | graph: rows only, median | graph: full rows, median / p95 | parquet: full rows, median / p95 |
|---|---|---|---|
| upstream 1 | 52 µs | 1.45 / 2.13 ms | 14.2 / 19.8 ms |
| upstream 10 | 55 µs | 1.83 / 2.19 ms | 19.5 / 28.2 ms |
| upstream 100 | 80 µs | 2.36 / 3.81 ms | 57.2 / 78.4 ms |
| upstream 1000 | 417 µs | 9.98 / 13.36 ms | 52.3 / 82.1 ms |
| downstream 1 | 64 µs | 1.21 / 1.66 ms | 30.2 / 63.9 ms |
| downstream 10 | 110 µs | 1.48 / 1.98 ms | 64.8 / 118.7 ms |
| downstream 100 | 108 µs | 2.85 / 4.68 ms | 82.1 / 134.5 ms |
| downstream 1000 | 605 µs | 12.70 / 41.39 ms | 99.0 / 143.9 ms |

#### omnipath
- rows 128,903, nodes 21,168; parquet index 1.9 MB, graph 13.1 MB; graph build 0.27 s
- open: dict, verify=True 32 ms; dict, verify=False 7 ms; searchsorted, verify=True 13 ms; searchsorted, verify=False 3 ms; warm (session) 12.4 µs median
- 1000-name lookup: dict 0.47 ms median; searchsorted 1.23 ms median
- parity: {'upstream': 9, 'downstream': 9, 'mismatches': 0}

| query | graph: rows only, median | graph: full rows, median / p95 | parquet: full rows, median / p95 |
|---|---|---|---|
| upstream 1 | 49 µs | 1.10 / 1.28 ms | 8.8 / 14.9 ms |
| upstream 10 | 54 µs | 1.19 / 1.31 ms | 11.7 / 15.1 ms |
| upstream 100 | 71 µs | 1.79 / 2.09 ms | 11.6 / 13.8 ms |
| upstream 1000 | 248 µs | 5.05 / 6.05 ms | 13.9 / 24.2 ms |
| downstream 1 | 55 µs | 1.14 / 1.28 ms | 11.8 / 13.7 ms |
| downstream 10 | 62 µs | 1.23 / 1.59 ms | 11.4 / 14.4 ms |
| downstream 100 | 86 µs | 2.57 / 4.25 ms | 14.5 / 17.9 ms |
| downstream 1000 | 321 µs | 9.94 / 14.04 ms | 17.0 / 24.6 ms |

#### kinet
- rows 14,301, nodes 10,263; parquet index 0.2 MB, graph 1.8 MB; graph build 0.03 s
- open: dict, verify=True 7 ms; dict, verify=False 3 ms; searchsorted, verify=True 5 ms; searchsorted, verify=False 2 ms; warm (session) 12.4 µs median
- 1000-name lookup: dict 0.41 ms median; searchsorted 1.10 ms median
- parity: {'upstream': 9, 'downstream': 9, 'mismatches': 0}

| query | graph: rows only, median | graph: full rows, median / p95 | parquet: full rows, median / p95 |
|---|---|---|---|
| upstream 1 | 48 µs | 0.93 / 1.14 ms | 4.6 / 5.6 ms |
| upstream 10 | 51 µs | 0.94 / 1.08 ms | 4.8 / 5.8 ms |
| upstream 100 | 68 µs | 1.27 / 1.43 ms | 6.0 / 13.8 ms |
| upstream 1000 | 236 µs | 2.84 / 3.05 ms | 6.9 / 9.7 ms |
| downstream 1 | 56 µs | 0.92 / 1.06 ms | 5.0 / 6.6 ms |
| downstream 10 | 60 µs | 1.23 / 1.65 ms | 6.5 / 10.2 ms |
| downstream 100 | 87 µs | 2.12 / 3.03 ms | 7.6 / 10.6 ms |

#### dbptm
not built: dbptm: the index has no source_id column; a graph needs edges


dbPTM's index is a site table (`id`, `reference`), not edges, so it has no graph; its lookups stay on the parquet
index.

### What these numbers say

- **Faster:** every query in the tables. Downstream lookups on PTMcode, where the parquet path cannot skip row groups,
  are 8–44× faster.
- **Microseconds:** only for the CSR lookup itself (48–605 µs). Full rows cost about 1 ms or more, mostly Arrow
  assembling and decoding the columns.
- **Cost:** disk. The PTMcode graph takes 169 MB against 5.4 MB of parquet: uncompressed, by design, so it can be
  memory-mapped. This is after dictionary-encoding the repetitive string columns; the first layout took 618 MB.
- **Verification:** opening checks the sha256 of every 8 MB block in parallel, in 41 ms for PTMcode (whole-file sha256
  in one thread: 188 ms). This used 32 threads here; machines with fewer cores will take longer.
- **Lookup method:** `searchsorted` is the default. It opens faster (10 ms vs 33–35 ms for PTMcode), and a build looks
  up once per open; `dict` is faster per lookup (0.7 ms vs 2.2 ms per 1000 names).

### Not measured

- Cold disk (dropping the page cache needs root), SSD or HDD latency, and network filesystems.
- Machines with fewer cores, and macOS or Windows.
- Memory use (RSS), and concurrent builds sharing one cache.
