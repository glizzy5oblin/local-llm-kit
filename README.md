# Local LLM Kit

Find the best local AI model for **your** computer by testing several on it, then tune the winner.

Which model runs best depends on your graphics card, memory and settings together, so you can't look it up. This kit works it out: it checks your hardware, picks models that should fit, tries them, runs the same tests on each one and recommends the best.

## Quick start

You need Python 3.10 or newer, with no extra packages.

```
git clone https://github.com/glizzy5oblin/local-llm-kit.git
cd local-llm-kit
python3 start.py
```

It shows what it found and which models it wants to try, and asks before downloading anything. To see the plan without starting, use `python3 start.py --plan`.

When it finishes, it also writes `bench/results/FULL-REPORT.md`. This has the hardware, the llama.cpp build, why the winner won, every tuning setup tried and whether it was kept, the results before and after tuning, the failures, and every table from `REPORT.md`. Folders under your home folder, the computer's name, network addresses and keys are left out. To write it again from the results so far, for example after testing an abliterated version as in step 7 of PROMPT.md, run `python3 start.py --report`. start.py doesn't do that optional step itself.

**Or use a coding agent.** Start one that can run terminal commands in that folder and tell it: *Read PROMPT.md and follow it.* It can also run the winner as a service and connect your AI app.

**Set aside plenty of time and disk space.** Models are often 5 to 25 GB each, and testing takes from a few hours to a day. A shorter list is quicker.

## How it picks models

1. **Checks your computer:** graphics card and free GPU memory, RAM, processor and disk space.
2. **Picks up to four models** from `bench/models.json`, using file sizes read live from Hugging Face. It aims for the longest chat that still leaves a choice, different model families, and two compression levels of the most promising model.
3. **Downloads llama.cpp** for your hardware, then the models, and verifies every checksum. If one llama.cpp build doesn't work, it tries the next suitable one.
4. **Tries each model** with a long message and a tool call. If one runs out of memory, it moves more of the model to RAM, then tries a smaller version, then another model. Models that are too slow are set aside.
5. **Tests the ones that work** and picks the best. If two are close, it repeats their agent and quality tests, and takes the faster one if they are still close.
6. **Tunes the best one.** It tries bigger reading steps, moving experts to RAM with a cache on the card, and drafting (MTP), skipping what the model or computer can't use. Each step builds on the best settings so far.
7. **Checks the tuned settings with every test.** If they crash, miss codes or lower the quality, it tries other settings or keeps the untuned model. Then it shows the speeds before and after, and the command to run the model.

| Option | What it does |
| --- | --- |
| `--plan` | Only show the hardware and the plan |
| `--count 6` | Test more or fewer models than four |
| `--try-only` | Download and try the models, but skip the long tests |
| `--no-tune` | Stop after comparing the models |
| `--gpu-memory 12` | Set the usable GPU memory in GB if it's detected wrongly; `0` uses the CPU |
| `--folder PATH` | Where models and engines go (default `~/local-llm`) |
| `--server PATH` | Use your own llama-server |
| `--new` | Choose models again instead of continuing |

The model list will age. To add a model, copy an entry in `bench/models.json`; the notes at the top explain the fields.

## What gets tested

| Test | What it does | What it tells you |
| --- | --- | --- |
| `long` | Fills one chat to 93% at 32K, 64K, 96K and 128K tokens, then asks for three codes hidden in the text | The longest chat that really works, its speed and memory use |
| `lanes` | Runs 4 to 24 chats at once, short and nearly full | How well the computer copes when shared |
| `agent` | Fixes a bug, then reads 12 long files and reports a code from each | Whether the model can finish a real job with a long memory |
| `quality` | 54 tasks: coding, tool use, reasoning, instructions and a long document | How good the answers are |
| `tune` | Compares speed settings on the winning model | Which settings are worth using |

Results go into one report, `bench/results/REPORT.md`. `start.py` adds a full report next to it, `FULL-REPORT.md`.

## Example: five models on a 12 GB card

Measured on an RTX 3060 12 GB with 32 GB of RAM and 16 CPU threads, all with this version of the kit (llama.cpp b13171), before tuning. Two of the models moved part of themselves to RAM to fit (`--n-cpu-moe`). Writing and GPU memory are at the longest chat that passed.

| Model | Longest chat that passed | Agent: files right, time | Quality | Writing | GPU memory |
| --- | --- | --- | --- | --- | --- |
| **Qwen4 35B IQ1_M** | 128K | 12 of 12, 107 s | 48/54 | 64.0 tokens/s | 11.6 GB |
| Qwen4 35B IQ2_XXS | 128K | 12 of 12, 113 s | 49/54 | 53.2 tokens/s | 11.2 GB |
| Qwen4 35B IQ1_S | 128K | 12 of 12, 95 s | 43/54 | 65.3 tokens/s | 10.6 GB |
| Inkling 2 Mini IQ2_XXS | 128K | 12 of 12, 345 s | 48/54 | 31.9 tokens/s | 10.8 GB |
| Gemma 4 26B Q4_K_XL | 128K | 5 of 12, 183 s | 43/54 | 28.4 tokens/s | 11.2 GB |

The kit picked IQ2_XXS, one quality point ahead, but one point is within the variation between runs. IQ1_M is the one tuned below: it wrote 20% faster, fit on the card without moving any of itself to RAM, and won an earlier comparison of eight models. More compression isn't free: IQ1_S wrote fastest but solved only 2 of 10 coding tasks, against 6 for the other two.

### The winner, before and after tuning

Qwen4 35B IQ1_M on the same computer, measured with this version of the kit (llama.cpp b13171):

| | Untuned | Tuned |
| --- | --- | --- |
| Writing, 32K chat | 72.5 tokens/s | 108.0 tokens/s |
| Writing, 128K chat | 64.7 tokens/s | 83.5 tokens/s |
| Reading, 128K chat | 1,063 tokens/s | 816 tokens/s |
| Wait to open a full 128K chat | 1 min 55 s | 2 min 29 s |
| Agent job | 12 of 12 in 98 s | 12 of 12 in 116 s |
| Quality | 48/54 | 49/54 |
| Four short chats at once, all together | 149.8 tokens/s | 124.2 tokens/s |
| GPU memory, 128K chat | 11,858 MiB | 11,642 MiB |
| RAM, 128K chat | 1.6 GB | 11.2 GB, mostly reclaimable file cache |

Tuning made one chat write 29 to 49% faster without hurting the answers. The cost is slower reading, so the agent job, which is mostly reading, took slightly longer. It was also slower with several chats at once. It suits one chat that writes a lot.

The settings were `--n-cpu-moe 12 --moe-cache-mib 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32`. They move part of the model to RAM, keep its busiest parts cached on the card, and use the space to draft two tokens ahead.

Each test ran once, and results vary between runs. One quality answer was re-marked after a mistake in the check was fixed, using the same rule for both. The full set of tests took 69 minutes for the two versions.

The full results, including all 23 setups that were tried and the earlier comparison of eight models, are in [`examples/12gb-nvidia.md`](examples/12gb-nvidia.md).

### What `start.py` found by itself

The tuning above was run separately, before `start.py` could tune. Later, `start.py` did the whole job on the same computer (llama.cpp b13368). It compared four models, and the two versions of Qwen4 35B were close, so it repeated their agent and quality tests. IQ1_M wasn't clearly faster overall, so it kept IQ2_XXS and tuned it:

| | Untuned | Tuned |
| --- | --- | --- |
| Writing, 128K chat | 53.1 tokens/s | 86.5 tokens/s |
| Reading, 128K chat | 988 tokens/s | 1,231 tokens/s |
| Agent job | 12 of 12 in 116 s | 12 of 12 in 86 s |
| Quality | 50.5/54 | 51/54 |
| GPU memory, 128K chat | 11,402 MiB | 11,599 MiB |

The untuned agent and quality results are averages of two runs. This time reading got faster too, so the agent job took 26% less time. The settings it added were `-ub 1024 --n-cpu-moe 24 --moe-cache-mib 2560 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32`.

### Even faster with a separate draft model

Later still, on the same computer, IQ1_M was tried with DFlash2, a small extra model that drafts ahead in place of the model's own MTP layer. It needs a newer llama.cpp (b13689) and one setting added to the draft file. Averages of four runs per job, on top of about 10,000 tokens of notes:

| | MTP (b13171) | DFlash2 (b13689) |
| --- | --- | --- |
| Writing new code | 81 tokens/s | 101 tokens/s |
| Planning | 83 tokens/s | 90 tokens/s |
| Rewriting a file | 121 tokens/s | 150 tokens/s |
| Reading | 1,394 tokens/s | 1,649 tokens/s |

Those are short jobs on repetitive notes. In a 22-step agent job on real files, the gain was smaller:

| | MTP (b13171) | MTP (b13689) | DFlash2 with `ngram-mod` (b13689) |
| --- | --- | --- | --- |
| Writing | 88.6 tokens/s | 99.2 tokens/s | 92.0 tokens/s |
| Reading | 1,089 tokens/s | 1,134 tokens/s | 1,295 tokens/s |
| Whole job | 154 s | 142 s | 139 s |

So DFlash2 took 10% less time than the older MTP setup, but only about 2% less than MTP on the same llama.cpp with a sampling option that helps both. It's the better choice for reading a lot and for printing files again. `ngram-mod`, which reuses text already in the chat, made small file edits about 29% faster in a test (126 to 162 tokens/s), but made no clear difference in real use. Quality wasn't tested. The settings, all the runs and how to prepare the draft file are in [`examples/12gb-nvidia-dflash.md`](examples/12gb-nvidia-dflash.md).

## Example: eight models on an 8 GB card

Measured on a different computer with an 8 GB NVIDIA card and 16 CPU threads, all with this version of the kit, before tuning. Every model moved part of itself to RAM to fit (`--n-cpu-moe` or `--n-cpu-ffn`). Writing and GPU memory are at the longest chat that passed.

| Model | Longest chat that passed | Agent: files right, time | Quality | Writing | GPU memory |
| --- | --- | --- | --- | --- | --- |
| **Qwen4 35B IQ1_M** | 128K | 12 of 12, 213 s | 49/54 | 44.4 tokens/s | 7.2 GB |
| Qwen4 35B IQ2_XXS | 128K | 12 of 12, 238 s | 46/54 | 40.9 tokens/s | 7.3 GB |
| Inkling 2 Mini Q2_K_XL | 128K | 12 of 12, 529 s | 48/54 | 15.3 tokens/s | 6.9 GB |
| Gemma 4 26B IQ2_M | 128K | 7 of 12, 446 s | 43/54 | 23.4 tokens/s | 6.9 GB |
| gpt-oss 20B MXFP4 | 128K | 0 of 12, 206 s | 40/54 | 13.7 tokens/s | 7.2 GB |
| MiniCPM5 15B Q4_K_M | 128K | 11 of 12, 447 s | not run | 8.6 tokens/s | 7.0 GB |
| Ornith 1.5 9B Q4_K_M | 96K | 12 of 12, 262 s | not run | 14.5 tokens/s | 6.3 GB |
| Granite 4.2 8B Q4_K_M | 32K | out of memory | not run | 11.8 tokens/s | 7.0 GB |

The same model was tuned on the 12 GB card. A small download isn't always the safer choice: Granite 4.2 8B is the smallest file here, but its chats use memory so fast that it couldn't open one longer than 32K.

### The winner, before and after tuning

| | Untuned | Tuned |
| --- | --- | --- |
| Writing, 32K chat | 48.9 tokens/s | 51.2 tokens/s |
| Writing, 128K chat | 44.4 tokens/s | 47.1 tokens/s |
| Reading, 128K chat | 454 tokens/s | 787 tokens/s |
| Wait to open a full 128K chat | 4 min 28 s | 2 min 35 s |
| Agent job | 12 of 12 in 213 s | 12 of 12 in 134 s |
| Quality | 49/54 | 46/54 |
| Four short chats at once, all together | 62.3 tokens/s | 76.4 tokens/s |
| 24 nearly full chats at once, all together | 20.2 tokens/s | 37.2 tokens/s |
| GPU memory, 128K chat | 7,401 MiB | 7,019 MiB |
| RAM, 128K chat | 10.9 GB | 11.0 GB |

The settings were `-ub 1024 --n-cpu-moe 40 --moe-cache-mib 2560`. They read the prompt in bigger pieces, and move the experts of all 40 layers to RAM, with a larger cache for the busiest ones on the card. Every speed went up and GPU memory went down. The quality drop is almost all in coding (6/10 to 4/10). These settings don't change what the model writes, and the untuned model's two quality runs also failed different coding tasks, so it is most likely chance.

**The best settings differed from the 12 GB card's.** Both moved experts to RAM with a cache on the card. There, MTP drafting was part of the winning mix, and reading got slower. Here, drafting sped up rewriting but usually slowed new code and planning, and with the bigger `-ub` it ran out of memory. Tune on your own computer instead of copying either set.

The full results, including all 16 settings that were tried, are in [`examples/8gb-nvidia.md`](examples/8gb-nvidia.md).

## Example: six models on a 16 GB card, on Windows

Measured on an RTX 5080 16 GB that also runs the desktop, with 32 GB of RAM and 16 CPU threads (Windows 10, llama.cpp b13368), before tuning. Writing and GPU memory are at the longest chat that passed. The top three ran the quality test twice.

| Model | Longest chat that passed | Agent: files right, time | Quality | Writing | GPU memory |
| --- | --- | --- | --- | --- | --- |
| **Qwen4 35B Q2_K_XL** | 128K | 12 of 12, 44 s | 50 and 49/54 | 120.2 tokens/s | 14.6 GB |
| Qwen4 35B IQ3_XXS | 128K | 12 of 12, 55 s | 50 and 48/54 | 95.3 tokens/s | 15.3 GB |
| Inkling 2 Mini IQ3_XXS | 128K | 12 of 12, 85 s | 51 and 47/54 | 81.1 tokens/s | 13.9 GB |
| Muse Glimmer 30B IQ3_M | 128K | 12 of 12, 84 s | 48/54 | 41.9 tokens/s | 13.9 GB |
| LFM2.5 24B Q3_K_XL | 96K | 0 of 12, 54 s | 41/54 | 184.4 tokens/s | 12.1 GB |
| Ornith 1.5 9B Q8_0 | 128K | 12 of 12, 40 s | 39/54 | 67.4 tokens/s | 11.2 GB |

The top three tied on quality, so speed decided it.

### The winner, before and after tuning

| | Untuned | Tuned |
| --- | --- | --- |
| Writing, 32K chat | 115.9 tokens/s | 143.6 tokens/s |
| Writing, 128K chat | 120.2 tokens/s | 142.9 tokens/s |
| Reading, 128K chat | 2,684 tokens/s | 3,146 tokens/s |
| Agent job | 12 of 12 in 44 s | 12 of 12 in 34 s |
| Quality, two runs | 50 and 49/54 | 52 and 48/54 |
| Four short 16K chats at once, all together | 214.7 tokens/s | 120.5 tokens/s |
| GPU memory, 128K chat | 14,904 MiB | 14,819 MiB |

The settings were `--n-cpu-moe 12 --moe-cache-mib 1024 -ub 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32`. They suit one long chat: several short chats at once ran at about half the speed.

The full results, including all 41 setups that were tried, are in [`examples/16gb-nvidia.md`](examples/16gb-nvidia.md).

## Example: five models on a 20 GB card, on Windows

Measured on an RTX A4500 20 GB in a Windows 11 cloud PC with 28 GB of RAM and 8 CPU threads (llama.cpp b13267), before tuning. Every model fit on the card at 128K. Writing and GPU memory are at 128K, the longest chat tested, which every model passed.

| Model | Agent: files right, time | Quality, without coding | Writing | GPU memory |
| --- | --- | --- | --- | --- |
| **Qwen3.6 35B IQ3_S** | 12 of 12, 76 s | 40/44 | 43.7 tokens/s | 15.2 GB |
| Qwen3.6 35B IQ4_NL | 12 of 12, 85 s | 37/44 | 44.6 tokens/s | 19.1 GB |
| Qwen3.8 27B GSQ-RCO IQ3_S | 12 of 12, 222 s | 42/44 | 15.0 tokens/s | 16.8 GB |
| Qwen3.5 27B IQ4_XS | 12 of 12, 173 s | 36/38, stopped early | 15.3 tokens/s | 19.3 GB |
| Gemma 4 26B IQ4_NL | 9 of 12, 197 s | not run | 39.8 tokens/s | 15.8 GB |

There was no Docker, so the 10 coding tasks were skipped. Don't compare these quality scores with the other cards' scores out of 54.

### The two best, before and after tuning

| | Qwen3.6 35B, untuned | Qwen3.6 35B, tuned | Qwen3.8 27B, untuned | Qwen3.8 27B, tuned |
| --- | --- | --- | --- | --- |
| Writing, 32K chat | 74.6 tokens/s | 128.4 tokens/s | 24.8 tokens/s | 40.2 tokens/s |
| Writing, 128K chat | 43.7 tokens/s | 79.1 tokens/s | 15.0 tokens/s | 25.6 tokens/s |
| Reading, 128K chat | 1,265 tokens/s | 1,657 tokens/s | 537 tokens/s | 507 tokens/s |
| Agent job | 12 of 12 in 76 s | 12 of 12 in 58 s | 12 of 12 in 222 s | 12 of 12 in 200 s |
| Quality, without coding | 40/44 | 36/44 | 42/44 | 43/44 |
| GPU memory, 128K chat | 15,521 MiB | 17,968 MiB | 17,236 MiB | 18,907 MiB |

The settings for both were `-ub 1024 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32`. They read the prompt in bigger pieces and draft two tokens ahead. The tuned 35B also uses a different file, 15.3 GB instead of 13.7 GB, which includes the layer that drafting needs.

Use the 35B for speed, or the 27B for quality if 26 to 40 tokens/s is enough. The 35B scored lower after tuning, but each version ran once, so the cause isn't known. With 16 or more chats at once, drafting didn't help: the 35B was faster with `-ub 1024` alone, and the 27B was faster untuned.

The full results, including all 15 setups that were tried, are in [`examples/20gb-nvidia.md`](examples/20gb-nvidia.md).

### What `start.py` found by itself

Later, `start.py` did the whole job on another cloud PC with the same card (llama.cpp b13368). It compared four other models, picked Qwen4 35B IQ4_XS and tuned it:

| | Untuned | Tuned |
| --- | --- | --- |
| Writing, 128K chat | 50.3 tokens/s | 68.7 tokens/s |
| Reading, 128K chat | 676 tokens/s | 1,604 tokens/s |
| Agent job | 12 of 12 in 147 s | 12 of 12 in 78 s |
| Quality | 53/54 | 51/54 |
| GPU memory, 128K chat | 19,776 MiB | 19,368 MiB |

The settings it added were `-ub 2048 --n-cpu-moe 12 --moe-cache-mib 1280 --spec-type draft-mtp --spec-draft-n-max 2 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-ubatch 32`. This model is too big for the card, so some of its experts were in RAM even before tuning.

It writes a little slower than the tuned Qwen3.6 35B above (68.7 against 79.1 tokens/s) but did better on quality: 44/44 without the coding tasks in its latest run, against 36/44. The coding tasks ran with no sandbox, because Docker doesn't work on this cloud PC. The full report is in [`examples/20gb-nvidia-start.md`](examples/20gb-nvidia-start.md).

## Run the tests yourself

To choose the models yourself instead of using `start.py`, you need:

- [llama.cpp](https://github.com/ggml-org/llama.cpp) build `b13171` or newer, and one or more models in GGUF format
- For the coding tasks: `bwrap` (bubblewrap) on Linux, or Docker or Podman. Without one, those 10 tasks are skipped (see [Safety](#safety) for running them with no sandbox).

Copy `bench/config.example.json` to `bench/config.json` and fill in the paths to llama-server and your models. Then, from the `bench` folder:

```
python3 bench.py check               # find problems before you start
python3 bench.py all                 # test every model
python3 bench.py tune --models NAME  # compare speed settings for one model
```

If it's interrupted, run the same command again and it carries on where it stopped.

## Hardware support

| System | Status |
| --- | --- |
| Linux with an NVIDIA card | Every test was run here with a 35B model, on 8 GB and 12 GB cards |
| Linux, CPU only | This version's scripts were tried here with a very small model |
| Windows with an NVIDIA card | Every test was run with real models on 16 GB and 20 GB cards. On the 20 GB card, the coding tasks ran with no sandbox. See below. |
| Windows, other hardware | Passes its automatic tests with a fake model, but not yet tried with a real one |
| AMD, Intel, Apple Silicon | Should work with the right llama.cpp build, but not yet tried with a real model |

`start.py` is newer. It has done everything, from picking models to testing the tuned winner, on Linux with an RTX 3060 and on Windows with an RTX A4500. It has also picked, downloaded and tried real models on Linux without a graphics card. Its detection and model choice are also tested with simulated cards from 4 to 96 GB. It hasn't yet been tried with a real AMD or Intel card, or with real models on a Mac.

GPU memory is read automatically on NVIDIA, on AMD under Linux, and on most cards under Windows. Elsewhere, use your system's own tool. Reports from other hardware are welcome as issues: `bench/results/FULL-REPORT.md` is ready to paste once you have read it.

### On Windows

- **NVIDIA cards:** before testing, open NVIDIA Control Panel > Manage 3D settings and set **CUDA - Sysmem Fallback Policy** to **Prefer No Sysmem Fallback**. Otherwise, a model that's too big can spill into normal memory and run very slowly instead of failing. The tests warn you if they notice this.
- **Coding tasks** need Docker Desktop, running and set to Linux containers. Without it, they are skipped. `start.py` tests it once before testing starts, and keeps that answer for the whole run so that every model's quality is out of the same points. If Docker stops partway through, `start.py` stops and asks you to start it again. Without Docker, `--unsafe-local-code` runs them with no sandbox: see [Safety](#safety).
- **Commands:** use `python` or `py` if `python3` isn't found.
- **Paths:** use forward slashes in `config.json`, such as `C:/Users/me/models/model.gguf`.
- **Sleep:** turn it off while the tests run.

## Safety

- The model server only accepts connections from your own computer.
- Code written by a model runs in a sandbox with no network and no access to your files. If there is no sandbox, it doesn't run, unless you ask for it:
  - `start.py --unsafe-local-code` (or `LLMBENCH_ALLOW_UNSAFE_LOCAL=1` for `bench.py`) runs it on your computer **with no sandbox**, as you, with your network and your files. It is only used when no sandbox works, and it is never chosen on its own.
  - It gets an empty environment (no keys or tokens), a temporary working folder, a time limit, and on Linux and macOS limits on CPU time and file size (and memory, on Linux). Everything it started is killed when it ends. These make an accident less likely, not impossible.
  - Every run prints a warning, and the full report names the models whose coding tasks ran this way.
- The agent test uses made-up files held in memory, so the model can't change anything on your disk.
- `PROMPT.md` tells your agent to ask before using admin rights or editing existing settings. Agents can make mistakes, so read what it asks to run.

## What's in here

| Path | Contents |
| --- | --- |
| `start.py` | Detects the hardware, then picks, downloads, tries, tests and tunes models |
| `bench/models.json` | The models it can pick from |
| `PROMPT.md` | Instructions for a coding agent |
| `bench/bench.py` | Runs the tests and writes the report |
| `bench/tuning.py` | Looks for the fastest settings for `start.py` |
| `bench/config.example.json` | Settings to copy and edit |
| `bench/quality.py`, `bench/tasks_*.py` | The 54 quality tasks |
| `bench/agent.py` | The agent jobs |
| `bench/sandbox.py` | Runs model-written code safely |
| `tests/` | Tests for the kit itself, using a fake model server |
| `examples/` | Full test reports from real computers |

After changing the scripts, run `python3 -m unittest discover tests`. It takes a few minutes and needs no model or GPU.

## License

[MIT](LICENSE)
