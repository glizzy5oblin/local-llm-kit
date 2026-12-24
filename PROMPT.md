# Set up and tune a local LLM server on this machine

Set up a local LLM server for use with an AI agent, choosing the engine, model and settings to suit the hardware you find here. Choose by testing: compare several models one by one under the same conditions, then tune the winner. The test scripts are in the `bench` folder next to this file. Don't assume any particular GPU, vendor, memory size or operating system.

## Goal

- One chat with the longest context that runs well. Aim for 128K tokens, with 64K as the useful minimum for agent work. If this machine can't reach 64K at a usable speed, tell me what it can do and what the trade-offs are.
- An OpenAI-compatible API on 127.0.0.1, running as a background service.
- My agent app connected to it with the correct context limit. Ask me which app I use.

## Ground rules

- Inspect first, read-only. Tell me what you found and what you plan to do before downloading anything.
- Keep everything in one folder, such as `~/local-llm` (engines, models, bin, bench).
- Ask before using admin rights, changing drivers or editing existing configs. Back up any config you edit.
- Download only from official sources and verify published checksums. The one exception is the optional step 7.
- Check every flag against `llama-server --help` for the build you install. Flags differ between versions and backends.
- Read the scripts in `bench` before running them. They start the model server, send it chats and write only to `bench/results`. Code written by the models runs in a sandbox, or not at all.
- Don't change a test partway through. If a setting has to change, change it for every model and rerun.
- Report measured results, including failures. Keep a dated log of changes and how to undo them.

## Shortcut: start.py

`python3 start.py --plan` does steps 1 to 3 without downloading anything: it detects the hardware and proposes models with their download sizes. Show me its plan, and check it against steps 1 to 3. Its model list, `bench/models.json`, may be out of date, so suggest newer models if there are better ones.

If I approve the plan, `python3 start.py --yes` does steps 2 to 6: it installs llama.cpp, downloads and tries the models, writes `bench/config.json`, runs the tests, repeats them for models that are close, and tunes the winner. The tuned version is saved in the config as `NAME-tuned`, unless tuning didn't help. Run it in the background. When it finishes, check its choice against "When it finishes" in step 5 and its settings against step 6, then carry on from the step after that. If it gets something wrong here, follow the steps by hand instead.

## Step 1: Inspect the hardware

Find out:

- Operating system and CPU, including core count and supported instruction sets
- Every GPU: vendor, model, total and free memory, driver version. Note whether memory is dedicated or shared with the system.
- Total and free RAM, and its speed if you can read it
- Free disk space, and whether it's an SSD
- What is already using GPU memory, including the desktop

If there are both integrated and dedicated graphics, suggest running the monitor from the integrated one to free up memory.

## Step 2: Choose the engine

Default to llama.cpp, using an official prebuilt release where one exists.

Use build `b13171` or newer. Older builds, including the stable release v1.1.1 (`b12977`), make Qwen4 about half as fast in long chats on NVIDIA cards. If the latest stable release is older than that, download `b13171` from the llama.cpp releases page. Check the build with `llama-server --version`, and use the same one for testing, tuning and everyday use. Agent apps such as Hermes may bundle an older one, so connect the app to this server instead.

| Hardware | Backend to try |
| --- | --- |
| NVIDIA | CUDA, with a build that matches the driver |
| AMD | ROCm if the card is supported, otherwise Vulkan |
| Intel GPU | SYCL or Vulkan |
| Apple Silicon | Metal |
| No usable GPU | CPU build |

If two backends could work, benchmark both briefly. Suggest a different engine only if it has a clear advantage here, and explain why.

If this is Windows, read "Notes for Windows" below before going on.

## Step 3: Shortlist 4 to 8 models

Work out the memory budget first:

- **GPU memory needed** = model weights kept on the GPU + context (KV cache) + working buffers + a safety margin of a few hundred MiB.
- **Context grows with length**, and its cost per token varies a lot between models. Measure it by loading two context sizes and comparing.
- **Shared memory** (Apple Silicon, integrated graphics): the model, the system and other apps share one pool, and the OS may cap the GPU's share. Leave room for normal use.
- **Several GPUs**: the model can be split across them, but check that it beats using the fastest one alone.

Then pick candidates:

- **Mixture-of-experts (MoE) models** suit limited GPU memory best. They use only a few experts per token, so some can sit in RAM at a modest cost in speed.
- **Dense models** slow down sharply when they spill into RAM. Choose one that fits entirely on the GPU with its context.
- **Compression**: use the least compressed version that leaves room for the context. A larger, heavily compressed model can still beat a smaller, lightly compressed one, so test instead of assuming.
- **File size can mislead.** Some models include large tables that stay off the GPU. Read the model page.
- The model must support tool calls and have been trained for the context length you want.

Look up current models and shortlist 4 to 8 that should fit. Vary them: different families and sizes, at least one MoE model if any fits, and two compression levels of the most promising one.

Show me the list with download sizes, why each is there, the total download and a rough estimate of the testing time. Eight models took most of a day on the example machine below. Let me approve or trim the list before you download anything. If time or disk space is short, test fewer models instead of skipping tests.

## Step 4: Set up the tests

1. Copy `bench/config.example.json` to `bench/config.json`. Fill in the server path, and each model's path and the sampling settings its page recommends.
2. Adjust `common_args` for this hardware. The example keeps the whole model on the GPU with a q8 context cache. Every model gets the same ones.
3. Leave speed tricks such as drafting off for now, so every model is compared on equal terms. If a model can't fit its test without moving some layers to RAM, add the smallest amount that works to that model's `args`, and say so in the results.
4. If this machine can't reach 128K, lower `contexts`, the agent job and the quality sizes for every model. Keep the agent's `job_tokens` at about 70% of its `context`.
5. From the `bench` folder, run `python3 bench.py check` and fix anything marked PROBLEM. Coding tasks need `bwrap` (Linux), Docker or Podman; without one they are skipped for every model.
6. Start each model once and confirm that a normal reply and a tool call both work.

**No GPU, or very slow?** Use `contexts` of 8K, 16K and, if it's quick enough, 32K. Shrink the agent job and quality sizes to match, and run one small `lanes` setup. Prefer mixture-of-experts models and small dense ones. Time one short chat first, estimate how long the full tests will take, and ask me before starting.

## Step 5: Test every model

Close other programs that use the GPU, then run:

```
python3 bench.py all
```

It runs each test for every model before moving to the next test. Finished tests are skipped, so an interrupted run can be continued with the same command. Run it in the background and keep me posted.

| Test | What it does | What it shows |
| --- | --- | --- |
| `long` | One chat at 32K, 64K, 96K and 128K, filled to 93%, with three hidden codes to find | Longest usable chat, reading and writing speed, memory |
| `lanes` | 4 to 24 chats at once, short and then nearly full | What the machine can do when shared |
| `agent` | Fixes a bug in one of three files, then reads 12 long files one at a time and reports a code from each | Whether it can finish a real job with a long memory |
| `quality` | 54 tasks: coding, tools, reasoning, instructions and a long document | How good the answers are |

If GPU memory can't be read here, note it yourself with the system's own tool during the `long` test.

When it finishes, read `bench/results/REPORT.md` and show me the comparison. Check failures in `results/logs` and `results/answers` before blaming a model: a crash, a time limit or too strict a check is not a wrong answer.

Then recommend a winner, in this order:

1. It finds all three codes at the context I need.
2. It does well on the agent job.
3. Quality score. One or two points is within normal variation.
4. Writing speed in a long chat, then reading speed.

Each test runs once, and results vary. If the top two are close, rerun both with `--redo --models NAME1,NAME2`. Let me confirm the winner.

## Step 6: Tune the winner

Edit `variants` in the config's `tune` section, then run `python3 bench.py tune --models NAME`. It compares reading and writing speed for each set of settings, using three kinds of writing in an 11K chat. Start with the empty variant as the baseline.

| Situation | Try |
| --- | --- |
| Memory left over | A less compressed version, then more context |
| Full, MoE model | Move some layers' experts to RAM (`--n-cpu-moe`), with a GPU cache for the busy ones if the build has it (`--moe-cache-mib`) |
| Full, dense model | More compression or less context before moving layers to RAM |
| Writes slowly | Speculative drafting: the model's built-in MTP if it has it (`--spec-type draft-mtp`), or a small draft model |
| Reads slowly | A larger `-ub`, if memory allows |
| Low on RAM | Avoid offloading, and watch for swapping |
| CPU only | Different thread counts (`-t`) |

Test combinations as well as single changes. Sweep the number of layers moved, the cache size and the number of drafted tokens. When you move more layers, grow the cache with them: too small a cache can make writing slower than before. Judge drafting on all three kinds of writing, not only the best one: it can speed up rewriting a lot while slowing new code and planning.

Then add the best settings to the config as a new model entry, such as `NAME-tuned`, and run `python3 bench.py all --models NAME-tuned`. This shows whether tuning hurt anything, and whether the settings survive a full chat. A setup that nearly fills memory can start normally and crash on the first message. If that happens, free up more memory.

## Step 7 (optional): Test an abliterated version

An abliterated model has had its tendency to refuse edited out of the weights, without normal retraining. It refuses less, but the edit can also damage reasoning, tool use or long-chat memory. Ask me whether I want this step, and skip it if I don't.

1. **Find one.** Look for a ready-made abliterated GGUF of the winner: same base model, same size and the same compression level. Show me the options with their download sizes, who made them, the method used and any quality figures on the page. Let me choose before you download.
2. **Download it safely.** These come from community uploaders, so this step is an exception to the official-sources rule. Take only `.gguf` files, check them against the checksums Hugging Face lists, and don't run any scripts from the repo. Put the file in its own folder, because it may have the same name as the original.
3. **Match the settings.** Add it to the config as `NAME-abliterated`, with the same `args` as `NAME-tuned`. If the tuned settings use MTP drafting, check that this file still has its MTP layer, as it may have been dropped. If it has, leave drafting off and say so: the speeds then can't be compared directly.
4. **Run the same tests:** `python3 bench.py all --models NAME-abliterated`. Compare it with `NAME-tuned`. If quality differs by only a few points, rerun both with `python3 bench.py quality --redo --models NAME-tuned,NAME-abliterated` before deciding.
5. **Check refusals.** The kit doesn't test these. Write 20 legitimate requests that cautious models often turn down, such as securing my own network, medicine safety facts, dark fiction, blunt legal questions and grim history. Add 10 everyday requests as a control. Show me the list first. Then send the same 30 to both models, each in a new chat with the same sampling settings and seed. Mark each reply as answered, partly answered or refused, and note any that are wrong or rambling: answering badly is not an improvement. Save the prompts, replies and marks in `bench/results/refusals.md`.

| | Tuned original | Abliterated |
| --- | --- | --- |
| Hidden codes found at the longest chat | | |
| Agent job: files right, time | | |
| Quality, by category | | |
| Writing and reading speed | | |
| Refused or partly answered, out of 20 | | |
| Everyday requests answered well, out of 10 | | |

Recommend the abliterated version only if it clearly refuses less, still finds all three codes, and does about as well on the agent job and quality. Otherwise keep the original. If the original hardly refuses anything I'd ask, there is nothing to gain. Let me make the final choice, and use that model in the steps below.

An abliterated model may also be less likely to turn down a harmful instruction hidden in a file or web page. If it will be used in an agent app, keep the app's approval prompts on for commands, deletions and anything sent online.

## Step 8: Make it a service

Write a small launcher with start, stop, status and logs that checks free memory first. Run it through the system's own service manager (a systemd user service, launchd or Task Scheduler) and restart it on failure. Ask me before starting it at boot.

## Step 9: Connect the agent app

- **Match the context limit to the server.** Check the loaded size with `curl -s http://127.0.0.1:8080/props` and look for `n_ctx`. Ignore `n_ctx_train`, which is what the model was trained for, not what is loaded.
- **Set the limit per model, not globally.** A global limit can follow you to another model and be wrong there. Requests over the server's real limit fail.
- **Turn on automatic context compression** if the app has it, so long chats shrink before they hit the limit.
- **Check which reasoning levels the model accepts.** Some reject common values such as `medium`. Low is a good starting point for agent work.

If the app is Hermes, use this in `~/.hermes/config.yaml`, leave `model.context_length` unset, and restart its gateway:

```yaml
providers:
  local:
    base_url: http://127.0.0.1:8080/v1
    transport: chat_completions
    default_model: my-model          # the server's --alias
    models:
      my-model:
        context_length: 131072       # must equal the server's n_ctx
compression:
  enabled: true
```

Merge these into the existing sections instead of adding duplicates. Finish with a multi-step job in the app that reads several files.

## Notes for Windows

- **Stop GPU memory from spilling.** When a model doesn't fit, NVIDIA drivers can quietly use normal RAM instead of failing, which makes it look like it fits but run very slowly. Before testing, ask me to open NVIDIA Control Panel > Manage 3D settings and set "CUDA - Sysmem Fallback Policy" to "Prefer No Sysmem Fallback", either for everything or just for `llama-server.exe`. I can set it back afterwards.
- **Watch for warnings.** The tests check for spilling and add a warning to the report. Also be suspicious if speed drops sharply from one context size to the next. Don't choose a setup that spills.
- **Allow for Windows itself.** The desktop and open apps use some GPU memory. Measure what is free with my usual apps open, and leave a larger safety margin than you would on Linux.
- **llama.cpp:** use the official Windows zip for this hardware. For NVIDIA, unpack the matching `cudart` zip into the same folder as `llama-server.exe`.
- **Config paths:** use forward slashes, such as `C:/Users/me/local-llm/models/model.gguf`. Use `python` or `py` if `python3` isn't found.
- **Coding tasks** need Docker Desktop, running and set to Linux containers. Ask me before installing it. Without it, those 10 tasks are skipped for every model.
- **Sleep:** ask me to turn off sleep while the tests run.
- **Background service:** write the launcher in PowerShell and run it from a Task Scheduler task at logon, with restart on failure and no time limit. Check that stopping the task also stops `llama-server.exe`.
- **WSL2 is a fallback, not the first choice.** If you use it, raise its memory limit if needed and keep the models on the Linux side, because reading them from the Windows drive is slow.

## Good to know

- `-c` is the total for all lanes: 4 lanes of 16K needs `-np 4 -c 65536`. More lanes raise total speed but slow each chat.
- Opening a long chat from scratch can take minutes. Later messages are usually quick, because only new text is read.
- Keep the server on 127.0.0.1. To reach it from other devices, use a private network such as Tailscale. Never expose the port to the internet.

## Lessons from earlier tests

These come from five computers with NVIDIA cards, each tested with this kit. Use them to decide what to try, not as settings to copy: the best settings were different on every card.

- **On the 8, 12 and 16 GB cards,** the best settings moved experts to RAM and kept the busiest ones in a cache on the card. Moving them with no cache, or one that was too small, was slower.
- **On the 20 GB cards,** it depended on the model. When everything fit, the one setup tried with experts in RAM was much slower. For a bigger model that didn't fit, more experts in RAM with a cache, `-ub 2048` and drafting were best together.
- **A bigger micro-batch can speed up reading a lot.** `-ub 1024` alone about doubled it for one model on the 16 GB card and one on the 20 GB card.
- **Drafting depends on the card.** On one it only fit, and only paid off, once experts were in RAM with a cache. On another it wasn't worth using. Two tokens ahead was usually best.
- **Every gain can have a cost.** Settings that made one chat write faster sometimes made reading, the agent job or several chats at once slower. Ask me whether I'll mostly read, mostly write or serve several chats.
- **Leave some GPU memory free.** The fastest setup isn't worth it if it nearly fills the card, above all when the card also runs the desktop.
- **Watch RAM too.** llama.cpp keeps old chats in RAM, up to 8 GB by default, and one 32 GB computer ran low. Limiting it to 2 GB with `--cache-ram 2048` fixed that. Use the limit in the final command too.
- **A lower `--n-cpu-moe` in a variant may be ignored.** If the model's own `args` already set a higher number, the higher one stayed in use. To test fewer layers in RAM, add a separate model entry without it.
- **A few quality points can be chance.** Rerun both versions before deciding that a setting hurt quality.
- **Small files aren't always worse or safer.** A heavily compressed larger model beat less compressed smaller ones on two of the cards, and the smallest file on one of them used memory so fast that it couldn't open a chat longer than 32K.

The models, settings and full results are in `examples/`: `8gb-nvidia.md`, `12gb-nvidia.md`, `12gb-nvidia-dflash.md`, `16gb-nvidia.md`, `20gb-nvidia.md` and `20gb-nvidia-start.md`. Open the one closest to this computer if you need details.

## Finish with

A short summary: the hardware found, the engine and model chosen and why, the final command, the model comparison table, the tuned results next to the untuned ones, the abliterated comparison if you ran it, how to start and stop the server, what you changed and how to undo it, and anything you couldn't test.

**Write a full report too.** Save it as `bench/results/FULL-REPORT.md`, laid out like the reports in `examples/`. Include:

- The hardware and driver, the operating system, and the llama.cpp version and backend.
- Each model's exact file and settings.
- Why the winner won, every tuning setup tried and whether it was kept, and the untuned and tuned results for every test.
- The abliterated comparison, if you ran it.
- Any failures, warnings, odd results or tests you skipped.

Copy every table from `REPORT.md` in full, and take the numbers from the results, not from memory. Leave out usernames, computer names, home folder paths, network addresses and keys. Show it to me, and ask before sharing it anywhere. If I agree, it can go to the kit's author as a GitHub issue.
