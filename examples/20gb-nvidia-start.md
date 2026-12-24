# Local model test results: full report

Written by `start.py` on 2026-12-23. The executive summary, hardware details, driver policy section and 96K command were added by hand. Folders under the home folder are shown as `~`, and hostnames, network addresses, and keys are omitted.

## Executive summary

- **Best overall (quality + tuned speed):** `qwen4-35b-ud-iq4_xs-tuned` — **51/54** quality on average, 52/54 in the latest run (18/18 tools, 12/12 reasoning, 8/8 instructions, 6/6 long document, 8/10 coding), **12/12** agent files fixed in **78 s**, **`68.7 t/s`** write and **`1,604 t/s`** read at full **128K** context (`19,368 MiB` VRAM).
- **Highest untuned quality:** `qwen4-35b-ud-iq4_xs` — **53/54** (9/10 coding, 0 cut-offs), `50.3 t/s` write / `676 t/s` read at 128K.
- **Fastest untuned, with no layers moved to RAM:** `qwen4-35b-ud-iq3_s` — **`66.8 t/s`** write / **`1,593 t/s`** read at 128K, 12/12 agent in **72 s**, but lower coding accuracy (**46/54**, 5/10 coding).
- **Runner-up (no layers moved to RAM, least GPU memory):** `inkling-2-mini-ud-iq4_xs` — **51/54** quality, 12/12 agent in 204 s, `18,213 MiB` VRAM at 128K.
- **Where the speed came from:** the tuned settings: `-ub 2048`, 12 layers' experts in RAM with a cache on the card, and MTP drafting. NVIDIA's `CUDA - Sysmem Fallback Policy` was also changed between the two tuning runs, but its own effect wasn't measured.

## This computer

- **Platform:** Blade Shadow PC (Cloud VM; nested virtualization disabled on host)
- **Operating System:** Microsoft Windows 11 Home, 64-bit (`10.0.26300`, Build `26300`)
- **CPU:** AMD EPYC 7543P (4 physical cores / 8 logical threads allocated, 2.80 GHz base)
- **System RAM:** 28.0 GB DDR4-3200 (`30,044,250,112` bytes: 16 GB + 12 GB virtual DIMMs)
- **GPU:** NVIDIA RTX A4500, 20.0 GB (`20,470 MiB` VRAM, Ampere Compute Capability `8.6`, PCIe Gen 3 ×16)
- **NVIDIA Driver:** `621.47`
- **NVIDIA CUDA Policy:** `CUDA - Sysmem Fallback Policy = Prefer No Sysmem Fallback` (set in NVIDIA Control Panel Global Settings prior to the final tuning sweep & validation)
- **Inference Engine:** `llama.cpp` build `b13368` (commit `7b923e60a`), CUDA `13.5` (`win-cuda-13.5-x64`)
- **Coding tasks:** run by the local Python `3.12.10` with **no sandbox**, using a fallback in that computer's copy of `bench/sandbox.py` (10/10 reference solutions passed). Docker and WSL2 don't work on this VM, because it has no nested virtualization
- **Context tested:** Up to `131,072` tokens (128K) on GPU
- **Common flags (all models):** `-ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 --cache-ram 2048 --jinja`

## The two tuning runs and `Prefer No Sysmem Fallback`

The models were first tested, and the winner first tuned, with NVIDIA's `CUDA - Sysmem Fallback Policy` on `Driver Default`. That tuning run stopped after 9 setups and kept none. The policy was then set to `Prefer No Sysmem Fallback` and the tuning was run again. It measured 14 setups and kept one.

| `qwen4-35b-ud-iq4_xs`, untuned, in the tuning test | `Driver Default` | `Prefer No Sysmem Fallback` |
| --- | --- | --- |
| Writing, average (tokens/s) | 57.8 | 57.5 |
| Rewriting (tokens/s) | 59.1 | 59.7 |
| GPU memory (MiB) | 19,736 | 19,457 |

**The policy didn't make the untuned model faster.** GPU memory in use was 279 MiB lower in the second run. That may be why the tuning got further, because `start.py` rejects setups that leave too little memory free. But each run was done once, and other programs also use GPU memory, so this doesn't show that the policy was the cause.

The gains in "How the winner was tuned" compare the untuned model under the old policy with the tuned model under the new one. With the untuned speeds this close, they come from the tuned settings.

The tables below say about 5,350 MiB of GPU memory is in normal RAM for the tuned model. That is expected: `--n-cpu-moe 12` puts the experts of 12 of the 40 layers there on purpose. `inkling-2-mini-ud-iq4_xs` had no layers moved, so its warnings at `-ub 1024` and `-ub 2048` may be real spilling.

## Which model won

start.py ranks models by the longest chat in which all three hidden codes were found, then the agent job (files right, plus the bug fixed), then quality, then writing speed.

| Rank | Model | Longest chat passed | Agent files right | Bug fixed | Quality | Writing (tokens/s) | Runs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | qwen4-35b-ud-iq4_xs | 131072 | 12 | 100% | 53/54 | 50.3 | 2 |
| 2 | inkling-2-mini-ud-iq4_xs | 131072 | 12 | 100% | 51/54 | 38.4 | 2 |
| 3 | ornith-1.5-35b-q4_k_m | 131072 | 12 | 100% | 47/54 | 39.3 | 1 |
| 4 | qwen4-35b-ud-iq3_s | 131072 | 12 | 100% | 46/54 | 66.8 | 1 |

qwen4-35b-ud-iq4_xs won, but inkling-2-mini-ud-iq4_xs is within normal variation: +2 quality points and +0 agent files for the winner, which writes at 50.3 tokens/s against 38.4. Their agent and quality tests were repeated, and the results above are averages.

## How the winner was tuned

start.py measured 14 setups for qwen4-35b-ud-iq4_xs (all of them are in the Tuning table at the end), then tested the most promising with every test:

- `-ub 2048 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32` (qwen4-35b-ud-iq4_xs-tuned): kept

The tuned version, qwen4-35b-ud-iq4_xs-tuned, added `-ub 2048 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32`. Before and after, on every test:

|  | Untuned | Tuned |
| --- | --- | --- |
| Longest chat with all three codes found | 131072 tokens | 131072 tokens |
| Writing at that length (tokens/s) | 50.3 | 68.7 |
| Reading at that length (tokens/s) | 676 | 1604 |
| Agent job: files right | 12 | 12 |
| Agent job: bug fixed | 100% of runs | 100% of runs |
| Agent job: time (s) | 147 | 78 |
| Quality | 53/54 | 51/54 |
| Coding | 9/10 | 8/10 |
| Tools | 18/18 | 18/18 |
| Reasoning | 12/12 | 12/12 |
| Instructions | 8/8 | 8/8 |
| Long document | 6/6 | 6/6 |
| Runs averaged (agent and quality) | 2 | 1 |
| Problem |  |  |

The tuned model's 51/54 is an average that includes an earlier quality run. The rows under it are from the latest run, which adds up to 52/54.

## Final command

### Maximum context (128K benchmark winner), now used every day
The daily setup started at 96K (below) and was later raised to 128K (`131,072` tokens). At that length the tests used `19,368` of `20,470 MiB` VRAM, with `68.7 t/s` write and `1,604 t/s` read.

Point apps at `http://127.0.0.1:8080/v1`:

```
~\local-llm\engines\llama-b13368-bin-win-cuda-13.5-x64\llama-server.exe -m ~\local-llm\models\unsloth--Qwen4-35B-A3B-GGUF\UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf -ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 --cache-ram 2048 --jinja --min-p 0 -ub 2048 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -np 1 -c 131072 --host 127.0.0.1 --port 8080
```

### Earlier daily profile (96K with extra VRAM headroom)
Uses `18,666` of `20,470 MiB` VRAM, with `72.8 t/s` write and `1,652 t/s` read verified at 96K (`98,304` tokens):

```
~\local-llm\engines\llama-b13368-bin-win-cuda-13.5-x64\llama-server.exe -m ~\local-llm\models\unsloth--Qwen4-35B-A3B-GGUF\UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf --alias qwen4-35b-ud-iq4_xs -ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 --cache-ram 2048 --jinja --metrics --min-p 0 -ub 2048 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -np 1 -c 98304 --host 127.0.0.1 --port 8080
```

## Settings used for each model

| Model | File | Download | Settings added | Note |
| --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq4_xs | Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf | 32.0 GB | --min-p 0 --n-cpu-moe 5 |  |
| qwen4-35b-ud-iq3_s | Qwen4-35B-A3B-UD-IQ3_S-00001-of-00002.gguf | 29.8 GB | --min-p 0 |  |
| inkling-2-mini-ud-iq4_xs | Inkling-2-Mini-UD-IQ4_XS.gguf | 15.7 GB | --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0 |  |
| ornith-1.5-35b-q4_k_m | Ornith-1.5-35B-Q4_K_M.gguf | 21.7 GB | --temp 0.6 --n-cpu-moe 8 |  |
| qwen4-35b-ud-iq4_xs-tuned | Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf | 32.0 GB | --min-p 0 -ub 2048 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | tuned from qwen4-35b-ud-iq4_xs |

## Abliterated version

Not tested. This step is optional, and start.py doesn't do it, because the file comes from a community uploader you choose yourself (PROMPT.md, step 7). To include it, add the model to bench/config.json as NAME-abliterated, run `python3 bench/bench.py all --models NAME-abliterated`, then `python3 start.py --report`.

## Failures, warnings and skipped tests

- qwen4-35b-ud-iq4_xs, tune --n-cpu-moe 17 --moe-cache-mib 4608: 7170 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs, tune --n-cpu-moe 29 --moe-cache-mib 9472: 10290 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs, tune --n-cpu-moe 40 --moe-cache-mib 13824: 10298 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs, tune --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32: 5160 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs, tune --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 1 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32: 5158 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs, tune --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 3 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32: 5160 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- inkling-2-mini-ud-iq4_xs, tune -ub 1024: 870 MiB of GPU memory is in normal RAM: this setup probably doesn't fit the card, so its speeds can't be trusted
- inkling-2-mini-ud-iq4_xs, tune -ub 2048: 1680 MiB of GPU memory is in normal RAM: this setup probably doesn't fit the card, so its speeds can't be trusted
- inkling-2-mini-ud-iq4_xs, tune -ub 1024 -ctk q4_0 -ctv q4_0: 870 MiB of GPU memory is in normal RAM: this setup probably doesn't fit the card, so its speeds can't be trusted
- qwen4-35b-ud-iq4_xs, tune --n-cpu-moe 12 --moe-cache-mib 1792 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32: 5160 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs, tune --n-cpu-moe 17 --moe-cache-mib 3840 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32: 7240 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs, tune -ub 512 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32: 5188 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs, tune -ub 1024 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32: 5240 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs, tune -ub 2048 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32: 5350 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, long 32768: 5250 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, long 65536: 5282 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, long 98304: 5316 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, long 131072: 5350 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 4x12288: 5286 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 4x16384: 5362 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 4x24576: 5412 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 4x32768: 5370 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 8x4096: 5366 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 8x8192: 5402 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 8x12288: 5426 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 16x2048: 5426 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 16x3072: 5434 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 20x2048: 5462 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, lanes 24x2048: 5498 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose
- qwen4-35b-ud-iq4_xs-tuned, agent 12 files, 90000 tokens: 5350 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose

## All results

Copied in full from REPORT.md.

### Summary

| Model | Download | Longest chat that passed | Writing | Reading | GPU memory | RAM | Agent job | Quality |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq4_xs | 32.0 GB | 131072 | 50.3 | 676 | 19776 | 19446 | 12 of 12 in 145 s | 53/54 |
| qwen4-35b-ud-iq3_s | 29.8 GB | 131072 | 66.8 | 1593 | 19698 | 17840 | 12 of 12 in 72 s | 46/54 |
| inkling-2-mini-ud-iq4_xs | 15.7 GB | 131072 | 38.4 | 459 | 18213 | 15874 | 12 of 12 in 204 s | 51/54 |
| ornith-1.5-35b-q4_k_m | 21.7 GB | 131072 | 39.3 | 370 | 18923 | 20742 | 12 of 12 in 256 s | 47/54 |
| qwen4-35b-ud-iq4_xs-tuned | 32.0 GB | 131072 | 68.7 | 1604 | 19368 | 20783 | 12 of 12 in 78 s | 52/54 |

A chat length passes when the model finds all three hidden codes. Setups that seem to spill out of GPU memory are left out. Writing, reading and memory are at that length.

### One long chat

| Model | Context | Wait (s) | Reading | Writing | Codes | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq4_xs | 32768 | 45.7 | 664 | 55.9 | 3 | 18184 | - |
| qwen4-35b-ud-iq4_xs | 65536 | 90.7 | 671 | 51.8 | 3 | 18900 | - |
| qwen4-35b-ud-iq4_xs | 98304 | 139.0 | 657 | 52.5 | 3 | 19365 | - |
| qwen4-35b-ud-iq4_xs | 131072 | 180.3 | 676 | 50.3 | 3 | 19776 | - |
| qwen4-35b-ud-iq3_s | 32768 | 18.9 | 1604 | 70.8 | 3 | 18220 | - |
| qwen4-35b-ud-iq3_s | 65536 | 38.2 | 1593 | 70.2 | 3 | 18726 | - |
| qwen4-35b-ud-iq3_s | 98304 | 57.6 | 1584 | 70.2 | 3 | 19196 | - |
| qwen4-35b-ud-iq3_s | 131072 | 76.4 | 1593 | 66.8 | 3 | 19698 | - |
| inkling-2-mini-ud-iq4_xs | 32768 | 42.4 | 716 | 51.9 | 3 | 16274 | - |
| inkling-2-mini-ud-iq4_xs | 65536 | 96.8 | 628 | 46.6 | 3 | 16921 | - |
| inkling-2-mini-ud-iq4_xs | 98304 | 170.7 | 535 | 41.8 | 3 | 17542 | - |
| inkling-2-mini-ud-iq4_xs | 131072 | 265.0 | 459 | 38.4 | 3 | 18213 | - |
| ornith-1.5-35b-q4_k_m | 32768 | 76.4 | 397 | 58.9 | 3 | 17862 | - |
| ornith-1.5-35b-q4_k_m | 65536 | 156.9 | 387 | 48.1 | 3 | 18487 | - |
| ornith-1.5-35b-q4_k_m | 98304 | 236.2 | 386 | 44.1 | 3 | 18799 | - |
| ornith-1.5-35b-q4_k_m | 131072 | 329.2 | 370 | 39.3 | 3 | 18923 | - |
| qwen4-35b-ud-iq4_xs-tuned | 32768 | 18.1 | 1675 | 70.5 | 3 | 17425 | 5250 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 65536 | 36.2 | 1682 | 71.7 | 3 | 18129 | 5282 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 98304 | 55.3 | 1652 | 72.8 | 3 | 18666 | 5316 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 131072 | 75.9 | 1604 | 68.7 | 3 | 19368 | 5350 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |

### Agent jobs

| Model | Bug fixed | Files right | Time (s) | Largest chat | Ended | Problem |
| --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq4_xs | True | 12 | 145 | 91135 | stop | - |
| qwen4-35b-ud-iq3_s | True | 12 | 72 | 91763 | stop | - |
| inkling-2-mini-ud-iq4_xs | True | 12 | 204 | 92616 | stop | - |
| ornith-1.5-35b-q4_k_m | True | 12 | 256 | 91680 | stop | - |
| qwen4-35b-ud-iq4_xs-tuned | True | 12 | 78 | 91511 | stop | 5350 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |

### Quality

| Model | Coding | Tools | Reasoning | Instructions | Long document | Answers cut off |
| --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq4_xs | 9/10 | 18/18 | 12/12 | 8/8 | 6/6 | 0 |
| qwen4-35b-ud-iq3_s | 5/10 | 17/18 | 11/12 | 7/8 | 6/6 | 0 |
| inkling-2-mini-ud-iq4_xs | 7/10 | 18/18 | 12/12 | 8/8 | 6/6 | 3 |
| ornith-1.5-35b-q4_k_m | 5/10 | 18/18 | 12/12 | 8/8 | 4/6 | 5 |
| qwen4-35b-ud-iq4_xs-tuned | 8/10 | 18/18 | 12/12 | 8/8 | 6/6 | 1 |

### Several chats at once

| Model | Lanes x context | Short: all | Short: each | Full: all | Full: each | Full: longest wait (s) | GPU memory | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq4_xs | 4x12288 | 81.9 | 28.9 | 7.9 | 7.1 | 59.8 | 18496 | - |
| qwen4-35b-ud-iq4_xs | 4x16384 | 78.4 | 29.6 | 6.0 | 5.5 | 80.4 | 18827 | - |
| qwen4-35b-ud-iq4_xs | 4x24576 | 78.7 | 28.1 | 4.0 | 3.3 | 121.5 | 19310 | - |
| qwen4-35b-ud-iq4_xs | 4x32768 | 84.1 | 29.8 | 3.1 | 2.4 | 160.5 | 19802 | - |
| qwen4-35b-ud-iq4_xs | 8x4096 | 101.9 | 18.0 | 21.0 | 7.2 | 41.1 | 18526 | - |
| qwen4-35b-ud-iq4_xs | 8x8192 | 99.4 | 17.8 | 11.3 | 3.6 | 82.4 | 18954 | - |
| qwen4-35b-ud-iq4_xs | 8x12288 | 101.4 | 18.2 | 7.8 | 2.4 | 123.8 | 19598 | - |
| qwen4-35b-ud-iq4_xs | 16x2048 | 104.9 | 10.1 | 28.0 | 5.1 | 61.7 | 19180 | - |
| qwen4-35b-ud-iq4_xs | 16x3072 | 99.6 | 10.3 | 18.7 | 3.0 | 98.1 | 19244 | - |
| qwen4-35b-ud-iq4_xs | 20x2048 | 108.6 | 8.5 | 26.8 | 3.2 | 81.1 | 19419 | - |
| qwen4-35b-ud-iq4_xs | 24x2048 | 105.1 | 7.5 | 26.6 | 2.8 | 99.7 | 19818 | - |
| qwen4-35b-ud-iq3_s | 4x12288 | 135.1 | 42.7 | 17.8 | 14.2 | 25.5 | 18386 | - |
| qwen4-35b-ud-iq3_s | 4x16384 | 139.3 | 45.0 | 13.9 | 11.2 | 33.6 | 18640 | - |
| qwen4-35b-ud-iq3_s | 4x24576 | 148.5 | 46.3 | 9.4 | 7.0 | 50.8 | 19136 | - |
| qwen4-35b-ud-iq3_s | 4x32768 | 144.8 | 45.6 | 6.9 | 5.1 | 69.9 | 19634 | - |
| qwen4-35b-ud-iq3_s | 8x4096 | 178.3 | 29.2 | 48.6 | 15.0 | 16.5 | 18388 | - |
| qwen4-35b-ud-iq3_s | 8x8192 | 180.0 | 28.8 | 27.3 | 8.0 | 32.7 | 18884 | - |
| qwen4-35b-ud-iq3_s | 8x12288 | 177.2 | 29.4 | 18.8 | 5.4 | 49.7 | 19382 | - |
| qwen4-35b-ud-iq3_s | 16x2048 | 221.0 | 18.4 | 74.0 | 11.9 | 21.0 | 18899 | - |
| qwen4-35b-ud-iq3_s | 16x3072 | 213.7 | 18.7 | 55.0 | 8.2 | 30.7 | 19146 | - |
| qwen4-35b-ud-iq3_s | 20x2048 | 228.6 | 16.2 | 74.9 | 8.7 | 26.6 | 19279 | - |
| qwen4-35b-ud-iq3_s | 24x2048 | 240.9 | 14.4 | 71.3 | 7.1 | 33.9 | 19656 | - |
| inkling-2-mini-ud-iq4_xs | 4x12288 | 93.7 | 29.1 | 9.1 | 11.4 | 51.5 | 16637 | - |
| inkling-2-mini-ud-iq4_xs | 4x16384 | 94.1 | 29.3 | 6.8 | 8.0 | 70.2 | 16921 | - |
| inkling-2-mini-ud-iq4_xs | 4x24576 | 97.3 | 29.4 | 4.4 | 4.0 | 111.6 | 17474 | - |
| inkling-2-mini-ud-iq4_xs | 4x32768 | 96.2 | 29.1 | 3.2 | 2.8 | 156.7 | 18027 | - |
| inkling-2-mini-ud-iq4_xs | 8x4096 | 105.4 | 16.6 | 25.2 | 11.5 | 32.7 | 16799 | - |
| inkling-2-mini-ud-iq4_xs | 8x8192 | 107.6 | 16.5 | 13.7 | 4.9 | 66.8 | 17347 | - |
| inkling-2-mini-ud-iq4_xs | 8x12288 | 107.3 | 16.6 | 9.0 | 3.0 | 106.4 | 18100 | - |
| inkling-2-mini-ud-iq4_xs | 16x2048 | 124.5 | 10.7 | 39.0 | 8.6 | 40.6 | 17770 | - |
| inkling-2-mini-ud-iq4_xs | 16x3072 | 120.1 | 10.4 | 25.8 | 4.8 | 67.1 | 18068 | - |
| inkling-2-mini-ud-iq4_xs | 20x2048 | 133.4 | 9.6 | 39.2 | 5.5 | 51.4 | 18352 | - |
| inkling-2-mini-ud-iq4_xs | 24x2048 | 134.1 | 8.2 | 38.2 | 4.3 | 65.1 | 18962 | - |
| ornith-1.5-35b-q4_k_m | 4x12288 | 76.0 | 29.3 | 4.5 | 4.4 | 109.2 | 18101 | - |
| ornith-1.5-35b-q4_k_m | 4x16384 | 72.9 | 27.7 | 3.4 | 3.2 | 147.4 | 18342 | - |
| ornith-1.5-35b-q4_k_m | 4x24576 | 62.5 | 24.4 | 2.2 | 1.9 | 225.3 | 19036 | - |
| ornith-1.5-35b-q4_k_m | 4x32768 | 70.6 | 26.9 | 1.7 | 1.4 | 295.0 | 19537 | - |
| ornith-1.5-35b-q4_k_m | 8x4096 | 86.2 | 15.9 | 12.9 | 5.1 | 70.8 | 18533 | - |
| ornith-1.5-35b-q4_k_m | 8x8192 | 81.1 | 15.4 | 6.7 | 2.3 | 144.7 | 18949 | - |
| ornith-1.5-35b-q4_k_m | 8x12288 | 86.1 | 16.6 | 4.7 | 1.5 | 209.1 | 19262 | - |
| ornith-1.5-35b-q4_k_m | 16x2048 | 81.9 | 9.3 | 19.1 | 3.7 | 94.0 | 18537 | - |
| ornith-1.5-35b-q4_k_m | 16x3072 | 83.3 | 9.3 | 12.3 | 2.1 | 154.2 | 18895 | - |
| ornith-1.5-35b-q4_k_m | 20x2048 | 87.3 | 7.7 | 18.9 | 2.4 | 119.5 | 18863 | - |
| ornith-1.5-35b-q4_k_m | 24x2048 | 90.0 | 6.4 | 18.9 | 2.0 | 144.7 | 19197 | - |
| qwen4-35b-ud-iq4_xs-tuned | 4x12288 | 79.3 | 26.2 | 15.6 | 10.9 | 28.5 | 18035 | 5286 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 4x16384 | 78.0 | 26.3 | 12.0 | 9.3 | 37.8 | 18236 | 5362 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 4x24576 | 74.9 | 26.6 | 8.6 | 6.5 | 55.6 | 18887 | 5412 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 4x32768 | 79.0 | 27.5 | 6.4 | 4.7 | 76.0 | 20018 | 5370 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 8x4096 | 82.8 | 14.0 | 31.6 | 9.3 | 24.6 | 17987 | 5366 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 8x8192 | 71.0 | 11.7 | 19.6 | 5.2 | 42.4 | 18552 | 5402 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 8x12288 | 71.5 | 11.7 | 14.6 | 4.0 | 62.1 | 19171 | 5426 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 16x2048 | 61.1 | 4.5 | 34.8 | 3.9 | 35.1 | 18707 | 5426 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 16x3072 | 67.1 | 5.0 | 31.3 | 3.3 | 42.3 | 18938 | 5434 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 20x2048 | 70.1 | 4.2 | 37.0 | 3.0 | 41.1 | 19104 | 5462 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs-tuned | 24x2048 | 72.7 | 3.7 | 36.9 | 2.8 | 54.2 | 19375 | 5498 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |

### Tuning

| Model | Settings added | Writing, average | New code | Planning | Rewriting | Reading | GPU memory | RAM | Problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen4-35b-ud-iq4_xs | (baseline) | 57.5 | 57.0 | 55.8 | 59.7 | 689 | 19457 | 19952 | - |
| qwen4-35b-ud-iq4_xs | -ub 512 | 56.9 | 57.0 | 55.9 | 57.7 | 1141 | 19605 | 19986 | - |
| qwen4-35b-ud-iq4_xs | -ub 1024 | 57.9 | 57.5 | 56.7 | 59.4 | 1584 | 19690 | 20034 | - |
| qwen4-35b-ud-iq4_xs | --n-cpu-moe 17 --moe-cache-mib 4608 | 64.2 | 61.4 | 63.8 | 67.3 | 415 | 19165 | 20070 | 7170 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | --n-cpu-moe 29 --moe-cache-mib 9472 | 57.2 | 53.7 | 57.3 | 60.6 | 221 | 18959 | 20013 | 10290 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | --n-cpu-moe 40 --moe-cache-mib 13824 | 53.2 | 48.7 | 54.0 | 56.9 | 151 | 18772 | 19823 | 10298 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 73.0 | 64.1 | 62.7 | 92.1 | 533 | 18706 | 20806 | 5160 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 1 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 63.7 | 57.2 | 56.7 | 77.2 | 522 | 18727 | 20781 | 5158 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 3 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 73.9 | 59.8 | 58.7 | 103.2 | 533 | 18659 | 20836 | 5160 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | --n-cpu-moe 12 --moe-cache-mib 1792 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 72.2 | 66.3 | 55.1 | 95.3 | 534 | 19178 | 20824 | 5160 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | --n-cpu-moe 17 --moe-cache-mib 3840 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 83.5 | 78.0 | 68.7 | 103.7 | 408 | 19189 | 20807 | 7240 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | -ub 512 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 66.3 | 56.0 | 59.0 | 83.9 | 845 | 18863 | 20868 | 5188 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | -ub 1024 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 71.2 | 63.1 | 59.5 | 91.0 | 1217 | 18852 | 20875 | 5240 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| qwen4-35b-ud-iq4_xs | -ub 2048 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 | 81.3 | 73.6 | 67.1 | 103.2 | 1615 | 19310 | 20995 | 5350 MiB of GPU memory is in normal RAM, which may just be the layers moved there on purpose |
| inkling-2-mini-ud-iq4_xs | (baseline) | 55.7 | 55.5 | 55.8 | 55.8 | 767 | 17869 | 15952 | - |
| inkling-2-mini-ud-iq4_xs | -ub 512 | 55.3 | 54.7 | 55.8 | 55.5 | 1002 | 18144 | 16151 | - |
| inkling-2-mini-ud-iq4_xs | -ub 1024 | 55.0 | 55.3 | 55.1 | 54.7 | 1081 | 18738 | 16552 | 870 MiB of GPU memory is in normal RAM: this setup probably doesn't fit the card, so its speeds can't be trusted |
| inkling-2-mini-ud-iq4_xs | -ub 2048 | 53.7 | 53.7 | 53.7 | 53.7 | 1086 | 19946 | 17269 | 1680 MiB of GPU memory is in normal RAM: this setup probably doesn't fit the card, so its speeds can't be trusted |
| inkling-2-mini-ud-iq4_xs | -ub 1024 -ctk q4_0 -ctv q4_0 | 54.6 | 55.0 | 54.9 | 54.0 | 1077 | 17634 | 16433 | 870 MiB of GPU memory is in normal RAM: this setup probably doesn't fit the card, so its speeds can't be trusted |
