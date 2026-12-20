# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=truenas-scale-build
# AI-NOTICE:Repository=https://github.com/pi0n00r/truenas-scale-build
import errno
import hashlib
import logging
import os
import re
import shutil
import tempfile
from pathlib import Path

from .exceptions import CallError
from .image.utils import run_in_chroot
from .utils.kernel import get_kernel_version
from .utils.manifest import get_manifest
from .utils.paths import TMP_DIR, PKG_DIR
from .utils.run import run

logger = logging.getLogger(__name__)


def mounted_paths_under(directory):
    """Find mounts in a tree, including bind mounts on the same filesystem."""
    root = os.path.realpath(directory)
    with open('/proc/self/mountinfo') as stream:
        mounts = []
        for line in stream:
            fields = line.split()
            if len(fields) < 5:
                raise RuntimeError('Invalid mountinfo entry during extension cleanup')
            mount = re.sub(r'\\([0-7]{3})', lambda match: chr(int(match.group(1), 8)), fields[4])
            if os.path.commonpath((root, os.path.realpath(mount))) == root:
                mounts.append(mount)
    return mounts


def build_extensions(rootfs_image, dst_dir):
    # The rootfs already occupies tmpfs. Two more unpacked copies there can
    # exhaust a 20 GiB builder while the NVIDIA installer extracts its payload.
    extension_root = tempfile.mkdtemp(prefix="extensions-", dir=TMP_DIR)
    chroot = os.path.join(extension_root, "chroot")
    chroot_base = os.path.join(extension_root, "base")

    try:
        os.makedirs(chroot_base)
        run(["unsquashfs", "-dest", chroot_base, rootfs_image])

        selected = [(DevToolsExtension, "dev-tools")]
        if "nvidia" in get_manifest().get("extensions", {}):
            selected.append((NvidiaExtension, "nvidia"))
        for klass, name in selected:
            klass(rootfs_image, chroot_base, chroot).build(name, f"{dst_dir}/{name}.raw")
    finally:
        mounted = mounted_paths_under(extension_root)
        if mounted:
            raise RuntimeError(f"Cannot remove mounted extension directory: {mounted}")
        shutil.rmtree(extension_root)


class Extension:
    def __init__(self, base_image: str, chroot_base: str, chroot: str):
        """
        :param base_image: rootfs squashfs image path
        :param chroot_base: a path where `base_image` is extracted
            (it will be used to compare which files were modified and should be included in the extension image)
        :param chroot: a path which will be used as chroot for extension install
        """
        self.base_image = base_image
        self.chroot_base = chroot_base
        self.chroot = chroot

    def build(self, name, dst_path):
        if os.path.exists(self.chroot):
            shutil.rmtree(self.chroot)
        os.makedirs(self.chroot)

        run(["unsquashfs", "-dest", self.chroot, self.base_image])

        mounts = []
        try:
            for target, command in (
                (os.path.join(self.chroot, "proc"), ["mount", "proc", os.path.join(self.chroot, "proc"), "-t", "proc"]),
                (os.path.join(self.chroot, "sys"), ["mount", "sysfs", os.path.join(self.chroot, "sys"), "-t", "sysfs"]),
                (os.path.join(self.chroot, "packages"), ["mount", "--bind", PKG_DIR, os.path.join(self.chroot, "packages")]),
            ):
                os.makedirs(target, exist_ok=True)
                try:
                    run(command)
                except (CallError, OSError):
                    if os.path.ismount(target):
                        mounts.append(target)
                    raise
                mounts.append(target)

            shutil.copyfile("/etc/resolv.conf", f"{self.chroot}/etc/resolv.conf")
            self.build_impl()
        finally:
            failed = []
            for target in reversed(mounts):
                try:
                    run(["umount", target])
                except (CallError, OSError) as exc:
                    logger.error('Cannot unmount extension path %s: %s', target, exc)
                    failed.append(target)
            if failed:
                raise RuntimeError(f"Cannot unmount extension paths: {failed}")

        self.build_extension(name, dst_path)

    def build_impl(self):
        raise NotImplementedError

    def build_extension(self, name, dst_path):
        changed_files = set()
        changes = run(
            ["rsync", "-aicn", "--out-format=%n", f"{self.chroot}/", f"{self.chroot_base}/"],
            log=False,
        ).stdout.splitlines()
        for name_in_root in changes:
            relative = Path(name_in_root)
            if relative.is_absolute() or ".." in relative.parts:
                raise RuntimeError(f"Unsafe extension path from rsync: {name_in_root!r}")
            source = Path(self.chroot) / relative
            if source.is_file() or source.is_symlink():
                changed_files.add(relative.as_posix())

        sysext_files = {
            path for path in changed_files if path.startswith("usr/") and not path.startswith("usr/src/")
        }
        if not sysext_files:
            raise RuntimeError(f"{name} extension has no changed /usr files")

        for root, dirs, files in os.walk(self.chroot, topdown=False):
            for f in files:
                path = os.path.relpath(os.path.abspath(os.path.join(root, f)), self.chroot)
                if path not in sysext_files:
                    os.unlink(os.path.join(root, f))

            for d in dirs:
                try:
                    os.rmdir(os.path.join(root, d))
                except NotADirectoryError:
                    os.unlink(os.path.join(root, d))  # It's a symlink
                except OSError as e:
                    if e.errno == errno.ENOTEMPTY:
                        pass
                    else:
                        raise

        os.makedirs(f"{self.chroot}/usr/lib/extension-release.d", exist_ok=True)
        with open(f"{self.chroot}/usr/lib/extension-release.d/extension-release.{name}", "w") as f:
            f.write("ID=_any\n")

        run(["mksquashfs", self.chroot, dst_path, "-comp", "xz"])

    def run(self, cmd: list[str]):
        run_in_chroot(cmd, chroot=self.chroot)


class DevToolsExtension(Extension):
    def build_impl(self):
        # Make `install-dev-tools` think that this is not necessary
        os.unlink(os.path.join(self.chroot, "usr/local/libexec/disable-rootfs-protection"))

        self.run(["install-dev-tools"])


class NvidiaExtension(Extension):
    binaries = ("apt", "apt-config", "dpkg")
    temporary_packages = ["gcc", "make", "pkg-config"]
    permanent_packages = ["libvulkan1", "vulkan-validationlayers"]
    toolkit_version = "1.20.2-1"
    toolkit_packages = (
        "libnvidia-container1",
        "libnvidia-container-tools",
        "nvidia-container-toolkit-base",
        "nvidia-container-toolkit",
    )
    expected_sha256 = {
        "NVIDIA-Linux-x86_64-580.173.02-no-compat32.run": "e90b79270cfc12fc9374721df4831c6cf0ec332f8ce993c40bb018b0e28bf238",
        "libnvidia-container-tools_1.20.2-1_amd64.deb": "a0ded4571083019155661eb53b5fd967d9b83bf7c68516d7e6f489c80caf6946",
        "libnvidia-container1_1.20.2-1_amd64.deb": "466e48e38325bd72ebda9d91653c36f44e71ef9bc261f949689132c892835a4b",
        "nvidia-container-toolkit-base_1.20.2-1_amd64.deb": "a6bd7f3a94b0b53b9748872709e70e810473081de0e836a59405073012c49368",
        "nvidia-container-toolkit_1.20.2-1_amd64.deb": "3ea74794dc7fd88526da6fece9fb142e976efac232892fa4c870a96a9708316b",
    }

    def build_impl(self):
        kernel_version = get_kernel_version(self.chroot)

        for binary in self.binaries:
            os.unlink(os.path.join(self.chroot, f"usr/local/bin/{binary}"))
            os.chmod(os.path.join(self.chroot, f"usr/bin/{binary}"), 0o755)

        local_dir, filenames = self.prepare_nvidia_inputs()
        try:
            self.run(["apt", "update"])
            self.run(["apt", "-y", "install"] + self.temporary_packages + self.permanent_packages + [
                f"/tmp/genasis-nvidia-input/{name}" for name in filenames[1:]
            ])
            self.install_nvidia_driver(kernel_version, local_dir / filenames[0])
            self.run(["apt", "-y", "remove"] + self.temporary_packages)
            self.run(["apt", "-y", "autoremove"])
        finally:
            shutil.rmtree(local_dir)

    def prepare_nvidia_inputs(self):
        input_path = os.environ.get("GENASIS_NVIDIA_INPUT_DIR")
        if not input_path:
            raise RuntimeError("Set GENASIS_NVIDIA_INPUT_DIR to the archived NVIDIA input directory")
        source_dir = Path(input_path)
        version = get_manifest()["extensions"]["nvidia"]["current"]
        filenames = (f"NVIDIA-Linux-x86_64-{version}-no-compat32.run",) + tuple(
            f"{package}_{self.toolkit_version}_amd64.deb" for package in self.toolkit_packages
        )
        checksum_file = source_dir / "SHA256SUMS"
        checksums = {}
        for line in checksum_file.read_text().splitlines():
            digest, filename = line.split(None, 1)
            checksums[filename.lstrip("* ")] = digest
        for filename in filenames:
            path = source_dir / filename
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != checksums.get(filename) or digest != self.expected_sha256.get(filename):
                raise RuntimeError(f"NVIDIA input checksum mismatch: {filename}")
        destination = Path(self.chroot) / "tmp/genasis-nvidia-input"
        destination.mkdir(parents=True, exist_ok=False)
        for filename in filenames:
            shutil.copy2(source_dir / filename, destination / filename)
            with (destination / filename).open('rb') as stream:
                copied_digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if copied_digest != checksums[filename] or copied_digest != self.expected_sha256[filename]:
                raise RuntimeError(f"Copied NVIDIA input checksum mismatch: {filename}")
        os.chmod(destination / filenames[0], 0o755)
        return destination, filenames

    def install_nvidia_driver(self, kernel_version, driver):

        self.run(
            [
                f"/tmp/genasis-nvidia-input/{driver.name}",
                "--skip-module-load",
                "--silent",
                f"--kernel-name={kernel_version}",
                "--allow-installation-with-running-driver",
                "--no-rebuild-initramfs",
                "--kernel-module-type=open"
            ]
        )
