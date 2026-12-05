# LeetCode practice notebooks

Turn a LeetCode problem into a Jupyter notebook and solve it there. Each notebook
holds the description and hints, an empty solution, and the examples ready to try.

## Setup

You need [uv](https://docs.astral.sh/uv/). From the project folder:

```sh
uv sync
```

**On a drive mounted `noexec`,** the virtual environment has to live elsewhere.
Before `uv sync`, create a folder for it and link `.venv` to that folder:

```sh
mkdir -p ~/.venvs/leetcode
ln -s ~/.venvs/leetcode .venv
```

## Get a problem

Run these from the project folder. Notebooks are saved in `problems/`.

Have a link? Use it:

```sh
uv run leetcode 'https://leetcode.com/problems/two-sum/'
```

Want a surprise? Pick a random free problem you do not have yet:

```sh
uv run leetcode pick
uv run leetcode pick --difficulty easy --category algorithms --topic hash-table
```

Every option is optional:

| Option | Values |
|---|---|
| `--difficulty` | `easy`, `medium`, `hard` |
| `--category` | `algorithms`, `pandas`, `concurrency` |
| `--topic` | a LeetCode tag slug, such as `array` or `hash-table` |

If nothing fits, or the topic is misspelled, you will see
`Nothing new matches those choices. Try widening them.`

### Or just ask

Open Claude Code in the project folder and say:

> Hey, what do we have today?

It asks what you feel like, then makes the notebook for you.

## Solve it

Open the notebook from `problems/` in your editor or Jupyter front end, and choose
the project's `.venv` as the kernel. Write your answer in the second cell, run it,
then run the third cell to try the examples.

An existing notebook is never overwritten. To redo a problem, rename the old file
(for example to `0001-two-sum-first-try.ipynb`) or delete it, then run the link
command again.

## Limits

- Only free problems on leetcode.com.
- Problems without Python starter code are not supported.
- It relies on an undocumented LeetCode endpoint, which could change without notice.
- Some examples cannot be turned into runnable code and appear as comments.
  Concurrency problems give you a threading outline to complete.

Happy solving!
