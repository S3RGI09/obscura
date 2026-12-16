# Obscura 2.0.3

**A clean, interactive terminal utility for encrypted, verifiable archives.**

Obscura creates encrypted 7z backups with AES-256, encrypted filenames, optional compression, configurable split volumes and integrity verification.

> Version 2.0.3 is a redesigned Python CLI. The original Bash implementation remains available as `obscura.sh` for existing workflows.

## Features

- Interactive folder browser — choose exactly which directory to protect.
- Passphrases of **3 characters or more**. No hard-coded 64-character secret.
- Hidden passphrase input and confirmation.
- AES-256 encryption through 7-Zip, including encrypted archive headers / filenames.
- Optional compression, with levels 1–9. Compression can also be disabled.
- Split archives by volume size (for example 700M, 2G, 4G) or keep one unlimited archive.
- Pre-flight preview: file count, total data size, compression settings, volume size and estimated number of parts.
- SHA-256 checksums for every archive volume.
- HMAC-SHA256 authenticated manifest, with a scrypt-derived key.
- Verify and restore workflows.
- No third-party Python packages required.

## Requirements

- Linux, macOS or Windows with a terminal (the folder picker and terminal styling work best on Linux).
- Python 3.10+
- 7-Zip: `7zz` or `7z` available on `PATH`.

Debian / Ubuntu:

```bash
sudo apt update
sudo apt install python3 7zip
```

Depending on your distribution, the executable may be named 7zz or 7z.

## Quick start

```bash
git clone https://github.com/S3RGI09/obscura.git
cd obscura
chmod +x obscura.py
python3 obscura.py
```

The main menu offers:

1. **Create encrypted archive** — browse to a source folder, configure the archive and review a preview before starting.
2. **Restore archive** — verify the manifest and volumes, test the archive, then extract to a destination.
3. **Verify archive** — check HMAC, SHA-256 and the encrypted 7z archive without extracting.
4. **Exit**.

## Encryption options

### Passphrase

Obscura accepts any passphrase with at least 3 characters. It asks for the passphrase without echoing it and asks for confirmation when creating a backup.

**Security note:** the 3-character minimum is a usability floor, not a recommendation. A short or common passphrase can be guessed. Prefer a long, unique passphrase (ideally 16+ random characters or several randomly selected words) and keep it in a password manager.

7-Zip is invoked with its interactive -p prompt rather than putting the passphrase in the process command line. On Linux and macOS, Obscura uses a pseudo-terminal with terminal echo disabled to answer 7-Zip's hidden password prompt with the confirmed passphrase and submit it correctly for archive creation, testing and extraction. On Windows, 7-Zip remains attached to the console and asks for the password interactively. The passphrase is not included in the visible process arguments.

### Compression

Choose whether to compress data:

- **Disabled** — fastest and appropriate for already-compressed photos, videos, archives and many media files.
- **Enabled** — choose a 1–9 compression level. Higher levels can take considerably longer and use more memory.

### Volume size

Choose a maximum size for each archive part, such as 700M, 2G or 4G, or choose `none` for one archive without splitting.

The preview estimates the number of parts using the source size. This is an estimate: compression, archive metadata and volume boundaries can change the final count.

## Output layout

A typical backup folder looks like:

```text
obscura-backup/
├── photos-backup.7z.001
├── photos-backup.7z.002
├── ...
├── OBSCURA-MANIFEST.json
└── OBSCURA-MANIFEST.hmac
```

The manifest records each volume's filename, size and SHA-256 digest. The HMAC authenticates the manifest using a key derived from the passphrase with scrypt.

Keep the manifest and HMAC files with the volumes. Do not edit them manually. Obscura verifies the HMAC before trusting the manifest, then checks each volume's size and SHA-256 digest.

## Important security and recovery notes

- **Do not lose your passphrase.** Without it, the encrypted archive cannot be restored.
- Keep a second copy of the passphrase somewhere safe and separate from the backup.
- A 3-character passphrase is accepted because the application allows it, but it is not suitable protection for sensitive data.
- Archive encryption does not protect files while they are open on your computer.
- Keep multiple backups and periodically test restoration.
- The number and approximate size of volumes remain visible.
- Obscura does not delete or modify source files.

## Legacy version

The original Bash script is still available as `obscura.sh`. It retains its original configuration-driven workflow and 64-character passphrase requirement. New users should start with `obscura.py`.

## License

MIT. See LICENSE.
