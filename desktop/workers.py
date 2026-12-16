"""Background operations shared by the Obscura Desktop interface."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QThread, Signal

import obscura as core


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
        core.run_7zip(binary, args, o["password"], cwd=source.parent)
        volumes = core.volume_files(output, archive.name)
        if not volumes:
            raise RuntimeError("7-Zip finished but no archive volumes were found.")
        self.progress.emit(f"Generating SHA-256 checksums for {len(volumes)} volume(s)…")
        core.write_integrity(output, archive.name, volumes, o["password"])
        self.progress.emit("Testing the encrypted archive…")
        core.run_7zip(binary, ["t", str(volumes[0])], o["password"])
        return f"Backup created and tested successfully.\n\n{output}\n\n{len(volumes)} volume(s) · {count:,} files"

    def _verify(self, restore: bool) -> str:
        o = self.options
        folder = Path(o["folder"]).expanduser().resolve()
        if not folder.is_dir():
            raise RuntimeError("The selected backup folder does not exist.")
        self.progress.emit("Authenticating the manifest and checking volume hashes…")
        manifest, volumes = core.verify_integrity(folder, o["password"])
        self.progress.emit("Testing the encrypted archive with 7-Zip…")
        core.run_7zip(core.find_7zip(), ["t", str(volumes[0])], o["password"])
        if not restore:
            return f"Backup verified successfully.\n\n{manifest.get('archive', 'Archive')}\n{len(volumes)} volume(s) · HMAC-SHA256 and SHA-256 valid"
        destination = Path(o["destination"]).expanduser().resolve()
        if destination.exists() and any(destination.iterdir()):
            raise RuntimeError("The restore destination must be empty.")
        destination.mkdir(parents=True, exist_ok=True)
        self.progress.emit(f"Restoring files to {destination}…")
        core.run_7zip(core.find_7zip(), ["x", str(volumes[0]), f"-o{destination}", "-y"], o["password"])
        return f"Restore completed.\n\nFiles extracted to:\n{destination}"
