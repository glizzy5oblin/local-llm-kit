# Local model test results

Machine: Linux-7.3.7-2-cachyos-x86_64-with-glibc2.44, NVIDIA RTX 3060 12 GB with the monitor on integrated graphics, 16 CPU threads, 32 GB RAM. Every test used llama.cpp b13171 (CUDA). Speeds are in tokens per second, memory in MiB.

These results come from three sessions on the same computer, in this order:

1. **A tuning sweep** of Qwen4 35B IQ1_M: 23 setups, run with a separate script before this kit's own `tune` test was used here.
2. **Untuned against tuned:** the full set of tests, run with this kit on IQ1_M without and then with the best settings from the sweep.
3. **A comparison of five models** that `start.py` picked, run with this kit.

## Summary

| Model | Download | Longest chat that passed | Writing | Reading | GPU memory | RAM | Agent job | Quality |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq1_m | 22.3 GB | 131072 | 64.0 | 1060 | 11858 | 1643 | 12 of 12 in 107 s | 48/54 |
| qwen4-35b-ud-iq2_xxs | 23.4 GB | 131072 | 53.2 | 1016 | 11456 | 12275 | 12 of 12 in 113 s | 49/54 |
| qwen4-35b-ud-iq1_s | 21.3 GB | 131072 | 65.3 | 1078 | 10834 | 1638 | 12 of 12 in 95 s | 43/54 |
| inkling-2-mini-ud-iq2_xxs | 8.5 GB | 131072 | 31.9 | 372 | 11100 | 1728 | 12 of 12 in 345 s | 48/54 |
| gemma-4-26b-ud-q4_k_xl | 14.2 GB | 131072 | 28.4 | 584 | 11486 | 6348 | 5 of 12 in 183 s | 43/54 |
| qwen4-35b-ud-iq1_m-untuned | 22.3 GB | 131072 | 64.7 | 1063 | 11858 | 1625 | 12 of 12 in 98 s | 48/54 |
| qwen4-35b-ud-iq1_m-tuned | 22.3 GB | 131072 | 83.5 | 816 | 11642 | 11506 | 12 of 12 in 116 s | 49/54 |

The first five rows are the comparison. The last two are the untuned and tuned runs of IQ1_M, which ran just before it. The untuned model was measured in both, and the two agree to within about 1 token/s on writing, but the agent job took 107 s in one and 98 s in the other. The tuned row's quality includes one answer that was re-marked (see the quality notes below).

A chat length passes when the model finds all three hidden codes. Setups that seem to spill out of GPU memory are left out. Writing, reading and memory are at that length.

### Which model won

The kit picked qwen4-35b-ud-iq2_xxs, one quality point ahead of qwen4-35b-ud-iq1_m. One point is within the variation between runs: IQ1_M scored 48/54 in both of its runs, but failed different tasks each time. IQ1_M wrote 20% faster (64.0 against 53.2 tokens/s at 128K) and fit on the card without moving any of itself to RAM. IQ2_XXS needed `--n-cpu-moe 7`, which is why its RAM use is 12 GB.

IQ1_M is the model that was tuned. It also won an earlier comparison of eight models, shown further down.

Other things worth knowing:

- **More compression isn't free.** IQ1_S is the smallest of the three Qwen4 files and wrote fastest (65.3 tokens/s), but solved only 2 of 10 coding tasks, against 6 for IQ1_M and IQ2_XXS.
- **Gemma 4 26B lost track of long documents.** It found all three codes at 32K and 128K, but only two at 64K and none at 96K. It scored 0 of 6 on the long document, and 9 of its quality answers were cut off.
- **Inkling 2 Mini is less than half the download** (8.5 GB against 22.3 GB) and matched IQ1_M's quality, but wrote half as fast and took more than three times as long on the agent job.

## How the winner was tuned

qwen4-35b-ud-iq1_m was tuned at a 131072-token context by trying 23 setups. The sweep used a separate script, not `bench.py tune`, but the idea is the same. Each setup started the same server, sent about 11,100 tokens of notes, and then ran three writing jobs of 1,000 tokens each:

- **New code:** a command-line calculator with a parser and 12 tests
- **Planning:** a three-day office move
- **Rewriting:** add type hints to a file of 40 small functions

"Writing" in the tuning table is all the tokens written divided by the total time. The jobs differ from the kit's `tune` jobs, so don't compare these numbers with the 8 GB card's tuning table.

### Starting point (untuned)

Settings shared by every setup:

```
-ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 -ub 256 --jinja
```

Settings for this model only:

```
--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0
```

The whole model fits on the card at 128K, with about 430 MiB to spare. Untuned, it wrote 74.2 tokens/s and read 1,133 tokens/s in the sweep.

### What was tried, step by step

"MTP" below means drafting with the model's own MTP layer: `--spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32`, plus `--spec-draft-n-max` for how many tokens it drafts ahead.

| Step | Change | Result | Kept? |
| --- | --- | --- | --- |
| 1 | MTP, 2 tokens ahead, with nothing moved to RAM | Did not start: out of GPU memory. The draft needs its own cache and buffers. | No |
| 2 | MTP with 2 to 5 layers of experts in RAM (`--n-cpu-moe 2` to `5`), and with 4 layers drafting 1 or 3 tokens ahead | Out of memory each time: five did not start, and 5 layers crashed on the first message. | No |
| 3 | MTP with 6 layers in RAM | It ran. Writing rose to 79.2 (+7%), and rewriting to 109.5, but planning fell to 64.5. Reading fell to 937. | As a start |
| 4 | Experts in RAM without MTP: `--n-cpu-moe 6` | Writing fell to 65.9 (-11%). Moving experts alone only costs speed. | No |
| 5 | MTP drafting 1 or 3 tokens ahead, with 6 layers in RAM | 83.2 with 1 token, 80.1 with 3. Three tokens sped up rewriting to 120.0 but slowed planning to 60.3. | No |
| 6 | MTP with an expert cache on the card: `--n-cpu-moe 6 --moe-cache-mib 512`, `8 / 512`, `10 / 1280` | Out of memory: two did not start, and 8 / 512 crashed on the first message. The cache needs room too. | No |
| 7 | MTP with `--n-cpu-moe 12 --moe-cache-mib 1280`, then `12 / 1024` | Writing 98.9 and 98.3 (+33% and +32%), with every job faster. 65% of drafted tokens were accepted. Reading fell to about 845. | Yes, 12 / 1024 MiB |
| 8 | More experts in RAM with bigger caches: 16 / 2048, 24 / 3700, 40 / 5000, 40 / 6700 MiB | Writing stayed between 95.5 and 99.9, while reading fell steadily, from 797 to 509. | No |
| 9 | MTP drafting 1 or 3 tokens ahead, with 16 / 2048 MiB | 96.9 with 1 token, 89.7 with 3. Three tokens again sped up rewriting (138.4) and slowed planning (71.2). | No, 2 is best |
| 10 | The chosen setup on a nearly full chat (about 121,000 tokens) | Writing 89.0 against 64.1 untuned (+39%). Reading 793 against 1,056. In a separate test at 119,881 tokens it found all 3 hidden codes and wrote 98.9 tokens/s. | Confirmed |

`--n-cpu-moe 12 --moe-cache-mib 1024` was chosen over 16 / 2048 MiB. It writes 1.6 tokens/s slower but reads 46 tokens/s faster and uses 174 MiB less GPU memory, leaving about 630 MiB of the card free instead of about 455 MiB.

The lesson: on this card, offloading experts is what makes room for MTP drafting, and the expert cache is what makes offloading cheap. Each alone gained little or lost speed. Together they wrote about a third faster.

**Not tried here:** a bigger micro-batch (`-ub 512` or `1024`), which nearly doubled reading on the 8 GB card, and the expert cache without MTP. Both are worth trying, because the main cost of these settings is slower reading.

### Final settings

The tuned model is qwen4-35b-ud-iq1_m with these settings added:

```
--n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32
```

The full server command, without the model's path:

```
llama-server -m Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf -ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 --jinja --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -c 131072
```

### Before and after, on every test

From the untuned and tuned runs, which ran back to back with this kit:

| Test | Untuned | Tuned | Change |
| --- | --- | --- | --- |
| Writing, 32K chat | 72.5 | 108.0 | +49% |
| Writing, 128K chat | 64.7 | 83.5 | +29% |
| Reading, 128K chat | 1063 | 816 | -23% |
| Wait to read a full 128K chat (s) | 114.5 | 149.2 | +30% |
| Agent job (s) | 98 | 116 | +18% |
| 4 short chats at once, total | 149.8 | 124.2 | -17% |
| 20 short chats at once, total | 209.5 | 151.5 | -28% |
| 20 full chats at once, total | 65.0 | 49.6 | -24% |
| 24 chats at once | did not start | 157.5 short, 50.4 full | now fits |
| GPU memory, 128K chat (MiB) | 11858 | 11642 | -216 |
| RAM, 128K chat (MiB) | 1625 | 11506 | +9881 |
| Quality | 48/54 | 49/54 | +1 |

Tuning helps one chat that writes a lot. Everything that is mostly reading got slower: opening a long chat, the agent job (which reads 12 long files), and several chats at once, where drafting helps less. Because it uses less GPU memory, the tuned setup could open 24 chats at once, and four chats of 32K, which didn't fit untuned.

The RAM figure is mostly the model file cached by the system, not memory taken from other programs: the sweep measured only about 370 MiB that the server held for itself. The system can reclaim the rest.

Writing in the sweep (98.3 tokens/s) is higher than in the 128K chat test (83.5), because the sweep's jobs sit on about 11,000 tokens of notes, not a nearly full 131072-token chat. Compare sweep rows only with each other.

**Quality:** one answer was re-marked after the run. The tuned model answered the Fahrenheit question with "75.2 °F", which is right, but the check at the time accepted only "75". The check was fixed to accept both, and the same rule was applied to both runs. Only the tuned run had that answer, which took its tools score from 16/18 to 17/18 and its total from 48 to 49. These settings change speed, not what the model writes, so the one-point gain is most likely chance.

## An earlier comparison of eight models

Before this kit was finished, eight models were compared on the same computer, before tuning. IQ1_M won:

| Model | Agent: files right, time | Quality | Writing at 128K | GPU memory at 128K |
| --- | --- | --- | --- | --- |
| **Qwen4 35B IQ1_M** | 12 of 12, 5 min | 48/54 | 65 tokens/s | 11.6 GB |
| Qwen4 35B IQ2_S | 12 of 12, 5 min | 47/54 | 59 tokens/s | 11.5 GB |
| Inkling 2 Mini Q2_K_XL | 11 of 12, 33 min | 48/54 | 35 tokens/s | 11.5 GB |
| Inkling 2 Mini IQ2_S | 12 of 12, 19 min | 47/54 | 36 tokens/s | 10.7 GB |
| Ornith 1.5 9B Q6_K | 10 of 12, 4 min | 39/54 | 28 tokens/s | 9.0 GB |
| MiniCPM5 15B Q4_K_M | 4 of 12, 32 min | 45/54 | 14 tokens/s | 10.6 GB |
| Gemma 4 12B Q4_K_XL | 0 of 12, 10 min | 42/54 | 24 tokens/s | 8.6 GB |
| Bonsai 2.5 27B | 6 of 12, 22 min | 45/54 | 15 tokens/s (at 112K) | 11.4 GB (at 112K) |

That version of the tests used a full agent app, which shortens old messages as the chat grows, and marked quality slightly more strictly. Don't compare its agent times or quality scores with the tables in this file.

## Settings used for each model

Every model also had the shared settings listed above. `--n-cpu-moe` moves the experts of that many layers into system RAM so the model fits in GPU memory. The comparison run set no sampling settings.

| Model | Settings for this model |
| --- | --- |
| qwen4-35b-ud-iq1_m | none |
| qwen4-35b-ud-iq2_xxs | `--n-cpu-moe 7` |
| qwen4-35b-ud-iq1_s | none |
| inkling-2-mini-ud-iq2_xxs | none |
| gemma-4-26b-ud-q4_k_xl | `--n-cpu-moe 11` |
| qwen4-35b-ud-iq1_m-untuned | `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0` |
| qwen4-35b-ud-iq1_m-tuned | `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32` |

## One long chat

| Model | Context | Wait (s) | Reading | Writing | Codes | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq1_m | 32768 | 26.6 | 1142 | 71.3 | 3 | 10386 | - |
| qwen4-35b-ud-iq1_m | 65536 | 54.6 | 1114 | 68.4 | 3 | 10892 | - |
| qwen4-35b-ud-iq1_m | 98304 | 84.1 | 1086 | 66.7 | 3 | 11362 | - |
| qwen4-35b-ud-iq1_m | 131072 | 114.9 | 1060 | 64.0 | 3 | 11858 | - |
| qwen4-35b-ud-iq2_xxs | 32768 | 28.0 | 1085 | 58.2 | 3 | 9976 | - |
| qwen4-35b-ud-iq2_xxs | 65536 | 57.1 | 1065 | 56.5 | 3 | 10468 | - |
| qwen4-35b-ud-iq2_xxs | 98304 | 87.2 | 1047 | 55.4 | 3 | 10960 | - |
| qwen4-35b-ud-iq2_xxs | 131072 | 119.9 | 1016 | 53.2 | 3 | 11456 | - |
| qwen4-35b-ud-iq1_s | 32768 | 26.3 | 1151 | 73.2 | 3 | 9362 | - |
| qwen4-35b-ud-iq1_s | 65536 | 54.1 | 1125 | 70.1 | 3 | 9868 | - |
| qwen4-35b-ud-iq1_s | 98304 | 83.0 | 1100 | 67.8 | 3 | 10338 | - |
| qwen4-35b-ud-iq1_s | 131072 | 112.9 | 1078 | 65.3 | 3 | 10834 | - |
| inkling-2-mini-ud-iq2_xxs | 32768 | 51.1 | 594 | 48.4 | 3 | 8940 | - |
| inkling-2-mini-ud-iq2_xxs | 65536 | 122.5 | 496 | 42.1 | 3 | 9660 | - |
| inkling-2-mini-ud-iq2_xxs | 98304 | 214.5 | 426 | 36.5 | 3 | 10380 | - |
| inkling-2-mini-ud-iq2_xxs | 131072 | 327.5 | 372 | 31.9 | 3 | 11100 | - |
| gemma-4-26b-ud-q4_k_xl | 32768 | 37.7 | 805 | 47.4 | 3 | 10170 | - |
| gemma-4-26b-ud-q4_k_xl | 65536 | 83.1 | 732 | 38.0 | 2 | 10526 | - |
| gemma-4-26b-ud-q4_k_xl | 98304 | 143.8 | 635 | 31.6 | 0 | 11002 | - |
| gemma-4-26b-ud-q4_k_xl | 131072 | 208.4 | 584 | 28.4 | 3 | 11486 | - |
| qwen4-35b-ud-iq1_m-untuned | 32768 | 26.5 | 1146 | 72.5 | 3 | 10386 | - |
| qwen4-35b-ud-iq1_m-untuned | 65536 | 54.4 | 1118 | 68.1 | 3 | 10892 | - |
| qwen4-35b-ud-iq1_m-untuned | 98304 | 83.8 | 1089 | 66.3 | 3 | 11362 | - |
| qwen4-35b-ud-iq1_m-untuned | 131072 | 114.5 | 1063 | 64.7 | 3 | 11858 | - |
| qwen4-35b-ud-iq1_m-tuned | 32768 | 34.5 | 879 | 108.0 | 3 | 9856 | - |
| qwen4-35b-ud-iq1_m-tuned | 65536 | 71.2 | 854 | 95.6 | 3 | 10418 | - |
| qwen4-35b-ud-iq1_m-tuned | 98304 | 109.1 | 837 | 95.9 | 3 | 11040 | - |
| qwen4-35b-ud-iq1_m-tuned | 131072 | 149.2 | 816 | 83.5 | 3 | 11642 | - |

## Agent jobs

| Model | Bug fixed | Files right | Time (s) | Largest chat | Ended | Problem |
| --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq1_m | True | 12 | 107 | 91968 | stop | - |
| qwen4-35b-ud-iq2_xxs | True | 12 | 113 | 91428 | stop | - |
| qwen4-35b-ud-iq1_s | True | 12 | 95 | 91212 | stop | - |
| inkling-2-mini-ud-iq2_xxs | True | 12 | 345 | 100101 | stop | - |
| gemma-4-26b-ud-q4_k_xl | True | 5 | 183 | 90594 | stop | - |
| qwen4-35b-ud-iq1_m-untuned | True | 12 | 98 | 91320 | stop | - |
| qwen4-35b-ud-iq1_m-tuned | True | 12 | 116 | 91682 | stop | - |

## Quality

| Model | Coding | Tools | Reasoning | Instructions | Long document | Answers cut off |
| --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq1_m | 6/10 | 18/18 | 11/12 | 8/8 | 5/6 | 1 |
| qwen4-35b-ud-iq2_xxs | 6/10 | 18/18 | 11/12 | 8/8 | 6/6 | 2 |
| qwen4-35b-ud-iq1_s | 2/10 | 18/18 | 10/12 | 7/8 | 6/6 | 2 |
| inkling-2-mini-ud-iq2_xxs | 5/10 | 18/18 | 12/12 | 8/8 | 5/6 | 5 |
| gemma-4-26b-ud-q4_k_xl | 6/10 | 18/18 | 11/12 | 8/8 | 0/6 | 9 |
| qwen4-35b-ud-iq1_m-untuned | 6/10 | 17/18 | 12/12 | 8/8 | 5/6 | 2 |
| qwen4-35b-ud-iq1_m-tuned | 7/10 | 17/18 | 12/12 | 7/8 | 6/6 | 0 |

## Several chats at once

| Model | Lanes x context | Short: all | Short: each | Full: all | Full: each | Full: longest wait (s) | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq1_m | 4x12288 | 140.3 | 47.2 | 12.5 | 10.5 | 37.5 | 10810 | - |
| qwen4-35b-ud-iq1_m | 4x16384 | 145.4 | 47.1 | 9.4 | 8.1 | 50.6 | 11064 | - |
| qwen4-35b-ud-iq1_m | 4x24576 | 147.2 | 47.2 | 6.2 | 4.8 | 78.4 | 11560 | - |
| qwen4-35b-ud-iq1_m | 4x32768 | - | - | - | - | - | - | did not start: 0.01.189.097 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 325.84 MiB on device 0: cudaMalloc failed: out of memory |
| qwen4-35b-ud-iq1_m | 8x4096 | 182.1 | 30.2 | 36.0 | 12.4 | 23.8 | 10812 | - |
| qwen4-35b-ud-iq1_m | 8x8192 | 179.4 | 30.2 | 18.9 | 5.9 | 49.0 | 11308 | - |
| qwen4-35b-ud-iq1_m | 8x12288 | 182.7 | 30.2 | 12.7 | 3.8 | 75.1 | 11802 | - |
| qwen4-35b-ud-iq1_m | 16x2048 | 198.3 | 17.5 | 63.9 | 9.9 | 24.9 | 11288 | - |
| qwen4-35b-ud-iq1_m | 16x3072 | 199.5 | 17.6 | 42.9 | 6.3 | 40.5 | 11532 | - |
| qwen4-35b-ud-iq1_m | 20x2048 | 208.2 | 15.4 | 65.0 | 7.1 | 31.2 | 11666 | - |
| qwen4-35b-ud-iq1_m | 24x2048 | - | - | - | - | - | - | did not start: 0.01.574.322 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 119.99 MiB on device 0: cudaMalloc failed: out of memory |
| qwen4-35b-ud-iq2_xxs | 4x12288 | 106.7 | 33.3 | 11.7 | 9.5 | 39.4 | 10414 | - |
| qwen4-35b-ud-iq2_xxs | 4x16384 | 112.1 | 33.7 | 8.8 | 7.3 | 53.1 | 10662 | - |
| qwen4-35b-ud-iq2_xxs | 4x24576 | 110.1 | 34.1 | 5.8 | 4.4 | 82.9 | 11154 | - |
| qwen4-35b-ud-iq2_xxs | 4x32768 | 109.6 | 33.9 | 4.3 | 3.3 | 112.6 | 11648 | - |
| qwen4-35b-ud-iq2_xxs | 8x4096 | 135.3 | 21.0 | 31.6 | 10.1 | 26.1 | 10418 | - |
| qwen4-35b-ud-iq2_xxs | 8x8192 | 135.7 | 21.0 | 17.3 | 5.2 | 52.5 | 10912 | - |
| qwen4-35b-ud-iq2_xxs | 8x12288 | 135.3 | 20.9 | 11.8 | 3.5 | 80.2 | 11404 | - |
| qwen4-35b-ud-iq2_xxs | 16x2048 | 155.4 | 13.5 | 53.4 | 7.9 | 28.9 | 10938 | - |
| qwen4-35b-ud-iq2_xxs | 16x3072 | 157.0 | 13.7 | 36.4 | 5.2 | 46.8 | 11176 | - |
| qwen4-35b-ud-iq2_xxs | 20x2048 | 166.6 | 11.8 | 54.2 | 5.7 | 36.4 | 11306 | - |
| qwen4-35b-ud-iq2_xxs | 24x2048 | 172.8 | 9.8 | 55.0 | 4.7 | 43.7 | 11680 | - |
| qwen4-35b-ud-iq1_s | 4x12288 | 143.9 | 47.7 | 12.7 | 10.8 | 36.8 | 9786 | - |
| qwen4-35b-ud-iq1_s | 4x16384 | 150.6 | 48.0 | 9.6 | 8.2 | 49.7 | 10040 | - |
| qwen4-35b-ud-iq1_s | 4x24576 | 148.5 | 47.7 | 6.3 | 4.8 | 77.3 | 10536 | - |
| qwen4-35b-ud-iq1_s | 4x32768 | 147.9 | 47.9 | 4.6 | 3.5 | 106.0 | 11034 | - |
| qwen4-35b-ud-iq1_s | 8x4096 | 187.5 | 31.1 | 36.5 | 12.6 | 23.6 | 9788 | - |
| qwen4-35b-ud-iq1_s | 8x8192 | 187.0 | 31.0 | 19.2 | 5.9 | 48.4 | 10284 | - |
| qwen4-35b-ud-iq1_s | 8x12288 | 181.0 | 30.5 | 13.0 | 3.9 | 73.8 | 10778 | - |
| qwen4-35b-ud-iq1_s | 16x2048 | 205.2 | 18.3 | 64.5 | 10.0 | 24.8 | 10264 | - |
| qwen4-35b-ud-iq1_s | 16x3072 | 201.8 | 18.5 | 43.1 | 6.4 | 40.4 | 10508 | - |
| qwen4-35b-ud-iq1_s | 20x2048 | 213.0 | 15.9 | 65.5 | 7.2 | 31.1 | 10642 | - |
| qwen4-35b-ud-iq1_s | 24x2048 | 223.9 | 14.4 | 66.3 | 5.9 | 37.5 | 11016 | - |
| inkling-2-mini-ud-iq2_xxs | 4x12288 | 86.3 | 26.8 | 7.3 | 9.7 | 65.1 | 9620 | - |
| inkling-2-mini-ud-iq2_xxs | 4x16384 | 86.7 | 26.8 | 5.4 | 6.7 | 88.6 | 9962 | - |
| inkling-2-mini-ud-iq2_xxs | 4x24576 | 86.4 | 26.7 | 3.5 | 3.2 | 141.6 | 10646 | - |
| inkling-2-mini-ud-iq2_xxs | 4x32768 | 86.5 | 26.8 | 2.5 | 2.2 | 198.9 | 11330 | - |
| inkling-2-mini-ud-iq2_xxs | 8x4096 | 96.5 | 15.0 | 21.0 | 10.3 | 40.0 | 9708 | - |
| inkling-2-mini-ud-iq2_xxs | 8x8192 | 96.8 | 15.0 | 11.0 | 4.1 | 83.9 | 10386 | - |
| inkling-2-mini-ud-iq2_xxs | 8x12288 | 96.9 | 15.0 | 7.3 | 2.5 | 131.5 | 11064 | - |
| inkling-2-mini-ud-iq2_xxs | 16x2048 | 117.3 | 10.5 | 35.7 | 8.2 | 44.9 | 10562 | - |
| inkling-2-mini-ud-iq2_xxs | 16x3072 | 116.6 | 10.4 | 23.8 | 4.6 | 73.6 | 10906 | - |
| inkling-2-mini-ud-iq2_xxs | 20x2048 | 125.7 | 9.2 | 36.6 | 5.3 | 56.0 | 11172 | - |
| inkling-2-mini-ud-iq2_xxs | 24x2048 | 131.8 | 8.3 | 37.0 | 4.1 | 67.4 | 11780 | - |
| gemma-4-26b-ud-q4_k_xl | 4x12288 | 88.4 | 27.6 | 9.3 | 14.3 | 49.6 | 10738 | - |
| gemma-4-26b-ud-q4_k_xl | 4x16384 | 92.5 | 27.6 | 7.1 | 9.5 | 66.7 | 10912 | - |
| gemma-4-26b-ud-q4_k_xl | 4x24576 | 91.9 | 27.5 | 4.7 | 4.5 | 103.4 | 11376 | - |
| gemma-4-26b-ud-q4_k_xl | 4x32768 | 93.6 | 28.0 | 3.4 | 3.1 | 142.1 | 11848 | - |
| gemma-4-26b-ud-q4_k_xl | 8x4096 | 111.2 | 16.9 | 24.2 | 12.6 | 34.1 | 10970 | - |
| gemma-4-26b-ud-q4_k_xl | 8x8192 | 110.5 | 16.7 | 13.8 | 5.3 | 66.0 | 11440 | - |
| gemma-4-26b-ud-q4_k_xl | 8x12288 | 111.6 | 16.9 | 9.4 | 3.3 | 99.8 | 11902 | - |
| gemma-4-26b-ud-q4_k_xl | 16x2048 | - | - | - | - | - | - | did not start: 0.01.135.105 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 284.94 MiB on device 0: cudaMalloc failed: out of memory |
| gemma-4-26b-ud-q4_k_xl | 16x3072 | - | - | - | - | - | - | did not start: 0.01.130.771 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 284.94 MiB on device 0: cudaMalloc failed: out of memory |
| gemma-4-26b-ud-q4_k_xl | 20x2048 | - | - | - | - | - | - | did not start: 0.01.110.986 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 2656.25 MiB on device 0: cudaMalloc failed: out of memory |
| gemma-4-26b-ud-q4_k_xl | 24x2048 | - | - | - | - | - | - | did not start: 0.01.109.350 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 3187.50 MiB on device 0: cudaMalloc failed: out of memory |
| qwen4-35b-ud-iq1_m-untuned | 4x12288 | 149.8 | 47.3 | 12.6 | 10.6 | 37.3 | 10810 | - |
| qwen4-35b-ud-iq1_m-untuned | 4x16384 | 149.5 | 47.3 | 9.4 | 8.1 | 50.5 | 11064 | - |
| qwen4-35b-ud-iq1_m-untuned | 4x24576 | 148.9 | 46.9 | 6.2 | 4.8 | 78.4 | 11560 | - |
| qwen4-35b-ud-iq1_m-untuned | 4x32768 | - | - | - | - | - | - | did not start: 0.01.397.649 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 325.84 MiB on device 0: cudaMalloc failed: out of memory |
| qwen4-35b-ud-iq1_m-untuned | 8x4096 | 183.0 | 30.2 | 36.1 | 12.3 | 23.8 | 10812 | - |
| qwen4-35b-ud-iq1_m-untuned | 8x8192 | 181.0 | 29.8 | 18.9 | 5.9 | 49.1 | 11308 | - |
| qwen4-35b-ud-iq1_m-untuned | 8x12288 | 179.0 | 30.2 | 12.8 | 3.8 | 75.0 | 11802 | - |
| qwen4-35b-ud-iq1_m-untuned | 16x2048 | 196.6 | 17.8 | 63.8 | 9.9 | 24.9 | 11288 | - |
| qwen4-35b-ud-iq1_m-untuned | 16x3072 | 197.5 | 17.9 | 42.8 | 6.3 | 40.5 | 11532 | - |
| qwen4-35b-ud-iq1_m-untuned | 20x2048 | 209.5 | 15.5 | 65.0 | 7.1 | 31.3 | 11666 | - |
| qwen4-35b-ud-iq1_m-untuned | 24x2048 | - | - | - | - | - | - | did not start: 0.02.304.422 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 119.99 MiB on device 0: cudaMalloc failed: out of memory |
| qwen4-35b-ud-iq1_m-tuned | 4x12288 | 124.2 | 41.7 | 10.1 | 9.4 | 47.8 | 10344 | - |
| qwen4-35b-ud-iq1_m-tuned | 4x16384 | 130.9 | 43.6 | 7.7 | 7.1 | 63.8 | 10644 | - |
| qwen4-35b-ud-iq1_m-tuned | 4x24576 | 123.8 | 43.0 | 5.0 | 4.1 | 98.8 | 11246 | - |
| qwen4-35b-ud-iq1_m-tuned | 4x32768 | 126.0 | 43.3 | 3.7 | 3.0 | 134.7 | 11850 | - |
| qwen4-35b-ud-iq1_m-tuned | 8x4096 | 162.2 | 28.9 | 29.3 | 10.8 | 30.4 | 10336 | - |
| qwen4-35b-ud-iq1_m-tuned | 8x8192 | 165.0 | 30.3 | 15.4 | 5.0 | 62.5 | 10922 | - |
| qwen4-35b-ud-iq1_m-tuned | 8x12288 | 156.7 | 29.7 | 10.3 | 3.2 | 95.0 | 11522 | - |
| qwen4-35b-ud-iq1_m-tuned | 16x2048 | 144.1 | 13.4 | 49.2 | 7.9 | 32.3 | 10908 | - |
| qwen4-35b-ud-iq1_m-tuned | 16x3072 | 141.1 | 13.3 | 32.8 | 4.9 | 53.0 | 11192 | - |
| qwen4-35b-ud-iq1_m-tuned | 20x2048 | 151.5 | 11.4 | 49.6 | 6.1 | 40.5 | 11320 | - |
| qwen4-35b-ud-iq1_m-tuned | 24x2048 | 157.5 | 9.7 | 50.4 | 4.8 | 48.7 | 11740 | - |

## Tuning

From the tuning sweep, in the order the setups were run. GPU memory was read after the three jobs. RAM is the server's resident memory after loading, which counts the model file cached by the system: the server's own share stayed between 356 and 380 MiB.

| Model | Settings added | Writing, overall | New code | Planning | Rewriting | Reading | Drafts accepted | GPU memory | RAM | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq1_m | (baseline) | 74.2 | 74.0 | 74.1 | 74.4 | 1133 | - | 11859 | 943 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 | - | - | - | - | - | - | - | - | did not start: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 2 | - | - | - | - | - | - | - | - | did not start: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 3 | - | - | - | - | - | - | - | - | did not start: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 4 | - | - | - | - | - | - | - | - | did not start: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 6 --moe-cache-mib 512 | - | - | - | - | - | - | - | - | did not start: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 10 --moe-cache-mib 1280 | - | - | - | - | - | - | - | - | did not start: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 1 --n-cpu-moe 4 | - | - | - | - | - | - | - | - | did not start: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 3 --n-cpu-moe 4 | - | - | - | - | - | - | - | - | did not start: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 5 | - | - | - | - | - | - | - | - | server crashed on the first message: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 6 | 79.2 | 75.2 | 64.5 | 109.5 | 937 | 58% | 11831 | 10680 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 8 --moe-cache-mib 512 | - | - | - | - | - | - | - | - | server crashed on the first message: out of GPU memory |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 12 --moe-cache-mib 1280 | 98.9 | 91.2 | 87.0 | 126.8 | 847 | 65% | 11901 | 10674 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 40 --moe-cache-mib 5000 | 95.5 | 86.7 | 84.3 | 124.1 | 511 | 65% | 9841 | 10682 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 1 --n-cpu-moe 6 | 83.2 | 80.3 | 75.0 | 97.1 | 938 | 72% | 11829 | 10686 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 3 --n-cpu-moe 6 | 80.1 | 79.7 | 60.3 | 120.0 | 939 | 55% | 11831 | 10679 | - |
| qwen4-35b-ud-iq1_m | --n-cpu-moe 6 | 65.9 | 65.4 | 65.7 | 66.4 | 971 | - | 10839 | 10653 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 12 --moe-cache-mib 1024 | 98.3 | 90.0 | 86.2 | 127.4 | 843 | 65% | 11659 | 10685 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 16 --moe-cache-mib 2048 | 99.9 | 91.6 | 87.8 | 128.7 | 797 | 65% | 11833 | 10680 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 24 --moe-cache-mib 3700 | 97.8 | 89.3 | 86.1 | 126.4 | 685 | 65% | 11825 | 10677 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 2 --n-cpu-moe 40 --moe-cache-mib 6700 | 97.8 | 88.8 | 86.6 | 126.8 | 509 | 65% | 11541 | 10678 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 3 --n-cpu-moe 16 --moe-cache-mib 2048 | 89.7 | 81.9 | 71.2 | 138.4 | 793 | 49% | 11819 | 10677 | - |
| qwen4-35b-ud-iq1_m | --spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 --spec-draft-n-max 1 --n-cpu-moe 16 --moe-cache-mib 2048 | 96.9 | 94.1 | 87.0 | 112.6 | 791 | 74% | 11829 | 10673 | - |
