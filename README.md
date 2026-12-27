# bloodwood

A grove with red sap: an experimental port of [Grove](https://github.com/nicksenap/grove) (`gw`, the Git worktree workspace
orchestrator) from Go to [Blood](https://github.com/anomalyco/blood).

**Use the Go version for real work.** Blood is pre-alpha and changes without backward compatibility.
This port reads and writes the same `~/.grove` as the Go `gw`, so `create` and `delete` act on your
real workspaces.

## Build

Needs Blood v0.0.25 and Clang 16 or newer. Only tested on macOS with Apple Silicon.

```sh
blood build -o build/gw
./build/gw --help
```

To use it beside the Go `gw`, as `gwb`, add this to `~/.zshrc` with the path to your checkout:

```sh
eval "$(~/dev/bloodwood/build/gw shell-init | sed -e 's/^gw()/gwb()/' -e 's|command gw|command ~/dev/bloodwood/build/gw|')"
```

## How it is checked

`./run.sh` needs Go, Python 3 and a Grove checkout in `../grove` (or `GO_REPO`). It runs:

- the Blood unit tests
- Grove's own Go e2e suite, against the Blood binary
- `parity/scenario.py`: the same steps with both programs, comparing output and what is left on disk
- `parity/parity.py`: read-only commands in every format, and timings with `--bench`

All of it runs in temporary home directories.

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
