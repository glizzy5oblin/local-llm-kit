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

**Or use a coding agent.** Start one that can run terminal commands in that folder and tell it: *Read PROMPT.md and follow it.* It can also tune the winner, run it as a service and connect your AI app.

**Set aside plenty of time and disk space.** Models are often 5 to 25 GB each, and testing takes from a few hours to a day. A shorter list is quicker.

## How it picks models

1. **Checks your computer:** graphics card and free GPU memory, RAM, processor and disk space.
2. **Picks up to four models** from `bench/models.json`, using file sizes read live from Hugging Face. It aims for the longest chat that still leaves a choice, different model families, and two compression levels of the most promising model.
3. **Downloads llama.cpp** for your hardware, then the models, and verifies every checksum. If one llama.cpp build doesn't work, it tries the next suitable one.
4. **Tries each model** with a long message and a tool call. If one runs out of memory, it moves more of the model to RAM, then tries a smaller version, then another model. Models that are too slow are set aside.
5. **Tests the ones that work**, then names the best and shows the command to run it.

| Option | What it does |
| --- | --- |
| `--plan` | Only show the hardware and the plan |
| `--count 6` | Test more or fewer models than four |
| `--try-only` | Download and try the models, but skip the long tests |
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

Results go into one report, `bench/results/REPORT.md`.

## Example: eight models on a 12 GB card

Measured on an RTX 3060 12 GB with 32 GB of RAM, before tuning:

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

This table came from an earlier version of the tests. Its agent test used a full agent app, and its quality marking was slightly stricter, so don't compare its agent times or quality scores with the ones below or your own.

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

## Run the tests yourself

To choose the models yourself instead of using `start.py`, you need:

- [llama.cpp](https://github.com/ggml-org/llama.cpp) build `b13171` or newer, and one or more models in GGUF format
- For the coding tasks: `bwrap` (bubblewrap) on Linux, or Docker or Podman. Without one, those 10 tasks are skipped.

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
| Linux with an NVIDIA card | Every test was run here with a 35B model |
| Linux, CPU only | This version's scripts were tried here with a very small model |
| Windows | Passes its automatic tests with a fake model, but not yet tried with a real one. See below. |
| AMD, Intel, Apple Silicon | Should work with the right llama.cpp build, but not yet tried with a real model |

`start.py` is newer. It has picked, downloaded and tried real models on Linux with an RTX 3060, and on Linux without a graphics card. Its detection and model choice are also tested with simulated cards from 4 to 96 GB. It hasn't yet been tried with a real AMD or Intel card, or with real models on Windows or a Mac.

GPU memory is read automatically on NVIDIA, on AMD under Linux, and on most cards under Windows. Elsewhere, use your system's own tool. Reports from other hardware are welcome as issues.

### On Windows

- **NVIDIA cards:** before testing, open NVIDIA Control Panel > Manage 3D settings and set **CUDA - Sysmem Fallback Policy** to **Prefer No Sysmem Fallback**. Otherwise, a model that's too big can spill into normal memory and run very slowly instead of failing. The tests warn you if they notice this.
- **Coding tasks** need Docker Desktop, set to Linux containers. Without it, they are skipped.
- **Commands:** use `python` or `py` if `python3` isn't found.
- **Paths:** use forward slashes in `config.json`, such as `C:/Users/me/models/model.gguf`.
- **Sleep:** turn it off while the tests run.

## Safety

- The model server only accepts connections from your own computer.
- Code written by a model runs in a sandbox with no network and no access to your files. If there is no sandbox, it doesn't run.
- The agent test uses made-up files held in memory, so the model can't change anything on your disk.
- `PROMPT.md` tells your agent to ask before using admin rights or editing existing settings. Agents can make mistakes, so read what it asks to run.

## What's in here

| Path | Contents |
| --- | --- |
| `start.py` | Detects the hardware, then picks, downloads, tries and tests models |
| `bench/models.json` | The models it can pick from |
| `PROMPT.md` | Instructions for a coding agent |
| `bench/bench.py` | Runs the tests and writes the report |
| `bench/config.example.json` | Settings to copy and edit |
| `bench/quality.py`, `bench/tasks_*.py` | The 54 quality tasks |
| `bench/agent.py` | The agent jobs |
| `bench/sandbox.py` | Runs model-written code safely |
| `tests/` | Tests for the kit itself, using a fake model server |

After changing the scripts, run `python3 -m unittest discover tests`. It takes a minute or two and needs no model or GPU.

## License

[MIT](LICENSE)
