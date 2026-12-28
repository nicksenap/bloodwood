# bloodwood

A grove with red sap: an experimental port of [Grove](https://github.com/nicksenap/grove) (`gw`, the Git worktree workspace
orchestrator) from Go to [Blood](https://github.com/anomalyco/blood).

**Use the Go version for real work.** Blood is pre-alpha and changes without backward compatibility.
This port reads and writes the same `~/.grove` as the Go `gw`, so `create` and `delete` act on your
real workspaces.

## Build

Needs Blood v0.0.25 and Clang 16 or newer. Tested on macOS (Apple Silicon) and Linux (x86-64).

```sh
blood pkg fetch
blood build -o build/bwd
./build/bwd --help
```

The command is `bwd`, so it can live beside the Go `gw`. (`bw` belongs to Bitwarden.) Put it on your
`PATH`, then add this to `~/.zshrc` or `~/.bashrc` so `bwd go` and `bwd create` can change directory:

```sh
eval "$(bwd shell-init)"
```

Plugins are shared with Grove and keep their `gw-<name>` names.

## How it is checked

`./run.sh` needs Go, Python 3 and a Grove checkout in `../grove` (or `GO_REPO`). It runs:

- the Blood unit tests, including a model of how `create`, `delete`, `rename` and `doctor --fix` interact
- Grove's own Go e2e suite, against the Blood binary
- `parity/scenario.py`: the same steps with both programs, comparing output and what is left on disk
- `parity/parity.py`: read-only commands in every format, and timings with `--bench`

Those tests expect a program called `gw`, so `run.sh` runs `bwd` through an alias of that name. Run as
`gw`, it calls itself `gw` in help and messages.

All of it runs in temporary home directories. CI runs `./run.sh` on Linux and macOS.

### The model

`src/ops_model_tests.blood` uses Blood's `verify` package to check every state two processes can reach
when git or disk steps fail and either process can die at any step. It checks the design, not the code.
It found three ways to lose a workspace, all shared with the Go version and not fixed yet:

- `rename` is killed between saving the new name and moving the directory. `doctor --fix` then drops
  the record. The files stay on disk, but `bwd` no longer knows them.
- `delete` is killed after moving the files to `.trash`, and a later `rename` of that workspace is
  killed too. `doctor --fix` then drops the record and deletes the files.
- `doctor --fix` looks through `.trash` without the lock, so it can delete files that a failing
  `delete` in another process is about to put back.

## Timings

Medians on one Apple Silicon Mac, against Grove v1.1.22. Most of `status` is `git` itself.

| | Go | Blood |
|---|---|---|
| `gw list` | 6.8 ms | 3.8 ms |
| `gw status`, 3 repos | 61 ms | 55 ms |
| Peak memory, `list -j` with 500 workspaces | 20.6 MB | 9.5 MB |
| Binary size | 9.6 MB | 2.1 MB |

## Differences from the Go version

- No "new version available" notice, and no PowerShell completion.
- The bash, zsh and fish completion scripts are new and not yet tested in a real shell.
- Plugins are downloaded with `curl`, because Blood's TLS is unaudited.
- Error text for invalid TOML and unreadable files can differ.

`spike/` holds the first feasibility probes.

## License

MIT, like Grove.
