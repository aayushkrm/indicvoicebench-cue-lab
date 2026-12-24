"""Local POSIX file boundaries for the optional fictional-control evaluator.

No networking, credentials, automatic file discovery, or arbitrary overwrite.
"""
from __future__ import annotations
import os
from pathlib import Path
import secrets
import stat
import unicodedata

MAX_REPORT_BYTES = 8_000_000


class LocalIOError(ValueError):
    """Fixed local error text; never include caller path or file contents."""


def require(ok, message):
    if not ok:
        raise LocalIOError(message)


def file_path(raw_path):
    """Gate caller syntax before Path can remove a terminal slash or dot."""
    try:
        raw = os.fspath(raw_path)
    except TypeError:
        raise LocalIOError("Choose a regular file path.") from None
    require(type(raw) is str and bool(raw), "Choose a regular file path.")
    require(not any(unicodedata.category(ch).startswith("C") or
                    unicodedata.category(ch) in {"Zl", "Zp"} for ch in raw),
            "File paths must not contain control or line-separator characters.")
    syntax = raw.replace(os.altsep, os.sep) if os.altsep else raw
    require(syntax.rsplit(os.sep, 1)[-1] not in ("", ".", ".."),
            "Choose a file, not directory-indicating path syntax.")
    return Path(raw)


def _fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _same_inode(a, b):
    return a.st_ino != 0 and (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)


def _require_platform():
    require(os.name == "posix" and all(hasattr(os, k) for k in
            ("O_NOFOLLOW", "O_NONBLOCK", "O_DIRECTORY", "geteuid")),
            "This evaluator requires local POSIX no-follow file support.")


def read_regular(path, limit):
    """Read the exact selected regular file once with a bounded descriptor read."""
    p = file_path(path)
    _require_platform()
    try:
        selected = os.lstat(p)
        require(stat.S_ISREG(selected.st_mode) and selected.st_ino != 0,
                "Choose a regular dataset file, not a symbolic link or special file.")
        require(0 < selected.st_size <= limit, "Dataset size is outside the local limit.")
        fp = _fingerprint(selected)
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(p, flags)
        try:
            before = os.fstat(fd)
            require(stat.S_ISREG(before.st_mode) and _fingerprint(before) == fp,
                    "The selected dataset changed before reading.")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                raw = stream.read(limit + 1)
            after = os.fstat(fd)
            path_after = os.lstat(p)
            require(len(raw) == selected.st_size and len(raw) <= limit and
                    _fingerprint(after) == fp and _fingerprint(path_after) == fp,
                    "The selected dataset changed during reading.")
        finally:
            os.close(fd)
    except LocalIOError:
        raise
    except (OSError, TypeError, ValueError, OverflowError):
        raise LocalIOError("Cannot safely read the selected dataset.") from None
    return raw


def _owner_controlled_directory(info):
    needed = stat.S_IWUSR | stat.S_IXUSR
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and (info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)) == 0
            and (info.st_mode & needed) == needed)


class ExclusiveJSONOutput:
    """Pin a selected owner-controlled directory and publish one complete new file.

    Local POSIX directory descriptors and exclusive hard links are required.
    No existing target is replaced and no in-place partial target is written.
    A same-UID process modifying a caller-owned directory is not a trust boundary.
    """
    def __init__(self, path):
        self.path = file_path(path)
        require(self.path.suffix.lower() == ".json", "Choose a new .json report filename.")
        self.name = self.path.name
        self.fd = None
        self.initial = None

    def __enter__(self):
        _require_platform()
        require(all(f in os.supports_dir_fd for f in (os.open, os.stat, os.link, os.unlink, os.access))
                and os.stat in os.supports_follow_symlinks and os.link in os.supports_follow_symlinks,
                "This evaluator requires local POSIX directory-descriptor support.")
        try:
            selected = os.lstat(self.path.parent)
            require(_owner_controlled_directory(selected),
                    "Choose an existing owner-controlled writable and searchable non-symlink report directory.")
            self.fd = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW |
                              getattr(os, "O_CLOEXEC", 0))
            self.initial = os.fstat(self.fd)
            require(_same_inode(selected, self.initial), "The selected report directory changed.")
            self._check_parent()
            self._require_absent()
            return self
        except LocalIOError:
            self.close()
            raise
        except (OSError, ValueError, TypeError):
            self.close()
            raise LocalIOError("Cannot safely use the selected report directory.") from None

    def _check_parent(self):
        selected = os.lstat(self.path.parent)
        current = os.fstat(self.fd)
        require(_same_inode(selected, self.initial) and _same_inode(current, self.initial)
                and _owner_controlled_directory(selected) and _owner_controlled_directory(current),
                "The selected report directory changed or is not owner-controlled.")
        require(os.access(".", os.W_OK | os.X_OK, dir_fd=self.fd,
                          effective_ids=os.access in os.supports_effective_ids),
                "The selected report directory is not writable and searchable.")

    def _require_absent(self):
        try:
            os.stat(self.name, dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        raise LocalIOError("The report filename already exists; choose a new name.")

    def close(self):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                raise LocalIOError("Could not close the selected report directory safely.") from None
            finally:
                self.fd = None

    def __exit__(self, *_):
        self.close()

    def save(self, raw):
        """Write a private complete temp file, then atomically link the new target."""
        require(self.fd is not None, "Validate the report directory before writing.")
        require(type(raw) is bytes and 0 < len(raw) <= MAX_REPORT_BYTES,
                "Report bytes are outside the local output limit.")
        temp = ".cue-inr-" + secrets.token_hex(16) + ".tmp"
        created = False
        published = False
        identity = None
        try:
            self._check_parent()
            self._require_absent()
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            fd = os.open(temp, flags, 0o600, dir_fd=self.fd)
            created = True
            try:
                identity = os.fstat(fd)
                require(stat.S_ISREG(identity.st_mode) and identity.st_uid == os.geteuid(),
                        "Cannot verify the temporary report file.")
                os.fchmod(fd, 0o600)
                with os.fdopen(fd, "wb", closefd=False) as stream:
                    require(stream.write(raw) == len(raw), "Could not write the complete temporary report.")
                    stream.flush()
                    os.fsync(fd)
                complete = os.fstat(fd)
                require(_same_inode(identity, complete) and complete.st_size == len(raw) and
                        stat.S_IMODE(complete.st_mode) == 0o600,
                        "Could not verify the complete temporary report.")
            finally:
                os.close(fd)
            self._check_parent()
            self._require_absent()
            current = os.stat(temp, dir_fd=self.fd, follow_symlinks=False)
            require(stat.S_ISREG(current.st_mode) and _fingerprint(current) == _fingerprint(complete),
                    "The temporary report changed before publication.")
            # An exclusive hard link fails if any target entry already exists.
            os.link(temp, self.name, src_dir_fd=self.fd, dst_dir_fd=self.fd, follow_symlinks=False)
            published = True
            # Linking changes ctime and link count; check the inode/size/mode/mtime.
            named = os.stat(self.name, dir_fd=self.fd, follow_symlinks=False)
            require(_same_inode(named, complete) and named.st_size == len(raw)
                    and stat.S_IMODE(named.st_mode) == 0o600 and named.st_mtime_ns == complete.st_mtime_ns,
                    "Report publication could not be verified; inspect the selected directory.")
            self._check_parent()
        except LocalIOError:
            if published:
                raise LocalIOError("Report publication occurred, but final verification failed; inspect the selected directory.") from None
            raise
        except (OSError, ValueError, TypeError):
            if published:
                raise LocalIOError("Report publication occurred, but final verification failed; inspect the selected directory.") from None
            raise LocalIOError("Could not publish a complete new report; no existing target was replaced.") from None
        finally:
            if created:
                try:
                    candidate = os.stat(temp, dir_fd=self.fd, follow_symlinks=False)
                    # Never remove an entry whose identity is not the temp file we opened.
                    require(identity is not None and _same_inode(candidate, identity),
                            "Temporary report cleanup could not be verified.")
                    os.unlink(temp, dir_fd=self.fd)
                except (OSError, LocalIOError):
                    if published:
                        raise LocalIOError("A complete report was linked, but temporary cleanup could not be verified; inspect the selected directory.") from None
                    raise LocalIOError("Report not published; temporary cleanup could not be verified.") from None
