"""Create test content with spaces/brackets in the names, plus matching .torrent files."""
import os
import sys
from pathlib import Path

import libtorrent as lt

root = Path(sys.argv[1])
show = root / "My Show [1080p]"
show.mkdir(parents=True, exist_ok=True)
(show / "Episode 01.txt").write_text("hello")
single_dir = root / "single files"
single_dir.mkdir(parents=True, exist_ok=True)
(single_dir / "my movie (2024).bin").write_bytes(os.urandom(40000))


def make(content: Path, out: Path) -> None:
    fs = lt.file_storage()
    lt.add_files(fs, str(content))
    t = lt.create_torrent(fs)
    lt.set_piece_hashes(t, str(content.parent))
    out.write_bytes(lt.bencode(t.generate()))


make(show, root / "show.torrent")
make(single_dir / "my movie (2024).bin", root / "single.torrent")
print("created")
