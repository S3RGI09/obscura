"""Background operations shared by the Obscura Desktop interface."""
from __future__ import annotations

import os
import re
import select
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal

import obscura as core


def run_7zip_gui(binary: str, args: list[str], password: str, cwd: Path | None = None) -> None:
    """Run 7-Zip with a private PTY so GUI launches never depend on stdout/stdin."""
    if os.name == "nt":
        raise RuntimeError(
            "Secure GUI password input on Windows is not implemented yet. "
            "Use Obscura's command-line interface on Windows for now."
        )

    import pty
    import termios

    command = [binary, *args]
    if args and args[0] == "a":
        command.append("-p")

    master, slave = pty.openpty()
    settings = termios.tcgetattr(slave)
    settings[3] &= ~termios.ECHO
    termios.tcsetattr(slave, termios.TCSANOW, settings)

    process = subprocess.Popen(
        command, cwd=cwd, stdin=slave, stdout=slave, stderr=slave, close_fds=True
    )
    os.close(slave)
    prompt_buffer = ""
    output_tail = ""
    return_code = None
    started = time.monotonic()
    try:
        while True:
            if time.monotonic() - started > 120:
                process.kill()
                process.wait()
                raise RuntimeError(f"7-Zip did not finish within 120 seconds. Last output: {output_tail[-300:]}")
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                decoded = chunk.decode("utf-8", errors="ignore")
                output_tail = (output_tail + decoded)[-1000:]
                prompt_buffer = (prompt_buffer + decoded)[-512:]
                lowered = prompt_buffer.lower()
                if (
                    "password" in lowered
                    and any(word in lowered for word in ("enter", "reenter", "re-enter", "verify"))
                ):
                    os.write(master, (password + "\\n").encode("utf-8"))
                    prompt_buffer = ""
            elif process.poll() is not None:
                break
        return_code = process.wait()
    except BaseException:
        process.terminate()
        process.wait()
        raise
    finally:
        os.close(master)

    if return_code != 0:
        raise RuntimeError(f"7-Zip exited with status {return_code}.")


class OperationWorker(QThread):
    progress = Signal(str)
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, operation: str, **options):
        super().__init__()
        self.operation = operation
        self.options = options

    def run(self) -> None:
        try:
            if self.operation == "create":
                result = self._create()
            elif self.operation == "verify":
                result = self._verify(restore=False)
            elif self.operation == "restore":
                result = self._verify(restore=True)
            else:
                raise ValueError("Unknown operation.")
            self.succeeded.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            # Drop our reference to the passphrase as soon as the operation ends.
            self.options["password"] = ""

    def _create(self) -> str:
        o = self.options
        source = Path(o["source"]).expanduser().resolve()
        output = Path(o["output"]).expanduser().resolve()
        name = re.sub(r"[^A-Za-z0-9._-]", "-", o["name"]).strip(".-")
        if not source.is_dir():
            raise RuntimeError("The source folder does not exist.")
        if not name:
            raise RuntimeError("Choose a valid archive name.")
        if output == source or source in output.parents:
            raise RuntimeError("The output folder must be outside the source folder.")
        if output.exists() and any(output.iterdir()):
            raise RuntimeError("The output folder must be empty.")
        count, total = core.scan_folder(source)
        if count == 0:
            raise RuntimeError("The selected folder contains no regular files.")
        binary = core.find_7zip()
        output.mkdir(parents=True, exist_ok=True)
        archive = output / f"{name}.7z"
        compression = bool(o["compression"])
        level = int(o["level"]) if compression else 0
        args = ["a", "-t7z", "-mhe=on", f"-mx={level}", "-bsp1"]
        volume_arg, _ = core.parse_volume(o["volume"])
        if volume_arg:
            args.append(f"-v{volume_arg}")
        args.extend([str(archive), source.name])
        self.progress.emit(f"Encrypting {count:,} files ({core.human_size(total)})…")
        run_7zip_gui(binary, args, o["password"], cwd=source.parent)
        volumes = core.volume_files(output, archive.name)
        if not volumes:
            raise RuntimeError("7-Zip finished but no archive volumes were found.")
        self.progress.emit(f"Generating SHA-256 checksums for {len(volumes)} volume(s)…")
        core.write_integrity(output, archive.name, volumes, o["password"])
        self.progress.emit("Testing the encrypted archive…")
        run_7zip_gui(binary, ["t", str(volumes[0])], o["password"])
        return f"Backup created and tested successfully.\\n\\n{output}\\n\\n{len(volumes)} volume(s) · {count:,} files"

    def _verify(self, restore: bool) -> str:
        o = self.options
        folder = Path(o["folder"]).expanduser().resolve()
        if not folder.is_dir():
            raise RuntimeError("The selected backup folder does not exist.")
        self.progress.emit("Authenticating the manifest and checking volume hashes…")
        manifest, volumes = core.verify_integrity(folder, o["password"])
        self.progress.emit("Testing the encrypted archive with 7-Zip…")
        run_7zip_gui(core.find_7zip(), ["t", str(volumes[0])], o["password"])
        if not restore:
            return f"Backup verified successfully.\\n\\n{manifest.get('archive', 'Archive')}\\n{len(volumes)} volume(s) · HMAC-SHA256 and SHA-256 valid"
        destination = Path(o["destination"]).expanduser().resolve()
        if destination.exists() and any(destination.iterdir()):
            raise RuntimeError("The restore destination must be empty.")
        destination.mkdir(parents=True, exist_ok=True)
        self.progress.emit(f"Restoring files to {destination}…")
        run_7zip_gui(core.find_7zip(), ["x", str(volumes[0]), f"-o{destination}", "-y"], o["password"])
        return f"Restore completed.\\n\\nFiles extracted to:\\n{destination}"
