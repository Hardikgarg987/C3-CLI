# Preparing a C3 alpha

Run from a clean Git checkout with Git, Python 3.11 or newer and uv available. All release preparation can run locally. Installing dependencies and missing Python interpreters requires downloads. The checks do not start Ollama or use model credentials.

## Build locally

1. Keep the release version in `pyproject.toml` and `c3/__init__.py` consistent. Update the install examples and add the newest version to the top of `CHANGELOG.md`. Refresh `uv.lock` with `uv lock` if package metadata changes.
2. Run `python -m scripts.release v0.1.0`. For a repeat build, use a different parent path with `--output PATH`. The command refuses to overwrite an existing version directory.
3. Inspect `dist/v0.1.0/`. It should contain a wheel, a source archive, `NOTES.md` and `SHA256SUMS`. The release command runs the checks on Python 3.11, 3.12 and 3.13. It retains the final tested wheel and its source archive, verifies their metadata and contents, then writes checksums.
4. Test the optional local Ollama workflow separately with the instructions in the README. Confirm that accepting an edit modifies only the intended file and declining a write leaves it unchanged.

## Check a download

From the folder containing the four files, run `sha256sum -c SHA256SUMS` on Linux or `shasum -a 256 -c SHA256SUMS` on macOS. In PowerShell run the following.

```powershell
Get-Content SHA256SUMS | ForEach-Object {
    $expected, $file = $_ -split '  ', 2
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file -ErrorAction Stop).Hash -ne $expected) {
        throw "Checksum mismatch for $file"
    }
}
```

Compare with a trusted copy of the checksum list. Checksums detect different file contents but cannot establish who published the files.

## Draft on GitHub

The **Draft C3 alpha** workflow accepts a manual version tag on the public repository's main branch. It skips private repositories. A push or merge alone cannot trigger this workflow. The job checks for an existing tag, runs local release preparation on the runner, and creates a draft marked as a prerelease. It does not publish to PyPI or automatically publish the draft.

Review the target commit, version, notes and assets before publishing. Check the repository history for private information before making the repository public. Keep a previous release available for rollback. To revert locally, reinstall the earlier wheel with `python -m pip install --force-reinstall ./PREVIOUS_WHEEL.whl` in the same environment.
