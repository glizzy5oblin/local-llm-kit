# Local model test results

Machine: Windows 11 Home (10.0.26300), NVIDIA RTX A4500 20 GB (driver 565.90), 8 CPU threads of an AMD EPYC 7543P, 28 GB RAM. This is a Shadow PC cloud virtual machine with the graphics card passed through to it. Every test used llama.cpp b13267 (CUDA 12.4). Speeds are in tokens per second, memory in MiB.

## Summary

| Model | Download | Longest chat that passed | Writing | Reading | GPU memory | RAM | Agent job | Quality |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3.6-35b-a3b-iq4nl | 18.0 GB | 131072 | 44.6 | 1332 | 19540 | 17570 | 12 of 12 in 85 s | 37/44 |
| qwen3.6-35b-a3b-iq3s | 13.7 GB | 131072 | 43.7 | 1265 | 15521 | 13533 | 12 of 12 in 76 s | 40/44 |
| qwen3.6-35b-a3b-iq3s-tuned | 13.7 GB | 131072 | 43.8 | 2004 | 15778 | 13677 | 12 of 12 in 58 s | 34/44 |
| qwen3.6-35b-a3b-iq3s-mtp | 15.3 GB | 131072 | 79.1 | 1657 | 17968 | 15588 | 12 of 12 in 58 s | 36/44 |
| qwen3.8-27b-gsq-rco | 12.1 GB | 131072 | 15.0 | 537 | 17236 | 12124 | 12 of 12 in 222 s | 42/44 |
| qwen3.8-27b-gsq-rco-mtp | 12.1 GB | 131072 | 25.6 | 507 | 18907 | 12728 | 12 of 12 in 200 s | 43/44 |
| qwen3.5-27b-iq4xs | 15.0 GB | 131072 | 15.3 | 578 | 19763 | 14556 | 12 of 12 in 173 s | 36/38 (incomplete) |
| gemma-4-26b-a4b-iq4nl | 13.6 GB | 131072 | 39.8 | 1282 | 16150 | 13982 | 9 of 12 in 197 s | - |

A chat length passes when the model finds all three hidden codes. Setups that seem to spill out of GPU memory are left out. Writing, reading and memory are at that length.

Every model fit on the card at 128K without moving any layers to RAM.

**These quality scores are out of 44, not 54.** Docker wasn't installed, so the 10 coding tasks were skipped. Don't compare the totals with the 8 GB and 12 GB reports. Two models were also stopped early: qwen3.5-27b-iq4xs has no long-document score, and gemma-4-26b-a4b-iq4nl has no quality score.

### Which model won

It depends on what you need. Both picks use MTP drafting, described below.

- **For speed: qwen3.6-35b-a3b-iq3s-mtp.** It wrote 79.1 tokens/s at 128K, three times as fast as the 27B, and finished the agent job in 58 s instead of 200 s.
- **For quality: qwen3.8-27b-gsq-rco-mtp.** The 27B scored 43/44 with drafting and 42/44 without. The three setups of the 35B IQ3_S scored 40, 36 and 34. Each setup ran once, but both 27B scores are above all three. It wrote 25.6 tokens/s at 128K.

Other things worth knowing:

- **The less compressed version didn't do better here.** qwen3.6-35b-a3b-iq4nl used about 4 GB more GPU memory than IQ3_S, ran at about the same speed and scored 37/44 against 40/44. Each ran once, so the three points may be chance.
- **The two 27B models were much slower.** Without drafting, they wrote about 15 tokens/s at 128K, against about 40 to 45 for the others, and took two to three times as long as the untuned Qwen3.6 models on the agent job.
- **Gemma 4 26B found all three codes at every length, but got only 9 of 12 files right** in the agent job, which ended when an answer hit the length limit.

## How the 35B was tuned

qwen3.6-35b-a3b-iq3s was tuned at a 131072-token context with `bench.py tune`, which compared five setups. Each one started the same server and ran the same three writing jobs (new code, planning, rewriting) on top of about 10,000 tokens of notes. MTP drafting was tested later, in the next section.

### Starting point (untuned)

Settings shared by every model:

```
-ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 -ub 256 --jinja
```

Settings for this model only:

```
--temp 0.6 --top-p 0.95 --top-k 20
```

### What was tried

| Change | Result | Kept? |
| --- | --- | --- |
| Bigger micro-batch: `-ub 1024` | Reading doubled, from 1,552 to 3,148. Writing went from 88.1 to 90.9. GPU memory rose 270 MiB. | Yes |
| Bigger still: `-ub 2048` | Reading 3,248 and writing 90.8, hardly different from `-ub 1024`. GPU memory rose another 382 MiB, and the kit warned that 646 MiB was in normal RAM. | No |
| `-ub 1024` with a q4 context cache: `-ctk q4_0 -ctv q4_0` | Writing 89.0, reading 3,237. Used 649 MiB less GPU memory than `-ub 1024` alone. | No |
| Experts in RAM with a cache on the card: `--n-cpu-moe 6 --moe-cache-mib 1024` | Writing fell to 68.5 and reading to 649. | No |

The `-ub 2048` warning may not mean the setup was too big: the card showed 16,162 of 20,470 MiB in use, and speed didn't drop. The cause wasn't looked into.

Moving experts to RAM was part of the best settings on the 8 GB and 12 GB cards. Here the whole model already fits, and it only cost speed.

**Not tried here:** `-ub 512`, and bigger expert caches.

### Settings after this step

The tuned model is qwen3.6-35b-a3b-iq3s with one setting added:

```
-ub 1024
```

The full server command, without the model's path:

```
llama-server -m Qwen3.6-35B-A3B-UD-IQ3_S.gguf -ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 --jinja --temp 0.6 --top-p 0.95 --top-k 20 -ub 1024 -c 131072
```

### Before and after, on every test

| Test | Untuned | Tuned | Change |
| --- | --- | --- | --- |
| Writing, 32K chat | 74.6 | 74.9 | about the same |
| Writing, 128K chat | 43.7 | 43.8 | about the same |
| Reading, 128K chat | 1265 | 2004 | +58% |
| Wait to read a full 128K chat (s) | 96.2 | 60.8 | -37% |
| Agent job (s) | 76 | 58 | -24% |
| 4 short chats at once, total | 177.9 | 192.5 | +8% |
| 24 short chats at once, total | 265.1 | 323.6 | +22% |
| 24 full chats at once, total | 81.1 | 129.0 | +59% |
| GPU memory, 128K chat (MiB) | 15521 | 15778 | +257 |
| RAM, 128K chat (MiB) | 13533 | 13677 | +144 |
| Quality, without coding | 40/44 | 34/44 | -6 |

Tuning made everything that involves a lot of reading faster, for very little memory. It didn't change how fast one chat writes.

**The quality drop is unexplained.** `-ub` sets how many prompt tokens are read at once and isn't meant to change the answers. But six points is more than the one or two that are normal between runs, and 9 answers were cut off at the length limit, against 4 untuned. Each version ran once, so a rerun of both would be needed to tell whether the drop is chance.

Writing in the tuning runs (90.9 tokens/s) is higher than in the 128K chat test (43.8), because the tuning jobs use about 10,000 tokens of notes, not a nearly full 131072-token chat. Compare tuning rows only with each other.

## Adding MTP drafting

MTP drafting has the model guess a few tokens ahead with its own extra layer, then check them all at once. Both models were tuned again at a 131072-token context with it. "MTP" below means:

```
--spec-type draft-mtp -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32
```

plus `--spec-draft-n-max` for how many tokens it drafts ahead.

The 35B needed a different file, 15.3 GB instead of 13.7 GB, which includes the MTP layer. It is listed as `qwen3.6-35b-a3b-iq3s-mtpfile` in the tuning table. The 27B's file already had the layer.

### What was tried

Writing is the average of the three writing jobs, in tokens/s.

| Change | 35B writing | 35B reading | 27B writing | 27B reading | Kept? |
| --- | --- | --- | --- | --- | --- |
| None (the MTP file for the 35B, with drafting off) | 99.1 | 1815 | 26.1 | 764 | - |
| `-ub 1024` | 98.7 | 3266 | 26.0 | 847 | Yes |
| `-ub 1024` and MTP, 1 token ahead | 120.2 | 2634 | 36.5 | 779 | No |
| `-ub 1024` and MTP, 2 tokens ahead | 131.6 | 2631 | 39.0 | 786 | Yes |
| `-ub 1024` and MTP, 3 tokens ahead | 126.8 | 2627 | 38.8 | 782 | No |

- **Two tokens ahead had the best average on both models.** Three tokens was faster for rewriting (143.9 against 140.7 on the 35B, 48.2 against 40.3 on the 27B), but slower for new code and planning.
- **Part of the 35B's gain comes from the different file.** With drafting off, the MTP file already wrote 99.1 tokens/s in the tuning test, against 88.1 for the first file. Drafting then added about 33%. The cause of the first difference wasn't looked into.
- **There was room for it.** On the 12 GB card, drafting ran out of memory until experts were moved to RAM. Here nothing had to be moved.

### Final settings

Both models use the same settings on top of the shared ones:

```
--temp 0.6 --top-p 0.95 --top-k 20 -ub 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32
```

### Before and after, on every test

"Untuned" has neither `-ub 1024` nor drafting. "MTP" has both. The 35B's first two columns use the smaller file, without the MTP layer.

| Test | 35B untuned | 35B `-ub 1024` | 35B MTP | 27B untuned | 27B MTP |
| --- | --- | --- | --- | --- | --- |
| Writing, 32K chat | 74.6 | 74.9 | 128.4 | 24.8 | 40.2 |
| Writing, 128K chat | 43.7 | 43.8 | 79.1 | 15.0 | 25.6 |
| Reading, 128K chat | 1265 | 2004 | 1657 | 537 | 507 |
| Wait to read a full 128K chat (s) | 96.2 | 60.8 | 73.5 | 227.0 | 240.3 |
| Agent job (s) | 76 | 58 | 58 | 222 | 200 |
| 4 short chats at once, total | 177.9 | 192.5 | 183.0 | 60.3 | 80.1 |
| 16 short chats at once, total | 249.8 | 297.5 | 289.5 | 129.7 | 122.6 |
| 16 full chats at once, total | 79.0 | 122.2 | 110.3 | 42.1 | 38.3 |
| GPU memory, 128K chat (MiB) | 15521 | 15778 | 17968 | 17236 | 18907 |
| RAM, 128K chat (MiB) | 13533 | 13677 | 15588 | 12124 | 12728 |
| Quality, without coding | 40/44 | 34/44 | 36/44 | 42/44 | 43/44 |

The 4-chat row uses 12288 tokens for each chat, and the 16-chat rows use 2048.

Drafting made one chat write 81% faster at 128K on the 35B and 71% faster on the 27B. It costs 1.7 to 2.2 GB of GPU memory, and the 35B reads more slowly than with `-ub 1024` alone. It suits one chat at a time. With 16 chats or more, the 35B was faster with `-ub 1024` alone, and the 27B was faster untuned.

**The quality question is still open.** Both 35B setups with `-ub 1024` scored below the untuned one, but the 27B scored 43/44 with the same setting. Reruns of the 35B would be needed to tell whether the drop is chance.

The 27B showed a "normal RAM" warning at 98K, and again with 24 chats at once. The 98K one is probably a false alarm, because the 128K chat used more GPU memory without it.

## Settings used for each model

Every model also had the shared settings listed above.

| Model | File | Settings for this model |
| --- | --- | --- |
| qwen3.6-35b-a3b-iq4nl | `Qwen3.6-35B-A3B-UD-IQ4_NL.gguf` | `--temp 0.6 --top-p 0.95 --top-k 20` |
| qwen3.6-35b-a3b-iq3s | `Qwen3.6-35B-A3B-UD-IQ3_S.gguf` | `--temp 0.6 --top-p 0.95 --top-k 20` |
| qwen3.6-35b-a3b-iq3s-tuned | `Qwen3.6-35B-A3B-UD-IQ3_S.gguf` | `--temp 0.6 --top-p 0.95 --top-k 20 -ub 1024` |
| qwen3.6-35b-a3b-iq3s-mtp | `Qwen3.6-35B-A3B-UD-IQ3_S.gguf`, the 15.3 GB version with the MTP layer | `--temp 0.6 --top-p 0.95 --top-k 20 -ub 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32` |
| qwen3.8-27b-gsq-rco | `Qwen3.8-27B-GSQ-RCO-IQ3_S-mtp.gguf` | `--temp 0.6 --top-p 0.95 --top-k 20` |
| qwen3.8-27b-gsq-rco-mtp | `Qwen3.8-27B-GSQ-RCO-IQ3_S-mtp.gguf` | `--temp 0.6 --top-p 0.95 --top-k 20 -ub 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32` |
| qwen3.5-27b-iq4xs | `Qwen3.5-27B-IQ4_XS.gguf` | `--temp 0.6 --top-p 0.95 --top-k 20` |
| gemma-4-26b-a4b-iq4nl | `gemma-4-26B-A4B-it-UD-IQ4_NL.gguf` | `--temp 1.0 --top-p 0.95 --top-k 64 --repeat-penalty 1.0` |

## One long chat

| Model | Context | Wait (s) | Reading | Writing | Codes | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3.6-35b-a3b-iq4nl | 32768 | 19.3 | 1571 | 76.4 | 3 | 18290 | - |
| qwen3.6-35b-a3b-iq4nl | 65536 | 41.0 | 1482 | 62.1 | 3 | 18700 | - |
| qwen3.6-35b-a3b-iq4nl | 98304 | 63.9 | 1428 | 52.8 | 3 | 19120 | - |
| qwen3.6-35b-a3b-iq4nl | 131072 | 91.4 | 1332 | 44.6 | 3 | 19540 | - |
| qwen3.6-35b-a3b-iq3s | 32768 | 18.4 | 1645 | 74.6 | 3 | 14235 | - |
| qwen3.6-35b-a3b-iq3s | 65536 | 42.1 | 1445 | 60.0 | 3 | 14747 | - |
| qwen3.6-35b-a3b-iq3s | 98304 | 68.0 | 1342 | 50.7 | 3 | 15197 | - |
| qwen3.6-35b-a3b-iq3s | 131072 | 96.2 | 1265 | 43.7 | 3 | 15521 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 32768 | 10.7 | 2842 | 74.9 | 3 | 14395 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 65536 | 23.9 | 2544 | 60.6 | 3 | 14823 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 98304 | 40.6 | 2246 | 51.1 | 3 | 15293 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 131072 | 60.8 | 2004 | 43.8 | 3 | 15778 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 32768 | 12.5 | 2422 | 128.4 | 3 | 16250 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 65536 | 28.5 | 2134 | 105.8 | 3 | 16759 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 98304 | 48.7 | 1874 | 91.8 | 3 | 17370 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 131072 | 73.5 | 1657 | 79.1 | 3 | 17968 | - |
| qwen3.8-27b-gsq-rco | 32768 | 43.0 | 707 | 24.8 | 3 | 13576 | - |
| qwen3.8-27b-gsq-rco | 65536 | 94.1 | 646 | 19.7 | 3 | 14757 | - |
| qwen3.8-27b-gsq-rco | 98304 | 156.3 | 584 | 17.0 | 3 | 15923 | - |
| qwen3.8-27b-gsq-rco | 131072 | 227.0 | 537 | 15.0 | 3 | 17236 | - |
| qwen3.8-27b-gsq-rco-mtp | 32768 | 41.6 | 730 | 40.2 | 3 | 14402 | - |
| qwen3.8-27b-gsq-rco-mtp | 65536 | 94.2 | 646 | 37.7 | 3 | 15916 | - |
| qwen3.8-27b-gsq-rco-mtp | 98304 | 158.9 | 575 | 30.5 | 3 | 17378 | 555 MiB of GPU memory is in normal RAM: this setup probably doesn't fit the card, so its speeds can't be trusted |
| qwen3.8-27b-gsq-rco-mtp | 131072 | 240.3 | 507 | 25.6 | 3 | 18907 | - |
| qwen3.5-27b-iq4xs | 32768 | 37.4 | 811 | 23.9 | 3 | 16039 | - |
| qwen3.5-27b-iq4xs | 65536 | 83.6 | 728 | 20.1 | 3 | 17271 | - |
| qwen3.5-27b-iq4xs | 98304 | 143.9 | 634 | 17.3 | 3 | 18543 | - |
| qwen3.5-27b-iq4xs | 131072 | 210.7 | 578 | 15.3 | 3 | 19763 | - |
| gemma-4-26b-a4b-iq4nl | 32768 | 17.0 | 1785 | 66.9 | 3 | 14655 | - |
| gemma-4-26b-a4b-iq4nl | 65536 | 37.5 | 1620 | 54.6 | 3 | 15138 | - |
| gemma-4-26b-a4b-iq4nl | 98304 | 63.8 | 1430 | 46.1 | 3 | 15625 | - |
| gemma-4-26b-a4b-iq4nl | 131072 | 95.0 | 1282 | 39.8 | 3 | 16150 | - |

## Agent jobs

| Model | Bug fixed | Files right | Time (s) | Largest chat | Ended | Problem |
| --- | --- | --- | --- | --- | --- | --- |
| qwen3.6-35b-a3b-iq4nl | True | 12 | 85 | 92121 | stop | - |
| qwen3.6-35b-a3b-iq3s | True | 12 | 76 | 91448 | stop | - |
| qwen3.6-35b-a3b-iq3s-tuned | True | 12 | 58 | 91436 | stop | - |
| qwen3.6-35b-a3b-iq3s-mtp | True | 12 | 58 | 91578 | stop | - |
| qwen3.8-27b-gsq-rco | True | 12 | 222 | 91575 | stop | - |
| qwen3.8-27b-gsq-rco-mtp | True | 12 | 200 | 91578 | stop | - |
| qwen3.5-27b-iq4xs | True | 12 | 173 | 91220 | stop | - |
| gemma-4-26b-a4b-iq4nl | True | 9 | 197 | 96389 | length | - |

## Quality

| Model | Coding | Tools | Reasoning | Instructions | Long document | Answers cut off |
| --- | --- | --- | --- | --- | --- | --- |
| qwen3.6-35b-a3b-iq4nl | not run | 18/18 | 8/12 | 8/8 | 3/6 | 7 |
| qwen3.6-35b-a3b-iq3s | not run | 18/18 | 9/12 | 8/8 | 5/6 | 4 |
| qwen3.6-35b-a3b-iq3s-tuned | not run | 16/18 | 6/12 | 7/8 | 5/6 | 9 |
| qwen3.6-35b-a3b-iq3s-mtp | not run | 18/18 | 7/12 | 7/8 | 4/6 | 7 |
| qwen3.8-27b-gsq-rco | not run | 18/18 | 11/12 | 8/8 | 5/6 | 1 |
| qwen3.8-27b-gsq-rco-mtp | not run | 18/18 | 12/12 | 8/8 | 5/6 | 1 |
| qwen3.5-27b-iq4xs | not run | 18/18 | 10/12 | 8/8 | not run | 2 |

## Several chats at once

| Model | Lanes x context | Short: all | Short: each | Full: all | Full: each | Full: longest wait (s) | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3.6-35b-a3b-iq4nl | 4x12288 | 182.4 | 58.8 | 18.2 | 15.0 | 25.3 | 18662 | - |
| qwen3.6-35b-a3b-iq4nl | 4x16384 | 184.3 | 58.9 | 14.0 | 11.6 | 33.7 | 18970 | - |
| qwen3.6-35b-a3b-iq4nl | 4x24576 | 187.9 | 59.1 | 9.4 | 7.0 | 51.5 | 19287 | - |
| qwen3.6-35b-a3b-iq4nl | 4x32768 | 185.5 | 58.3 | 6.6 | 4.9 | 74.6 | 19693 | - |
| qwen3.6-35b-a3b-iq4nl | 8x4096 | 211.9 | 34.8 | 45.8 | 15.1 | 18.2 | 18773 | - |
| qwen3.6-35b-a3b-iq4nl | 8x8192 | 219.4 | 35.9 | 26.5 | 8.0 | 34.5 | 19082 | - |
| qwen3.6-35b-a3b-iq4nl | 8x12288 | 224.6 | 36.2 | 18.7 | 5.6 | 50.6 | 19486 | - |
| qwen3.6-35b-a3b-iq4nl | 16x2048 | 258.1 | 22.5 | 83.3 | 12.5 | 18.8 | 19160 | - |
| qwen3.6-35b-a3b-iq4nl | 16x3072 | 259.3 | 22.1 | 57.9 | 8.5 | 29.5 | 19360 | - |
| qwen3.6-35b-a3b-iq4nl | 20x2048 | 269.1 | 19.0 | 85.0 | 9.0 | 23.4 | 19517 | - |
| qwen3.6-35b-a3b-iq4nl | 24x2048 | 283.0 | 16.6 | 84.8 | 7.1 | 28.7 | 19868 | - |
| qwen3.6-35b-a3b-iq3s | 4x12288 | 177.9 | 57.3 | 18.0 | 14.8 | 25.7 | 14582 | - |
| qwen3.6-35b-a3b-iq3s | 4x16384 | 177.4 | 56.8 | 13.8 | 11.8 | 34.1 | 14788 | - |
| qwen3.6-35b-a3b-iq3s | 4x24576 | 185.6 | 57.9 | 9.4 | 7.4 | 51.2 | 15197 | - |
| qwen3.6-35b-a3b-iq3s | 4x32768 | 180.6 | 58.0 | 7.1 | 5.3 | 68.8 | 15602 | - |
| qwen3.6-35b-a3b-iq3s | 8x4096 | 218.2 | 35.2 | 49.2 | 15.8 | 16.9 | 14632 | - |
| qwen3.6-35b-a3b-iq3s | 8x8192 | 216.3 | 34.9 | 27.3 | 7.9 | 33.1 | 15054 | - |
| qwen3.6-35b-a3b-iq3s | 8x12288 | 206.9 | 33.8 | 17.5 | 5.2 | 54.3 | 15439 | - |
| qwen3.6-35b-a3b-iq3s | 16x2048 | 249.8 | 22.2 | 79.0 | 12.1 | 20.0 | 15109 | - |
| qwen3.6-35b-a3b-iq3s | 16x3072 | 246.6 | 22.0 | 55.1 | 8.2 | 31.1 | 15313 | - |
| qwen3.6-35b-a3b-iq3s | 20x2048 | 270.3 | 19.0 | 80.8 | 8.6 | 24.7 | 15468 | - |
| qwen3.6-35b-a3b-iq3s | 24x2048 | 265.1 | 16.1 | 81.1 | 7.0 | 29.9 | 15818 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 4x12288 | 192.5 | 56.1 | 29.9 | 20.5 | 14.3 | 14698 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 4x16384 | 187.7 | 55.6 | 23.1 | 15.4 | 19.2 | 14899 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 4x24576 | 195.5 | 56.3 | 15.5 | 10.5 | 30.0 | 15326 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 4x32768 | 196.2 | 56.7 | 11.3 | 7.9 | 42.0 | 15813 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 8x4096 | 235.7 | 33.9 | 70.8 | 18.1 | 10.5 | 14822 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 8x8192 | 235.0 | 34.2 | 43.4 | 11.4 | 19.4 | 15221 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 8x12288 | 235.6 | 33.9 | 30.4 | 8.1 | 29.3 | 15627 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 16x2048 | 297.5 | 22.5 | 122.2 | 13.4 | 10.9 | 15289 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 16x3072 | 297.7 | 22.3 | 94.5 | 10.9 | 15.7 | 15501 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 20x2048 | 310.5 | 19.1 | 125.2 | 11.2 | 13.8 | 15649 | - |
| qwen3.6-35b-a3b-iq3s-tuned | 24x2048 | 323.6 | 16.2 | 129.0 | 9.4 | 16.3 | 15971 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 4x12288 | 183.0 | 63.4 | 25.4 | 18.1 | 17.6 | 16702 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 4x16384 | 192.9 | 59.6 | 20.6 | 14.9 | 22.7 | 16721 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 4x24576 | 199.5 | 63.8 | 13.7 | 10.2 | 35.2 | 17256 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 4x32768 | 203.5 | 63.4 | 10.1 | 7.6 | 48.9 | 17783 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 8x4096 | 249.2 | 41.1 | 68.7 | 19.7 | 11.9 | 16474 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 8x8192 | 259.0 | 41.9 | 39.9 | 11.8 | 22.8 | 16991 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 8x12288 | 249.5 | 40.7 | 27.9 | 8.2 | 33.9 | 17493 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 16x2048 | 289.5 | 24.2 | 110.3 | 13.9 | 13.3 | 16989 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 16x3072 | 283.4 | 23.7 | 85.6 | 10.9 | 18.7 | 17278 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 20x2048 | 277.2 | 18.0 | 108.4 | 10.2 | 16.8 | 17403 | - |
| qwen3.6-35b-a3b-iq3s-mtp | 24x2048 | 287.1 | 15.4 | 109.6 | 8.6 | 20.5 | 17774 | - |
| qwen3.8-27b-gsq-rco | 4x12288 | 60.3 | 19.1 | 7.8 | 6.0 | 57.8 | 14561 | - |
| qwen3.8-27b-gsq-rco | 4x16384 | 63.3 | 19.4 | 5.7 | 4.5 | 81.5 | 15176 | - |
| qwen3.8-27b-gsq-rco | 4x24576 | 59.3 | 17.9 | 3.8 | 2.8 | 126.3 | 16372 | - |
| qwen3.8-27b-gsq-rco | 4x32768 | 59.6 | 18.0 | 2.8 | 2.1 | 172.7 | 17620 | - |
| qwen3.8-27b-gsq-rco | 8x4096 | 91.8 | 15.3 | 22.6 | 7.4 | 36.6 | 14607 | - |
| qwen3.8-27b-gsq-rco | 8x8192 | 93.1 | 15.5 | 12.4 | 3.7 | 73.1 | 15791 | - |
| qwen3.8-27b-gsq-rco | 8x12288 | 92.4 | 15.4 | 8.6 | 2.5 | 109.5 | 16999 | - |
| qwen3.8-27b-gsq-rco | 16x2048 | 129.7 | 12.7 | 42.1 | 6.5 | 38.5 | 15718 | - |
| qwen3.8-27b-gsq-rco | 16x3072 | 129.7 | 12.7 | 31.5 | 4.6 | 54.6 | 16320 | - |
| qwen3.8-27b-gsq-rco | 20x2048 | 136.0 | 10.5 | 41.4 | 5.0 | 49.9 | 16599 | - |
| qwen3.8-27b-gsq-rco | 24x2048 | 142.2 | 9.6 | 40.0 | 4.2 | 63.7 | 17502 | - |
| qwen3.8-27b-gsq-rco-mtp | 4x12288 | 80.1 | 27.8 | 8.2 | 6.8 | 57.4 | 15386 | - |
| qwen3.8-27b-gsq-rco-mtp | 4x16384 | 84.8 | 27.8 | 6.2 | 4.9 | 77.3 | 16079 | - |
| qwen3.8-27b-gsq-rco-mtp | 4x24576 | 76.4 | 24.9 | 4.1 | 3.1 | 120.7 | 17486 | - |
| qwen3.8-27b-gsq-rco-mtp | 4x32768 | 78.6 | 26.1 | 3.0 | 2.3 | 166.4 | 18958 | - |
| qwen3.8-27b-gsq-rco-mtp | 8x4096 | 102.8 | 18.7 | 22.5 | 7.1 | 38.7 | 15222 | - |
| qwen3.8-27b-gsq-rco-mtp | 8x8192 | 98.9 | 17.6 | 12.3 | 3.9 | 77.0 | 16650 | - |
| qwen3.8-27b-gsq-rco-mtp | 8x12288 | 104.9 | 18.9 | 8.3 | 2.5 | 117.2 | 18070 | - |
| qwen3.8-27b-gsq-rco-mtp | 16x2048 | 122.6 | 11.9 | 38.3 | 5.1 | 42.6 | 16504 | - |
| qwen3.8-27b-gsq-rco-mtp | 16x3072 | 113.1 | 10.8 | 28.6 | 4.0 | 60.4 | 17247 | - |
| qwen3.8-27b-gsq-rco-mtp | 20x2048 | 119.1 | 8.7 | 35.3 | 4.3 | 59.4 | 17513 | - |
| qwen3.8-27b-gsq-rco-mtp | 24x2048 | 114.9 | 7.1 | 33.5 | 3.2 | 76.4 | 18502 | 541 MiB of GPU memory is in normal RAM: this setup probably doesn't fit the card, so its speeds can't be trusted |
| qwen3.5-27b-iq4xs | 4x12288 | 75.4 | 22.7 | 9.2 | 7.0 | 48.9 | 17175 | - |
| qwen3.5-27b-iq4xs | 4x16384 | 76.0 | 22.3 | 7.0 | 5.4 | 66.3 | 17742 | - |
| qwen3.5-27b-iq4xs | 4x24576 | 76.2 | 22.2 | 4.6 | 3.4 | 102.9 | 18958 | - |
| qwen3.5-27b-iq4xs | 4x32768 | 76.5 | 22.4 | 3.4 | 2.5 | 142.4 | 20111 | - |
| qwen3.5-27b-iq4xs | 8x4096 | 120.3 | 19.8 | 26.0 | 8.7 | 32.4 | 17045 | - |
| qwen3.5-27b-iq4xs | 8x8192 | 120.6 | 19.7 | 14.1 | 4.3 | 64.8 | 18267 | - |
| qwen3.5-27b-iq4xs | 8x12288 | 120.6 | 19.8 | 9.6 | 2.9 | 98.4 | 19483 | - |
| qwen3.5-27b-iq4xs | 16x2048 | 156.6 | 14.3 | 50.6 | 7.8 | 31.3 | 18215 | - |
| qwen3.5-27b-iq4xs | 16x3072 | 153.6 | 13.4 | 35.4 | 5.1 | 48.3 | 18831 | - |
| qwen3.5-27b-iq4xs | 20x2048 | 157.5 | 11.5 | 48.6 | 5.3 | 41.4 | 19119 | - |
| qwen3.5-27b-iq4xs | 24x2048 | 167.6 | 10.4 | 46.3 | 4.5 | 54.3 | 20001 | - |
| gemma-4-26b-a4b-iq4nl | 4x12288 | 144.6 | 51.0 | 21.9 | 26.7 | 20.3 | 15225 | - |
| gemma-4-26b-a4b-iq4nl | 4x16384 | 174.5 | 51.3 | 16.8 | 22.3 | 27.3 | 15461 | - |
| gemma-4-26b-a4b-iq4nl | 4x24576 | 172.0 | 51.3 | 11.0 | 9.8 | 43.1 | 15931 | - |
| gemma-4-26b-a4b-iq4nl | 4x32768 | 173.4 | 50.8 | 8.1 | 6.9 | 59.3 | 16405 | - |
| gemma-4-26b-a4b-iq4nl | 8x4096 | 206.4 | 30.7 | 55.7 | 23.2 | 13.7 | 15517 | - |
| gemma-4-26b-a4b-iq4nl | 8x8192 | 206.5 | 30.8 | 32.1 | 11.3 | 27.1 | 15989 | - |
| gemma-4-26b-a4b-iq4nl | 8x12288 | 204.7 | 30.6 | 22.2 | 7.3 | 41.2 | 16459 | - |
| gemma-4-26b-a4b-iq4nl | 16x2048 | 254.6 | 21.5 | 83.2 | 17.9 | 18.2 | 16583 | - |
| gemma-4-26b-a4b-iq4nl | 16x3072 | 256.8 | 21.8 | 60.2 | 11.5 | 27.4 | 16791 | - |
| gemma-4-26b-a4b-iq4nl | 20x2048 | 276.5 | 19.2 | 85.8 | 12.1 | 22.5 | 17246 | - |
| gemma-4-26b-a4b-iq4nl | 24x2048 | 289.8 | 17.0 | 86.5 | 10.0 | 27.2 | 17895 | - |

## Tuning

| Model | Settings added | Writing, average | New code | Planning | Rewriting | Reading | GPU memory | RAM | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3.6-35b-a3b-iq3s | (baseline) | 88.1 | 90.2 | 84.3 | 89.7 | 1552 | 15510 | 13666 | - |
| qwen3.6-35b-a3b-iq3s | -ub 1024 | 90.9 | 90.8 | 91.3 | 90.7 | 3148 | 15780 | 13866 | - |
| qwen3.6-35b-a3b-iq3s | -ub 2048 | 90.8 | 90.2 | 91.3 | 90.9 | 3248 | 16162 | 14154 | 646 MiB of GPU memory is in normal RAM: this setup probably doesn't fit the card, so its speeds can't be trusted |
| qwen3.6-35b-a3b-iq3s | -ctk q4_0 -ctv q4_0 -ub 1024 | 89.0 | 88.3 | 90.2 | 88.4 | 3237 | 15131 | 13865 | - |
| qwen3.6-35b-a3b-iq3s | --n-cpu-moe 6 --moe-cache-mib 1024 | 68.5 | 69.2 | 70.0 | 66.4 | 649 | 14987 | 13683 | 1786 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen3.6-35b-a3b-iq3s-mtpfile | (baseline) | 99.1 | 100.0 | 98.9 | 98.5 | 1815 | 16766 | 14917 | - |
| qwen3.6-35b-a3b-iq3s-mtpfile | -ub 1024 | 98.7 | 99.1 | 98.7 | 98.3 | 3266 | 17044 | 15115 | - |
| qwen3.6-35b-a3b-iq3s-mtpfile | -ub 1024 --spec-type draft-mtp --spec-draft-n-max 1 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 120.2 | 120.6 | 118.4 | 121.5 | 2634 | 17840 | 15691 | - |
| qwen3.6-35b-a3b-iq3s-mtpfile | -ub 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 131.6 | 125.1 | 129.1 | 140.7 | 2631 | 17834 | 15703 | - |
| qwen3.6-35b-a3b-iq3s-mtpfile | -ub 1024 --spec-type draft-mtp --spec-draft-n-max 3 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 126.8 | 120.0 | 116.6 | 143.9 | 2627 | 17894 | 15711 | - |
| qwen3.8-27b-gsq-rco | (baseline) | 26.1 | 26.2 | 26.1 | 25.9 | 764 | 17298 | 12411 | - |
| qwen3.8-27b-gsq-rco | -ub 1024 | 26.0 | 26.1 | 26.0 | 26.0 | 847 | 17642 | 12664 | - |
| qwen3.8-27b-gsq-rco | -ub 1024 --spec-type draft-mtp --spec-draft-n-max 1 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 36.5 | 35.0 | 35.2 | 39.3 | 779 | 18773 | 13145 | - |
| qwen3.8-27b-gsq-rco | -ub 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 39.0 | 40.2 | 36.5 | 40.3 | 786 | 18896 | 13164 | - |
| qwen3.8-27b-gsq-rco | -ub 1024 --spec-type draft-mtp --spec-draft-n-max 3 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 38.8 | 32.5 | 35.7 | 48.2 | 782 | 18909 | 13186 | - |
