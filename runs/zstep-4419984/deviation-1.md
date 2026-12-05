# organoid-zstep-4419984/v1 — deviation 1 (recorded before any result was read)

**What happened:** the stamped script (SHA-256 da6c3251…6091) ran on all four files on DLBOX99PU164.
`SupplementaryFigure_8_SizeOscillationEvents_mPO_Organoid-1_Hyperstack` stopped with a harness error before any
value was computed: it is stored as RGB (TZYXS, the file §15.11 noted), and the script assumed one channel
(`cannot reshape array of size 153140988 into shape (14,61,247,3)`). This is a harness failure, not a result.

**Change:** only how an RGB(A) file is read. If the three channels are identical, channel 0 is used; otherwise the
channel with the largest variance, and the rule that applied is written into the result. Single-channel files are
read exactly as before. The measures, the time points and the decision bands are unchanged.

**New script:** harness/zstep_check.py, SHA-256 a355ccbdac6ec753bd1e078083cbf072379c396a5409424a9ab316ab19c859ab. It is rerun on all four files, so every result comes from
one script.

**Order:** this record and the fix were written before the three other files' outputs were opened. Those outputs
from the first script are kept as first-run-*.json and compared with the rerun; they must be identical.
