# Local model test results

Machine: Linux-7.3.8-1-cachyos-x86_64-with-glibc2.44, 16 CPU threads. Speeds are in tokens per second, memory in MiB.

## Summary

| Model | Download | Longest chat that passed | Writing | Reading | GPU memory | RAM | Agent job | Quality |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq1m | 22.3 GB | 131072 | 44.4 | 454 | 7401 | 11133 | 12 of 12 in 213 s | 49/54 |
| qwen4-35b-iq2xxs | 23.4 GB | 131072 | 40.9 | 428 | 7479 | 12028 | 12 of 12 in 238 s | 46/54 |
| inkling2-mini-q2kxl | 9.1 GB | 131072 | 15.3 | 144 | 7071 | 7016 | 12 of 12 in 529 s | 48/54 |
| gemma4-26b-iq2m | 10.0 GB | 131072 | 23.4 | 321 | 7111 | 7593 | 7 of 12 in 446 s | 43/54 |
| gpt-oss-20b-mxfp4 | 12.1 GB | 131072 | 13.7 | 342 | 7411 | 7867 | 0 of 12 in 206 s | 40/54 |
| minicpm5-15b-q4km | 9.1 GB | 131072 | 8.6 | 294 | 7217 | 5193 | 11 of 12 in 447 s | - |
| ornith15-9b-q4km | 5.8 GB | 98304 | 14.5 | 599 | 6487 | 2900 | 12 of 12 in 262 s | - |
| granite42-8b-q4km | 5.3 GB | 32768 | 11.8 | 571 | 7195 | 2229 | failed | - |
| qwen4-35b-iq1m-tuned | 22.3 GB | 131072 | 47.1 | 787 | 7019 | 11298 | 12 of 12 in 134 s | 46/54 |

A chat length passes when the model finds all three hidden codes. Setups that seem to spill out of GPU memory are left out. Writing, reading and memory are at that length.

## How the winner was tuned

The winner, qwen4-35b-iq1m, was tuned at a 131072-token context by trying 16 setups, one change at a time, and then combining the changes that helped. Every setup started the same server and ran the same three writing jobs (new code, planning, rewriting) on top of about 10,000 tokens of notes.

### Starting point (untuned)

Settings shared by every model:

```
-ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 -ub 256 --jinja
```

Settings for this model only:

```
--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --presence-penalty 0.0 --n-cpu-moe 25
```

- `--n-cpu-moe 25` keeps the expert weights of the first 25 layers in system RAM, so the 22.3 GB model fits on the 8 GB card.
- `-ub 256` is the micro-batch: how many prompt tokens are read in one GPU pass.

### What was tried, step by step

| Step | Change | Result | Kept? |
| --- | --- | --- | --- |
| 1 | Bigger micro-batch: `-ub 512`, then `-ub 1024` | Reading went from 463 to 682 to 914 tokens/s. Writing stayed at about 49.5. GPU memory rose 180 MiB. | Yes, `-ub 1024` |
| 2 | More experts in RAM, with a GPU cache for them: `--n-cpu-moe 28 --moe-cache-mib 512` | Writing dropped to 44.8 (rewriting to 40.8). The cache was too small for that many experts. | No |
| 3 | Same idea with a bigger cache: `--n-cpu-moe 30 --moe-cache-mib 1024` | Writing rose to 52.2 (+5%). | Yes, as a direction |
| 4 | Speculative decoding with the model's MTP draft (`--spec-type draft-mtp`, 2 or 3 tokens ahead), four variants | Rewriting rose to as much as 69.0, but new code and planning fell to as low as 35.9. Average writing ranged from 42.2 to 52.4. Reading fell to about 400. | No |
| 5 | `-ub 1024` with `--n-cpu-moe 30 --moe-cache-mib 1024` | Writing 52.1, reading 905. The two gains add up. | Yes |
| 6 | `-ub 1024` with MTP | The server crashed: out of GPU memory. | No |
| 7 | `-ub 1024` and more experts with a bigger cache: 34 / 1536 MiB, 37 / 2048 MiB, 40 / 2560 MiB, 40 / 3072 MiB | Writing 54.0, 55.6, 57.5, 59.1. Reading 810 to 860. GPU memory fell to 7041 MiB at 40 / 2560, then rose to 7553 MiB at 40 / 3072. | Yes, 40 / 2560 MiB |

`--n-cpu-moe 40 --moe-cache-mib 2560` was chosen over 3072 MiB. It writes 1.6 tokens/s slower but uses 512 MiB less GPU memory, leaving about 1.1 GB of the 8 GB card free instead of about 0.6 GB.

### Final settings

The tuned model is qwen4-35b-iq1m with these settings added, as listed under qwen4-35b-iq1m-tuned in the config:

```
-ub 1024 --n-cpu-moe 40 --moe-cache-mib 2560
```

The full server command, without the model's path:

```
llama-server -m Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf -ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 --jinja --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --presence-penalty 0.0 -ub 1024 --n-cpu-moe 40 --moe-cache-mib 2560 -c 131072
```

### Before and after, on every test

| Test | Untuned | Tuned | Change |
| --- | --- | --- | --- |
| Writing, 32K chat | 48.9 | 51.2 | +5% |
| Writing, 128K chat | 44.4 | 47.1 | +6% |
| Reading, 128K chat | 454 | 787 | +73% |
| Wait to read a full 128K chat (s) | 268.0 | 154.8 | -42% |
| Agent job (s) | 213 | 134 | -37% |
| 24 short chats at once, total | 71.4 | 99.8 | +40% |
| 24 full chats at once, total | 20.2 | 37.2 | +84% |
| GPU memory, 128K chat (MiB) | 7401 | 7019 | -382 |
| RAM, 128K chat (MiB) | 11133 | 11298 | +165 |
| Quality | 49/54 | 46/54 | -3 |

Writing in the tuning runs (57.5 tokens/s) is higher than in the 128K chat test (47.1), because the tuning jobs use about 10,000 tokens of notes, not a nearly full 131072-token chat. Compare tuning rows only with each other.

The quality drop is almost all in coding (6/10 to 4/10). These settings change speed, not what the model writes, and quality is sampled at temperature 1.0, so the drop is most likely chance: the untuned model's two quality runs also failed different coding tasks.

## Settings used for each model

Every model also had the shared settings listed above. The `--n-cpu-moe` and `--n-cpu-ffn` values move part of each model into system RAM so it fits in GPU memory.

| Model | Settings for this model |
| --- | --- |
| qwen4-35b-iq1m | `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --presence-penalty 0.0 --n-cpu-moe 25` |
| qwen4-35b-iq2xxs | `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --presence-penalty 0.0 --n-cpu-moe 28` |
| inkling2-mini-q2kxl | `--temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0 --n-cpu-moe 17` |
| gemma4-26b-iq2m | `--temp 1.0 --top-p 0.95 --top-k 64 --min-p 0.0 --n-cpu-moe 20` |
| gpt-oss-20b-mxfp4 | `--temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0 --n-cpu-moe 15` |
| minicpm5-15b-q4km | `--temp 1.0 --top-p 0.95 --top-k 0 --min-p 0.0 --n-cpu-moe 15` |
| ornith15-9b-q4km | `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --presence-penalty 1.5 --n-cpu-ffn 12` |
| granite42-8b-q4km | `--temp 1.0 --top-p 0.95 --top-k 0 --min-p 0.0 --n-cpu-ffn 12` |
| qwen4-35b-iq1m-tuned | `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --presence-penalty 0.0 -ub 1024 --n-cpu-moe 40 --moe-cache-mib 2560` |

## One long chat

| Model | Context | Wait (s) | Reading | Writing | Codes | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq1m | 32768 | 65.2 | 465 | 48.9 | 3 | 6053 | - |
| qwen4-35b-iq1m | 65536 | 132.0 | 461 | 47.7 | 3 | 6657 | - |
| qwen4-35b-iq1m | 98304 | 198.3 | 460 | 45.9 | 3 | 6907 | - |
| qwen4-35b-iq1m | 131072 | 268.0 | 454 | 44.4 | 3 | 7401 | - |
| qwen4-35b-iq2xxs | 32768 | 70.0 | 433 | 44.4 | 3 | 6013 | - |
| qwen4-35b-iq2xxs | 65536 | 141.0 | 431 | 37.6 | 3 | 6493 | - |
| qwen4-35b-iq2xxs | 98304 | 212.7 | 429 | 42.4 | 3 | 6985 | - |
| qwen4-35b-iq2xxs | 131072 | 284.5 | 428 | 40.9 | 3 | 7479 | - |
| inkling2-mini-q2kxl | 32768 | 182.0 | 167 | 19.3 | 3 | 4987 | - |
| inkling2-mini-q2kxl | 65536 | 383.2 | 159 | 18.7 | 3 | 5631 | - |
| inkling2-mini-q2kxl | 98304 | 601.3 | 152 | 16.5 | 3 | 6351 | - |
| inkling2-mini-q2kxl | 131072 | 846.0 | 144 | 15.3 | 3 | 7071 | - |
| gemma4-26b-iq2m | 32768 | 73.7 | 412 | 35.5 | 3 | 5659 | - |
| gemma4-26b-iq2m | 65536 | 160.4 | 379 | 30.3 | 3 | 6143 | - |
| gemma4-26b-iq2m | 98304 | 262.9 | 347 | 26.2 | 3 | 6627 | - |
| gemma4-26b-iq2m | 131072 | 379.7 | 321 | 23.4 | 3 | 7111 | - |
| gpt-oss-20b-mxfp4 | 32768 | 74.8 | 406 | 21.9 | 3 | 6029 | - |
| gpt-oss-20b-mxfp4 | 65536 | 158.8 | 383 | 18.7 | 3 | 6453 | - |
| gpt-oss-20b-mxfp4 | 98304 | 252.9 | 361 | 17.6 | 3 | 6923 | - |
| gpt-oss-20b-mxfp4 | 131072 | 356.2 | 342 | 13.7 | 3 | 7411 | - |
| minicpm5-15b-q4km | 32768 | 70.0 | 433 | 24.5 | 3 | 5741 | - |
| minicpm5-15b-q4km | 65536 | 161.0 | 378 | 14.7 | 0 | 6233 | - |
| minicpm5-15b-q4km | 98304 | 275.9 | 331 | 11.0 | 3 | 6725 | - |
| minicpm5-15b-q4km | 131072 | 414.6 | 294 | 8.6 | 3 | 7217 | - |
| ornith15-9b-q4km | 32768 | 40.6 | 748 | 16.1 | 3 | 5111 | - |
| ornith15-9b-q4km | 65536 | 91.1 | 667 | 15.8 | 3 | 5797 | - |
| ornith15-9b-q4km | 98304 | 152.3 | 599 | 14.5 | 3 | 6487 | - |
| ornith15-9b-q4km | 131072 | 224.5 | 542 | 13.4 | 2 | 7175 | - |
| granite42-8b-q4km | 32768 | 53.1 | 571 | 11.8 | 3 | 7195 | - |
| granite42-8b-q4km | 65536 | - | - | - | - | - | did not start: 0.00.836.416 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 5440.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 98304 | - | - | - | - | - | did not start: 0.00.761.920 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 8160.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 131072 | - | - | - | - | - | did not start: 0.00.759.420 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 10880.00 MiB on device 0: cudaMalloc failed: out of memory |
| qwen4-35b-iq1m-tuned | 32768 | 37.0 | 819 | 51.2 | 3 | 5523 | - |
| qwen4-35b-iq1m-tuned | 65536 | 75.0 | 811 | 50.0 | 3 | 6047 | - |
| qwen4-35b-iq1m-tuned | 98304 | 114.1 | 800 | 48.2 | 3 | 6515 | - |
| qwen4-35b-iq1m-tuned | 131072 | 154.8 | 787 | 47.1 | 3 | 7019 | - |

## Agent jobs

| Model | Bug fixed | Files right | Time (s) | Largest chat | Ended | Problem |
| --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq1m | True | 12 | 213 | 91239 | stop | - |
| qwen4-35b-iq2xxs | True | 12 | 238 | 91668 | stop | - |
| inkling2-mini-q2kxl | True | 12 | 529 | 92422 | stop | - |
| gemma4-26b-iq2m | True | 7 | 446 | 88887 | length | - |
| gpt-oss-20b-mxfp4 | True | 0 | 206 | 38687 | stop | - |
| minicpm5-15b-q4km | True | 11 | 447 | 98950 | stop | - |
| ornith15-9b-q4km | True | 12 | 262 | 91763 | stop | - |
| granite42-8b-q4km | - | - | - | - | - | did not start: 0.04.223.709 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 10880.00 MiB on device 0: cudaMalloc failed: out of memory |
| qwen4-35b-iq1m-tuned | True | 12 | 134 | 91554 | stop | - |

## Quality

| Model | Coding | Tools | Reasoning | Instructions | Long document | Answers cut off |
| --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq1m | 6/10 | 17/18 | 12/12 | 8/8 | 6/6 | 1 |
| qwen4-35b-iq2xxs | 4/10 | 18/18 | 10/12 | 8/8 | 6/6 | 3 |
| inkling2-mini-q2kxl | 8/10 | 18/18 | 12/12 | 7/8 | 3/6 | 4 |
| gemma4-26b-iq2m | 7/10 | 18/18 | 10/12 | 8/8 | 0/6 | 9 |
| gpt-oss-20b-mxfp4 | 5/10 | 15/18 | 9/12 | 8/8 | 3/6 | 0 |
| qwen4-35b-iq1m-tuned | 4/10 | 17/18 | 11/12 | 8/8 | 6/6 | 1 |

## Several chats at once

| Model | Lanes x context | Short: all | Short: each | Full: all | Full: each | Full: longest wait (s) | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq1m | 4x12288 | 62.3 | 20.3 | 5.0 | 4.6 | 95.9 | 6332 | - |
| qwen4-35b-iq1m | 4x16384 | 61.0 | 20.7 | 3.8 | 3.5 | 127.9 | 6580 | - |
| qwen4-35b-iq1m | 4x24576 | 63.1 | 20.6 | 2.5 | 2.1 | 195.1 | 7072 | - |
| qwen4-35b-iq1m | 4x32768 | 64.0 | 20.9 | 1.9 | 1.5 | 265.3 | 7566 | - |
| qwen4-35b-iq1m | 8x4096 | 70.1 | 11.7 | 13.2 | 4.6 | 65.5 | 6352 | - |
| qwen4-35b-iq1m | 8x8192 | 69.5 | 11.7 | 7.4 | 2.3 | 127.9 | 6832 | - |
| qwen4-35b-iq1m | 8x12288 | 70.1 | 11.8 | 5.0 | 1.5 | 192.4 | 7324 | - |
| qwen4-35b-iq1m | 16x2048 | 70.5 | 6.7 | 20.6 | 3.4 | 80.9 | 6858 | - |
| qwen4-35b-iq1m | 16x3072 | 70.5 | 6.6 | 13.8 | 2.2 | 130.4 | 7086 | - |
| qwen4-35b-iq1m | 20x2048 | 69.8 | 5.2 | 20.3 | 2.3 | 102.7 | 7219 | - |
| qwen4-35b-iq1m | 24x2048 | 71.4 | 4.5 | 20.2 | 1.8 | 123.6 | 7593 | - |
| qwen4-35b-iq2xxs | 4x12288 | 58.1 | 19.2 | 4.6 | 4.2 | 103.8 | 6443 | - |
| qwen4-35b-iq2xxs | 4x16384 | 56.8 | 19.1 | 3.5 | 3.3 | 137.3 | 6691 | - |
| qwen4-35b-iq2xxs | 4x24576 | 56.0 | 19.0 | 2.3 | 1.9 | 210.0 | 7183 | - |
| qwen4-35b-iq2xxs | 4x32768 | - | - | - | - | - | 7611 | server crashed: 0.05.205.146 E CUDA error: out of memory |
| qwen4-35b-iq2xxs | 8x4096 | 61.4 | 10.5 | 12.5 | 4.4 | 69.8 | 6465 | - |
| qwen4-35b-iq2xxs | 8x8192 | 64.1 | 10.7 | 6.8 | 2.2 | 137.5 | 6945 | - |
| qwen4-35b-iq2xxs | 8x12288 | 59.3 | 10.0 | 4.7 | 1.4 | 205.8 | 7437 | - |
| qwen4-35b-iq2xxs | 16x2048 | 57.4 | 5.5 | 18.7 | 3.1 | 88.9 | 6973 | - |
| qwen4-35b-iq2xxs | 16x3072 | 60.3 | 5.6 | 12.7 | 2.0 | 141.6 | 7201 | - |
| qwen4-35b-iq2xxs | 20x2048 | 60.7 | 4.4 | 18.5 | 2.0 | 111.7 | 7335 | - |
| qwen4-35b-iq2xxs | 24x2048 | - | - | - | - | - | 7625 | server crashed: 0.06.262.901 E CUDA error: out of memory |
| inkling2-mini-q2kxl | 4x12288 | 20.0 | 6.2 | 1.8 | 2.6 | 258.7 | 5603 | - |
| inkling2-mini-q2kxl | 4x16384 | 19.7 | 6.3 | 1.4 | 1.8 | 348.3 | 5933 | - |
| inkling2-mini-q2kxl | 4x24576 | 19.9 | 6.4 | 0.9 | 0.9 | 529.0 | 6617 | - |
| inkling2-mini-q2kxl | 4x32768 | 20.8 | 6.4 | 0.7 | 0.6 | 717.9 | 7301 | - |
| inkling2-mini-q2kxl | 8x4096 | 23.2 | 3.7 | 5.0 | 2.6 | 170.6 | 5757 | - |
| inkling2-mini-q2kxl | 8x8192 | 23.1 | 3.7 | 2.7 | 1.0 | 345.9 | 6361 | - |
| inkling2-mini-q2kxl | 8x12288 | 22.9 | 3.6 | 1.8 | 0.6 | 525.6 | 7039 | - |
| inkling2-mini-q2kxl | 16x2048 | 23.7 | 2.2 | 6.7 | 1.8 | 248.3 | 6637 | - |
| inkling2-mini-q2kxl | 16x3072 | 23.7 | 2.2 | 4.5 | 0.9 | 399.0 | 6909 | - |
| inkling2-mini-q2kxl | 20x2048 | 24.9 | 1.8 | 6.8 | 1.0 | 309.2 | 7213 | - |
| inkling2-mini-q2kxl | 24x2048 | - | - | - | - | - | - | did not start: 0.04.244.800 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 310.03 MiB on device 0: cudaMalloc failed: out of memory |
| gemma4-26b-iq2m | 4x12288 | 45.5 | 14.8 | 4.8 | 8.9 | 99.5 | 6293 | - |
| gemma4-26b-iq2m | 4x16384 | 48.2 | 15.0 | 3.6 | 5.4 | 133.8 | 6529 | - |
| gemma4-26b-iq2m | 4x24576 | 50.1 | 15.0 | 2.4 | 2.4 | 206.6 | 7001 | - |
| gemma4-26b-iq2m | 4x32768 | 51.2 | 15.4 | 1.8 | 1.6 | 282.2 | 7473 | - |
| gemma4-26b-iq2m | 8x4096 | 57.8 | 8.7 | 12.6 | 7.2 | 67.0 | 6473 | - |
| gemma4-26b-iq2m | 8x8192 | 58.3 | 8.8 | 7.0 | 2.8 | 133.2 | 7057 | - |
| gemma4-26b-iq2m | 8x12288 | 56.8 | 8.8 | 4.7 | 1.7 | 202.6 | 7527 | - |
| gemma4-26b-iq2m | 16x2048 | 57.0 | 4.8 | 16.7 | 4.6 | 97.5 | 7533 | - |
| gemma4-26b-iq2m | 16x3072 | - | - | - | - | - | - | did not start: 0.01.440.415 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 212.57 MiB on device 0: cudaMalloc failed: out of memory |
| gemma4-26b-iq2m | 20x2048 | - | - | - | - | - | - | did not start: 0.01.170.690 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 2656.25 MiB on device 0: cudaMalloc failed: out of memory |
| gemma4-26b-iq2m | 24x2048 | - | - | - | - | - | - | did not start: 0.01.166.979 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 3187.50 MiB on device 0: cudaMalloc failed: out of memory |
| gpt-oss-20b-mxfp4 | 4x12288 | 26.9 | 8.1 | 4.2 | 5.6 | 107.0 | 6253 | - |
| gpt-oss-20b-mxfp4 | 4x16384 | 28.3 | 8.2 | 3.3 | 3.6 | 141.6 | 6457 | - |
| gpt-oss-20b-mxfp4 | 4x24576 | 28.3 | 8.1 | 2.3 | 2.2 | 212.8 | 6917 | - |
| gpt-oss-20b-mxfp4 | 4x32768 | 27.3 | 8.1 | 1.7 | 1.5 | 291.8 | 7393 | - |
| gpt-oss-20b-mxfp4 | 8x4096 | 34.1 | 5.2 | 10.6 | 4.7 | 73.5 | 6087 | - |
| gpt-oss-20b-mxfp4 | 8x8192 | 33.7 | 5.1 | 6.1 | 2.3 | 143.9 | 6499 | - |
| gpt-oss-20b-mxfp4 | 8x12288 | 34.1 | 5.1 | 4.3 | 1.5 | 213.7 | 6953 | - |
| gpt-oss-20b-mxfp4 | 16x2048 | 41.1 | 3.6 | 14.1 | 3.5 | 111.1 | 6059 | - |
| gpt-oss-20b-mxfp4 | 16x3072 | 40.2 | 3.6 | 9.8 | 2.0 | 174.7 | 6263 | - |
| gpt-oss-20b-mxfp4 | 20x2048 | 43.7 | 3.1 | 14.5 | 2.4 | 137.8 | 6175 | - |
| gpt-oss-20b-mxfp4 | 24x2048 | 46.4 | 2.8 | 14.7 | 1.8 | 166.3 | 6291 | - |
| minicpm5-15b-q4km | 4x12288 | 47.7 | 14.0 | 5.1 | 3.3 | 90.3 | 5987 | - |
| minicpm5-15b-q4km | 4x16384 | 47.9 | 13.5 | 3.8 | 2.5 | 123.6 | 6245 | - |
| minicpm5-15b-q4km | 4x24576 | 48.2 | 14.0 | 2.5 | 1.7 | 194.3 | 6725 | - |
| minicpm5-15b-q4km | 4x32768 | 47.6 | 13.7 | 1.8 | 1.2 | 270.1 | 7205 | - |
| minicpm5-15b-q4km | 8x4096 | 58.1 | 8.2 | 14.9 | 3.5 | 54.4 | 5761 | - |
| minicpm5-15b-q4km | 8x8192 | 57.7 | 8.1 | 7.8 | 2.0 | 116.8 | 6239 | - |
| minicpm5-15b-q4km | 8x12288 | 58.8 | 8.3 | 5.2 | 1.4 | 182.0 | 6717 | - |
| minicpm5-15b-q4km | 16x2048 | 61.9 | 4.9 | 20.1 | 2.3 | 80.2 | 5740 | - |
| minicpm5-15b-q4km | 16x3072 | 62.6 | 5.1 | 13.3 | 1.5 | 133.2 | 5976 | - |
| minicpm5-15b-q4km | 20x2048 | 66.5 | 4.0 | 20.3 | 1.9 | 100.6 | 5858 | - |
| minicpm5-15b-q4km | 24x2048 | 70.3 | 3.8 | 20.6 | 1.5 | 120.6 | 5978 | - |
| ornith15-9b-q4km | 4x12288 | 52.6 | 14.7 | 8.1 | 5.9 | 54.1 | 5612 | - |
| ornith15-9b-q4km | 4x16384 | 53.1 | 14.8 | 6.2 | 4.7 | 74.0 | 5952 | - |
| ornith15-9b-q4km | 4x24576 | 52.8 | 14.7 | 4.1 | 3.0 | 114.8 | 6628 | - |
| ornith15-9b-q4km | 4x32768 | 52.5 | 14.6 | 3.0 | 2.2 | 158.1 | 7304 | - |
| ornith15-9b-q4km | 8x4096 | 54.2 | 7.6 | 20.0 | 5.1 | 35.2 | 5442 | - |
| ornith15-9b-q4km | 8x8192 | 54.5 | 7.6 | 11.7 | 3.2 | 71.6 | 6150 | - |
| ornith15-9b-q4km | 8x12288 | 54.1 | 7.6 | 8.2 | 2.2 | 109.9 | 6820 | - |
| ornith15-9b-q4km | 16x2048 | 86.9 | 7.0 | 34.5 | 4.6 | 41.5 | 5826 | - |
| ornith15-9b-q4km | 16x3072 | 87.3 | 7.1 | 24.0 | 3.3 | 68.0 | 6162 | - |
| ornith15-9b-q4km | 20x2048 | 71.1 | 4.3 | 32.2 | 2.9 | 52.4 | 6196 | - |
| ornith15-9b-q4km | 24x2048 | 81.6 | 4.3 | 32.9 | 2.5 | 64.0 | 6566 | - |
| granite42-8b-q4km | 4x12288 | - | - | - | - | - | - | did not start: 0.05.407.316 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 4080.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 4x16384 | - | - | - | - | - | - | did not start: 0.00.752.661 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 5440.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 4x24576 | - | - | - | - | - | - | did not start: 0.00.754.897 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 8160.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 4x32768 | - | - | - | - | - | - | did not start: 0.00.749.372 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 10880.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 8x4096 | 52.3 | 7.1 | 19.0 | 3.9 | 34.9 | 7220 | - |
| granite42-8b-q4km | 8x8192 | - | - | - | - | - | - | did not start: 0.00.895.207 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 5440.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 8x12288 | - | - | - | - | - | - | did not start: 0.00.759.552 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 8160.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 16x2048 | 83.8 | 6.2 | 34.2 | 3.5 | 40.7 | 7202 | - |
| granite42-8b-q4km | 16x3072 | - | - | - | - | - | - | did not start: 0.00.948.565 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 4080.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 20x2048 | - | - | - | - | - | - | did not start: 0.00.765.093 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 3400.00 MiB on device 0: cudaMalloc failed: out of memory |
| granite42-8b-q4km | 24x2048 | - | - | - | - | - | - | did not start: 0.00.773.185 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 4080.00 MiB on device 0: cudaMalloc failed: out of memory |
| qwen4-35b-iq1m-tuned | 4x12288 | 76.4 | 24.5 | 8.6 | 7.0 | 53.4 | 5969 | - |
| qwen4-35b-iq1m-tuned | 4x16384 | 76.6 | 24.4 | 6.6 | 5.0 | 71.8 | 6193 | - |
| qwen4-35b-iq1m-tuned | 4x24576 | 76.3 | 24.3 | 4.4 | 3.3 | 110.6 | 6697 | - |
| qwen4-35b-iq1m-tuned | 4x32768 | 78.2 | 25.1 | 3.2 | 2.5 | 152.8 | 7397 | - |
| qwen4-35b-iq1m-tuned | 8x4096 | 86.1 | 13.6 | 21.4 | 6.1 | 38.2 | 5923 | - |
| qwen4-35b-iq1m-tuned | 8x8192 | 79.0 | 12.1 | 12.7 | 3.5 | 70.4 | 6445 | - |
| qwen4-35b-iq1m-tuned | 8x12288 | 85.5 | 13.4 | 8.6 | 2.4 | 108.3 | 6949 | - |
| qwen4-35b-iq1m-tuned | 16x2048 | 91.7 | 7.1 | 36.2 | 4.2 | 39.3 | 6431 | - |
| qwen4-35b-iq1m-tuned | 16x3072 | 89.3 | 7.0 | 26.9 | 3.2 | 58.4 | 6655 | - |
| qwen4-35b-iq1m-tuned | 20x2048 | 94.4 | 5.9 | 36.7 | 3.4 | 49.9 | 6801 | - |
| qwen4-35b-iq1m-tuned | 24x2048 | 99.8 | 5.1 | 37.2 | 2.8 | 60.5 | 7165 | - |

## Tuning

| Model | Settings added | Writing, average | New code | Planning | Rewriting | Reading | GPU memory | RAM | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq1m | (baseline) | 49.6 | 49.4 | 49.4 | 50.0 | 463 | 7365 | 11338 | - |
| qwen4-35b-iq1m | -ub 512 | 49.3 | 49.1 | 49.0 | 49.8 | 682 | 7421 | 11384 | - |
| qwen4-35b-iq1m | -ub 1024 | 49.5 | 49.7 | 49.5 | 49.3 | 914 | 7545 | 11449 | - |
| qwen4-35b-iq1m | --n-cpu-moe 28 --moe-cache-mib 512 | 44.8 | 46.3 | 47.3 | 40.8 | 455 | 7261 | 11382 | - |
| qwen4-35b-iq1m | --n-cpu-moe 30 --moe-cache-mib 1024 | 52.2 | 52.9 | 53.8 | 49.9 | 461 | 7377 | 11400 | - |
| qwen4-35b-iq1m | --n-cpu-moe 30 --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 | 50.6 | 43.4 | 44.2 | 64.2 | 397 | 7329 | 11626 | - |
| qwen4-35b-iq1m | --n-cpu-moe 30 --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 3 | 47.8 | 38.6 | 35.9 | 69.0 | 398 | 7329 | 11673 | - |
| qwen4-35b-iq1m | --n-cpu-moe 32 --moe-cache-mib 512 --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 | 42.2 | 40.2 | 39.4 | 47.1 | 400 | 7431 | 11657 | - |
| qwen4-35b-iq1m | --n-cpu-moe 34 --moe-cache-mib 1024 --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 | 52.4 | 47.7 | 50.1 | 59.5 | 405 | 7531 | 11653 | - |
| qwen4-35b-iq1m | --n-cpu-moe 34 --moe-cache-mib 1024 --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 3 | 48.4 | 38.0 | 47.2 | 60.0 | 404 | 7531 | 11746 | - |
| qwen4-35b-iq1m | -ub 1024 --n-cpu-moe 30 --moe-cache-mib 1024 | 52.1 | 53.1 | 53.2 | 49.9 | 905 | 7561 | 11554 | - |
| qwen4-35b-iq1m | -ub 1024 --n-cpu-moe 34 --moe-cache-mib 1536 | 54.0 | 54.8 | 55.7 | 51.5 | 859 | 7251 | 11539 | - |
| qwen4-35b-iq1m | -ub 1024 --n-cpu-moe 37 --moe-cache-mib 2048 | 55.6 | 57.4 | 56.5 | 52.9 | 825 | 7147 | 11564 | - |
| qwen4-35b-iq1m | -ub 1024 --n-cpu-moe 34 --moe-cache-mib 1024 --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 | - | - | - | - | - | - | - | server crashed: 0.14.761.815 E CUDA error: out of memory |
| qwen4-35b-iq1m | -ub 1024 --n-cpu-moe 40 --moe-cache-mib 2560 | 57.5 | 57.4 | 58.7 | 56.4 | 812 | 7041 | 11546 | - |
| qwen4-35b-iq1m | -ub 1024 --n-cpu-moe 40 --moe-cache-mib 3072 | 59.1 | 59.8 | 60.6 | 56.9 | 810 | 7553 | 11579 | - |
