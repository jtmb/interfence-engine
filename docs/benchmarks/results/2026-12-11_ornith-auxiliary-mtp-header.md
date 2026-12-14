# Ornith GTX 1660 Ti: separate Qwen3.5 MTP draft header audit

Card `mxjelpln-94-zsukj0`, under `mxjbuvyu-61-amg4og`.
Compared the installed Ornith base's header with a bounded 16 MiB HTTP
range from the published
[Q4_K_M MTP-only draft](https://huggingface.co/a4lg/Qwen3.5-9B-MTP-ONLY-GGUF/tree/b609b41c40921b0d1912f0d42347e53e28d22731).
The range returned HTTP 206 and declared the same file size as the
[publisher's file manifest](https://huggingface.co/api/models/a4lg/Qwen3.5-9B-MTP-ONLY-GGUF/tree/b609b41c40921b0d1912f0d42347e53e28d22731).
An initial 8 MiB prefix was too short to parse the headers. The
successful audit parsed tensor directories with the vendored GGUF reader
and stopped before interpreting tensor data. It did not download the full
draft, load either model, or modify the base.

| Metadata | Installed base | Separate draft |
| --- | ---: | ---: |
| Architecture | `qwen35` | `qwen35` |
| Vocabulary entries | 248,320 | 248,320 |
| Tensor directory entries | 427 | 18 |
| Next-token prediction layers declared | None | 1 |
| Header bytes through tensor alignment | 10,967,520 | 10,943,776 |

Seven of eight non-template `tokenizer.*` metadata fields matched
exactly, including token texts and merges. `tokenizer.ggml.add_bos_token`
differed; matching token tables do not by themselves establish runtime
compatibility. The draft header SHA-256 is
`678883a2f9bea7fae6788864c8221f10a3cec29b3c04a6199a20ee1db02112ee`.
The manifest pins the full draft at 1,576,551,712 bytes with LFS SHA-256
`82f356f754e70172f474e70229153bb0fe7137f3a181af5bc5e6fe43d56876fa`;
the whole-file digest was not verified locally.

## Decision

The draft's separate `output.weight` alone is 834,355,200 bytes
(795.7 MiB); its separate embedding table is 572,129,280 bytes
(545.6 MiB). The other tensors total about 151.7 MiB. The output
matrix alone exceeds the 216–387 MiB of dedicated headroom measured
in the existing Ornith full-decode runs. Reject co-resident use of the
unmodified donor with the tested base placement. These bytes do not
establish actual WDDM paging or the speed of a CPU or shared-memory
variant; neither was run.

Keep the installed base and its GGUF header exact. A smaller auxiliary
projection or engine-level reuse of immutable base tensors would be a
different candidate, with its own memory, launch, output-coverage and
target-verification tests. Merging a donor into a replacement base GGUF
does not satisfy the unchanged-base requirement. No trained draft or
end-to-end speedup has been measured.
