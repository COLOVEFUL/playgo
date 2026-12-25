"""发行演练的进程生命周期测试，不实际联网或占用服务端口。"""

import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from rehearse import execute


class PrepareTests(unittest.TestCase):
    def test_preparation_waits_for_the_installer(self):
        # 用受控调用表示下载耗时，防止测试本身也要依赖慢网。
        def slow_installer(args, *, timeout, **_):
            if timeout is not None and timeout < 240:
                raise subprocess.TimeoutExpired(args, timeout)
            return subprocess.CompletedProcess(args, 0, "准备完成".encode())

        with patch("rehearse.subprocess.run", side_effect=slow_installer):
            result = execute(Path("独立目录"), 1234, {}, "--prepare")
            self.assertEqual(result, "准备完成")

    def test_installation_failure_is_visible(self):
        with patch(
            "rehearse.subprocess.run", return_value=subprocess.CompletedProcess([], 1, b"uv failed")
        ):
            with self.assertRaisesRegex(RuntimeError, "uv failed"):
                execute(Path("独立目录"), 1234, {}, "--prepare")


if __name__ == "__main__":
    unittest.main()
