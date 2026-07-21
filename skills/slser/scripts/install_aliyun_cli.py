#!/usr/bin/env python3
"""安装 aliyun CLI（Linux / macOS / Windows 三平台）。

- Linux/macOS: 调官方 bash 安装脚本（自动检测架构、版本、写 /usr/local/bin + PATH）
- Windows: 下载官方 zip 到 %LOCALAPPDATA%/AliyunCLI，解压，加用户 PATH

参考: https://help.aliyun.com/zh/cli/install-zh
用法: python install_aliyun_cli.py
"""
import os
import platform
import subprocess
import sys
import urllib.request
import zipfile
import io
from pathlib import Path

WIN_ZIP = "https://aliyuncli.alicdn.com/aliyun-cli-windows-latest-amd64.zip"
UNIX_INSTALLER = "https://aliyuncli.alicdn.com/install.sh"


def detect_platform() -> str:
    s = platform.system()
    if s == "Windows":
        return "windows"
    if s == "Darwin":
        return "macos"
    return "linux"


def install_unix() -> int:
    """Linux/macOS: 官方 bash 脚本。ponytail: 不重写官方已做好的架构/版本/PATH 逻辑。"""
    print(f"⬇️  运行官方安装脚本: {UNIX_INSTALLER}")
    cmd = f'/bin/bash -c "$(curl -fsSL {UNIX_INSTALLER})"'
    return subprocess.run(cmd, shell=True).returncode


def install_windows(install_dir: str | None = None) -> int:
    """Windows: 下载 zip → 解压 → 加用户 PATH（PowerShell 安全追加，避免 setx 截断）。"""
    dest = Path(install_dir) if install_dir else Path(os.environ["LOCALAPPDATA"]) / "AliyunCLI"
    dest.mkdir(parents=True, exist_ok=True)
    print(f"⬇️  下载 {WIN_ZIP}")
    data = urllib.request.urlopen(WIN_ZIP, timeout=180).read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(dest)
    # 加用户 PATH（PowerShell，不截断、不重复）
    ps = (
        f"$d='{dest}';"
        "$p=[Environment]::GetEnvironmentVariable('Path','User');"
        "if($p -notlike \"*$d*\"){[Environment]::SetEnvironmentVariable('Path',\"$p;$d\",'User')}"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False)
    print(f"✅ 装到 {dest}，已加用户 PATH（新终端生效）")
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass
    import argparse
    p = argparse.ArgumentParser(description="安装 aliyun CLI（三平台）")
    p.add_argument("--install-dir", help="Windows 自定义安装目录")
    args = p.parse_args(argv)

    plat = detect_platform()
    print(f"platform: {plat}")
    if plat == "windows":
        return install_windows(args.install_dir)
    return install_unix()


if __name__ == "__main__":
    sys.exit(main())
