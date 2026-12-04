import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ipv8.test.base import TestBase

from tribler.core.file_manager import reveal_in_file_manager


class TestFileManager(TestBase):
    """
    Tests for showing files and folders in the system file manager.
    """

    def test_missing_path(self) -> None:
        """
        Test if a path that does not exist is refused instead of handed to the file manager.
        """
        with patch("subprocess.Popen") as popen, self.assertRaises(FileNotFoundError):
            reveal_in_file_manager(Path("/does/not/exist/at/all"))
        popen.assert_not_called()

    def test_file_is_never_opened(self) -> None:
        """
        Test if a file is only shown in its folder (Linux: its folder is opened), never opened itself.
        """
        with TemporaryDirectory() as tmp, patch.object(sys, "platform", "linux"), patch("subprocess.Popen") as popen:
            file = Path(tmp) / "run me.exe"
            file.write_bytes(b"")
            reveal_in_file_manager(file)
        popen.assert_called_once_with(["xdg-open", str(Path(tmp))])

    def test_folder(self) -> None:
        """
        Test if a folder is opened itself.
        """
        with TemporaryDirectory() as tmp, patch.object(sys, "platform", "linux"), patch("subprocess.Popen") as popen:
            reveal_in_file_manager(Path(tmp))
        popen.assert_called_once_with(["xdg-open", str(Path(tmp))])
