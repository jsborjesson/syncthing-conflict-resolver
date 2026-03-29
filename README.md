# Syncthing Conflict Resolver

Web UI for resolving Syncthing sync conflicts -- side-by-side text diffs with per-hunk merge, and entry-level KeePass (.kdbx) database merging.

## Getting started

### Run

```sh
# Point it at your Syncthing-synced folder (requires podman)
./run.sh /path/to/syncthing/folder

# Optional: specify a port (default: 8384)
./run.sh /path/to/syncthing/folder 9090
```

Then open http://127.0.0.1:8384.

### Test

```sh
./test.sh -v
```
