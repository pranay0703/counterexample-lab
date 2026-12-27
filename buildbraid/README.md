# Same Files, Different Price

**Same source bytes, different price.** The example static site generator caches a page by its title. Edit the price before renaming the product and Apricots cost $7. Rename it first and the same final sources produce $4.

```sh
python3 buildbraid.py demo > evidence.json
python3 buildbraid.py fixture/recipe.json --replay evidence.json
python3 -m unittest
```

The first different byte is at offset 21. The clean build agrees with price-first. Removing the cache shortcut makes both orders agree.

## Test your own build

Create a small reproduction using [the recipe](fixture/recipe.json) as a starting point and run `python3 buildbraid.py path/to/recipe.json`. Use **trusted local commands and inputs only**. Each run creates a fresh working directory but inherits your environment and machine access. The report includes a 128-byte preview of the output. Keep private artifacts private.

* List up to 64 ordinary `sources` relative to the recipe. They are copied by content, without metadata or executable bits. Give replacement UTF-8 text for two or three distinct files in `edits`. Each edit must change its file and fit 64 KiB.
* `command` is an argument array. The token `{python}` expands to the running interpreter. Write one declared `artifact` and keep all caches local to the working directory. Source and artifact files are limited to 1 MiB each. Build stderr passes through. Each invocation gets a 10-second timeout on its direct process.
* An incremental run builds the baseline and rebuilds after each edit. A clean run builds once with the same final inputs. The tool checks the declared source bytes after every build and compares actual artifact bytes. It repeats each experiment twice. A changed final artifact aborts the search as unstable. This screen cannot guarantee determinism. Avoid timestamps, path-dependent outputs and global caches.

## Why the first witness is shortest

Search subsets of edits by increasing size, then all permutations of each subset. If all outputs match the first permutation, they match each other. Otherwise that first permutation and a differing one are a witness. A single edit has no distinct ordering. Three edits require at most 86 serial build calls including the two clean controls. Replay compares a SHA-256 digest of the source names and bytes, replacement edits, command tokens and artifact path before starting any builds. Capture a fresh witness for older reports without `inputs_sha256`. Moving the fixture or reformatting the recipe preserves the digest. Replay reruns the selected orders and compares their outputs. It cannot authenticate an untrusted report, freeze the interpreter or environment, or recheck minimality.

This tests order dependence only. Identically stale results in every order can escape detection. [mkcheck](https://github.com/nandor/mkcheck) and [incremental dependency analysis](https://arxiv.org/abs/2404.13295) address build dependency errors. Buildbraid isolates a small pair of conflicting edit histories without inspecting the dependency graph.
