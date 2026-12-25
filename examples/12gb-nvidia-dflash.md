# Faster drafting on a 12 GB card: DFlash2 against MTP

Machine: Linux, NVIDIA RTX 3060 12 GB (driver 620.85.02) with the monitor on integrated graphics, 16 CPU threads, 32 GB RAM. Tested on 2026-12-24 with Qwen4 35B IQ1_M, the model tuned in [`12gb-nvidia.md`](12gb-nvidia.md), at a 131,072-token context. Speeds are in tokens per second, memory in MiB.

## Summary

DFlash2 with 3 guesses beat the tuned MTP setup on every one of these test jobs, with about the same GPU memory. **In an agent job on real files the gain was smaller: 10% less time in total, with writing 4% faster and reading 19% faster.** See [the agent job](#the-same-agent-job-on-four-setups).

| | MTP (starting point) | DFlash2 | Change |
| --- | --- | --- | --- |
| New code, 10K chat | 81 | 101 | +24% |
| Planning, 10K chat | 83 | 90 | +8% |
| Rewriting, 10K chat | 121 | 150 | +24% |
| Reading, 10K chat | 1,394 | 1,649 | +18% |
| New code, 118K chat | 69 | 85 | +24% |
| Planning, 118K chat | 70 | 76 | +10% |
| Rewriting, 118K chat | 103 | 129 | +25% |
| Reading, 118K chat | 1,270 | 1,520 | +20% |
| GPU memory, 118K chat | 11,269 | 11,341 | |

- **Reading a 118,000-token chat took 78 seconds instead of 93.** Both setups found all three hidden codes in it.
- **Pictures work the same with both.** Each copied three lines of plain text from a picture correctly 6 out of 6 times. Both struggled with a short text in an ornate script font: MTP got it exactly right 1 time in 6, DFlash2 2 in 12. The MTP version was run on the processor for this check, without drafting.
- **Real text reads about 16% slower than the test notes,** and real use has a lot of reading. See [real use](#real-use). MTP read slower on real files too.
- **Part of the gain isn't DFlash2.** MTP on the newer llama.cpp with probabilistic draft sampling is close on code (95) and ahead on planning (94). DFlash2's own advantage is rewriting (150 against 123) and reading. In the agent job, that MTP setup wrote faster than DFlash2 (99 against 92) and finished in nearly the same time (142 against 139 seconds).
- **Adding `ngram-mod` made small file edits about 29% faster** and changed nothing else in the tests. It made no clear difference in the agent job or in real use. See [the hill climb](#follow-up-a-hill-climb-for-one-chat).
- **The usual 7 guesses were too many here.** They slowed down new code and planning.
- **Not tested:** answer quality, whether agent jobs are solved as well (only their speed), several chats at once with DFlash2, and hours of continuous use.

## Settings

Shared by every setup:

```
-ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -no-kvu -b 2048 -ub 1024 --jinja --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --moe-cache-mib 1024 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32 -np 1 -c 131072
```

The model's image file was loaded too, but kept in RAM (`--mmproj`, `--no-mmproj-offload`, `--image-max-tokens 1024`).

Starting point, llama.cpp b13171:

```
--n-cpu-moe 15 --spec-type draft-mtp --spec-draft-n-max 2
```

Best DFlash2 setup from this comparison, llama.cpp b13689 (the hill climb later [added to it](#the-final-setup-in-full)):

```
--n-cpu-moe 12 --spec-type draft-dflash2 --spec-draft-model dflash-Qwen4-35B-A3B-Q4_K_M-attn_input.gguf -ngld 99 --spec-draft-n-max 3 --spec-draft-sampling probabilistic
```

For mostly rewriting files, `--spec-draft-n-max 7 --spec-draft-p-min 0.5` in place of the last two options reached 187 on rewriting, but planning fell to 78.

## What you need for DFlash2

1. **A llama.cpp with the fix for this model.** The fix is [pull request 33695](https://github.com/ggml-org/llama.cpp/pull/33695), merged on 2026-12-16. b13171 lists the option but doesn't have the fix. b13689 has it.
2. **The draft model:** `MTP/dflash-Qwen4-35B-A3B-Q4_K_M.gguf` (240 MB) from [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF). It is a conversion of [RadixArk/Qwen4-35B-A3B-Dflash2](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2).
3. **One extra setting inside that file:** `dflash.target_feature_tap = attn_input`. The fix only turns on when the draft file has it, and Unsloth's file didn't on 2026-12-24. The script at the end of this page makes a copy that does. Only the copy was tested, so there is no measurement of the file without it.

## How it was tested

Each setup started a server on an otherwise empty card, sent about 10,000 tokens of notes, and ran the kit's three `tune` jobs of up to 700 tokens each: new code, planning and rewriting. Answers are random at temperature 1.0, so single runs vary, most of all on new code. The finalists were therefore repeated: four runs per job over two server starts, with the order reversed the second time.

### Repeated runs

| Setup | New code | Planning | Rewriting | Reading | GPU memory |
| --- | --- | --- | --- | --- | --- |
| Starting point: b13171, MTP, 15 layers | 81 | 83 | 121 | 1,394 | 11,263 |
| b13689, MTP, probabilistic, 14 layers | 95 | 94 | 123 | 1,493 | 11,491 |
| **b13689, DFlash2, 3 guesses, probabilistic, 12 layers** | 101 | 90 | 150 | 1,649 | 11,275 |
| b13689, DFlash2, 4 guesses, probabilistic, 12 layers | 89 | 86 | 166 | 1,664 | 11,275 |
| b13689, DFlash2, 5 guesses, probabilistic, cutoff 0.4, 12 layers | 85 | 79 | 144 | 1,663 | 11,293 |
| b13689, DFlash2, 7 guesses, cutoff 0.5, 12 layers | 90 | 78 | 187 | 1,640 | 11,297 |
| b13689, DFlash2, 7 guesses, cutoff 0.7, 12 layers | 84 | 78 | 187 | 1,639 | 11,299 |

Averages. GPU memory is the highest seen. The rows with 4 and 5 guesses had one server start and two runs per job.

| Setup | Runs per job | New code | Planning | Rewriting |
| --- | --- | --- | --- | --- |
| Starting point: b13171, MTP, 15 layers | 4 | 81.2 (75 to 86) | 83.2 (80 to 85) | 121.2 (118 to 123) |
| b13689, MTP, probabilistic, 14 layers | 4 | 94.7 (90 to 103) | 93.5 (91 to 96) | 123.2 (122 to 124) |
| **b13689, DFlash2, 3 guesses, probabilistic, 12 layers** | 4 | 100.8 (92 to 108) | 89.6 (84 to 95) | 149.8 (148 to 151) |
| b13689, DFlash2, 4 guesses, probabilistic, 12 layers | 2 | 88.8 (85 to 93) | 85.7 (85 to 86) | 165.6 (164 to 167) |
| b13689, DFlash2, 5 guesses, probabilistic, cutoff 0.4, 12 layers | 2 | 85.3 (85 to 86) | 79.0 (74 to 84) | 143.9 (124 to 164) |
| b13689, DFlash2, 7 guesses, cutoff 0.5, 12 layers | 4 | 89.6 (88 to 93) | 78.0 (76 to 80) | 187.1 (172 to 196) |
| b13689, DFlash2, 7 guesses, cutoff 0.7, 12 layers | 4 | 84.4 (76 to 92) | 78.2 (77 to 80) | 187.4 (175 to 198) |

Average, with the lowest and highest run.

### A nearly full chat

118,056 tokens with three hidden codes, then the same three jobs twice each.

| Setup | New code | Planning | Rewriting | Reading | GPU memory |
| --- | --- | --- | --- | --- | --- |
| Starting point: b13171, MTP, 15 layers | 69 | 70 | 103 | 1,270 | 11,269 |
| **b13689, DFlash2, 3 guesses, probabilistic, 12 layers** | 85 | 76 | 129 | 1,520 | 11,341 |

### Single runs that led there

One run each, all on b13689 except the first row, so differences of a few tokens per second mean little.

| Setup | New code | Planning | Rewriting | Reading | GPU memory |
| --- | --- | --- | --- | --- | --- |
| b13171, MTP, 2 guesses, 15 layers | 86 | 80 | 120 | 1,385 | 11,245 |
| MTP, 2 guesses, 15 layers | 81 | 81 | 122 | 1,417 | 11,011 |
| MTP, 2 guesses, probabilistic, 14 layers | 89 | 94 | 120 | 1,463 | 11,473 |
| MTP, 2 guesses, plus `ngram-mod`, 14 layers | 90 | 84 | 124 | 1,477 | 11,473 |
| DFlash2, 7 guesses, 15 layers | 63 | 62 | 170 | 1,543 | 10,607 |
| DFlash2, 7 guesses, 12 layers | 73 | 68 | 152 | 1,611 | 11,283 |
| DFlash2, 3 guesses, 15 layers | 88 | 79 | 142 | 1,566 | 10,599 |
| DFlash2, 3 guesses, 12 layers | 84 | 79 | 144 | 1,628 | 11,275 |
| DFlash2, 3 guesses, probabilistic, 12 layers | 104 | 83 | 140 | 1,637 | 11,289 |
| DFlash2, 7 guesses, cutoff 0.3, 12 layers | 68 | 64 | 181 | 1,662 | 11,299 |
| DFlash2, 7 guesses, cutoff 0.5, 12 layers | 89 | 77 | 180 | 1,633 | 11,297 |
| DFlash2, 7 guesses, cutoff 0.7, 12 layers | 84 | 79 | 183 | 1,659 | 11,297 |
| DFlash2, 7 guesses, cutoff 0.3, probabilistic, 12 layers | 74 | 76 | 184 | 1,632 | 11,297 |
| DFlash2, 7 guesses, cutoff 0.5, probabilistic, 12 layers | 85 | 75 | 172 | 1,671 | 11,297 |

"Layers" is `--n-cpu-moe`, "guesses" is `--spec-draft-n-max`, "cutoff" is `--spec-draft-p-min`, and "probabilistic" is `--spec-draft-sampling probabilistic`.

What these show:

- **The newer llama.cpp alone changed little.** With the same MTP settings, both versions wrote at about the same speed.
- **At 7 guesses, most were wasted.** Only 19% were accepted on new code and planning, against 81% on rewriting (15 layers). A cutoff of 0.5 drops the guesses the draft model is unsure of. It brought new code back up from 73 to 89.
- **DFlash2 needs less GPU memory than MTP.** With 15 layers in RAM it used 412 MiB less. With only 12 it used 11,275 MiB, about as much as the starting point. Having those three layers on the card made reading slightly faster with 3 guesses, but didn't clearly speed up writing.

## Follow-up: a hill climb for one chat

Starting from the best DFlash2 setup, a script changed one setting at a time (or two that share memory) and kept a change only if writing got at least 1.5% faster over five rounds, or reading at least 5% faster with writing level. It tried 30 changes.

**Only one change mattered: adding `ngram-mod`, which drafts from text already in the chat.** It helps when the model prints a file again with a small change, and does nothing otherwise. The final setup differs from the starting one by:

```
-t 7 --n-cpu-moe 14 --moe-cache-mib 1474 --spec-type ngram-mod,draft-dflash2
```

The final check started each setup twice, in the order A B C C B A, and never repeated a question within one start. Averages of four runs per job:

| Job | A: DFlash2 as above | B: new layers, cache and threads | C: B with `ngram-mod` |
| --- | --- | --- | --- |
| New code | 97.0 | 97.8 | 97.0 |
| Planning | 90.8 | 91.7 | 90.8 |
| Rewriting with type hints | 138.7 | 139.6 | 138.7 |
| Small edit, whole file printed again | 125.5 | 127.1 | 162.0 |
| Reading | 1,635 | 1,631 | 1,625 |
| Small edit, 118K chat (one run) | 91 | not run | 106 |
| GPU memory, 118K chat | 11,355 | not run | 11,409 |

The four small edits were 5% to 74% faster with C than with A.

### Every try

| Changed from the start | Average | New code | Planning | Rewriting | Reading | GPU MiB | Rounds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| (start) | 102.8 | 91.0 | 82.5 | 144.9 | 1,685 | 11,350 | 5 |
| CPU share 0.25 | 100.6 | 90.9 | 80.9 | 138.4 | 1,665 | 11,273 | 2 |
| CPU share 0.5 | 99.5 | 86.4 | 82.5 | 138.4 | 1,649 | 11,273 | 2 |
| load mode none | 103.2 | 91.4 | 81.5 | 147.4 | 1,667 | 11,279 | 5 |
| layers in RAM 10, cache 574 | 103.9 | 91.7 | 83.6 | 146.5 | 1,661 | 11,271 | 5 |
| layers in RAM 14, cache 1474 | 105.2 | 93.0 | 84.7 | 147.7 | 1,678 | 11,315 | 5 |
| layers in RAM 16, cache 1924 | 104.7 | 92.4 | 84.6 | 146.9 | 1,661 | 11,305 | 5 |
| layers in RAM 13, cache 1249 | 105.3 | 93.1 | 84.7 | 148.2 | 1,680 | 11,305 | 5 |
| layers in RAM 15, cache 1699 | 105.8 | 93.4 | 85.2 | 148.8 | 1,689 | 11,291 | 5 |
| layers in RAM 14, cache 1602 | 106.9 | 94.5 | 86.0 | 150.2 | 1,694 | 11,443 | 5 |
| layers in RAM 14, cache 1474, threads 6 | 106.6 | 94.2 | 85.8 | 149.9 | 1,701 | 11,315 | 5 |
| layers in RAM 14, cache 1474, threads 7 | 107.2 | 94.9 | 86.2 | 150.6 | 1,696 | 11,315 | 5 |
| guesses 4, layers in RAM 14, cache 1474, threads 7 | 107.0 | 89.5 | 85.2 | 160.7 | 1,708 | 11,317 | 5 |
| guesses 2, layers in RAM 14, cache 1474, threads 7 | 102.1 | 92.3 | 90.2 | 128.0 | 1,713 | 11,315 | 2 |
| cutoff 0.2, layers in RAM 14, cache 1474, threads 7 | 103.1 | 84.3 | 85.3 | 152.1 | 1,699 | 11,313 | 2 |
| cutoff 0.4, layers in RAM 14, cache 1474, threads 7 | 101.8 | 84.9 | 84.2 | 147.8 | 1,694 | 11,313 | 2 |
| guesses 4, cutoff 0.3, layers in RAM 14, cache 1474, threads 7 | 101.0 | 82.8 | 81.2 | 153.4 | 1,695 | 11,315 | 2 |
| guesses 5, cutoff 0.5, sampling greedy, layers in RAM 14, cache 1474, threads 7 | 101.0 | 79.8 | 78.4 | 164.7 | 1,698 | 11,317 | 2 |
| drafting MTP, guesses 2, layers in RAM 16, cache 1474, threads 7 | 102.3 | 97.0 | 89.1 | 123.9 | 1,518 | 11,249 | 2 |
| drafting MTP, layers in RAM 16, cache 1474, threads 7 | 102.4 | 90.6 | 86.5 | 137.1 | 1,520 | 11,231 | 2 |
| ngram-mod on, layers in RAM 14, cache 1474, threads 7 | - | 93.6 | 87.1 | 151.8 * | 1,697 | 11,345 | 5 |
| ngram-mod on, layers in RAM 15, cache 1474, `-ub` 1536, threads 7 | - | 89.0 | 90.8 | 145.6 * | 1,655 | 11,485 | 2 |
| ngram-mod on, layers in RAM 17, cache 1474, `-ub` 2048, threads 7 | - | 89.3 | 84.3 | 147.4 * | 1,851 | 11,287 | 2 |
| ngram-mod on, layers in RAM 14, cache 1474, `-ub` 512, threads 7 | - | 87.0 | 80.6 | 145.1 * | 1,360 | 11,137 | 2 |
| ngram-mod on, layers in RAM 14, cache 1474, threads 7, polling 100 | - | 94.1 | 87.6 | 150.9 * | 1,701 | 11,345 | 5 |
| ngram-mod on, layers in RAM 14, cache 1474, threads 7, polling 0 | - | 95.6 | 86.1 | 149.4 * | 1,676 | 11,345 | 2 |
| ngram-mod on, layers in RAM 14, cache 1474, threads 7, draft cache type f16 | - | 93.4 | 84.0 | 152.3 * | 1,711 | 11,329 | 2 |
| ngram-mod on, layers in RAM 14, cache 1474, threads 7, CPU share 0.25 | - | 92.8 | 83.4 | 138.5 * | 1,703 | 11,315 | 2 |
| ngram-mod on, layers in RAM 14, cache 1474, threads 7, CPU share 0.5 | - | 90.6 | 85.4 | 148.0 * | 1,699 | 11,329 | 2 |
| ngram-mod on, layers in RAM 14, cache 1474, threads 7, load mode none | - | 96.0 | 86.3 | 150.5 * | 1,663 | 11,333 | 2 |
| ngram-mod on, threads 7 | - | 93.6 | 87.3 | 151.5 * | 1,697 | 11,319 | 5 |

\* First round only. The script asked the same questions every round, and `ngram-mod` remembers earlier answers, so later rewriting rounds ran at up to 297 tokens/s by copying the server's own reply. This also means the tries after `ngram-mod` was added had to beat an inflated score, so a small gain among them could have been missed.

- **Speeds crept up during the climb whatever was changed.** The layer, cache and thread changes looked 4.3% faster there, but only about 1% in the final check. Repeat the starting setup at the end of a climb before believing small gains.
- **`-ub 2048` with 17 layers in RAM is a trade.** It read about 9% faster and wrote about 5% slower.

### The final setup, in full

llama.cpp b13689, with the model and image file as above:

```
-ngl 99 -fit off -fa on -ctk q8_0 -ctv q8_0 -np 1 -c 131072 -no-kvu -b 2048 -ub 1024 --jinja --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 -t 7 --n-cpu-moe 14 --moe-cache-mib 1474 --spec-type ngram-mod,draft-dflash2 --spec-draft-n-max 3 --spec-draft-sampling probabilistic --spec-draft-model dflash-Qwen4-35B-A3B-Q4_K_M-attn_input.gguf -ngld 99 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32
```

### On the everyday server

This setup then replaced the MTP one on the computer's everyday server. One run each, right after the switch:

| Job | Writing | Reading |
| --- | --- | --- |
| New code, 10K chat | 97 | 1,709 |
| Small edit, 907 tokens, 10K chat | 157 | 1,420 |
| Small edit, 584 tokens, 10K chat | 185 | 1,212 |
| Short answer, 108K chat | 88 | 1,511 |

- **The edits were clean.** All 58 and all 46 non-empty lines of the two original files were still there.
- **A tool call worked,** with valid arguments and a correct answer from the result. Three lines of text in a picture were copied correctly.
- **Memory:** the highest GPU use was 11,479 MiB, with 452 MiB left. That's about 70 MiB more than in the 118K test above, so leave some room when tuning close to the limit.
- **Reading looks slower in the edits** because the notes were already loaded, so only 758 to 1,717 new tokens were read, and short reads are slower per token.

### Real use

The first 40 requests from an agent app on this server, over 13 minutes, with chats of up to 87,520 tokens:

| | Requests | Writing | Reading | Written tokens per second, reading time included |
| --- | --- | --- | --- | --- |
| Answers under 300 tokens | 21 | 87 | 1,280 | 20 |
| Answers of 300 tokens or more | 19 | 91 | 1,237 | 78 |
| All | 40 | 91 | 1,263 | 66 |

- **Writing was close to the planning test (91) and a little under new code (97).** Single requests ranged from 68 to 124.
- **Nothing reached the speeds of the rewriting and small edit tests.** No answer of 100 tokens or more was written faster than 105, so `ngram-mod` made no visible difference here.
- **Reading was slower than in the tests:** 1,319 for reads of more than 4,000 tokens, against 1,625. It took 138 of the 500 seconds the server worked.

The test notes are one sentence pattern repeated with different numbers. To see if that matters, the same server read 10,027 new tokens of each of these, in the order notes, code, documents, documents, code, notes:

| Text | First | Second |
| --- | --- | --- |
| The kit's test notes | 1,664 | 1,661 |
| Python source code | 1,392 | 1,380 |
| This kit's own documents | 1,412 | 1,404 |

So the reading speeds measured with the test notes, which is most of this page, are too high for real text, which read 15 to 17% slower. A likely reason is that varied text uses more different experts, so more of them have to be copied from RAM. About twice as much data went to the card with the code as with the notes, but not clearly more with the documents, so that isn't settled.

### The same agent job on four setups

The tests above are short jobs on repetitive notes. To see what's left of the gain in longer work, one job was recorded on the everyday server and then replayed on each setup. It has 7 tasks on this kit's own files (explain, write tests, find weaknesses, write a guide, add an option, sum up) in 22 steps, and the chat grows to 81,584 tokens. At every step each setup got exactly the same chat and wrote its own next answer of up to 500 tokens.

| Setup | Writing (each run) | Reading | Guesses accepted | Whole job |
| --- | --- | --- | --- | --- |
| Starting point: b13171, MTP | 88.6 (89.8, 87.6) | 1,089 | 63% | 154 s |
| b13689, MTP, probabilistic | 99.2 (99.0, 99.4) | 1,134 | 73% | 142 s |
| b13689, MTP, probabilistic, `ngram-mod` | 96.5 (97.3, 95.6) | 1,136 | 62% | 143 s |
| **b13689, DFlash2, `ngram-mod` (the final setup)** | 92.0 (91.5, 92.6) | 1,295 | 44% | 139 s |

Two runs each. The first, second and fourth rows ran in mirrored order; the third was added afterwards. Reading counts the steps that read 4,000 tokens or more. Answers differ in length, so "whole job" is worked out for the same amount of writing and reading on every setup, from the speeds at each step.

- **Against the starting point, the final setup took 10% less time.** Most of that is reading, which was 19% faster. Over the long answers, writing was about 8% faster (95% range 2 to 18%), far from the 24% in the new code test.
- **Against MTP on the same llama.cpp, it's close to a tie:** 139 against 142 seconds. DFlash2 read 14% faster, MTP wrote 8% faster. Over the long answers alone, the difference in writing wasn't clear.
- **DFlash2 was far ahead in one step,** where the model wrote out a file again right after writing it: 173 against 107 to 114 for the MTP setups. Without that step it wrote at 89, about the same as the starting point (87).
- **`ngram-mod` didn't clearly change MTP:** 2% slower over the long answers, with a range from 7% slower to 3% faster.

For a chat that reads a lot or prints files again, DFlash2 is the better choice. For mostly new text, MTP on b13689 with `--spec-draft-sampling probabilistic` is as good and needs no extra draft file.

## Before that: reading faster with MTP

Earlier the same day, the starting point itself changed from 12 layers with `-ub 256` to 15 layers with `-ub 1024`. A bigger `-ub` reads the prompt in larger pieces but needs more GPU memory, so more layers had to move to RAM. All on b13171 with MTP and 2 guesses, one run per row:

| Layers | `-ub` | New code | Planning | Rewriting | Reading | GPU memory |
| --- | --- | --- | --- | --- | --- | --- |
| 12 | 256 | 91 | 91 | 116 | 846 | 11,815 |
| 12 | 256 | 80 | 83 | 126 | 865 | 11,815 |
| 14 | 1024 | 78 | 83 | 124 | 1,411 | 11,609 |
| 15 | 256 | 79 | 83 | 120 | 844 | 11,175 |
| 15 | 512 | 80 | 83 | 117 | 1,117 | 11,239 |
| 15 | 1024 | 83 | 87 | 122 | 1,382 | 11,395 |
| 15 | 1024 | 83 | 83 | 123 | 1,383 | 11,395 |
| 15 | 2048 | - | - | - | - | out of memory |

With a 121,768-token chat, reading rose from 809 to 1,275 and the wait fell from 151 to 96 seconds. The short answer that followed was written at 84 instead of 95.

## Adding the missing setting to the draft file

Save this as `add_tap.py` and run `python3 add_tap.py dflash-Qwen4-35B-A3B-Q4_K_M.gguf dflash-Qwen4-35B-A3B-Q4_K_M-attn_input.gguf`. It writes a new file, leaves the original alone, and checks that the model data is identical.

```python
"""Copy a GGUF, adding dflash.target_feature_tap = attn_input. Tensor data is copied unchanged."""
import hashlib, os, struct, sys
SZ = {0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
KEY, VAL = b"dflash.target_feature_tap", b"attn_input"
def layout(b):
    u32 = lambda p: struct.unpack_from("<I", b, p)[0]; u64 = lambda p: struct.unpack_from("<Q", b, p)[0]
    assert b[:4] == b"GGUF" and u32(4) == 3
    nt, nk, p, keys, align = u64(8), u64(16), 24, {}, 32
    def skip(t, p):
        if t == 8: return p + 8 + u64(p)
        if t == 9:
            et, n = u32(p), u64(p + 4); p += 12
            if et in SZ: return p + SZ[et] * n
            for _ in range(n): p = skip(et, p)
            return p
        return p + SZ[t]
    for _ in range(nk):
        n = u64(p); k = b[p+8:p+8+n]; p += 8 + n; t = u32(p); v = p + 4; p = skip(t, v)
        keys[k] = b[v+8:p] if t == 8 else None
        if k == b"general.alignment": align = u32(v)
    kv_end = p; ti = []
    for _ in range(nt):
        n = u64(p); name = b[p+8:p+8+n]; p += 8 + n; nd = u32(p); p += 4 + 8 * nd + 4; ti.append((name, u64(p))); p += 8
    return nt, nk, keys, kv_end, p, (p + align - 1) // align * align, align, ti
src, dst = sys.argv[1:3]
b = open(src, "rb").read(); nt, nk, keys, kv_end, ti_end, data, align, ti = layout(b)
assert KEY not in keys, "marker already there"
new = struct.pack("<Q", len(KEY)) + KEY + struct.pack("<IQ", 8, len(VAL)) + VAL
head = b[:16] + struct.pack("<Q", nk + 1) + b[24:kv_end] + new + b[kv_end:ti_end]
head += b"\0" * (-len(head) % align)
with open(dst, "xb") as f: f.write(head); f.write(b[data:])
c = open(dst, "rb").read(); nt2, nk2, keys2, _, _, data2, _, ti2 = layout(c)
assert keys2[KEY] == VAL and nt2 == nt and nk2 == nk + 1 and ti2 == ti and {k: v for k, v in keys2.items() if k != KEY} == keys
assert hashlib.sha256(b[data:]).digest() == hashlib.sha256(c[data2:]).digest()
print(f"ok: {nt} tensors unchanged, settings {nk} -> {nk2}, {keys2[KEY].decode()}, {os.path.getsize(dst)} bytes")
```
