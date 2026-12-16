#!/usr/bin/env python3
"""Obscura 2.0 — encrypted, verifiable archives from a clean terminal UI."""
from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VERSION = "2.0.3"
MANIFEST = "OBSCURA-MANIFEST.json"
SIGNATURE = "OBSCURA-MANIFEST.hmac"
SCRYPT_N, SCRYPT_R, SCRYPT_P = 1 << 14, 8, 1
RESET, DIM, BOLD = "\033[0m", "\033[2m", "\033[1m"
CYAN, GREEN, YELLOW, RED, WHITE = "\033[96m", "\033[92m", "\033[93m", "\033[91m", "\033[97m"


def paint(value: str, colour: str) -> str:
    return value if not sys.stdout.isatty() or os.environ.get("NO_COLOR") else f"{colour}{value}{RESET}"


def banner() -> None:
    print()
    print(paint("  ◈  O B S C U R A", CYAN + BOLD))
    print(paint(f"     Secure archive utility  ·  v{VERSION}", DIM))
    print(paint("  ─────────────────────────────────────────────────────", DIM))
    print()


def section(name: str) -> None:
    print()
    print(paint(f"  {name.upper()}", CYAN + BOLD))
    print(paint("  " + "─" * 54, DIM))


def status(label: str, message: str, colour: str = GREEN) -> None:
    print(f"  {paint('●', colour)}  {label:<12} {message}")


def pause() -> None:
    input(paint("\n  Press ENTER to continue...", DIM))


def ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    value = input(f"  {prompt}{suffix}: ").strip()
    return value if value else (default or "")


def find_7zip() -> str:
    for candidate in ("7zz", "7z"):
        path = shutil.which(candidate)
        if path:
            return path
    raise RuntimeError("7-Zip was not found. Install 7zz or 7z first.")


def choose_folder(start: Path | None = None) -> Path:
    current = (start or Path.home()).expanduser().resolve()
    while True:
        section("Choose source folder")
        print(f"  Current location: {paint(str(current), WHITE)}")
        try:
            folders = sorted(
                (p for p in current.iterdir() if p.is_dir() and not p.is_symlink()),
                key=lambda p: p.name.casefold(),
            )
        except PermissionError:
            folders = []
            status("WARNING", "Cannot list this location.", YELLOW)
        print(f"  {paint('0', CYAN)}  Select this folder")
        print(f"  {paint('..', CYAN)} Move to parent folder")
        for index, folder in enumerate(folders[:40], 1):
            print(f"  {paint(str(index), CYAN):<15} {folder.name}/")
        if len(folders) > 40:
            print(paint(f"  ... and {len(folders) - 40} more folders", DIM))
        print(f"  {paint('p', CYAN)}  Enter a path manually")
        choice = ask("Choose")
        if choice == "0":
            return current
        if choice == "..":
            current = current.parent
        elif choice.lower() == "p":
            candidate = Path(ask("Absolute or relative path")).expanduser()
            if not candidate.is_absolute():
                candidate = Path.cwd() / candidate
            if candidate.is_dir():
                return candidate.resolve()
            status("ERROR", "That folder does not exist.", RED)
        elif choice.isdigit() and 1 <= int(choice) <= min(40, len(folders)):
            current = folders[int(choice) - 1].resolve()
        else:
            status("ERROR", "Invalid selection.", RED)


def scan_folder(folder: Path) -> tuple[int, int]:
    count = total = 0
    for root, dirs, files in os.walk(folder, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
        for filename in files:
            path = Path(root) / filename
            if path.is_symlink():
                continue
            try:
                if path.is_file():
                    count += 1
                    total += path.stat().st_size
            except OSError:
                continue
    return count, total


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:,.1f} {unit}"
        value /= 1024
    return f"{size} B"


def parse_volume(raw: str) -> tuple[str | None, int | None]:
    raw = raw.strip().lower()
    if raw in ("", "none", "no", "unlimited", "0"):
        return None, None
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(b|k|kb|kib|m|mb|mib|g|gb|gib|t|tb|tib)", raw)
    if not match:
        raise ValueError("Use a size such as 700M, 2G, 4GiB, or 'none'.")
    amount, unit = float(match.group(1)), match.group(2)
    power = 1024  # 7-Zip volume suffixes use binary units
    multiplier = {"b": 1, "k": power, "m": power**2, "g": power**3, "t": power**4}[unit[0]]
    size = int(amount * multiplier)
    if size < 1:
        raise ValueError("Volume size must be greater than zero.")
    return f"{amount:g}{unit[0]}", size


def get_password(confirm: bool = False) -> str:
    while True:
        password = getpass.getpass("  Passphrase (minimum 3 characters): ")
        if len(password) < 3:
            status("ERROR", "Use at least 3 characters.", RED)
            continue
        if len(password) < 12:
            status("WARNING", "Short passphrases are much easier to guess.", YELLOW)
        if confirm:
            again = getpass.getpass("  Confirm passphrase: ")
            if not hmac.compare_digest(password, again):
                status("ERROR", "Passphrases do not match.", RED)
                continue
        return password


def derive_key(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt,
                          n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)


def run_7zip(binary: str, args: list[str], password: str,
              cwd: Path | None = None) -> None:
    # Con "a", un "-p" vacío hace que 7-Zip pida la contraseña.
    # Con "t"/"x", un "-p" vacío significa "contraseña vacía", así que
    # se omite y 7-Zip la pide al abrir las cabeceras cifradas.
    command = [binary, *args]
    if args and args[0] == "a":
        command.append("-p")

    if os.name == "nt":
        # Windows does not provide the stdlib pty module. Keep 7-Zip's
        # password prompt attached to the user's console instead of putting
        # the secret in argv; the user enters it when 7-Zip asks.
        result = subprocess.run(command, cwd=cwd)
        if result.returncode != 0:
            raise RuntimeError(f"7-Zip exited with status {result.returncode}.")
        return

    # 7-Zip reads its hidden password from a terminal, not a redirected pipe.
    # Give it a pseudo-terminal and answer the password prompt there. This
    # keeps the passphrase out of argv and avoids asking the user twice.
    import pty
    import select
    import termios

    master, slave = pty.openpty()
    # Disable terminal echo before starting 7-Zip so the passphrase is never
    # written back to the screen by the PTY driver.
    terminal_settings = termios.tcgetattr(slave)
    terminal_settings[3] &= ~termios.ECHO
    termios.tcsetattr(slave, termios.TCSANOW, terminal_settings)

    process = subprocess.Popen(
        command, cwd=cwd, stdin=slave, stdout=slave, stderr=slave,
        close_fds=True,
    )
    os.close(slave)
    prompt_buffer = ""
    prompts_answered = 0

    try:
        while True:
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
                prompt_buffer = (prompt_buffer + chunk.decode("utf-8", errors="ignore"))[-512:]
                lowered = prompt_buffer.lower()
                if ("password" in lowered and
                        ("enter" in lowered or "reenter" in lowered or "re-enter" in lowered or "verify" in lowered)):
                    os.write(master, (password + "\n").encode("utf-8"))
                    prompts_answered += 1
                    prompt_buffer = ""
            elif process.poll() is not None:
                break

        return_code = process.wait()
    finally:
        os.close(master)

    if return_code != 0:
        raise RuntimeError(f"7-Zip exited with status {return_code}.")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def volume_files(folder: Path, archive_name: str) -> list[Path]:
    stem = archive_name + "."
    found = [p for p in folder.iterdir() if p.is_file() and p.name.startswith(stem)
             and p.name[len(stem):].isdigit()]
    if found:
        return sorted(found, key=lambda p: int(p.name[len(stem):]))
    single = folder / archive_name
    return [single] if single.is_file() else []


def write_integrity(folder: Path, archive_name: str, volumes: list[Path], password: str) -> None:
    salt = os.urandom(16)
    manifest = {
        "format": "obscura", "version": 2, "archive": archive_name,
        "encryption": "7z AES-256", "headers_encrypted": True,
        "volumes": [{"name": p.name, "size": p.stat().st_size, "sha256": sha256_file(p)}
                    for p in volumes],
        "kdf": {"name": "scrypt", "n": SCRYPT_N, "r": SCRYPT_R, "p": SCRYPT_P,
                "salt": salt.hex()},
    }
    encoded = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    (folder / MANIFEST).write_bytes(encoded)
    key = derive_key(password, salt)
    signature = hmac.new(key, b"Obscura-2.0-manifest\0" + encoded, hashlib.sha256).hexdigest()
    (folder / SIGNATURE).write_text(signature + "\n", encoding="ascii")


def verify_integrity(folder: Path, password: str) -> tuple[dict, list[Path]]:
    manifest_path, signature_path = folder / MANIFEST, folder / SIGNATURE
    if not manifest_path.is_file() or not signature_path.is_file():
        raise RuntimeError("Integrity manifest is missing.")
    encoded = manifest_path.read_bytes()
    try:
        manifest = json.loads(encoded)
        salt = bytes.fromhex(manifest["kdf"]["salt"])
        expected = signature_path.read_text(encoding="ascii").strip()
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("Integrity manifest is invalid.") from exc
    key = derive_key(password, salt)
    actual = hmac.new(key, b"Obscura-2.0-manifest\0" + encoded, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(actual, expected):
        raise RuntimeError("Passphrase incorrect or manifest has been modified.")
    volumes: list[Path] = []
    for item in manifest.get("volumes", []):
        path = folder / item["name"]
        if not path.is_file():
            raise RuntimeError(f"Missing volume: {item['name']}")
        if path.stat().st_size != item["size"]:
            raise RuntimeError(f"Unexpected size: {item['name']}")
        if not hmac.compare_digest(sha256_file(path), item["sha256"]):
            raise RuntimeError(f"SHA-256 mismatch: {item['name']}")
        volumes.append(path)
    if not volumes:
        raise RuntimeError("Manifest does not contain any archive volumes.")
    return manifest, volumes


def encrypt(binary: str) -> None:
    section("New encrypted archive")
    source = choose_folder(Path.cwd())
    count, total = scan_folder(source)
    if count == 0:
        raise RuntimeError("The selected folder contains no regular files.")
    status("SOURCE", str(source), WHITE)
    status("FILES", f"{count:,} files · {human_size(total)}")

    compression = ask("Compress files? (y/N)", "n").lower() in ("y", "yes")
    level = 0
    if compression:
        while True:
            raw_level = ask("Compression level (1–9)", "5")
            if raw_level.isdigit() and 1 <= int(raw_level) <= 9:
                level = int(raw_level)
                break
            status("ERROR", "Choose a level from 1 to 9.", RED)
    while True:
        try:
            volume_arg, volume_bytes = parse_volume(
                ask("Maximum size per volume (e.g. 2G or none)", "none"))
            break
        except ValueError as exc:
            status("ERROR", str(exc), RED)

    default_output = source.parent / f"{source.name}-obscura-backup"
    output = Path(ask("Output directory", str(default_output))).expanduser().resolve()
    archive_name = ask("Archive name (without extension)", source.name.replace(" ", "-") + "-backup")
    archive_name = re.sub(r"[^A-Za-z0-9._-]", "-", archive_name).strip(".-")
    if not archive_name:
        raise RuntimeError("Archive name is empty.")
    if output == source or source in output.parents:
        raise RuntimeError("Choose an output directory outside the source folder.")
    if output.exists() and any(output.iterdir()):
        raise RuntimeError("Output directory already exists and is not empty.")

    estimated = (total + volume_bytes - 1) // volume_bytes if volume_bytes else 1
    section("Review")
    status("SOURCE", str(source), WHITE)
    status("OUTPUT", str(output), WHITE)
    status("FILES", f"{count:,}")
    status("DATA", human_size(total))
    status("COMPRESSION", f"Enabled · level {level}" if compression else "Disabled")
    status("VOLUME SIZE", volume_arg or "Unlimited")
    status("EST. PARTS", f"about {estimated:,} (actual count may vary)")
    print(paint("  AES-256 · encrypted filenames · SHA-256 + HMAC integrity", DIM))
    if ask("Start encryption? (y/N)", "n").lower() not in ("y", "yes"):
        status("CANCELLED", "Nothing has been encrypted.", YELLOW)
        return

    password = get_password(confirm=True)
    output.mkdir(parents=True, exist_ok=True)
    archive_path = output / f"{archive_name}.7z"
    args = ["a", "-t7z", "-mhe=on", f"-mx={level if compression else 0}", "-bsp1"]
    if volume_arg:
        args.append(f"-v{volume_arg}")
    args.extend([str(archive_path), source.name])
    section("Encrypting")
    print("  Passing the confirmed passphrase through a private terminal session...")
    try:
        run_7zip(binary, args, password, cwd=source.parent)
        volumes = volume_files(output, archive_path.name)
        if not volumes:
            raise RuntimeError("7-Zip finished but no archive volumes were found.")
        section("Integrity")
        status("HASHING", f"Creating SHA-256 checksums for {len(volumes)} volume(s)...")
        write_integrity(output, archive_path.name, volumes, password)
        status("VERIFY", "Testing the encrypted archive with 7-Zip...")
        run_7zip(binary, ["t", str(volumes[0])], password)
        status("COMPLETE", f"Encrypted backup saved to {output}")
        status("PARTS", f"{len(volumes)} volume(s)")
        status("MANIFEST", str(output / MANIFEST))
    except Exception:
        status("WARNING", f"Partial output retained at {output}", YELLOW)
        raise
    finally:
        password = ""


def locate_backup() -> Path:
    folder = Path(ask("Folder containing the Obscura backup",
                      str(Path.cwd() / "obscura-backup"))).expanduser().resolve()
    if not folder.is_dir():
        raise RuntimeError("Backup folder does not exist.")
    return folder


def verify(binary: str, extract: bool = False) -> None:
    section("Restore backup" if extract else "Verify backup")
    folder = locate_backup()
    password = get_password()
    manifest, volumes = verify_integrity(folder, password)
    status("MANIFEST", "HMAC-SHA256 valid")
    status("CHECKSUMS", f"All {len(volumes)} volume(s) match SHA-256")
    status("ARCHIVE", f"{manifest.get('archive', 'archive')} · {manifest.get('encryption', 'unknown')}")
    status("7-ZIP", "Testing encrypted archive...")
    run_7zip(binary, ["t", str(volumes[0])], password)
    status("VERIFIED", "Backup integrity and archive test passed.")
    if extract:
        destination = Path(ask("Restore destination", str(Path.cwd() / "obscura-restored"))).expanduser().resolve()
        if destination.exists() and any(destination.iterdir()):
            raise RuntimeError("Restore destination exists and is not empty.")
        destination.mkdir(parents=True, exist_ok=True)
        status("RESTORE", f"Extracting to {destination}")
        run_7zip(binary, ["x", str(volumes[0]), f"-o{destination}", "-y"], password)
        status("COMPLETE", "Restore finished.")


def main() -> int:
    try:
        binary = find_7zip()
        while True:
            banner()
            print(f"  {paint('1', CYAN)}  Create encrypted archive")
            print(f"  {paint('2', CYAN)}  Restore archive")
            print(f"  {paint('3', CYAN)}  Verify archive")
            print(f"  {paint('4', CYAN)}  Exit")
            choice = ask("Select an option")
            try:
                if choice == "1":
                    encrypt(binary)
                    pause()
                elif choice == "2":
                    verify(binary, extract=True)
                    pause()
                elif choice == "3":
                    verify(binary, extract=False)
                    pause()
                elif choice == "4":
                    print(paint("\n  Stay private. Stay safe.\n", DIM))
                    return 0
                else:
                    status("ERROR", "Choose 1, 2, 3 or 4.", RED)
            except KeyboardInterrupt:
                status("CANCELLED", "Operation interrupted.", YELLOW)
                pause()
            except Exception as exc:
                status("ERROR", str(exc), RED)
                pause()
    except KeyboardInterrupt:
        print()
        return 130
    except Exception as exc:
        print(paint(f"\n  ERROR: {exc}\n", RED))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
