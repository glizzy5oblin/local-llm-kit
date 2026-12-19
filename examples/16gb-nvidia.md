# Local model test results: RTX 5080 16 GB on Windows

Tested on 2026-12-18 with local-llm-kit. Speeds are in tokens per second and memory is in MiB unless stated.

**Result:** Qwen4 35B A3B at Q2_K_XL won out of six models. Tuned for one 128K chat, it writes 142.9 tokens/s and reads 3146 with a nearly full chat, against 120.2 and 2684 untuned. Quality did not change measurably. Several chats at once got much slower.

An abliterated version has not been tested. If it is, the comparison will be added later.

## Test machine

| Part | Details |
| --- | --- |
| GPU | NVIDIA RTX 5080, 16,303 MiB, also driving the desktop |
| Driver | 621.47, CUDA sysmem fallback policy set to "Prefer No Sysmem Fallback" |
| CPU | AMD Ryzen 7 5800X3D, 8 cores, 16 threads |
| RAM | 32 GB at 3600 MT/s |
| System | Windows 10 Pro, build 19045 |
| Engine | llama.cpp b13368 (commit 7b923e60a), official Windows CUDA 13.5 build |
| Coding sandbox | Docker, `python:3-slim` |

The goal was one long chat for coding and game modding through an agent app, so the single 128K chat mattered most. The desktop's own GPU memory use varied from about 280 to 1,367 MiB during the day.

## Summary

| Model | Download | Longest chat that passed | Writing | Reading | GPU memory | RAM | Agent job | Quality |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq3xxs | 37.3 GB | 131072 | 95.3 | 1973 | 15718 | 14577 | 12 of 12 in 55 s | 48/54 |
| qwen4-35b-q2kxl | 36.2 GB | 131072 | 120.2 | 2684 | 14904 | 13611 | 12 of 12 in 44 s | 49/54 |
| inkling2-mini-iq3xxs | 11.7 GB | 131072 | 81.1 | 1121 | 14191 | 12303 | 12 of 12 in 85 s | 47/54 |
| muse-glimmer-30b-iq3m | 14.1 GB | 131072 | 41.9 | 1974 | 14226 | 13220 | 12 of 12 in 84 s | 48/54 |
| lfm2.5-24b-q3kxl | 10.9 GB | 98304 | 184.4 | 5635 | 12432 | 11292 | 0 of 12 in 54 s | 41/54 |
| ornith1.5-9b-q8 | 9.8 GB | 131072 | 67.4 | 4713 | 11518 | 8816 | 12 of 12 in 40 s | 39/54 |
| qwen4-35b-q2kxl-tuned | 36.2 GB | 131072 | 142.9 | 3146 | 14819 | 13888 | 12 of 12 in 34 s | 48/54 |
| qwen4-35b-q2kxl-nooffload | 36.2 GB | - | - | - | - | - | - | - |

A chat length passes when the model finds all three hidden codes. Setups that seem to spill out of GPU memory are left out. Writing, reading and memory are at that length.

Kit tables keep only the latest run of each test. For the top three and the tuned version that is the second quality run. The `nooffload` row was used only for tuning. The agent time covers the 12-file job and not the separate bug fix.

## Why Q2_K_XL won

The top three were within one quality point after the first run, so quality was run again for those three:

| Model | Two runs | Total | Coding |
| --- | --- | --- | --- |
| qwen4-35b-iq3xxs | 50 + 48 | 98/108 | 15/20 |
| qwen4-35b-q2kxl | 50 + 49 | 99/108 | 15/20 |
| inkling2-mini-iq3xxs | 51 + 47 | 98/108 | 13/20 |
| qwen4-35b-q2kxl-tuned | 52 + 48 | 100/108 | 15/20 |

- **Quality was a tie.** The untuned top three are within one point of each other over 108, which is well within the variation between runs. Coding scores for the same model moved by up to three tasks.
- **Speed decided it.** At 128K, Q2_K_XL wrote 120.2 tokens/s against 95.3 for IQ3_XXS and 81.1 for Inkling, and it read fastest of the three.
- **Muse Glimmer 30B** matched the others on short tasks but scored 3/6 on the long document and wrote slowest.
- **LFM2.5 24B** was by far the fastest, but failed the 12-file agent job (0 of 12: it reached the reply limit without an answer), solved 2 of 10 coding tasks and found 2 of 3 codes at 128K.
- **Ornith 1.5 9B** did the agent job fastest of the six, but solved 1 of 10 coding tasks, with many answers cut off. It ran with its general sampling settings and not its coding settings, so this may understate it.

## Models and settings

Settings shared by every model: `-ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 --jinja`, plus `-ub 256` (or `-ub 128` with 16 or more lanes) unless a model sets its own.

| Model | Hugging Face repo | File | Settings for this model |
| --- | --- | --- | --- |
| qwen4-35b-iq3xxs | ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF | Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS (2 files) | `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --n-cpu-moe 4` |
| qwen4-35b-q2kxl | ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF | Qwen4-35B-A3B-GSQ-RCO-Q2_K_XL (2 files) | `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --n-cpu-moe 2` |
| inkling2-mini-iq3xxs | unsloth/Inkling-2-Mini-GGUF | Inkling-2-Mini-UD-IQ3_XXS | `--temp 1.0` |
| muse-glimmer-30b-iq3m | unsloth/Muse-Glimmer-30B-GGUF | Muse-Glimmer-30B-UD-IQ3_M | `--temp 1.0 --top-p 0.95 --top-k 64` |
| lfm2.5-24b-q3kxl | unsloth/LFM2.5-24B-A2B-GGUF | LFM2.5-24B-A2B-UD-Q3_K_XL | `--temp 0.1 --top-k 50 --repeat-penalty 1.05` |
| ornith1.5-9b-q8 | ornith-ai/Ornith-1.5-9B-GGUF | Ornith-1.5-9B-Q8_0 | `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --presence-penalty 1.5` |

All files matched the SHA-256 checksums listed by Hugging Face. Both Qwen4 builds include the MTP layer and share one 21.8 GB ngram file, which is why their downloads are about 36 to 37 GB. They have 2 or 4 layers of experts in RAM to leave GPU memory free for the desktop.

## How the winner was tuned

41 setups were tried at a 131,072-token context, in two rounds of 26 and 15. Each one wrote new code, a plan and a rewrite on top of about 10,000 tokens of notes. `MTP1`, `MTP2` and `MTP3` stand for `--spec-type draft-mtp --spec-draft-n-max N -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32`.

The baseline has `--n-cpu-moe 2`. A later, higher value replaces it, but a lower one does not, so the two `--n-cpu-moe 0` rows are not real no-offload tests. Those were redone with a separate model entry, shown as `nooffload`.

**Reading the last column:** it compares each setup with the chosen one (row 23), not with the baseline. Some rows marked "slower writing" still beat the baseline.

| # | Model entry | Settings added | Writing | New code | Planning | Rewriting | Reading | GPU memory | Kept? |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | standard | `(baseline)` | 128.2 | 125.5 | 128.3 | 130.8 | 2245 | 14846 | Baseline |
| 2 | standard | `-ub 512` | 130.0 | 128.3 | 129.3 | 132.5 | 3945 | 14904 | No: slower writing |
| 3 | standard | `-ub 1024` | 130.1 | 129.1 | 129.2 | 132.1 | 5075 | 15182 | No: slower writing |
| 4 | standard | `-ub 2048` | 130.7 | 130.1 | 129.1 | 133.0 | 5736 | 15576 | No: only 727 MiB free |
| 5 | standard | `--n-cpu-moe 0` | 130.4 | 130.3 | 129.0 | 132.0 | 2634 | 14846 | Invalid: 2 layers stayed in RAM |
| 6 | standard | `--n-cpu-moe 0 -ub 1024` | 127.0 | 126.9 | 123.5 | 130.6 | 4891 | 15182 | Invalid: 2 layers stayed in RAM |
| 7 | standard | `--n-cpu-moe 6` | 98.9 | 95.1 | 96.2 | 105.3 | 1910 | 13974 | No: slower writing |
| 8 | standard | `--n-cpu-moe 6 --moe-cache-mib 1024` | 136.4 | 130.3 | 129.9 | 149.1 | 1957 | 15004 | No: slower writing |
| 9 | standard | `--n-cpu-moe 12 --moe-cache-mib 1024` | 127.1 | 121.6 | 123.0 | 136.7 | 1362 | 13516 | No: slower writing |
| 10 | standard | `--n-cpu-moe 12 --moe-cache-mib 2048` | 141.9 | 137.9 | 142.7 | 145.1 | 1390 | 14516 | No: slower writing |
| 11 | standard | `--n-cpu-moe 16 --moe-cache-mib 3072` | 139.6 | 134.6 | 140.9 | 143.3 | 1146 | 14568 | No: slower writing |
| 12 | standard | `MTP2` | 163.3 | 151.2 | 136.5 | 202.2 | 2286 | 15638 | No: only 665 MiB free |
| 13 | standard | `--n-cpu-moe 4 MTP2` | 143.0 | 129.8 | 125.3 | 173.9 | 2014 | 15226 | No: only 1077 MiB free |
| 14 | standard | `--n-cpu-moe 6 MTP2` | 121.5 | 110.3 | 102.7 | 151.5 | 1761 | 14766 | No: slower writing |
| 15 | standard | `--n-cpu-moe 8 MTP2` | 112.5 | 106.4 | 96.2 | 134.8 | 1556 | 14296 | No: slower writing |
| 16 | standard | `--n-cpu-moe 12 --moe-cache-mib 1024 MTP1` | 158.2 | 148.6 | 146.5 | 179.6 | 1287 | 14326 | No: slower writing |
| 17 | standard | `--n-cpu-moe 12 --moe-cache-mib 1024 MTP2` | 173.2 | 155.0 | 148.2 | 216.5 | 1274 | 14328 | No: slower reading |
| 18 | standard | `--n-cpu-moe 12 --moe-cache-mib 1024 MTP3` | 172.2 | 132.4 | 143.1 | 241.0 | 1289 | 14328 | No: slower reading |
| 19 | standard | `--n-cpu-moe 12 --moe-cache-mib 2048 MTP2` | 191.9 | 170.1 | 166.9 | 238.7 | 1304 | 15354 | No: only 949 MiB free |
| 20 | standard | `--n-cpu-moe 16 --moe-cache-mib 2048 MTP2` | 179.5 | 154.4 | 165.9 | 218.1 | 1086 | 14380 | No: slower reading |
| 21 | standard | `--n-cpu-moe 16 --moe-cache-mib 3072 MTP2` | 188.5 | 164.2 | 166.0 | 235.4 | 1058 | 15404 | No: only 899 MiB free |
| 22 | standard | `--n-cpu-moe 6 MTP2 -ub 1024` | 126.7 | 119.9 | 105.1 | 155.0 | 3461 | 15128 | No: slower writing |
| 23 | standard | `--n-cpu-moe 12 --moe-cache-mib 1024 MTP2 -ub 1024` | 183.9 | 162.8 | 163.9 | 224.9 | 2721 | 14936 | **Yes, chosen** |
| 24 | standard | `--spec-type ngram-mod` | 130.3 | 129.3 | 130.5 | 131.1 | 2602 | 14846 | No: slower writing |
| 25 | standard | `--spec-type ngram-simple` | 113.8 | 126.8 | 129.9 | 84.8 | 2586 | 14856 | No: slower writing |
| 26 | standard | `--n-cpu-moe 2` | 131.0 | 130.0 | 130.7 | 132.3 | 2607 | 14846 | Baseline repeat |
| 27 | standard | `--n-cpu-moe 12 --moe-cache-mib 1024 MTP2 -ub 512` | 179.5 | 165.1 | 151.8 | 221.6 | 1971 | 14388 | No: slower reading |
| 28 | standard | `--n-cpu-moe 12 --moe-cache-mib 1024 MTP2 -ub 2048` | 178.2 | 156.9 | 152.6 | 225.2 | 3137 | 15324 | No: only 979 MiB free |
| 29 | standard | `--n-cpu-moe 12 --moe-cache-mib 1536 MTP2 -ub 1024` | 177.6 | 155.4 | 146.6 | 230.8 | 2729 | 15444 | No: only 859 MiB free |
| 30 | standard | `--n-cpu-moe 12 --moe-cache-mib 2048 MTP2 -ub 1024` | 180.3 | 153.2 | 156.2 | 231.4 | 2684 | 15872 | No: only 431 MiB free |
| 31 | standard | `--n-cpu-moe 8 --moe-cache-mib 1024 MTP2 -ub 1024` | 190.8 | 156.2 | 174.5 | 241.8 | 3188 | 15630 | No: only 673 MiB free |
| 32 | standard | `--n-cpu-moe 10 --moe-cache-mib 1024 MTP2 -ub 1024` | 190.2 | 158.3 | 175.4 | 237.0 | 2950 | 15406 | No: only 897 MiB free |
| 33 | standard | `--n-cpu-moe 10 --moe-cache-mib 1536 MTP2 -ub 1024` | 189.4 | 162.2 | 167.6 | 238.4 | 2886 | 15860 | No: only 443 MiB free |
| 34 | standard | `--n-cpu-moe 14 --moe-cache-mib 1536 MTP2 -ub 1024` | 182.3 | 155.7 | 166.6 | 224.7 | 2550 | 15006 | No: no clear gain |
| 35 | standard | `--n-cpu-moe 16 --moe-cache-mib 2048 MTP2 -ub 1024` | 185.5 | 161.9 | 167.4 | 227.1 | 2299 | 14954 | No: slower reading |
| 36 | standard | `--n-cpu-moe 12 --moe-cache-mib 1024 MTP1 -ub 1024` | 155.1 | 142.8 | 138.5 | 184.0 | 2689 | 14900 | No: slower writing |
| 37 | standard | `--n-cpu-moe 12 --moe-cache-mib 1024 MTP3 -ub 1024` | 173.4 | 148.9 | 126.8 | 244.6 | 2696 | 14902 | No: no clear gain |
| 38 | nooffload | `(baseline)` | 149.5 | 147.1 | 145.8 | 155.5 | 3340 | 15180 | No: starting point of the no-offload tests |
| 39 | nooffload | `-ub 1024` | 145.8 | 142.1 | 139.8 | 155.4 | 6067 | 15530 | No: only 773 MiB free |
| 40 | nooffload | `MTP2` | 187.3 | 165.9 | 159.4 | 236.5 | 2693 | 15820 | No: only 483 MiB free |
| 41 | nooffload | `MTP2 -ub 1024` | - | - | - | - | - | - | No: out of GPU memory |

### What was learned

Figures are writing / reading.

- **The baseline is noisy.** Two identical runs gave 128.2 / 2245 and 131.0 / 2607. Reading differed by about 16%, so small reading differences mean little.
- **A bigger micro-batch helps reading a lot.** `-ub 1024` alone gave 130.1 / 5075, and `-ub 2048` gave 130.7 / 5736.
- **MTP drafting helps writing, most of all rewriting.** Two tokens was the best average with experts in RAM and a cache. Three sped up rewriting but slowed planning.
- **Experts in RAM need a cache.** `--n-cpu-moe 6` alone fell to 98.9 / 1910. Twelve layers in RAM with a 1 GB cache, MTP2 and `-ub 1024` gave 183.9 / 2721.
- **N-gram drafting did not help.** `ngram-mod` made no difference and `ngram-simple` slowed rewriting.
- **The fastest setups nearly fill the card.** Eight layers in RAM instead of twelve wrote about 4% faster, but left under 700 MiB free. The chosen setup leaves 1,367 MiB, which matters because the desktop can take an extra 1 GB.

### Final settings

```
llama-server -m Qwen4-35B-A3B-GSQ-RCO-Q2_K_XL-00001-of-00002.gguf -ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 --jinja --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 --cache-ram 2048 -np 1 -c 131072 --host 127.0.0.1
```

`--cache-ram 2048` was added after a RAM problem, described under Problems below. Most of the tuned tests ran without it.

## Untuned against tuned

| Test | Untuned | Tuned | Change |
| --- | --- | --- | --- |
| Writing, 32K chat | 115.9 | 143.6 | +24% |
| Reading, 32K chat | 2546 | 3036 | +19% |
| Writing, 64K chat | 116.4 | 150.7 | +29% |
| Reading, 64K chat | 2652 | 3205 | +21% |
| Writing, 96K chat | 114.0 | 148.9 | +31% |
| Reading, 96K chat | 2643 | 3181 | +20% |
| Writing, 128K chat | 120.2 | 142.9 | +19% |
| Reading, 128K chat | 2684 | 3146 | +17% |
| Wait to read a full 128K chat (s) | 45.4 | 38.7 | -15% |
| Codes found at 128K | 3/3 | 3/3 | same |
| Agent job: 12 files (s) | 44 | 34 | -23% |
| Agent job: steps used | 13 | 3 | - |
| Agent job: bug fix (s) | 12 | 7 | -42% |
| Agent job: files right | 12/12 | 12/12 | same |
| 4 chats of 16K, short, total | 214.7 | 120.5 | -44% |
| 4 chats of 16K, full, total | 22.6 | 23.7 | +5% |
| 8 chats of 8K, short, total | 278.3 | 121.1 | -56% |
| 8 chats of 8K, full, total | 43.2 | 39.1 | -9% |
| 24 chats of 2K, short, total | 322.9 | 170.3 | -47% |
| 24 chats of 2K, full, total | 115.4 | 84.3 | -27% |
| GPU memory, 128K chat (MiB) | 14904 | 14819 | -85 |
| RAM, 128K chat (MiB) | 13611 | 13888 | +277 |
| Quality, two runs | 50 + 49 | 52 + 48 | +1 of 108 |

Each speed test ran once. The agent times are not a clean speed comparison, because the two runs used a different number of steps.

**Quality:** 100 against 99 out of 108 over two runs each, with coding at 15 of 20 for both. The tuned scores of 52 and 48 show how much a single run can vary.

**Several chats at once:** tuning made these much slower. It suits one long chat, and a server shared by many chats should use other settings. The tuned entry's `-ub 1024` also replaced the smaller micro-batch the kit uses for these tests.

## Every quality run

| Model | Run | Coding | Tools | Reasoning | Instructions | Long document | Total | Cut off | Failed tasks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq3xxs | 1 | 8/10 | 18/18 | 11/12 | 7/8 | 6/6 | 50/54 | 1 | code/duration, code/jsonpatch, reason/digits, instruct/stairs |
| qwen4-35b-iq3xxs | 2 | 7/10 | 16/18 | 12/12 | 7/8 | 6/6 | 48/54 | 1 | code/csv, code/semver, code/rooms, tools/ask, tools/rename, instruct/stairs |
| qwen4-35b-q2kxl | 1 | 7/10 | 18/18 | 12/12 | 7/8 | 6/6 | 50/54 | 0 | code/csv, code/glob, code/rooms, instruct/stairs |
| qwen4-35b-q2kxl | 2 | 8/10 | 18/18 | 10/12 | 7/8 | 6/6 | 49/54 | 1 | code/toposort, code/jsonpatch, reason/digits, reason/knights, instruct/stairs |
| inkling2-mini-iq3xxs | 1 | 8/10 | 18/18 | 12/12 | 8/8 | 5/6 | 51/54 | 1 | code/glob, code/jsonpatch, long/hop |
| inkling2-mini-iq3xxs | 2 | 5/10 | 17/18 | 12/12 | 8/8 | 5/6 | 47/54 | 4 | code/calc, code/csv, code/glob, code/bugfix, code/jsonpatch, tools/ask, long/hop |
| muse-glimmer-30b-iq3m | 1 | 7/10 | 18/18 | 12/12 | 8/8 | 3/6 | 48/54 | 2 | code/duration, code/csv, code/semver, long/lead_c4, long/shut_count, long/hop |
| lfm2.5-24b-q3kxl | 1 | 2/10 | 18/18 | 11/12 | 8/8 | 2/6 | 41/54 | 6 | code/duration, code/calc, code/toposort, code/csv, code/glob, code/semver, code/jsonpatch, code/rooms, reason/date, long/lead_c4, long/shut_hours, long/shut_count, long/hop |
| ornith1.5-9b-q8 | 1 | 1/10 | 17/18 | 11/12 | 7/8 | 3/6 | 39/54 | 8 | code/duration, code/ttl_lru, code/calc, code/toposort, code/csv, code/glob, code/semver, code/jsonpatch, code/rooms, tools/timer, reason/digits, instruct/stairs, long/shut_hours, long/shut_count, long/hop |
| qwen4-35b-q2kxl-tuned | 1 | 9/10 | 18/18 | 11/12 | 8/8 | 6/6 | 52/54 | 0 | code/semver, reason/digits |
| qwen4-35b-q2kxl-tuned | 2 | 6/10 | 18/18 | 11/12 | 7/8 | 6/6 | 48/54 | 2 | code/csv, code/glob, code/semver, code/rooms, reason/digits, instruct/stairs |

## Problems and odd results

1. **The kit's GPU memory check did not work on this PC.** The Windows WMI classes it reads were missing, so per-process GPU memory and the spill warning were blank. `bench.py` was changed to read the same counters through `Get-Counter`. Tests and scoring were not changed. All results here used the changed version, and no spill warning appeared. The replacement:

```python
WIN_MEMORY = """$ErrorActionPreference='SilentlyContinue'
$s=@((Get-Counter -Counter '\\GPU Process Memory(pid_@PID_*)\\Dedicated Usage','\\GPU Process Memory(pid_@PID_*)\\Shared Usage','\\GPU Adapter Memory(*)\\Dedicated Usage').CounterSamples)
function Total($like) { $x=@($s | Where-Object { $_.Path -like $like }); if ($x.Count) { [math]::Floor(($x | Measure-Object CookedValue -Sum).Sum / 1MB) } else { $null } }
ConvertTo-Json -Compress @{ ram=[math]::Floor((Get-Process -Id @PID).WorkingSet64 / 1MB); own=(Total '*gpu process memory*dedicated usage'); shared=(Total '*gpu process memory*shared usage'); card=(Total '*gpu adapter memory*dedicated usage') }"""
```

2. **The PC ran low on RAM during the tuned tests.** The agent app running the tests stopped them during the 20-lane test. A second quality run was later stopped by a RAM monitor at about 600 MiB free. The server log showed llama.cpp's prompt cache at its default 8 GB limit. With the limit at 2 GB, the same quality test never had less than 6,405 MiB free. The last two multi-chat tests, also at 2 GB, went as low as 3,700 MiB. The ngram file is memory-mapped and may account for part of the RAM use, but this was not measured separately.
3. **The tuned tests did not all use the same prompt cache limit.** The long chats, agent job, first quality run and the multi-chat tests up to 16 lanes used the 8 GB default. The second quality run and the 20 and 24 lane tests used 2 GB. The two interrupted tests were rerun from the start.
4. **One tuning setup crashed:** no experts in RAM with MTP2 and `-ub 1024` ran out of GPU memory.
5. **IQ3_XXS ran out of GPU memory at 128K** with everything on the card, before the comparison. It ran with four layers of experts in RAM.
6. **LFM2.5 missed a code at 128K.** The kit does not save which one, so the cause can't be checked.

Not tested: an abliterated version, the tuned setup inside an agent app, long sessions over many hours, and real game-modding work.

## Full tables from the kit

Kit tables keep only the latest run of each test. For the top three and the tuned version that is the second quality run.

### One long chat

| Model | Context | Wait (s) | Reading | Writing | Codes | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq3xxs | 32768 | 15.8 | 1924 | 105.1 | 3 | 14118 | - |
| qwen4-35b-iq3xxs | 65536 | 29.1 | 2092 | 111.0 | 3 | 14598 | - |
| qwen4-35b-iq3xxs | 98304 | 45.8 | 1992 | 97.0 | 3 | 15097 | - |
| qwen4-35b-iq3xxs | 131072 | 61.7 | 1973 | 95.3 | 3 | 15718 | - |
| qwen4-35b-q2kxl | 32768 | 11.9 | 2546 | 115.9 | 3 | 13444 | - |
| qwen4-35b-q2kxl | 65536 | 22.9 | 2652 | 116.4 | 3 | 13948 | - |
| qwen4-35b-q2kxl | 98304 | 34.5 | 2643 | 114.0 | 3 | 14428 | - |
| qwen4-35b-q2kxl | 131072 | 45.4 | 2684 | 120.2 | 3 | 14904 | - |
| inkling2-mini-iq3xxs | 32768 | 17.5 | 1732 | 99.4 | 3 | 12420 | - |
| inkling2-mini-iq3xxs | 65536 | 40.7 | 1493 | 93.9 | 3 | 12977 | - |
| inkling2-mini-iq3xxs | 98304 | 71.3 | 1281 | 87.0 | 3 | 13569 | - |
| inkling2-mini-iq3xxs | 131072 | 108.6 | 1121 | 81.1 | 3 | 14191 | - |
| muse-glimmer-30b-iq3m | 32768 | 13.5 | 2245 | 48.8 | 3 | 13410 | - |
| muse-glimmer-30b-iq3m | 65536 | 27.7 | 2194 | 46.9 | 3 | 13662 | - |
| muse-glimmer-30b-iq3m | 98304 | 43.9 | 2080 | 44.7 | 3 | 13930 | - |
| muse-glimmer-30b-iq3m | 131072 | 61.7 | 1974 | 41.9 | 3 | 14226 | - |
| lfm2.5-24b-q3kxl | 32768 | 4.8 | 6365 | 248.1 | 3 | 11592 | - |
| lfm2.5-24b-q3kxl | 65536 | 10.1 | 6001 | 212.0 | 3 | 12012 | - |
| lfm2.5-24b-q3kxl | 98304 | 16.2 | 5635 | 184.4 | 3 | 12432 | - |
| lfm2.5-24b-q3kxl | 131072 | 23.1 | 5280 | 163.9 | 2 | 12852 | - |
| ornith1.5-9b-q8 | 32768 | 4.9 | 6143 | 78.0 | 3 | 9454 | - |
| ornith1.5-9b-q8 | 65536 | 10.5 | 5802 | 77.2 | 3 | 10142 | - |
| ornith1.5-9b-q8 | 98304 | 17.6 | 5196 | 72.0 | 3 | 10830 | - |
| ornith1.5-9b-q8 | 131072 | 25.8 | 4713 | 67.4 | 3 | 11518 | - |
| qwen4-35b-q2kxl-tuned | 32768 | 10.0 | 3036 | 143.6 | 3 | 12927 | - |
| qwen4-35b-q2kxl-tuned | 65536 | 19.0 | 3205 | 150.7 | 3 | 13523 | - |
| qwen4-35b-q2kxl-tuned | 98304 | 28.7 | 3181 | 148.9 | 3 | 14173 | - |
| qwen4-35b-q2kxl-tuned | 131072 | 38.7 | 3146 | 142.9 | 3 | 14819 | - |

### Agent jobs

| Model | Bug fixed | Files right | Time (s) | Largest chat | Ended | Problem |
| --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq3xxs | True | 12 | 55 | 91184 | stop | - |
| qwen4-35b-q2kxl | True | 12 | 44 | 91320 | stop | - |
| inkling2-mini-iq3xxs | True | 12 | 85 | 91841 | stop | - |
| muse-glimmer-30b-iq3m | True | 12 | 84 | 92125 | stop | - |
| lfm2.5-24b-q3kxl | True | 0 | 54 | 81381 | length | - |
| ornith1.5-9b-q8 | True | 12 | 40 | 91731 | stop | - |
| qwen4-35b-q2kxl-tuned | True | 12 | 34 | 91130 | stop | - |

### Quality

| Model | Coding | Tools | Reasoning | Instructions | Long document | Answers cut off |
| --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq3xxs | 7/10 | 16/18 | 12/12 | 7/8 | 6/6 | 1 |
| qwen4-35b-q2kxl | 8/10 | 18/18 | 10/12 | 7/8 | 6/6 | 1 |
| inkling2-mini-iq3xxs | 5/10 | 17/18 | 12/12 | 8/8 | 5/6 | 4 |
| muse-glimmer-30b-iq3m | 7/10 | 18/18 | 12/12 | 8/8 | 3/6 | 2 |
| lfm2.5-24b-q3kxl | 2/10 | 18/18 | 11/12 | 8/8 | 2/6 | 6 |
| ornith1.5-9b-q8 | 1/10 | 17/18 | 11/12 | 7/8 | 3/6 | 8 |
| qwen4-35b-q2kxl-tuned | 6/10 | 18/18 | 11/12 | 7/8 | 6/6 | 2 |

### Several chats at once

| Model | Lanes x context | Short: all | Short: each | Full: all | Full: each | Full: longest wait (s) | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-iq3xxs | 4x12288 | 135.7 | 55.5 | 22.2 | 17.7 | 20.6 | 14350 | - |
| qwen4-35b-iq3xxs | 4x16384 | 174.6 | 58.1 | 17.1 | 14.2 | 27.3 | 14598 | - |
| qwen4-35b-iq3xxs | 4x24576 | 171.5 | 58.3 | 11.6 | 8.8 | 41.4 | 15116 | - |
| qwen4-35b-iq3xxs | 4x32768 | 175.4 | 58.4 | 8.8 | 6.6 | 55.7 | 15608 | - |
| qwen4-35b-iq3xxs | 8x4096 | 218.4 | 36.5 | 57.9 | 18.3 | 14.1 | 14370 | - |
| qwen4-35b-iq3xxs | 8x8192 | 216.2 | 35.8 | 32.3 | 9.7 | 27.9 | 14850 | - |
| qwen4-35b-iq3xxs | 8x12288 | 216.8 | 35.9 | 22.6 | 6.6 | 41.5 | 15368 | - |
| qwen4-35b-iq3xxs | 16x2048 | 234.6 | 20.7 | 85.1 | 12.4 | 18.0 | 14862 | - |
| qwen4-35b-iq3xxs | 16x3072 | 238.6 | 20.7 | 58.5 | 8.3 | 28.8 | 15090 | - |
| qwen4-35b-iq3xxs | 20x2048 | 242.7 | 17.2 | 85.7 | 8.9 | 22.6 | 15250 | - |
| qwen4-35b-iq3xxs | 24x2048 | 256.1 | 14.7 | 82.9 | 6.7 | 28.9 | 15598 | - |
| qwen4-35b-q2kxl | 4x12288 | 183.4 | 69.6 | 29.2 | 22.5 | 15.4 | 13776 | - |
| qwen4-35b-q2kxl | 4x16384 | 214.7 | 71.2 | 22.6 | 18.1 | 20.5 | 14024 | - |
| qwen4-35b-q2kxl | 4x24576 | 212.5 | 70.7 | 15.3 | 11.3 | 31.3 | 14516 | - |
| qwen4-35b-q2kxl | 4x32768 | 217.6 | 71.6 | 11.4 | 8.5 | 42.5 | 15034 | - |
| qwen4-35b-q2kxl | 8x4096 | 281.9 | 47.1 | 75.7 | 23.4 | 10.7 | 13806 | - |
| qwen4-35b-q2kxl | 8x8192 | 278.3 | 46.4 | 43.2 | 12.7 | 20.7 | 14302 | - |
| qwen4-35b-q2kxl | 8x12288 | 265.1 | 43.5 | 29.9 | 8.7 | 31.2 | 14794 | - |
| qwen4-35b-q2kxl | 16x2048 | 307.7 | 25.9 | 114.4 | 16.4 | 13.2 | 14302 | - |
| qwen4-35b-q2kxl | 16x3072 | 304.1 | 26.6 | 79.8 | 11.2 | 20.9 | 14520 | - |
| qwen4-35b-q2kxl | 20x2048 | 312.7 | 21.6 | 115.3 | 11.7 | 16.5 | 14654 | - |
| qwen4-35b-q2kxl | 24x2048 | 322.9 | 19.0 | 115.4 | 9.5 | 20.0 | 15028 | - |
| inkling2-mini-iq3xxs | 4x12288 | 174.4 | 55.2 | 21.3 | 25.2 | 21.8 | 12996 | - |
| inkling2-mini-iq3xxs | 4x16384 | 195.9 | 62.3 | 16.2 | 18.1 | 29.5 | 13254 | - |
| inkling2-mini-iq3xxs | 4x24576 | 194.3 | 62.0 | 10.4 | 9.4 | 46.7 | 13810 | - |
| inkling2-mini-iq3xxs | 4x32768 | 203.7 | 62.0 | 7.5 | 6.5 | 65.8 | 14364 | - |
| inkling2-mini-iq3xxs | 8x4096 | 237.7 | 37.6 | 59.1 | 26.1 | 13.8 | 13130 | - |
| inkling2-mini-iq3xxs | 8x8192 | 237.9 | 37.4 | 32.5 | 11.6 | 28.0 | 13680 | - |
| inkling2-mini-iq3xxs | 8x12288 | 237.8 | 37.4 | 21.7 | 7.2 | 43.7 | 14230 | - |
| inkling2-mini-iq3xxs | 16x2048 | 257.5 | 21.6 | 90.9 | 17.4 | 16.5 | 13966 | - |
| inkling2-mini-iq3xxs | 16x3072 | 255.4 | 21.6 | 62.7 | 10.8 | 26.6 | 14264 | - |
| inkling2-mini-iq3xxs | 20x2048 | 285.8 | 19.9 | 94.9 | 12.3 | 20.4 | 14572 | - |
| inkling2-mini-iq3xxs | 24x2048 | 297.1 | 17.6 | 96.1 | 9.7 | 24.6 | 15146 | - |
| muse-glimmer-30b-iq3m | 4x12288 | 126.4 | 38.4 | 23.4 | 26.3 | 18.6 | 13684 | - |
| muse-glimmer-30b-iq3m | 4x16384 | 159.1 | 46.5 | 18.1 | 20.5 | 25.1 | 13812 | - |
| muse-glimmer-30b-iq3m | 4x24576 | 159.1 | 46.4 | 12.4 | 11.2 | 38.1 | 14068 | - |
| muse-glimmer-30b-iq3m | 4x32768 | 159.5 | 46.5 | 9.3 | 8.0 | 51.7 | 14300 | - |
| muse-glimmer-30b-iq3m | 8x4096 | 256.3 | 40.0 | 64.7 | 29.9 | 12.3 | 13730 | - |
| muse-glimmer-30b-iq3m | 8x8192 | 257.4 | 40.3 | 36.1 | 13.6 | 24.7 | 13968 | - |
| muse-glimmer-30b-iq3m | 8x12288 | 257.0 | 40.3 | 24.8 | 8.5 | 37.6 | 14248 | - |
| muse-glimmer-30b-iq3m | 16x2048 | 360.3 | 32.6 | 124.2 | 27.4 | 12.2 | 14010 | - |
| muse-glimmer-30b-iq3m | 16x3072 | 358.7 | 32.6 | 84.7 | 16.3 | 19.6 | 14218 | - |
| muse-glimmer-30b-iq3m | 20x2048 | 385.5 | 28.2 | 127.2 | 18.9 | 15.1 | 14240 | - |
| muse-glimmer-30b-iq3m | 24x2048 | 416.6 | 26.3 | 130.1 | 14.8 | 18.2 | 14470 | - |
| lfm2.5-24b-q3kxl | 4x12288 | 483.2 | 149.3 | 68.0 | 51.4 | 6.6 | 11816 | - |
| lfm2.5-24b-q3kxl | 4x16384 | 502.7 | 151.9 | 52.4 | 40.8 | 8.8 | 12020 | - |
| lfm2.5-24b-q3kxl | 4x24576 | 467.2 | 145.9 | 34.9 | 25.7 | 13.6 | 12428 | - |
| lfm2.5-24b-q3kxl | 4x32768 | 489.6 | 151.1 | 26.2 | 19.5 | 18.5 | 12836 | - |
| lfm2.5-24b-q3kxl | 8x4096 | 602.3 | 91.1 | 176.1 | 50.5 | 4.4 | 11612 | - |
| lfm2.5-24b-q3kxl | 8x8192 | 605.0 | 91.5 | 99.3 | 28.1 | 8.8 | 12018 | - |
| lfm2.5-24b-q3kxl | 8x12288 | 612.6 | 91.7 | 68.7 | 19.6 | 13.4 | 12424 | - |
| lfm2.5-24b-q3kxl | 16x2048 | 612.3 | 47.8 | 244.3 | 32.1 | 5.8 | 11606 | - |
| lfm2.5-24b-q3kxl | 16x3072 | 613.9 | 47.9 | 170.3 | 22.6 | 9.4 | 11808 | - |
| lfm2.5-24b-q3kxl | 20x2048 | 663.7 | 41.8 | 250.0 | 24.0 | 7.2 | 11712 | - |
| lfm2.5-24b-q3kxl | 24x2048 | 686.0 | 36.6 | 251.5 | 19.8 | 8.8 | 11814 | - |
| ornith1.5-9b-q8 | 4x12288 | 166.5 | 47.0 | 58.4 | 33.9 | 6.6 | 9958 | - |
| ornith1.5-9b-q8 | 4x16384 | 248.2 | 67.9 | 46.8 | 30.2 | 8.9 | 10294 | - |
| ornith1.5-9b-q8 | 4x24576 | 250.6 | 67.9 | 32.4 | 20.9 | 13.7 | 10948 | - |
| ornith1.5-9b-q8 | 4x32768 | 252.3 | 68.4 | 24.4 | 16.3 | 18.8 | 11624 | - |
| ornith1.5-9b-q8 | 8x4096 | 369.9 | 52.4 | 145.6 | 35.5 | 4.5 | 9794 | - |
| ornith1.5-9b-q8 | 8x8192 | 373.4 | 52.8 | 90.4 | 23.2 | 8.8 | 10468 | - |
| ornith1.5-9b-q8 | 8x12288 | 373.9 | 52.6 | 64.5 | 17.1 | 13.3 | 11142 | - |
| ornith1.5-9b-q8 | 16x2048 | 474.9 | 34.8 | 234.1 | 26.5 | 5.1 | 10202 | - |
| ornith1.5-9b-q8 | 16x3072 | 470.7 | 35.0 | 177.8 | 20.9 | 7.9 | 10538 | - |
| ornith1.5-9b-q8 | 20x2048 | 493.9 | 29.4 | 242.5 | 20.6 | 6.4 | 10574 | - |
| ornith1.5-9b-q8 | 24x2048 | 512.1 | 25.6 | 246.6 | 17.2 | 7.7 | 10942 | - |
| qwen4-35b-q2kxl-tuned | 4x12288 | 111.4 | 35.4 | 30.1 | 20.6 | 14.4 | 13339 | - |
| qwen4-35b-q2kxl-tuned | 4x16384 | 120.5 | 38.9 | 23.7 | 15.2 | 18.6 | 13771 | - |
| qwen4-35b-q2kxl-tuned | 4x24576 | 121.2 | 40.3 | 17.0 | 11.6 | 27.6 | 14433 | - |
| qwen4-35b-q2kxl-tuned | 4x32768 | 119.8 | 38.1 | 13.0 | 9.5 | 37.2 | 15095 | - |
| qwen4-35b-q2kxl-tuned | 8x4096 | 128.4 | 20.3 | 56.6 | 13.9 | 12.0 | 13457 | - |
| qwen4-35b-q2kxl-tuned | 8x8192 | 121.1 | 19.3 | 39.1 | 9.9 | 20.6 | 13857 | - |
| qwen4-35b-q2kxl-tuned | 8x12288 | 119.7 | 18.5 | 29.5 | 7.9 | 30.2 | 14517 | - |
| qwen4-35b-q2kxl-tuned | 16x2048 | 158.6 | 12.5 | 89.9 | 9.5 | 14.0 | 13981 | - |
| qwen4-35b-q2kxl-tuned | 16x3072 | 158.7 | 12.3 | 74.0 | 8.5 | 18.7 | 14241 | - |
| qwen4-35b-q2kxl-tuned | 20x2048 | 165.6 | 10.5 | 82.8 | 7.7 | 20.0 | 14445 | - |
| qwen4-35b-q2kxl-tuned | 24x2048 | 170.3 | 9.2 | 84.3 | 7.3 | 24.8 | 14825 | - |

### Tuning

| Model | Settings added | Writing, average | New code | Planning | Rewriting | Reading | GPU memory | RAM | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-q2kxl | (baseline) | 128.2 | 125.5 | 128.3 | 130.8 | 2245 | 14846 | 13881 | - |
| qwen4-35b-q2kxl | -ub 512 | 130.0 | 128.3 | 129.3 | 132.5 | 3945 | 14904 | 13902 | - |
| qwen4-35b-q2kxl | -ub 1024 | 130.1 | 129.1 | 129.2 | 132.1 | 5075 | 15182 | 13952 | - |
| qwen4-35b-q2kxl | -ub 2048 | 130.7 | 130.1 | 129.1 | 133.0 | 5736 | 15576 | 14053 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 0 | 130.4 | 130.3 | 129.0 | 132.0 | 2634 | 14846 | 13870 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 0 -ub 1024 | 127.0 | 126.9 | 123.5 | 130.6 | 4891 | 15182 | 13951 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 6 | 98.9 | 95.1 | 96.2 | 105.3 | 1910 | 13974 | 13825 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 6 --moe-cache-mib 1024 | 136.4 | 130.3 | 129.9 | 149.1 | 1957 | 15004 | 13864 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1024 | 127.1 | 121.6 | 123.0 | 136.7 | 1362 | 13516 | 13793 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 2048 | 141.9 | 137.9 | 142.7 | 145.1 | 1390 | 14516 | 13788 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 16 --moe-cache-mib 3072 | 139.6 | 134.6 | 140.9 | 143.3 | 1146 | 14568 | 13758 | - |
| qwen4-35b-q2kxl | --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 163.3 | 151.2 | 136.5 | 202.2 | 2286 | 15638 | 14530 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 4 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 143.0 | 129.8 | 125.3 | 173.9 | 2014 | 15226 | 14507 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 6 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 121.5 | 110.3 | 102.7 | 151.5 | 1761 | 14766 | 14514 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 8 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 112.5 | 106.4 | 96.2 | 134.8 | 1556 | 14296 | 14471 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 1 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 158.2 | 148.6 | 146.5 | 179.6 | 1287 | 14326 | 14416 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 173.2 | 155.0 | 148.2 | 216.5 | 1274 | 14328 | 14444 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 3 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 172.2 | 132.4 | 143.1 | 241.0 | 1289 | 14328 | 14480 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 2048 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 191.9 | 170.1 | 166.9 | 238.7 | 1304 | 15354 | 14448 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 16 --moe-cache-mib 2048 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 179.5 | 154.4 | 165.9 | 218.1 | 1086 | 14380 | 14431 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 16 --moe-cache-mib 3072 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 188.5 | 164.2 | 166.0 | 235.4 | 1058 | 15404 | 14422 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 6 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 126.7 | 119.9 | 105.1 | 155.0 | 3461 | 15128 | 14574 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 183.9 | 162.8 | 163.9 | 224.9 | 2721 | 14936 | 14543 | - |
| qwen4-35b-q2kxl | --spec-type ngram-mod | 130.3 | 129.3 | 130.5 | 131.1 | 2602 | 14846 | 13886 | - |
| qwen4-35b-q2kxl | --spec-type ngram-simple | 113.8 | 126.8 | 129.9 | 84.8 | 2586 | 14856 | 14016 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 2 | 131.0 | 130.0 | 130.7 | 132.3 | 2607 | 14846 | 13872 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 512 | 179.5 | 165.1 | 151.8 | 221.6 | 1971 | 14388 | 14463 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 2048 | 178.2 | 156.9 | 152.6 | 225.2 | 3137 | 15324 | 14629 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1536 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 177.6 | 155.4 | 146.6 | 230.8 | 2729 | 15444 | 14542 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 2048 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 180.3 | 153.2 | 156.2 | 231.4 | 2684 | 15872 | 14596 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 8 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 190.8 | 156.2 | 174.5 | 241.8 | 3188 | 15630 | 14567 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 10 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 190.2 | 158.3 | 175.4 | 237.0 | 2950 | 15406 | 14551 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 10 --moe-cache-mib 1536 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 189.4 | 162.2 | 167.6 | 238.4 | 2886 | 15860 | 14626 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 14 --moe-cache-mib 1536 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 182.3 | 155.7 | 166.6 | 224.7 | 2550 | 15006 | 14504 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 16 --moe-cache-mib 2048 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 185.5 | 161.9 | 167.4 | 227.1 | 2299 | 14954 | 14486 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 1 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 155.1 | 142.8 | 138.5 | 184.0 | 2689 | 14900 | 14490 | - |
| qwen4-35b-q2kxl | --n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 3 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | 173.4 | 148.9 | 126.8 | 244.6 | 2696 | 14902 | 14555 | - |
| qwen4-35b-q2kxl-nooffload | (baseline) | 149.5 | 147.1 | 145.8 | 155.5 | 3340 | 15180 | 13874 | - |
| qwen4-35b-q2kxl-nooffload | -ub 1024 | 145.8 | 142.1 | 139.8 | 155.4 | 6067 | 15530 | 13935 | - |
| qwen4-35b-q2kxl-nooffload | --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 187.3 | 165.9 | 159.4 | 236.5 | 2693 | 15820 | 14660 | - |
| qwen4-35b-q2kxl-nooffload | --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -ub 1024 | - | - | - | - | - | - | - | server crashed: 0.05.593.569 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 64.03 MiB on device 0: cudaMalloc failed: out of memory |
