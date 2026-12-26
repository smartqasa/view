"""Build a reproducible, config-root-relative install archive. Standard library only."""

import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
COMPONENT = ROOT / "custom_components" / "smartqasa_view"


def package(output: Path = ROOT / "build") -> Path:
    version = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))["version"]
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"smartqasa_view-{version}.zip"
    with ZipFile(target, "w") as archive:
        for path in sorted(COMPONENT.rglob("*")):
            if not path.is_file() or (
                path.suffix not in {".py", ".json", ".png", ".js"}
                and path != COMPONENT / "services.yaml"
            ):
                continue
            info = ZipInfo(path.relative_to(ROOT).as_posix())
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            content = path.read_bytes()
            if path.suffix != ".png":
                content = content.replace(b"\r\n", b"\n")
            archive.writestr(info, content, compress_type=ZIP_DEFLATED)
    with ZipFile(target) as archive:
        inventory = {name: sha256(archive.read(name)).hexdigest() for name in archive.namelist()}
    target.with_suffix(".inventory.json").write_bytes(
        (json.dumps(inventory, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    return target


if __name__ == "__main__":
    print(package())
