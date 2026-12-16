# Obscura Desktop

A native desktop interface for Obscura, built with Python and PySide6. The existing `obscura.py` CLI is intentionally kept unchanged; the desktop application imports and reuses its archive, integrity and 7-Zip routines.

## Requirements

- Python 3.10+
- 7-Zip (`7zz` or `7z`) available on `PATH`
- PySide6 (see `requirements-desktop.txt`)

## Run

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-desktop.txt
python launch-obscura-desktop.py
```

On Windows, activate the environment with `.venv\\Scripts\\activate` instead.

## Included workflows

- Create an encrypted 7z archive with AES-256 header encryption.
- Optional compression and split volumes.
- Generate the existing Obscura authenticated manifest and SHA-256 volume hashes.
- Verify the manifest, volume hashes and archive test.
- Verify before restoring an archive.

The GUI runs archive work in a background Qt thread and uses a private pseudo-terminal for 7-Zip password prompts, so archive passwords are not placed in process arguments or written to the terminal. Desktop archive operations are currently supported on POSIX systems (Linux/macOS); Windows GUI password handling is not implemented yet. The core archive format and existing CLI remain unchanged. The desktop interface currently targets the existing Obscura 2.x manifest format; it does not introduce a new archive format.

## Notes

- Use a long, unique passphrase and keep it separate from the backup.
- Keep every archive volume together with `OBSCURA-MANIFEST.json` and `OBSCURA-MANIFEST.hmac`.
- Test restores periodically. A successful verification is not a substitute for testing the restored files.
- The first desktop release is an early development build. Review the output and test with non-critical data before relying on it for important backups.
- CI includes an end-to-end test that creates a real encrypted archive, verifies it, rejects an incorrect passphrase and restores the original files using 7-Zip.
