"""Download only missing pinned public inputs. Existing files must match SHA-256."""

import json
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

MANIFEST = Path(__file__).resolve().parents[1] / "app/seeds/open_bank/sources.json"


def inputs(folder, download=False):
    folder.mkdir(exist_ok=True, parents=True)
    for name, spec in json.loads(MANIFEST.read_text("utf8")).items():
        path = folder / name
        if download and not path.exists():
            tmp = None
            try:
                with NamedTemporaryFile(dir=folder, delete=False) as out:
                    tmp = Path(out.name)
                    with urlopen(spec["url"], timeout=120) as response:
                        while part := response.read(1024 * 1024):
                            out.write(part)
                verify(tmp, spec["sha256"])
                tmp.replace(path)
            finally:
                if tmp:
                    tmp.unlink(missing_ok=True)
        else:
            verify(path, spec["sha256"])
        yield path


def verify(path, expected):
    digest = sha256()
    with path.open("rb") as stream:
        while part := stream.read(1024 * 1024):
            digest.update(part)
    if digest.hexdigest() != expected:
        raise ValueError(f"{path.name}: 内容与来源清单不符，已停止，请单独核实来源版本")


if __name__ == "__main__":
    for path in inputs(Path(sys.argv[1]), download=True):
        print("OK", path.name)
