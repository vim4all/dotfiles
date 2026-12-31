# Searching files

- Search the narrowest folder that can hold the answer (the project), not a whole tree of
  projects or `~`: on a spinning disk one broad `find` or `du` slows the whole desktop for
  many minutes.
- Prefer `fdfind` (or `fd`) and `rg`: they skip what `.gitignore` lists. Add `--no-ignore`
  only when ignored files are what you look for.
- A wider search is needed? Limit it (`--max-depth`, `timeout 60`), leave out network and
  Windows mounts, and run one at a time.
