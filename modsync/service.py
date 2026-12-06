"""High-level ModSync operations the GUI calls.

Remembers which MO2 instance this machine uses, reports and fixes the game's
runtime version, and — only once the user opts in — owns the Syncthing daemon
(one dedicated instance) that shares the instance as a vault. Nothing here starts
Syncthing unless a sync operation needs it. All methods are synchronous/blocking —
the GUI runs them on a worker thread.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import socket
import threading
import time
from collections.abc import Iterable
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from modsync import config, gameversion, pairing_lan, platforms, restore_points, skse, steamos
from modsync.downgrade import engine, recipe
from modsync.games import SKYRIM_SE
from modsync.mo2 import usvfs, vcruntime
from modsync.mo2.launch import (LaunchPlan, Launcher, build_plan, mark_portable, nested_desktop_display,
                                plan_system32, prefix_system32, run_in_prefix)
from modsync.pairing_code import PairingCode
from modsync.state import State
from modsync.steam import appinfo, libraries as libs, prefixes, shortcuts
from modsync.steam.appmanifest import AppManifest, PinChange
from modsync.sync import conflicts, folders, pairing, stignore
from modsync.sync.manager import SyncthingManager

try:
    import fcntl
except ImportError:  # pragma: no cover - not on Windows
    fcntl = None

log = logging.getLogger(__name__)

# Where "Copy from another machine" keeps the files it replaced or set aside,
# one folder per copy. .stignore's "/*" keeps it out of sync.
COPY_ARCHIVE_DIR = ".modsync-before-join"
_FOLDER_BUSY = ("syncing", "sync-preparing", "sync-waiting", "scanning", "scan-waiting", "cleaning")


def _absolute(path: Path | str) -> Path:
    """An absolute path without following symlinks (an instance may live behind
    one on an SD card). Syncthing reads a relative folder or versioning path
    from its own directory, not ours."""
    return Path(os.path.abspath(os.path.expanduser(str(path))))


@contextmanager
def _copy_owner(*, wait: bool = False):
    """True while this process may act on a copy, False while another one does.
    Held for a single step, so the app and the background service take turns.
    With ``wait`` it waits for a step under way elsewhere to finish instead."""
    if fcntl is None:
        yield True
        return
    path = config.config_dir() / "copy.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


@dataclass
class DeviceStatus:
    id: str
    name: str
    connected: bool


@dataclass
class CopyProgress:
    """Where a "Copy from another machine" is (see ``advance_copy``)."""

    phase: str  # "waiting" (for the source) | "indexing" | "receiving" | "setting-aside" | "done"
    source: str  # the name of the machine being copied
    need_items: int = 0
    need_bytes: int = 0
    errors: int = 0
    set_aside: int = 0  # once done: files kept in the archive


@dataclass
class SyncStatus:
    device_id: str
    folder_id: str | None
    configured: bool
    folder_state: str | None
    completion: float | None
    devices: list[DeviceStatus]
    paused: bool = False
    need_items: int = 0  # files and folders this machine knows it hasn't received yet
    copy: CopyProgress | None = None
    conflicts: int = 0  # conflict copies waiting for a choice (see conflicts.find)
    game_folders: list[folders.FolderStatus] = field(default_factory=list)  # the games' folders synced here


@dataclass
class LaunchCheck:
    """What syncing says about starting a game (or its MO2) now. ``blocked``
    means don't; each warning is worth a "Play anyway"."""

    blocked: str = ""
    warnings: list[str] = field(default_factory=list)
    # How much it knows: "off" (nothing syncs for the game here), "known"
    # (Syncthing answered), "unavailable" (no Syncthing running here, or it
    # didn't answer: only the conflicts on disk were looked at).
    sync: str = "off"
    conflicts: int = 0  # conflict copies among the warnings: worth "Review conflicts"

    @property
    def attention(self) -> str:
        """What to say before launching, "" when nothing needs a decision."""
        return self.blocked or (self.warnings[0] if self.warnings else "")


@dataclass
class GameStatus:
    """Everything the dashboard/CLI need to talk about the game's version."""

    installed: gameversion.GameVersion | None
    expected: gameversion.GameVersion | None  # what the setup's record says
    game_dir: Path | None
    language: str
    steam_public_build: int | None
    steam_is_current: bool | None  # does Steam think the install is up to date?
    steam_running: bool
    pending_pin: bool
    recipe_from: str | None
    steam_updating: bool = False  # Steam is mid-download/commit; nothing here is final
    recipe_targets: list[str] = field(default_factory=list)
    recipe_origin: str = ""
    recipe_skipped: str = ""  # why the latest list wasn't used (recipe.Index.skipped)
    skse_runtime: gameversion.GameVersion | None = None  # what the installed SKSE is built for
    skse_runtimes: list[str] = field(default_factory=list)  # all of them, when DLLs for several exist
    skse_source: str = ""  # e.g. "skse64_1_6_1170.dll in the game folder"
    skse_case_duplicates: int = 0  # scripts in Data/Scripts under two spellings (skse.case_duplicates)
    backup_present: bool = False  # a downgrade left the originals in .modsync-downgrade/backup
    backup_stale: bool = False  # ...but the game folder already holds those files again (Steam re-installed)
    backup_from: str | None = None  # the game version the backup came from, per its manifest
    backup_bytes: int = 0
    pinned_by_modsync: bool = False  # a pin record exists, so 'unpin' can put the manifest back
    awaiting_vault_version: bool = False

    @property
    def mismatch(self) -> bool:
        return self.installed is not None and self.expected is not None and self.installed != self.expected

    @property
    def wanted(self) -> gameversion.GameVersion | None:
        """The runtime this setup should be on: the vault's record when it has
        one, otherwise what the installed SKSE was built for."""
        if self.awaiting_vault_version:
            return None
        return self.expected if self.expected is not None else self.skse_runtime

    @property
    def wanted_from(self) -> str:
        """"vault" | "skse" | "" — where ``wanted`` came from."""
        if self.awaiting_vault_version:
            return ""
        if self.expected is not None:
            return "vault"
        return "skse" if self.skse_runtime is not None else ""

    @property
    def recipe_note(self) -> str:
        """Why the list of downgrade patches may be out of date, when it may be."""
        if self.recipe_origin == "unavailable":
            return "ModSync couldn't load its list of downgrade patches."
        used = "the one it saved last time" if self.recipe_origin == "cached" else "the one it came with"
        if self.recipe_skipped == "newer":
            return f"ModSync's latest list of downgrade patches is for a newer ModSync, so it used {used}."
        if self.recipe_skipped == "unreadable":
            return f"ModSync couldn't read its latest list of downgrade patches, so it used {used}."
        if self.recipe_skipped:
            return f"ModSync couldn't download its latest list of downgrade patches, so it used {used}."
        return ""

    @property
    def needs_downgrade(self) -> bool:
        return not self.steam_updating and self.installed is not None and self.wanted is not None and self.installed != self.wanted

    @property
    def can_downgrade_to(self) -> list[str]:
        """Targets the current recipe can reach from what's installed."""
        if self.installed is None or self.recipe_from is None or str(self.installed) != self.recipe_from:
            return []
        return [t for t in self.recipe_targets if t != str(self.installed)]

    @property
    def suggested_target(self) -> str | None:
        """The version to downgrade to, if the recipe can get there from here:
        the vault's, or failing that the one the installed SKSE is built for."""
        if self.needs_downgrade and str(self.wanted) in self.can_downgrade_to:
            return str(self.wanted)
        return None

    @property
    def skse_state(self) -> str:
        """How the SKSE in the game folder relates to the installed game:
        "ok" | "missing" | "wrong" (built for another runtime) | "several" | "".
        Empty while the game version is unknown, Steam is mid-update, or the
        game itself still needs switching — SKSE is the step *after* that."""
        if self.awaiting_vault_version or self.installed is None or self.steam_updating or self.needs_downgrade:
            return ""
        if (self.skse_runtimes and len(self.skse_runtimes) > 1) or self.skse_case_duplicates:
            return "several"
        if self.skse_runtime is None:
            return "missing"
        return "ok" if self.skse_runtime == self.installed else "wrong"

    @property
    def skse_build(self) -> skse.SkseBuild | None:
        """The SKSE build to install here, when one is needed and known."""
        if self.skse_state in ("", "ok"):
            return None
        return skse.build_for(self.installed)

    @property
    def needs_pin(self) -> bool:
        """Steam wants to update; pinning would keep the installed files."""
        return self.steam_is_current is False and not self.steam_updating and not self.awaiting_vault_version

    @property
    def can_unpin(self) -> bool:
        """A ModSync pin is in effect that unpinning would reverse."""
        return self.pinned_by_modsync and self.steam_is_current is True and not self.pending_pin


@dataclass
class RestoreOutcome:
    """What a restore did (see ``ModSyncService.restore_profile``)."""

    preview: restore_points.Preview
    before: str  # the restore point holding how things were just before
    synced: bool  # the vault syncs: the restored files reach the other machines
    paused: bool  # ...but it is paused, so only once it resumes


@dataclass
class PinOutcome:
    applied: bool
    queued: bool
    changes: list[PinChange]
    message: str


def _not_found(exc: Exception) -> bool:
    """Syncthing answered that there's no such folder (a KeyError: the tests' stand-in)."""
    response = getattr(exc, "response", None)
    return isinstance(exc, KeyError) or getattr(response, "status_code", None) == 404


def _event_ids(events) -> list[int]:
    return [e["id"] for e in events or [] if isinstance(e, dict) and isinstance(e.get("id"), int)]


class ModSyncService:
    def __init__(self, manager: SyncthingManager | None = None) -> None:
        self.state = State.load()
        self.launcher = Launcher()
        self._copy_lock = threading.Lock()  # the page's poll and the launch check can overlap
        self.manager = manager or SyncthingManager(
            home=config.syncthing_home(),
            log_file=config.data_dir() / "syncthing.log",
        )

    # --- lifecycle ---
    def ensure_running(self, timeout: float = 40.0) -> None:
        if not self.manager.running:
            self.manager.start(timeout=timeout)
        self._refresh_stignore()
        self._refresh_game_folders()
        self._clear_stand_in_names()
        self._introduce_one_way()
        self._drop_forgotten()
        if self.state.paused_for_play and not self.holds_for_play:
            try:
                self.resume_after_play()
            except Exception as exc:  # the next call tries again
                log.warning("could not resume the folders paused for a game: %s", exc)

    def _clear_stand_in_names(self) -> None:
        """Once: paired machines an older version named after the vault get
        their own names (see ``pairing.clear_stand_in_names``). Only once,
        since a machine's own name can match too: two Decks both called
        "steamdeck"."""
        if self.state.stand_in_names_cleared:
            return
        try:
            with self.manager.client() as client:
                cleared = pairing.clear_stand_in_names(client, [self.state.instance_label, socket.gethostname()])
        except Exception as exc:
            log.info("could not check the paired machines' names: %s", exc)
            return
        self.update_state(stand_in_names_cleared=True)
        if cleared:
            log.info("paired machines take their own names when they connect: %s", ", ".join(d[:7] for d in cleared))

    def _introduce_one_way(self, *, required: bool = False) -> None:
        """Once: pairings made before each pair introduced only one way get
        sorted out (see ``pairing.introduce_one_way``). It must happen before
        this machine pairs with another, or it would turn the new pairing
        around: so under the state's lock, rechecked there (the app and the
        background service each run it), and ``required`` by every way of
        pairing, which fails rather than go ahead without it."""
        if self.state.one_way_introducers:
            return

        def settle(st: State) -> None:
            if st.one_way_introducers:
                return
            with self.manager.client() as client:
                changed = pairing.introduce_one_way(client)
            st.one_way_introducers = True
            if changed:
                log.info("paired machines now introduce one way: %s", ", ".join(d[:7] for d in changed))

        try:
            self.state = State.change(settle)
        except Exception as exc:
            if required:
                raise RuntimeError(f"Syncthing didn't answer while getting ready to pair: {exc}") from exc
            log.info("could not settle which paired machines introduce the others: %s", exc)

    def _drop_forgotten(self) -> list[str]:
        """Remove forgotten machines another machine has passed on again.
        Runs whenever ModSync talks to Syncthing, so one that's back has little
        time to sync. Reads the list under the lock, so a machine being paired
        again right now isn't removed after it was taken off the list."""
        if not self.state.forgotten_devices:
            return []
        try:
            with State.held() as st, self.manager.client() as client:
                self.state = st
                back = pairing.drop_forgotten(client, st.forgotten_devices)
        except Exception as exc:
            log.info("could not check for forgotten machines: %s", exc)
            return []
        for device_id in back:
            log.info("forgot %s… again: another machine passed it on", device_id[:7])
        return back

    _FOLDERS_REFRESH_S = 60.0
    _folders_refreshed_at: float | None = None

    def _refresh_game_folders(self, *, force: bool = False) -> None:
        """Follow games that moved and keep their .stignore current: at most
        once a minute, since everything Syncthing-bound comes through here."""
        now = time.monotonic()
        if not (self.state.game_folders or self.state.held_folders):
            return
        if not force and self._folders_refreshed_at is not None and now - self._folders_refreshed_at < self._FOLDERS_REFRESH_S:
            return
        self._folders_refreshed_at = now
        try:
            with self.manager.client() as client:
                folders.refresh(client)
        except Exception as exc:
            log.info("could not refresh the games' folders: %s", exc)

    def _refresh_stignore(self) -> None:
        """Keep an existing vault's .stignore current with this version of ModSync
        (e.g. so a vault created before the game-version record whitelisted
        ``modsync-vault.json`` starts syncing it). Syncthing watches the file, so
        no restart is needed. Only rewrites when the content actually differs."""
        path = self.state.instance_path
        if not self.state.syncing or not path or not Path(path).is_dir():
            return
        target = Path(path) / ".stignore"
        try:
            if target.read_text(encoding="utf-8") == stignore.stignore_text():
                return
        except OSError:
            pass
        try:
            stignore.write_stignore(path)
        except OSError:
            pass  # read-only instance dir etc.; not worth failing startup over

    def shutdown(self) -> None:
        self.manager.stop()

    def reload_state(self) -> State:
        """Read what is set up from disk: the app and the background service
        each change it."""
        self.state = State.load()
        return self.state

    def update_state(self, **changes) -> State:
        """Change just these fields on disk, never writing back stale others."""
        self.state = State.update(**changes)
        return self.state

    def device_id(self) -> str:
        self.ensure_running()
        return self.manager.device_id()

    # --- the MO2 instance (no sync involved) ---
    def choose_instance(self, instance_path: Path | str, label: str | None = None) -> None:
        """Use this MO2 instance on this machine. Does not touch Syncthing.

        If the instance has no game-version record yet, one is made now (from the
        SKSE that sits next to it when possible), so the dashboard can offer the
        matching downgrade straight away."""
        instance_path = _absolute(instance_path)
        if self.state.syncing and str(instance_path) != self.state.instance_path:
            raise RuntimeError("stop syncing before switching to a different instance")
        log.info("using MO2 instance %s", instance_path)
        self.update_state(instance_path=str(instance_path),
                          instance_label=label or instance_path.name or "Mod Organizer 2")
        if not self.state.awaiting_vault_version and gameversion.VaultMeta.load(instance_path) is None:
            self.record_initial_vault_version()

    def prepare_mo2(self, *, play: bool = False, download: str | None = None) -> tuple[LaunchPlan, str]:
        """Everything Play / Open MO2 needs before MO2 starts, whoever starts it:
        ModSync itself (:meth:`launch_mo2`), Steam's launch hook or a Nexus
        download (``download``, its nxm:// link). Returns the plan and a note
        for the user ("" when there is none)."""
        plan = build_plan(self.state.instance_path, play=play, download=download)
        self.take_restore_point("play")
        note = ""
        try:
            # Only when the prefix's own runtime is too old for MO2 (a hand-made
            # or synced instance); MO2-LINT's prefixes already have a current one.
            vcruntime.ensure_instance_runtime(plan.cwd, system32=plan_system32(plan))
        except (OSError, RuntimeError, ValueError) as exc:
            # MO2 may still work if the prefix has a current runtime; don't block it.
            log.warning("could not add the VC++ runtime to %s: %s", plan.cwd, exc)
            note = (" The Visual C++ runtime MO2 needs could not be downloaded; "
                    "if MO2 closes right away, check the connection and try again.")
        mark_portable(plan)
        return plan, note

    def launch_mo2(self, *, play: bool = False) -> str:
        plan, note = self.prepare_mo2(play=play)
        message = self.launcher.start(plan) + note
        if nested_desktop_display():
            # The VR pointer arrives there as touch, and Qt's touch handling calls
            # USER32.GetPointerFrameTouchInfo, which Wine doesn't implement.
            message += " Use a mouse or the keyboard in MO2 here: the VR pointer makes it close."
        return message

    def prefix_runtime_problems(self) -> list[str]:
        """Why the game prefix's VC++ runtime is too old for this instance's USVFS
        (0.5.7+ uses the runtime of the programs MO2 starts); [] when it's fine or
        doesn't matter."""
        path = self.state.instance_path
        if not path or not vcruntime.usvfs_needs_prefix_runtime(path):
            return []
        try:
            return vcruntime.prefix_runtime_problems(prefix_system32(path))
        except (RuntimeError, OSError) as exc:  # Steam/Proton not ready: nothing to offer yet
            log.info("could not check the prefix's VC++ runtime: %s", exc)
            return []

    def usvfs_status(self) -> usvfs.Status:
        path = self.state.instance_path
        if not path:
            return usvfs.Status("missing", "Choose an installed Mod Organizer 2 instance first.")
        if not usvfs.worth_checking(path):
            return usvfs.Status("not-needed", "This machine does not need the USVFS ARM64 fix.")
        return usvfs.status(path)

    def apply_usvfs_fix(self) -> str:
        return self._change_usvfs(usvfs.apply)

    def restore_usvfs(self) -> str:
        return self._change_usvfs(usvfs.restore)

    def _change_usvfs(self, change) -> str:
        if not self.state.instance_path:
            raise RuntimeError("Choose an MO2 instance first.")
        # A launch from this app that hasn't loaded USVFS yet (Proton still
        # starting) is invisible to usvfs's own process check.
        if self.launcher.running():
            raise RuntimeError("Close Mod Organizer 2 and the game before changing USVFS.")
        return change(self.state.instance_path)

    def install_prefix_runtime(self) -> str:
        """Install Microsoft's VC++ runtime into the game prefix, after backing up
        the DLLs it replaces. Only ever run on the user's request."""
        path = self.state.instance_path
        if not path:
            raise RuntimeError("Choose an MO2 instance first.")
        if self.launcher.running():
            raise RuntimeError("Close Mod Organizer 2 and the game first.")
        system32 = prefix_system32(path)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = vcruntime.backup_prefix_runtime(system32, config.data_dir() / "backups" / f"prefix-vcruntime-{stamp}")
        installer = vcruntime.redist_installer()
        log.info("installing the VC++ runtime into %s (backup in %s)", system32, backup)
        result = run_in_prefix(path, installer, ["/install", "/quiet", "/norestart"])
        if not vcruntime.installer_succeeded(result.returncode):
            log.error("VC++ runtime install failed (%s): %s", result.returncode, result.stdout[-2000:])
            raise RuntimeError(
                f"The Visual C++ runtime installer exited with code {result.returncode}. "
                f"The previous DLLs are backed up in {backup}."
            )
        left = vcruntime.prefix_runtime_problems(system32)
        if left:
            raise RuntimeError(
                "The Visual C++ runtime installer finished, but the prefix still has "
                + "; ".join(left) + f". The previous DLLs are backed up in {backup}."
            )
        return "Installed the Visual C++ runtime into the game's Proton prefix."

    def forget_instance(self) -> None:
        """Stop using the chosen instance (and its vault, if any). Files stay."""
        if self.state.syncing:
            self.stop_sync()
        # Everything about MO2 and its vault goes; the other games, and what
        # this machine knows about its pairings, stay.
        blank = State()

        def forget(st: State) -> None:
            for name in ("instance_path", "folder_id", "instance_label", "awaiting_vault_version", "sync_paused",
                         "copy_phase", "copy_source", "copy_expected", "copy_archive", "set_aside"):
                setattr(st, name, getattr(blank, name))

        self.state = State.change(forget)

    # --- vaults ---
    @staticmethod
    def _new_folder_id() -> str:
        return "modsync-" + secrets.token_hex(8)

    def create_vault(self, instance_path: Path | str, label: str = "Mod Organizer 2") -> PairingCode:
        """This machine holds the canonical setup; start a new vault for it."""
        self.ensure_running()
        instance_path = _absolute(instance_path)
        folder_id = self.state.folder_id or self._new_folder_id()
        with self.manager.client() as client:
            # Pairing is machine-wide: machines already paired for another game get it too.
            pairing.share_instance_folder(client, folder_id, instance_path, folders.peers(client), label=label)
            device_id = client.my_id()
        self._remember(instance_path, folder_id, label)
        log.info("created vault %s for %s", folder_id, instance_path)
        # The creating machine defines which game runtime the vault is built for;
        # joiners receive this file through sync and compare against it.
        if gameversion.VaultMeta.load(instance_path) is None:
            self.record_initial_vault_version()
        return PairingCode(device_id, folder_id, label)

    def join_vault(
        self,
        code: PairingCode,
        instance_path: Path | str,
        *,
        peer_host: str | None = None,
        peer_name: str = "",
        merge: bool = False,
        paired: list[str] | None = None,
    ) -> PairingCode:
        """Join a vault advertised by another machine's pairing code.

        By default this machine becomes a copy of the vault: the folder starts
        receive-only, so nothing here reaches the other machines, and
        ``advance_copy`` sets aside whatever the vault doesn't have before
        syncing both ways. Files here that match are kept as they are, so a
        machine that synced before downloads only what changed. ``merge`` joins
        both ways at once instead: files from both sides end up everywhere and
        where a file differs, the newer one wins.

        ``peer_host`` is the address the peer was reached on during LAN pairing,
        so Syncthing can connect without its own discovery, and ``peer_name``
        the name it gave. Without one, Syncthing names the peer once it connects.

        ``paired``: the machines to share the vault with, all already paired
        here (:meth:`join_kept_vault`); the code's machine is left as it is
        then, rather than paired again.

        A copy of this vault kept here for other machines gives way, and when
        the instance has no mods or downloads yet, its files move in, so
        nothing downloads again (``folders.kept_copy_gives_way``)."""
        if not code.has_vault:
            raise RuntimeError("That code pairs machines that sync only games' folders, not Mod Organizer 2. "
                               "Use the code from the machine whose Mod Organizer 2 setup you want.")
        self.ensure_running()
        instance_path = _absolute(instance_path)
        self.take_restore_point("copy", instance_path)
        label = code.label or self.state.instance_label
        archive = None if merge else self._new_copy_archive(instance_path)
        # The vault's game-version record comes from the machine we're copying;
        # anything written here before joining (choose_instance records the
        # local runtime) would be newer and win Syncthing's conflict resolution,
        # overwriting the real one on every machine.
        local_meta = gameversion.VaultMeta.path(instance_path)
        if local_meta.exists():
            log.info("setting aside local %s before joining; the vault's copy wins", local_meta.name)
            if archive is not None:
                archive.mkdir(parents=True, exist_ok=True)
                shutil.move(local_meta, archive / local_meta.name)
            else:
                local_meta.unlink()
        if paired is None:
            self._introduce_one_way(required=True)
            self._unforget(code.device_id)
        key = code.folder_id.removeprefix(folders.FOLDER_PREFIX)
        spec = folders.vault_spec(key) if code.folder_id.startswith(folders.FOLDER_PREFIX) else None
        with self.manager.client() as client:
            if paired is None:
                pairing.add_peer_device(
                    client,
                    code.device_id,
                    peer_name,
                    addresses=pairing.static_addresses(peer_host),
                    introducer=True,
                )
            with folders.kept_copy_gives_way(client, spec, instance_path) if spec else nullcontext() as kept:
                # The machines the kept copy was shared with keep syncing it with this one.
                had = [d.get("deviceID") for d in (kept.folder or {}).get("devices", [])] if kept else []
                pairing.share_instance_folder(
                    client, code.folder_id, instance_path, [code.device_id, *(paired or []), *filter(None, had)],
                    label=label, receive_only=not merge, versions_dir=archive,
                )
                folders.share_with(client, code.device_id)
                device_id = client.my_id()
                self._remember(instance_path, code.folder_id, label, sync_paused=False, paired=True,
                               copy_phase="" if merge else "receiving",
                               copy_source="" if merge else code.device_id,
                               copy_expected=-1 if merge or code.sequence is None else code.sequence,
                               copy_archive=str(archive) if archive else "", set_aside="",
                               awaiting_vault_version=True)
        if spec is not None:
            self._undecline(key)  # declined when this machine left the vault before
        log.info("joined vault %s from device %s… into %s (%s%s)", code.folder_id, code.device_id[:7],
                 instance_path, "merge" if merge else "copy",
                 ", using the copy kept here" if kept is not None and kept.moved else "")
        return PairingCode(device_id, code.folder_id, label)

    def join_kept_vault(self, instance_path: Path | str, *, merge: bool = False) -> PairingCode:
        """Join the Skyrim vault this machine keeps a copy of for the others:
        they're paired already, so no code is needed. Copies from one that's
        connected now (any of them when none is), and shares the vault with
        every machine the kept copy was shared with. See :meth:`join_vault`."""
        key = folders.kept_vault(self.reload_state())
        if key is None:
            raise RuntimeError("No copy of Skyrim's mods is kept here. Join with the other machine's "
                               "pairing code instead.")
        folder_id = folders.FOLDER_PREFIX + key
        self.ensure_running()
        with self.manager.client() as client:
            me = client.my_id()
            try:
                folder = client.get_folder(folder_id)
            except Exception as exc:
                raise RuntimeError(f"Syncthing doesn't have the copy kept here any more: {exc}") from exc
            forgotten = set(self.state.forgotten_devices)
            others = [d["deviceID"] for d in folder.get("devices", [])
                      if d.get("deviceID") not in (None, "", me) and d["deviceID"] not in forgotten]
            try:
                conns = client.connections().get("connections", {})
            except Exception:
                conns = {}

            def remote_state(device: str) -> str:
                try:
                    return client.completion(folder_id, device).get("remoteState") or ""
                except Exception:
                    return ""

            # The copy is kept for every paired machine, including ones that
            # sync only games and never had the vault: copy from one that
            # shares it, connected first. One Syncthing can't tell about yet
            # (offline since it started) may do; the copy moves on to another
            # if it turns out not to (_copy_from_another).
            states = {d: remote_state(d) for d in others}
        sharing = [d for d in others if states[d] == "valid"]
        maybe = [d for d in others if states[d] not in ("valid", "notSharing")]
        candidates = sharing or maybe
        if not candidates:
            raise RuntimeError("No paired machine shares Skyrim's mods with this one any more. "
                               "Join with the pairing code of the machine that has them instead.")
        source = next((d for d in candidates if (conns.get(d) or {}).get("connected")), candidates[0])
        return self.join_vault(PairingCode(source, folder_id, ""), instance_path, merge=merge,
                               paired=[d for d in others if d != source])

    def _undecline(self, key: str) -> None:
        if key not in State.load().declined_folders:
            return

        def change(st: State) -> None:
            st.declined_folders = [k for k in st.declined_folders if k != key]

        self.state = State.change(change)

    @staticmethod
    def _new_copy_archive(instance_path: Path) -> Path:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        archive = instance_path / COPY_ARCHIVE_DIR / stamp
        n = 1
        while archive.exists():  # never mix two copies' files
            n += 1
            archive = instance_path / COPY_ARCHIVE_DIR / f"{stamp}-{n}"
        return archive

    @staticmethod
    def local_mod_count(instance_path: Path | str) -> int:
        """How many mods and downloads are here already. Above zero, joining
        asks whether to copy (setting these aside) or merge."""
        count = 0
        for name in ("mods", "downloads"):
            try:
                count += sum(1 for p in (Path(instance_path) / name).iterdir()
                             if not p.name.startswith(".") and p.suffix != ".meta")  # MO2's note per download
            except OSError:
                pass
        return count

    # --- copying from another machine ---
    # How long the source's list of files must have stopped growing before it
    # counts as complete. Syncthing sends it in batches back to back; this
    # covers a slow link between two of them.
    INDEX_QUIET_S = 15.0
    # A source whose list never reaches the length it gave with the pairing
    # code (it has reset its database since) is taken as it is after this long.
    INDEX_STALL_S = 300.0

    def advance_copy(self) -> CopyProgress | None:
        """Take a copy from another machine one step further, and say where it
        is. The Sync page and the background service both call this, so a copy
        carries on wherever ModSync runs; a lock file lets one process act at a
        time while any other only reports. Returns None when no copy is under way.

        1. **waiting**: until the source is connected and shares the folder.
        2. **indexing**: until its list of files has arrived. Syncthing calls
           the source "valid" as soon as it shares the folder, before any of
           the list; meanwhile the folder reads idle and 100% complete. So the
           list must reach the length the source gave with the pairing code
           (``copy_expected``, its Syncthing sequence then) and stop growing
           for ``INDEX_QUIET_S``.
        3. **receiving**: until everything on the list is here, with no errors,
           for two polls in a row. Then revert the folder's local changes:
           files the vault doesn't have, and the conflict copies Syncthing made
           of files that differed here. The folder's trash-can versioning moves
           them into the copy's archive.
        4. **setting-aside**: once no local change is left and nothing is
           needed, make the folder send-and-receive without versioning, as a
           vault created here would be."""
        if not self.reload_state().copying:
            return None
        self.ensure_running()
        with self._copy_lock, _copy_owner() as owner, self.manager.client() as client:
            # Another process may have finished or left the copy while this
            # one waited for the locks: act only on what is on disk now.
            st = self.reload_state()
            if not st.copying:
                return None
            identity = (st.folder_id, st.copy_source, st.copy_archive)
            if identity != self._copy_identity:
                self._copy_identity = identity
                self._copy_seen = self._index_seen = None
            conns = client.connections().get("connections", {})
            names = {d["deviceID"]: d.get("name", "") for d in client.devices()}
            return self._copy_step(client, conns, names, act=owner, observe=True)

    def _copy_step(self, client, connections: dict, names: dict[str, str], *,
                   act: bool, observe: bool) -> CopyProgress:
        """One look at the copy, acting on it only with ``act``. Without
        ``observe`` it changes nothing, not even what the gates remember, so
        a status poll between two steps can't make things look settled."""
        st = self.state
        fid, source = st.folder_id, st.copy_source
        name = names.get(source) or "the other machine"
        try:
            status = client.folder_status(fid)
        except Exception as exc:
            log.info("copy: folder status unavailable: %s", exc)
            return CopyProgress("waiting", name)
        errors = int(status.get("pullErrors") or 0) + int(status.get("errors") or 0)
        need = int(status.get("needTotalItems") or 0)
        progress = CopyProgress(st.copy_phase, name, need, int(status.get("needBytes") or 0), errors)
        ready = status.get("state") == "idle" and not need and not errors and not st.sync_paused
        if st.copy_phase == "receiving":
            try:
                remote = client.completion(fid, source)
            except Exception:
                remote = {}
            if not connections.get(source, {}).get("connected") or remote.get("remoteState") != "valid":
                if observe:
                    self._copy_seen = self._index_seen = None
                progress.phase = "waiting"
                if act and st.copy_expected == -1:
                    self._copy_from_another(client, fid, source, connections)
                return progress
            if not self._index_complete(int(remote.get("sequence") or 0), st.copy_expected, observe):
                # A one-off look (`modsync sync status`) has no earlier poll to
                # time the list by; files arriving show it has come.
                if observe or self._index_seen is not None or not need:
                    progress.phase = "indexing"
                return progress
            if not self._copy_settled(status, ready, observe) or not act:
                return progress
            if status.get("receiveOnlyTotalItems"):
                log.info("copy: setting aside %s local change(s)", status.get("receiveOnlyTotalItems"))
                client.revert(fid)
            self.update_state(copy_phase="setting-aside")
            self._copy_seen = None
            progress.phase = "setting-aside"
            return progress
        if not self._copy_settled(status, ready, observe) or not act:
            return progress
        if status.get("receiveOnlyTotalItems"):
            # Written here since the revert (MO2 left open): set that aside too.
            self._revert_again(client, fid, Path(st.copy_archive) if st.copy_archive else None)
            self._copy_seen = None
            return progress
        folder = client.get_folder(fid)
        folder["type"] = "sendreceive"
        folder["versioning"] = dict(pairing.NO_VERSIONING)
        client.put_folder(folder)
        archive = Path(st.copy_archive) if st.copy_archive else None
        kept = self._file_count(archive)
        if archive is not None and not kept:
            shutil.rmtree(archive, ignore_errors=True)
            try:
                archive.parent.rmdir()  # only when no other copy's archive is in it
            except OSError:
                pass
        self.update_state(set_aside=str(archive) if archive is not None and kept else "",
                          copy_phase="", copy_source="", copy_expected=0, copy_archive="")
        log.info("copy finished; %d file(s) set aside in %s", kept, archive)
        return CopyProgress("done", name, set_aside=kept)

    _copy_seen: tuple | None = None
    _index_seen: tuple[int, float] | None = None
    _copy_identity: tuple | None = None

    def _revert_again(self, client, fid: str, archive: Path | None) -> None:
        """Set aside what was written here since the last revert. Trash-can
        versioning keeps one version per path and replaces it, so a second
        revert into the same folder would overwrite what was here before the
        join with what was written during the copy. Each later revert gets a
        folder of its own in the archive. Pointing the folder there restarts
        it, so the revert itself waits for a later, settled poll."""
        folder = client.get_folder(fid)
        versioning = dict(folder.get("versioning") or {})
        current = Path(versioning["fsPath"]) if versioning.get("fsPath") else None  # not Path(""), the CWD
        if archive is not None and self._file_count(current):
            n = 1
            while (archive / f"during-copy-{n}").exists():
                n += 1
            fresh = archive / f"during-copy-{n}"
            fresh.mkdir(parents=True)
            versioning["fsPath"] = str(fresh)
            folder["versioning"] = versioning
            client.put_folder(folder)
            log.info("copy: later changes will be set aside in %s", fresh)
            return
        client.revert(fid)

    def _copy_from_another(self, client, fid: str, source: str, connections: dict) -> None:
        """The machine a copy waits for can't be copied from now (offline, or
        it doesn't share the vault: joined without a code, from a copy kept
        for machines that include ones that sync only games). Copy from a
        connected machine that shares it instead. Only when the join didn't
        say how far its source's list went, which ties the copy to that one
        machine. The switch happens under the state's lock, rechecked there,
        so a machine being forgotten meanwhile isn't chosen."""
        try:
            devices = [d.get("deviceID") for d in client.get_folder(fid).get("devices", [])]
        except Exception:
            return
        forgotten = set(self.state.forgotten_devices)
        for device in devices:
            if (device in (None, "", source) or device in forgotten
                    or not (connections.get(device) or {}).get("connected")):
                continue
            try:
                if client.completion(fid, device).get("remoteState") != "valid":
                    continue
            except Exception:
                continue

            def switch(st: State, device=device) -> None:
                if (st.copying and st.folder_id == fid and st.copy_source == source
                        and st.copy_expected == -1 and device not in st.forgotten_devices):
                    st.copy_source = device

            self.state = State.change(switch)
            if self.state.copy_source == device:
                log.info("copy: %s… can't be copied from now; copying %s from %s… instead",
                         source[:7], fid, device[:7])
            return

    def _copy_settled(self, status: dict, ready: bool, observe: bool) -> bool:
        """Ready now, and nothing changed since the last observed poll."""
        key = tuple(status.get(k) for k in ("sequence", "globalFiles", "globalDirectories", "globalBytes",
                                             "receiveOnlyTotalItems")) if ready else None
        settled = key is not None and key == self._copy_seen
        if observe:
            self._copy_seen = key
        return settled

    def _index_complete(self, received: int, expected: int, observe: bool) -> bool:
        """Has the source's whole list of files arrived? ``received`` is how far
        its list here goes (its Syncthing sequence), ``expected`` how far it
        said it went: 0 for a vault with nothing in it, -1 when its pairing
        code didn't say (an older version, or it couldn't tell)."""
        now = time.monotonic()
        seen = self._index_seen
        if seen is None or seen[0] != received:
            if observe:
                self._index_seen = (received, now)
            quiet = 0.0
        else:
            quiet = now - seen[1]
        if expected < 0:
            # Only the list itself to go on. One that never starts is taken as
            # empty, after as long as a stalled one.
            return quiet >= (self.INDEX_QUIET_S if received > 0 else self.INDEX_STALL_S)
        if received >= expected:  # an empty vault (0) is complete with nothing received
            return quiet >= self.INDEX_QUIET_S
        # Short of what the code promised: the source may have changed since.
        return quiet >= self.INDEX_STALL_S

    @staticmethod
    def _file_count(root: Path | None) -> int:
        if root is None or not root.is_dir():
            return 0
        return sum(len(files) for _root, _dirs, files in os.walk(root))

    def dismiss_set_aside(self, *, delete: bool = False) -> None:
        """Forget the files a finished copy set aside, deleting them if asked."""
        path = self.reload_state().set_aside
        if delete and path:
            archive = Path(path)
            instance = Path(self.state.instance_path or "")
            # Only ever an archive this copy made, inside the instance.
            if archive.parent == instance / COPY_ARCHIVE_DIR:
                shutil.rmtree(archive, ignore_errors=True)
                try:
                    archive.parent.rmdir()
                except OSError:
                    pass
        self.update_state(set_aside="")

    # --- pausing ---
    def pause_sync(self, paused: bool = True) -> None:
        """Pause or resume the vault. Unlike leaving it, pausing keeps Syncthing's
        record of what was in sync, so on resuming the changes made in between
        carry over both ways: a mod removed here while paused is removed there
        too, instead of coming back."""
        if not self.reload_state().folder_id:
            raise RuntimeError("no vault configured on this machine yet")
        self.ensure_running()

        def apply(st: State) -> None:
            # Under the state's lock: the background service pausing or
            # resuming folders for a game, or a restore, can't come in between.
            journal = restore_points.pending(st.instance_path) if st.instance_path else None
            if not paused and journal is not None and journal.get("phase") != "done":
                if journal.get("stuck"):
                    raise RuntimeError(f"Profile {journal.get('profile')} is half restored, so sync stays paused "
                                       "until it is whole. Restore it from a restore point.")
                # A restore under way resumes it once the profile is whole.
                restore_points.note(st.instance_path, resume=st.folder_id)
                st.sync_paused = False
                return
            with self.manager.client() as client:
                folder = client.get_folder(st.folder_id)
                folder["paused"] = paused
                client.put_folder(folder)
            st.sync_paused = paused

        self.state = State.change(apply)
        log.info("%s vault %s", "paused" if paused else "resumed", self.state.folder_id)

    # --- before playing ---
    def launch_check(self) -> LaunchCheck:
        """Whether syncing says to wait before starting MO2 here. Only what
        Syncthing knows: changes another machine made since it was last
        connected can't be known until it connects again."""
        st = self.reload_state()
        if not st.syncing:
            return LaunchCheck()
        status = None
        try:
            # Starting Syncthing here would hold Play up to 40 s, and a daemon
            # that has only just started knows nothing from the others yet.
            if self.manager.running:
                status = self.status()
        except Exception as exc:
            log.info("launch check: sync status unavailable: %s", exc)
        st = self.state  # as status() just read it
        known = "known" if status is not None else "unavailable"
        if st.copy_phase:
            source = status.copy.source if status and status.copy else "the other machine"
            return LaunchCheck(blocked=f"Mods are still being copied from {source}. Play once the copy has "
                                       "finished, so nothing you change here is set aside with it.", sync=known)
        check = LaunchCheck(sync=known)
        if status is not None and not st.sync_paused and (status.need_items or status.folder_state in _FOLDER_BUSY):
            n = status.need_items
            what = f"{n} change{'' if n == 1 else 's'}" if n else "Some changes"
            check.warnings.append(f"{what} from another machine haven't arrived yet. Changes you make in MO2 "
                                  "now could clash with them.")
        found = self.conflicts()
        if found:
            n = check.conflicts = len(found)
            check.warnings.append(f"{n} file{' was' if n == 1 else 's were'} changed on two machines at once. "
                                  "Until you choose a version under Sync, MO2 uses the newer one.")
        return check

    def syncs_game(self, keys: Iterable[str]) -> bool:
        """Whether any of a game's folders (by key) syncs here, so a launch
        is worth a :meth:`game_launch_check`. Cheap enough for the UI thread."""
        st = State.load()
        return any(k in st.game_folders and not folders.stopping(k, st) for k in keys)

    def game_launch_check(self, keys: Iterable[str]) -> LaunchCheck:
        """:meth:`launch_check` for a game other than Skyrim, by the keys of
        its folders (``ManagedGame.folder``, ``dfu.LAUNCH_FOLDERS``). Only the
        ones this machine uses for the game count: another game's folders, and
        copies kept here for other machines, never hold it up.

        Conflicts are looked for on disk. What hasn't arrived yet is what a
        Syncthing already running here knows (the background service's, or a
        window's); none is started for this, since one that has only just
        started knows nothing from the others yet. Without one, ``sync`` says
        "unavailable". A machine that isn't connected may have changes nothing
        here knows about: none of this claims otherwise."""
        st = self.reload_state()
        synced = []
        for key in dict.fromkeys(keys):
            path = st.game_folders.get(key)
            spec = folders.spec_for(key)
            if path and spec is not None and not folders.stopping(key, st):
                synced.append((spec, Path(path)))
        if not synced:
            return LaunchCheck()
        check = LaunchCheck(sync="unavailable")
        try:
            if self.manager.running or self.manager.attach():
                warnings, answered = self._arriving(synced)
                check.warnings += warnings  # what one folder said stands when another's didn't answer
                if answered:
                    check.sync = "known"
        except Exception as exc:  # noqa: BLE001 — the conflicts on disk are still worth a look
            log.info("launch check: sync status unavailable: %s", exc)
        found = 0
        for spec, root in synced:
            if spec.content:
                self._tidy_game_folder(spec, root)  # as Sync shows them: what the game must never see goes first
                found += len(conflicts.find(root, spec.content))
        if found:
            check.conflicts = found
            check.warnings.append(f"{found} file{' was' if found == 1 else 's were'} changed on two machines at "
                                  "once. Until you choose a version under Sync, the game uses the newer one.")
        return check

    def _arriving(self, synced: list[tuple[folders.FolderSpec, Path]]) -> tuple[list[str], bool]:
        """What Syncthing says hasn't arrived yet in these folders, as
        warnings, and whether it answered for every one of them."""
        out = []
        answered = True
        with self.manager.client() as client:
            me = client.my_id()
            conns = client.connections().get("connections", {})
            for spec, _root in synced:
                try:
                    folder = client.get_folder(spec.folder_id)
                    status = None if folder.get("paused") else client.folder_status(spec.folder_id)
                except Exception as exc:  # noqa: BLE001 — the other folders still count
                    log.info("launch check: no status for %s: %s", spec.folder_id, exc)
                    answered = False
                    continue
                if status is None:
                    continue  # paused: nothing arrives until it's resumed, so waiting wouldn't bring it
                need = int(status.get("needTotalItems") or 0)
                if not need and status.get("state") not in _FOLDER_BUSY:
                    continue
                what = spec.label.removesuffix(" (ModSync)")
                count = f"{need} change{'' if need == 1 else 's'}" if need else "Some changes"
                peers = [d.get("deviceID") for d in folder.get("devices", []) if d.get("deviceID") != me]
                if need and not any(conns.get(p, {}).get("connected") for p in peers):
                    out.append(f"{count} to {what} haven't arrived yet, and the machine that has them isn't "
                               "connected. What you change while playing could clash with them.")
                else:
                    out.append(f"{count} to {what} haven't arrived yet. What you change while playing could "
                               "clash with them.")
        return out, answered

    def play_attention(self) -> str | None:
        """Why Steam's Play should open ModSync and wait instead of playing
        straight away, or None. The same things Home puts ahead of Play: a
        repair MO2 needs, a game version or SKSE that doesn't match, a Steam
        update waiting, or what ``launch_check`` says about syncing."""
        if not self.state.has_instance:
            return None
        if self.prefix_runtime_problems():
            return "MO2 needs a newer Visual C++ runtime."
        st = self.usvfs_status()
        if st.state != "missing" and (usvfs.is_arm64() or st.can_restore) and st.can_apply:
            return "MO2 needs the ARM64 fix to start games."
        game = self.game_status(refresh_index=False)
        if game.needs_downgrade or (game.mismatch and not game.steam_updating):
            return f"Your mods need Skyrim {game.wanted or game.expected}. Installed: {game.installed}."
        if game.skse_state in ("wrong", "several"):
            return "SKSE does not match the installed game."
        if game.needs_pin and not game.pending_pin:
            return "Steam has an update waiting for Skyrim."
        check = self.launch_check()
        if check.blocked:
            return check.blocked
        if check.warnings:
            return check.warnings[0]
        return None

    # --- conflicts ---
    # Status polls every few seconds; the walk needn't. It reads every name in
    # mods/, so a big instance on an SD card waits longer between walks: the
    # walk takes at most about 1% of the time, and runs at least every 10 minutes.
    _CONFLICT_RESCAN_S = 30.0
    _CONFLICT_RESCAN_MAX_S = 600.0
    _conflict_cache: tuple[float, float, int] | None = None  # (when, walk seconds, count)

    def conflicts(self) -> list[conflicts.Conflict]:
        """Every conflict waiting for a choice. Always walks the instance."""
        path = self.state.instance_path
        if not self.state.syncing or not path or self.state.copying:
            return []  # while copying, the copy's revert settles what differs
        started = time.monotonic()
        found = conflicts.find(path)
        self._conflict_cache = (started, time.monotonic() - started, len(found))
        return found

    def _conflict_count(self) -> int:
        cached = self._conflict_cache
        if cached is not None:
            when, took, count = cached
            wait = min(max(self._CONFLICT_RESCAN_S, 100 * took), self._CONFLICT_RESCAN_MAX_S)
            if time.monotonic() - when < wait:
                return count
        return len(self.conflicts())

    def resolve_conflicts(self, group: list[conflicts.Conflict], keep: str) -> Path:
        """Keep one version of each conflicted file in ``group`` (see
        ``conflicts.related``). The others go to one new folder under
        ``.modsync-conflicts`` in the instance, which is returned."""
        instance = Path(self.state.instance_path or "")
        if not all(c.path.is_relative_to(instance) for c in group):
            raise RuntimeError("That file isn't in this instance.")
        if self.reload_state().copying:
            # The copy's own revert settles these: a choice made now is undone by it.
            raise RuntimeError("Mods are still being copied. Choose once the copy has finished.")
        # MO2 started by Steam or by another ModSync isn't in our Launcher.
        if self.launcher.running() or usvfs.in_use(instance):
            raise RuntimeError("Close Mod Organizer 2 and the game first.")
        gone = [c for c in group if not c.path.is_file()]
        if gone:
            self._conflict_cache = None
            raise conflicts.GoneError(f"The other version of {gone[0].relative(instance)} is gone. Another "
                                      "machine may have settled it already.")
        if any(c.kind != "file" for c in group):
            self.take_restore_point("conflict")
        archive = conflicts.new_archive(instance)
        done: list[tuple[conflicts.Conflict, Path]] = []
        try:
            for c in group:
                done.append((c, conflicts.resolve(instance, c, keep, archive=archive)))
        except Exception:
            # All of a profile's lists or none: put back the ones already done.
            for c, moved in reversed(done):
                try:
                    conflicts.undo(instance, c, keep, moved)
                except OSError as exc:
                    log.error("could not put back %s after a failed decision: %s (it is in %s)",
                              c.relative(instance), exc, archive)
            for path in sorted(archive.rglob("*"), reverse=True):  # leave no empty archive behind
                if path.is_dir() and not any(path.iterdir()):
                    path.rmdir()
            if not any(archive.iterdir()):
                archive.rmdir()
            raise
        finally:
            self._conflict_cache = None
        for c, _moved in done:
            log.info("conflict on %s: kept the %s version, the other is in %s", c.relative(instance), keep, archive)
        return archive

    def add_peer(self, code: PairingCode, *, peer_host: str | None = None, peer_name: str = "",
                 introducer: bool = True) -> None:
        """Pair another machine with this one, sharing the vault and every
        game folder synced here with it. Entering its code here makes it pass
        on the machines it knows; the machine showing the LAN PIN adds the one
        that entered it with ``introducer=False``."""
        if not self.reload_state().syncs_anything:
            raise RuntimeError("no vault configured on this machine yet")
        self._pair_device(code, peer_host, peer_name, introducer=introducer)

    def pair(self, code: PairingCode, *, peer_host: str | None = None, peer_name: str = "") -> None:
        """Pair with the machine a code names, without joining a vault: the
        two share every game folder each syncs."""
        self._pair_device(code, peer_host, peer_name, take_offers=True)
        log.info("paired with %s… (%s)", code.device_id[:7], peer_name or "no name yet")

    def _pair_device(self, code: PairingCode, peer_host: str | None, peer_name: str = "", *,
                     introducer: bool = True, take_offers: bool = False) -> None:
        # A code carries the vault's label, not the machine's name: until the
        # machine connects and names itself, it goes by ``peer_name`` or its id.
        self.ensure_running()
        self._introduce_one_way(required=True)
        self._unforget(code.device_id)  # first: a forgotten one is removed again on sight
        with self.manager.client() as client:
            pairing.add_peer_device(
                client,
                code.device_id,
                peer_name,
                addresses=pairing.static_addresses(peer_host),
                introducer=introducer,
            )
            if self.state.folder_id:
                self._add_to_vault(client, code.device_id)
            folders.share_with(client, code.device_id)
            if take_offers:
                folders.take_offers(client)
        self.update_state(paired=True)

    def _unforget(self, device_id: str) -> None:
        """Pairing with a machine on purpose takes it off the forgotten list."""
        if device_id not in State.load().forgotten_devices:
            return

        def change(st: State) -> None:
            st.forgotten_devices = [d for d in st.forgotten_devices if d != device_id]

        self.state = State.change(change)

    def _add_to_vault(self, client, device_id: str) -> None:
        folder = client.get_folder(self.state.folder_id)
        folder["devices"] = folders.device_entries([*(d["deviceID"] for d in folder.get("devices", [])), device_id])
        client.put_folder(folder)

    def accept_pending(self) -> list[str]:
        """Add any devices that have tried to connect, sharing the vault with them.

        This is what lets the side that *created* the vault accept the side that
        *joined* it without a second round of code-pasting. Returns the accepted
        device ids. Only a device that knows our device id (i.e. has our pairing
        code) can become pending, and accepting it only grants this one vault.
        """
        st = self.reload_state()
        if not st.active:
            return []
        self.ensure_running()
        accepted: list[str] = []
        with self.manager.client() as client:
            # Only a machine that shares something here hands out codes, so only
            # it accepts machines that come knocking. The one knocking entered
            # this machine's code, so it takes introductions from here, not
            # the other way round.
            pending = (client.pending_devices() or {}) if st.syncs_anything else {}
            pending = {d: info for d, info in pending.items() if d not in st.forgotten_devices}
            if pending:  # pairing with a forgotten one again takes entering its code here
                self._introduce_one_way(required=True)
            for device_id, info in pending.items():
                name = (info or {}).get("name") or ""
                pairing.add_peer_device(client, device_id, name, introducer=False)
                if st.folder_id:
                    self._add_to_vault(client, device_id)
                folders.share_with(client, device_id)
                accepted.append(device_id)
                log.info("accepted pending device %s… (%s)", device_id[:7], name)
            # Machines another one introduced are paired without coming
            # through here: the games' folders are shared with them now.
            folders.share_with_peers(client)
            # A paired machine may have started syncing a game set up here too.
            taken = folders.take_offers(client)
        if accepted or taken:
            self.update_state(paired=True)
        return accepted

    def find_machine(self, text: str) -> str:
        """The device id of the paired machine ``text`` names: its device id,
        the start of it (at least 7 characters), or its name."""
        want = text.strip().upper().replace("-", "")
        self.ensure_running()
        with self.manager.client() as client:
            me = client.my_id()
            devices = [d for d in client.devices() if d.get("deviceID") not in (None, "", me)]
        if not want:
            raise RuntimeError("Name a machine: its name or the start of its device id.")
        named = [d["deviceID"] for d in devices if (d.get("name") or "").strip().upper() == text.strip().upper()]
        by_id = [d["deviceID"] for d in devices if len(want) >= 7 and d["deviceID"].replace("-", "").startswith(want)]
        found = list(dict.fromkeys(by_id or named))
        if len(found) == 1:
            return found[0]
        if not found:
            raise RuntimeError(f"No paired machine is called {text!r} or has a device id starting with it.")
        raise RuntimeError(f"More than one paired machine matches {text!r}: "
                           f"{', '.join(d[:7] for d in found)}. Use more of the device id.")

    def forget_machine(self, device_id: str) -> None:
        """Unpair one machine here: it leaves every folder and Syncthing's list,
        and if another machine passes it on again, it's removed again. Its
        files and this machine's stay. Pairing with it on purpose (entering
        its code or PIN here) undoes this."""
        st = self.reload_state()
        if st.copying and st.copy_source == device_id:
            raise RuntimeError("This machine is still copying the vault from that one. "
                               "Let the copy finish, or leave the vault, first.")
        self.ensure_running()

        def forget(st: State) -> None:
            # Under the state's lock, so pairing with it again can't interleave,
            # nor a copy moving on to it (_copy_from_another).
            if st.copying and st.copy_source == device_id:
                raise RuntimeError("This machine is still copying the vault from that one. "
                                   "Let the copy finish, or leave the vault, first.")
            with self.manager.client() as client:
                me = client.my_id()
                if device_id == me:
                    raise RuntimeError("That's this machine.")
                pairing.forget_device(client, device_id)
                left = [d for d in client.devices() if d.get("deviceID") not in (None, "", me)]
            st.forgotten_devices = [*(d for d in st.forgotten_devices if d != device_id), device_id]
            if not left:
                st.paired = False

        self.state = State.change(forget)
        log.info("forgot %s…", device_id[:7])

    # --- the games' folders (see modsync.sync.folders) ---
    def share_game_folder(self, key: str) -> Path:
        """Start syncing one of a game's folders, with every paired machine."""
        spec = folders.spec_for(key)
        if spec is None:
            raise RuntimeError(f"ModSync has no folder called {key!r}")
        self.ensure_running()
        with self.manager.client() as client:
            root = folders.share(client, spec)
        self.reload_state()
        if spec.tidy is not None:
            try:
                spec.tidy(root)  # e.g. the saves there now go into the folder straight away
            except Exception as exc:
                log.warning("could not tidy %s: %s", spec.folder_id, exc)
        return root

    def games_elsewhere(self) -> dict[str, list[str]]:
        """The paired machines that sync each game's folder, by name, keyed
        by the folder's key: the ones offering it here, and the ones a copy
        kept here is shared with. Only what a running Syncthing knows; this
        never starts one, and says {} when there's none or it doesn't answer."""
        st = State.load()
        if not st.active:
            return {}
        try:
            if not (self.manager.running or self.manager.attach()):
                return {}
            with self.manager.client() as client:
                me = client.my_id()
                forgotten = set(st.forgotten_devices)
                names = {d["deviceID"]: d.get("name") or d["deviceID"][:7]
                         for d in client.devices() if d.get("deviceID") and d["deviceID"] != me
                         and d["deviceID"] not in forgotten}
                found: dict[str, list[str]] = {}

                def add(folder_id: str, devices) -> None:
                    if not folder_id.startswith(folders.FOLDER_PREFIX):
                        return
                    key = folder_id.removeprefix(folders.FOLDER_PREFIX)
                    machines = found.setdefault(key, [])
                    for device in devices:
                        if device in names and names[device] not in machines:
                            machines.append(names[device])

                for folder_id, info in (client.pending_folders() or {}).items():
                    add(folder_id, (info or {}).get("offeredBy") or {})
                for folder in client.folders():
                    if folder.get("id", "").removeprefix(folders.FOLDER_PREFIX) in st.held_folders:
                        add(folder["id"], [d.get("deviceID") for d in folder.get("devices", [])])
        except Exception as exc:  # noqa: BLE001 — the app shows what it knows without this
            log.info("can't tell which games the other machines sync: %s", exc)
            return {}
        return {key: machines for key, machines in found.items() if machines}

    def hold_game_folder(self, key: str) -> Path:
        """Keep a copy of one of a game's folders here for the other machines,
        the game not being set up here."""
        spec = folders.spec_for(key)
        if spec is None:
            raise RuntimeError(f"ModSync has no folder called {key!r}")
        self.ensure_running()
        with self.manager.client() as client:
            root = folders.hold(client, spec)
        self.reload_state()
        return root

    def hold_skyrim_vault(self) -> Path:
        """Keep a copy of the Skyrim vault a paired machine offers here, for
        the other machines, Skyrim not being set up here."""
        self.ensure_running()
        with self.manager.client() as client:
            offered = folders.offered_vaults(client)
        if not offered:
            raise RuntimeError("No paired machine offers Skyrim's mods here. It offers them once it shares "
                               "them and both machines are on.")
        if len(offered) > 1:
            raise RuntimeError("More than one Skyrim setup is offered here: "
                               + ", ".join(offered) + ". Name one with 'modsync sync hold <id>'.")
        return self.hold_game_folder(offered[0])

    def hold_all_games(self, on: bool) -> list[str]:
        """Keep a copy of every game's folder paired machines offer, for games
        not set up here, now and later (or stop taking new ones up). Returns
        the keys taken up now."""
        if not on:
            folders.hold_all(None, False)
            self.reload_state()
            return []
        self.ensure_running()
        with self.manager.client() as client:
            taken = folders.hold_all(client, True)
        self.reload_state()
        return taken

    def use_dfu_install(self, path: Path | str):
        """Use a Daggerfall Unity installed by hand (see ``dfu.adopt``). Mods
        sync, if on, moves to it now rather than at the next refresh, so it's
        in place before the game can start from there, also when Steam's
        Play button couldn't follow (that error still comes through).
        Returns what ``dfu.adopt`` does."""
        from modsync import dfu

        previous = State.load().dfu_path
        try:
            return dfu.adopt(path)
        finally:
            self.reload_state()
            if self.state.dfu_path != previous and dfu.MODS_FOLDER.key in self.state.game_folders:
                try:
                    self.ensure_running()
                    self._refresh_game_folders(force=True)
                except Exception as exc:  # it moves at the next refresh, once DFU is closed
                    log.warning("mods sync didn't move to %s yet: %s", path, exc)
                self.reload_state()

    def use_game_instance(self, game, path: Path | str) -> list[str]:
        """Use another MO2 instance for a game from the table (see
        ``mo2games.ManagedGame.use_instance``). Mods sync, if on, moves to it
        now rather than at the next refresh, so it's in place before the game
        can start from there; with the game running it couldn't, so that's
        refused. The store's Play hook follows. Returns what the user should know."""
        key = game.folder.key
        syncing = key in State.load().game_folders
        if syncing and game.game_running():
            raise RuntimeError(f"Close {game.name} and Mod Organizer 2 first: mods sync moves to the new instance.")
        instance = game.use_instance(path)
        notes = [f"Using Mod Organizer 2 in {instance}."]
        notes += game.refresh_hook()
        self.reload_state()
        if syncing:
            try:
                self.ensure_running()
                self._refresh_game_folders(force=True)
            except Exception as exc:  # it moves at the next refresh
                log.warning("mods sync didn't move to %s yet: %s", instance, exc)
            self.reload_state()
            if self.state.game_folders.get(key) != str(instance):
                notes.append("Mods sync moves to it once Syncthing answers; wait a moment before playing.")
        return notes

    def stop_game_folder(self, key: str) -> bool:
        """Stop syncing one of a game's folders here. Its files stay. Returns
        whether Syncthing let go of it now; otherwise it does the next time
        ModSync reaches Syncthing, and the folder shows as stopping until then."""
        spec = folders.spec_for(key)
        if spec is None:
            raise RuntimeError(f"ModSync has no folder called {key!r}")
        try:
            self.ensure_running()
            with self.manager.client() as client:
                done = folders.stop(client, spec)
        except Exception as exc:
            log.info("Syncthing unavailable while stopping %s: %s", key, exc)
            done = folders.stop(None, spec)
        if not done:
            self._folders_refreshed_at = None  # try again at the next chance
        self.reload_state()
        return done

    def game_conflicts(self) -> list[tuple[folders.FolderSpec, conflicts.Conflict]]:
        """Conflict copies in the games' folders, each with the folder's spec."""
        st = self.reload_state()
        found = []
        for key, path in st.game_folders.items():
            spec = folders.spec_for(key)
            if spec is None or not spec.content or folders.stopping(key, st):
                continue
            self._tidy_game_folder(spec, Path(path))  # what the game must never see goes first
            found += [(spec, c) for c in conflicts.find(path, spec.content)]
        return found

    @staticmethod
    def _tidy_game_folder(spec: folders.FolderSpec, root: Path) -> None:
        if spec.tidy is None:
            return
        try:
            spec.tidy(root)
        except Exception as exc:  # the conflicts are still there to choose from
            log.warning("could not tidy %s: %s", spec.folder_id, exc)

    def resolve_game_conflict(self, key: str, conflict: conflicts.Conflict, keep: str) -> Path:
        """Keep one version of a file in a game's folder, whole. The other goes
        to a new folder under ``.modsync-conflicts`` there, which is returned."""
        spec = folders.spec_for(key)
        path = self.reload_state().game_folders.get(key)
        if spec is None or not path:
            raise RuntimeError(f"{key} doesn't sync on this machine.")
        root = Path(path)
        if not conflict.path.is_relative_to(root):
            raise RuntimeError("That file isn't in that folder.")
        if spec.in_use is not None and spec.in_use():
            # The game writes its files back when it exits, over the choice.
            raise RuntimeError("Close the game first.")
        archive = conflicts.new_archive(root)
        try:
            conflicts.resolve(root, conflict, keep, archive=archive)
        except Exception:
            if not any(archive.rglob("*")):
                archive.rmdir()
            raise
        log.info("conflict on %s in %s: kept the %s version, the other is in %s",
                 conflict.relative(root), key, keep, archive)
        # The version kept reaches what the game reads now (DFU's own key bindings),
        # not at the next look.
        self._tidy_game_folder(spec, root)
        return archive

    # --- restore points (modsync.restore_points) ---
    def _restore_instance(self) -> Path:
        path = self.reload_state().instance_path
        if not path or not Path(path).is_dir():
            raise RuntimeError("No Mod Organizer 2 instance is chosen on this machine.")
        return Path(path)

    def take_restore_point(self, reason: str, instance: Path | str | None = None) -> None:
        """Keep the profiles as they are now, if they changed since the last
        restore point. Never fails what it comes before: a restore point that
        can't be taken is only logged."""
        path = instance or self.state.instance_path
        if not path:
            return
        try:
            restore_points.capture(path, reason)
        except Exception as exc:  # noqa: BLE001 - whatever it is, what comes next goes ahead
            log.warning("couldn't take a restore point (%s) of %s: %s", reason, path, exc)

    def restore_points(self) -> list[restore_points.Point]:
        """Restore points and archives for the instance, newest first. Only
        reads: a restore cut short is seen through by ``finish_interrupted_restore``."""
        return restore_points.points(self._restore_instance())

    def restore_pending(self) -> bool:
        """A restore was cut short and hasn't been seen through yet."""
        path = self.state.instance_path
        return bool(path and Path(path).is_dir() and restore_points.pending(path) is not None)

    def restore_usage(self) -> restore_points.Usage:
        return restore_points.usage(self._restore_instance())

    def save_restore_point(self) -> restore_points.Point | None:
        """A restore point now, whether or not anything changed since the last."""
        instance = self._restore_instance()
        return restore_points.capture(instance, "manual", force=True)

    def restore_preview(self, point_id: str, profile: str) -> restore_points.Preview:
        instance = self._restore_instance()
        return restore_points.preview(instance, restore_points.find(instance, point_id), profile)

    def restore_blocked(self) -> str:
        """Why a profile can't be restored now, or ""."""
        st = self.reload_state()
        if st.copying:
            return "Mods are still being copied from another machine. Restore once the copy has finished."
        instance = st.instance_path or ""
        try:
            # MO2 started by Steam or by another ModSync isn't in our Launcher.
            if self.launcher.running() or usvfs.in_use(instance):
                return "Close Mod Organizer 2 and the game first."
        except usvfs.UsvfsError as exc:
            return str(exc)
        from modsync import playing

        if playing.game_running():
            return "Close the game first."
        return ""

    def restore_profile(self, point_id: str, profile: str) -> RestoreOutcome:
        """Put ``profile`` back as ``point_id`` has it, all of its files at once.
        How things were is kept as a restore point first. While the vault syncs
        here, it is paused until the profile is whole again, so no machine gets
        half of it; resuming sends the restored files to the others. Only one
        restore runs at a time, across the app, commands and the background
        service. Raises, having changed nothing, when it can't go ahead. A
        profile left half restored by an earlier one is repaired by this."""
        instance = self._restore_instance()
        with restore_points.transaction(instance, wait=False) as mine:
            if not mine:
                raise RuntimeError("Another restore is under way. Try again once it has finished.")
            self._finish_interrupted(instance)
            stuck = restore_points.pending(instance)
            if stuck is not None:
                if not stuck.get("stuck"):
                    raise RuntimeError("A restore cut short earlier hasn't finished yet. Close Mod Organizer 2 "
                                       "and the game, and make sure Syncthing runs, then try again.")
                if stuck.get("profile") != profile:
                    raise RuntimeError(f"Profile {stuck.get('profile')} is half restored, so sync stays paused. "
                                       "Restore it from a restore point first.")
            blocked = self.restore_blocked()
            if blocked:
                raise RuntimeError(blocked)
            point = restore_points.find(instance, point_id)
            # A whole point without the profile restores its absence: only for one there now.
            absent = profile not in point.files
            if (not point.restorable and not point.whole) or (absent and not (
                    point.whole and (restore_points.profiles_dir(instance) / profile).is_dir())):
                raise RuntimeError(f"{point_id} has no profile {profile}.")
            preview = restore_points.preview(instance, point, profile)
            try:
                before = restore_points.capture(instance, "restore", newest=True, empty=True, protect=(point.id,))
            except restore_points.CaptureError as exc:
                raise RuntimeError(f"ModSync couldn't keep the profiles as they are now, so it changed nothing "
                                   f"({exc}).") from exc
            if before is None:
                raise RuntimeError("ModSync couldn't keep the profiles as they are now, so it changed nothing.")
            if stuck is None:
                restore_points.begin(instance, point, profile, before=before.id)
            else:
                # Half written already: a crash from here on still must not resume sync.
                restore_points.begin(instance, point, profile, before=before.id, phase="apply", stuck=True,
                                     resume=str(stuck.get("resume") or ""))
            try:
                self._hold_sync(instance)
            except Exception as exc:  # noqa: BLE001 - whatever it was, nothing more is written
                log.warning("couldn't pause sync for a restore: %s", exc)
                if stuck is None:
                    restore_points.note(instance, phase="done")  # nothing to apply, only to resume
                    self._end_restore(instance)
                raise RuntimeError("Syncthing didn't pause syncing, so nothing was restored. Try again in a "
                                   "moment.") from exc
            restore_points.note(instance, phase="apply")
            try:
                restore_points.apply(instance, point, profile)
            except Exception as failed:
                try:
                    restore_points.apply(instance, before, profile)
                except Exception as exc:  # noqa: BLE001 - the journal stays, sync paused, to try again
                    log.error("couldn't put %s back after a failed restore: %s", profile, exc)
                    restore_points.note(instance, stuck=True, error=f"{failed}; {exc}")
                    raise RuntimeError(f"ModSync couldn't restore {profile} or put it back as it was ({failed}). "
                                       "Sync stays paused until it is whole: ModSync tries again, or restore "
                                       "it from another restore point.") from exc
                restore_points.note(instance, phase="done", stuck=False)
                self._end_restore(instance)
                raise
            restore_points.note(instance, phase="done", stuck=False)
            self._end_restore(instance)
        log.info("restored profile %s from %s (how it was is in %s)", profile, point_id, before.id)
        st = self.reload_state()
        return RestoreOutcome(preview=preview, before=before.id, synced=st.syncing, paused=st.sync_paused)

    def restore_stuck(self) -> str:
        """The profile an earlier restore left half written, which keeps sync
        paused until it is restored again, or ""."""
        path = self.state.instance_path
        journal = restore_points.pending(path) if path and Path(path).is_dir() else None
        return str(journal.get("profile") or "") if journal and journal.get("stuck") else ""

    def _syncthing_here(self) -> bool:
        try:
            return self.manager.running or self.manager.attach()
        except Exception:  # noqa: BLE001 - none to pause, then
            return False

    def _hold_sync(self, instance: Path) -> None:
        """Make sure the vault is paused before a restore writes anything,
        under the state's lock. One paused already (by the user, or for a game)
        stays as it is: while the journal says files are being written,
        nothing resumes it. Otherwise the journal notes it is to be resumed
        before it is paused, so even an answer lost on the way leaves it
        noted. Nothing to do when the vault doesn't sync here or Syncthing
        isn't running (it can't send a half-written profile). Raises when
        Syncthing can't confirm it is paused."""
        st = self.reload_state()
        if not st.syncing or not self._syncthing_here():
            return
        folder_id = st.folder_id

        def pause(_st: State) -> None:
            with self.manager.client() as client:
                folder = client.get_folder(folder_id)
                if folder.get("paused"):
                    return
                restore_points.note(instance, resume=folder_id)
                folder["paused"] = True
                client.put_folder(folder)
                if not client.get_folder(folder_id).get("paused"):
                    raise RuntimeError("Syncthing didn't pause it")

        State.change(pause)

    def _end_restore(self, instance: Path) -> bool:
        """Resume the folder the restore paused, unless it should stay paused
        now, and close the journal, under the state's lock. False, leaving the
        journal, when its files may be half written or Syncthing didn't
        answer."""
        ended = False

        def go(st: State) -> None:
            nonlocal ended
            journal = restore_points.pending(instance)
            if restore_points.writing(journal):
                return  # half written: sync stays paused
            resume = str((journal or {}).get("resume") or "")
            if resume and st.folder_id == resume and not st.sync_paused and resume not in st.paused_for_play:
                with self.manager.client() as client:
                    folder = client.get_folder(resume)
                    if folder.get("paused"):
                        folder["paused"] = False
                        client.put_folder(folder)
            restore_points.end(instance)
            ended = True

        try:
            State.change(go)
        except Exception as exc:  # noqa: BLE001 - the journal stays, to resume later
            log.warning("couldn't resume sync after a restore: %s", exc)
            return False
        return ended

    def finish_interrupted_restore(self) -> str:
        """See a restore that was cut short through: finish its files, or put
        them back as they were, once MO2 and the games are closed and sync is
        paused, then resume sync. Returns what was done, "" when nothing was
        (none, it has to wait, or another process is seeing to it)."""
        path = self.state.instance_path
        if not path or not Path(path).is_dir() or restore_points.pending(path) is None:
            return ""
        with restore_points.transaction(path, wait=False) as mine:
            return self._finish_interrupted(Path(path)) if mine else ""

    def _finish_interrupted(self, instance: Path) -> str:
        """Under ``restore_points.transaction``."""
        journal = restore_points.pending(instance)
        if journal is None:
            return ""
        if restore_points.writing(journal):
            if self.restore_blocked():
                return ""  # MO2 may be writing the profile: once it's closed
            try:
                self._hold_sync(instance)
            except Exception as exc:  # noqa: BLE001 - not while it may sync: later
                log.warning("couldn't pause sync to finish a restore: %s", exc)
                return ""
        done = restore_points.finish(instance, journal)
        if done == "left":
            return done  # half written: the journal stays and sync paused
        if (restore_points.pending(instance) or {}).get("resume") and not self._syncthing_here():
            # Not running here: it starts with the folder paused. Leave the
            # journal, to resume it once Syncthing runs again.
            return done
        self._end_restore(instance)
        return done

    # --- LAN pairing (no code typing) ---
    def host_network_pairing(
        self,
        name: str,
        pin: str,
        *,
        on_ready=None,
        stop=None,
        timeout: float = 120.0,
    ) -> pairing_lan.PairPayload:
        """Offer this machine's vault on the LAN and wait for a peer to pair with
        the PIN, then add it to the vault. Requires a vault here already. Blocks."""
        self.ensure_running()
        if not self.reload_state().syncs_anything:
            raise RuntimeError("create a vault on this machine first")
        payload = pairing_lan.PairPayload(
            self.device_id(), self.state.folder_id or "", self.state.instance_label if self.state.folder_id else "ModSync",
            sequence=self._folder_sequence(), name=name,
        )
        peer = pairing_lan.host_pairing(
            payload, name, pin, on_ready=on_ready, stop=stop, timeout=timeout
        )
        self.add_peer(
            PairingCode(peer.device_id, self.state.folder_id or "", peer.label),
            peer_host=peer.host,
            peer_name=peer.name,  # ``name`` is this machine's
            introducer=False,  # the one entering the PIN takes introductions from here
        )
        return peer

    def discover_hosts(self, timeout: float = 3.0) -> list[pairing_lan.Announcement]:
        """List ModSync machines currently offering to pair on the LAN."""
        return pairing_lan.discover(timeout)

    def join_via_network(
        self,
        announcement: pairing_lan.Announcement,
        pin: str,
        instance_path: Path | str | None,
        *,
        timeout: float = 15.0,
        merge: bool = False,
        pair_only: bool = False,
    ) -> pairing_lan.PairPayload:
        """Pair with a discovered host via PIN and join its vault (see
        ``join_vault`` for ``merge``). A host that syncs only games' folders
        is refused unless ``pair_only``, when the two machines just pair.
        Without ``instance_path`` (no Mod Organizer 2 here to join a vault
        into) they just pair, whatever the host offers. Blocks."""
        self.ensure_running()
        payload = pairing_lan.PairPayload(self.device_id(), name=socket.gethostname())
        peer = pairing_lan.join_pairing(announcement, payload, pin, timeout=timeout)
        peer_name = peer.name or announcement.name
        if not peer.folder_id or instance_path is None:
            if not peer.folder_id and not pair_only and instance_path is not None:
                raise RuntimeError("that machine isn't offering a vault to join")
            # Only games' folders: pair, and they're offered here.
            self.pair(PairingCode(peer.device_id, "", peer.label), peer_host=peer.host, peer_name=peer_name)
            return peer
        self.join_vault(
            PairingCode(peer.device_id, peer.folder_id, peer.label, peer.sequence),
            instance_path,
            peer_host=peer.host,
            peer_name=peer_name,
            merge=merge,
        )
        return peer

    # --- undo ---
    def stop_sync(self, *, forget_devices: bool = True) -> None:
        """Leave the vault but keep using the instance on this machine.

        Stops syncing the folder and drops paired devices. **Your mods are never
        touched** — removing a Syncthing folder only stops syncing it; every file
        stays on disk.
        """
        # A copy step under way (here or in the background service) could put
        # the folder back after it's removed: wait for it, and keep the next
        # one out until the state says there's no vault.
        with self._copy_lock, _copy_owner(wait=True):
            self._leave_vault(forget_devices)

    def _leave_vault(self, forget_devices: bool) -> None:
        folder_id = self.reload_state().folder_id
        games = [*self.state.game_folders, *self.state.held_folders]
        if forget_devices and (games or self.state.hold_all):
            # Pairing is machine-wide: the games' folders still sync with them,
            # or are kept here for them.
            log.info("keeping the paired machines for %s", ", ".join(games) or "the games kept here")
            forget_devices = False
        log.info("leaving vault %s (forget devices: %s)", folder_id, forget_devices)
        try:
            self.ensure_running()
            with self.manager.client() as client:
                if folder_id:
                    try:
                        client.delete_folder(folder_id)
                    except Exception:
                        pass
                if forget_devices:
                    me = client.my_id()
                    for dev in client.devices():
                        did = dev.get("deviceID")
                        if did and did != me:
                            try:
                                client.delete_device(did)
                            except Exception:
                                pass
        except Exception:
            pass  # daemon may be down; clearing our own state is what matters
        if folder_id and folders.is_vault(folder_id.removeprefix(folders.FOLDER_PREFIX)):
            # Left on purpose: offers of it aren't kept here as a copy for the
            # others (joining again, or turning "Keep games not installed
            # here" on again without Skyrim here, takes it back).
            def decline(st: State) -> None:
                st.declined_folders = sorted({*st.declined_folders, folder_id.removeprefix(folders.FOLDER_PREFIX)})

            State.change(decline)
        # A copy left half-way leaves what it set aside so far in its archive.
        self.update_state(folder_id=None, sync_paused=False, copy_phase="", copy_source="", copy_expected=0,
                          copy_archive="", set_aside="", awaiting_vault_version=False,
                          **({"paired": False} if forget_devices else {}))

    def reset(self, *, forget_devices: bool = True) -> None:
        """Forget everything on this machine: the vault and the chosen instance."""
        self.stop_sync(forget_devices=forget_devices)
        self.forget_instance()

    def my_pairing_code(self) -> PairingCode | None:
        """The code other machines join with: the vault's when there is one,
        else (only games' folders sync here) one naming just this machine."""
        if self.state.syncing:
            return PairingCode(self.device_id(), self.state.folder_id, self.state.instance_label,
                               self._folder_sequence())
        if self.state.game_folders or self.state.held_folders:
            return PairingCode(self.device_id(), "", "ModSync")
        return None

    def _folder_sequence(self) -> int | None:
        """How far this machine's list of the vault's files goes, for a joiner
        to know when it has all of it; 0 for a vault with nothing in it. None
        while this machine is itself copying (it can't vouch for the list yet),
        before its first scan has finished, or when Syncthing can't say."""
        if not self.state.folder_id or self.state.copying:
            return None
        try:
            self.ensure_running()
            with self.manager.client() as client:
                status = client.folder_status(self.state.folder_id)
        except Exception as exc:
            log.info("folder sequence unavailable: %s", exc)
            return None
        sequence = int(status.get("sequence") or 0)
        if not sequence and status.get("state") != "idle":
            return None  # nothing scanned yet, or still scanning
        return sequence

    def rescan(self) -> None:
        if not self.state.folder_id:
            return
        self.ensure_running()
        with self.manager.client() as client:
            client.rescan(self.state.folder_id)

    # --- game runtime version ---
    def game_version_check(self) -> gameversion.VersionCheck:
        """Compare the game runtime installed here with the one the vault records."""
        return gameversion.check(self.state.instance_path)

    def adopt_local_game_version(self) -> gameversion.VaultMeta | None:
        """Record this machine's installed runtime as the vault's expected version.

        Used when the vault is created, and explicitly by the user after they
        upgrade or downgrade the game on purpose. Returns None if there is no
        instance or the runtime cannot be detected."""
        if not self.state.instance_path:
            return None
        game_dir = gameversion.find_game_dir(self.state.instance_path)
        installed = gameversion.installed_version(game_dir) if game_dir else None
        if installed is None:
            return None
        return gameversion.record_vault_version(self.state.instance_path, installed)

    def record_initial_vault_version(self) -> gameversion.VaultMeta | None:
        """First record for a brand-new vault. An imported MO2 setup was built
        for the SKSE that sits next to it, which may be older than the game
        Steam has patched to since; prefer SKSE's answer when it is unambiguous,
        so the dashboard immediately offers the right downgrade."""
        if not self.state.instance_path:
            return None
        game_dir = gameversion.find_game_dir(self.state.instance_path)
        installed = gameversion.installed_version(game_dir) if game_dir else None
        skse = gameversion.scan_skse(game_dir, self.state.instance_path)
        version, source = gameversion.choose_vault_version(installed, skse)
        if version is None:
            return None
        return gameversion.record_vault_version(self.state.instance_path, version, source=source)

    # --- game downgrade / Steam pinning ---
    def _steam_app(self):
        plat = platforms.current()
        libraries = libs.all_libraries(plat.steam_roots())
        app = libs.find_app(libraries, SKYRIM_SE.appid)
        if app is None:
            return None, None, None
        acf = app.library.steamapps / f"appmanifest_{SKYRIM_SE.appid}.acf"
        root = self._steam_root_for(app.library.path, plat.steam_roots())
        return app, acf, (appinfo.appinfo_path(root) if root else None)

    @staticmethod
    def _steam_root_for(library_path: Path, roots: list[Path]) -> Path | None:
        # appinfo.vdf lives under the Steam *root*, not under every library.
        for r in roots:
            if appinfo.appinfo_path(r).exists():
                return r
        return None

    @staticmethod
    def _pending_pin_path() -> Path:
        return config.config_dir() / "pending-pin.json"

    @staticmethod
    def _pin_record_path() -> Path:
        """What the last pin changed, so ``unpin_game_version`` can put it back."""
        return config.config_dir() / "pin-record.json"

    def game_status(self, *, refresh_index: bool = True) -> GameStatus:
        app, acf, appinfo_path = self._steam_app()
        vc = gameversion.check(self.state.instance_path)
        waiting = self.state.awaiting_vault_version and vc.expected is None
        if self.state.awaiting_vault_version and not waiting:
            self.update_state(awaiting_vault_version=False)
        language = "english"
        steam_current: bool | None = None
        public_build: int | None = None
        updating = False
        if app and acf and acf.exists():
            try:
                manifest = AppManifest.load(acf)
                language = manifest.language
                updating = manifest.update_in_progress
                if appinfo_path and appinfo_path.exists():
                    info = appinfo.read_app(appinfo_path, SKYRIM_SE.appid)
                    if info:
                        public_build = info.public_buildid
                        steam_current = manifest.is_current(info)
            except (OSError, ValueError, appinfo.AppInfoError):
                pass
        try:
            idx = recipe.load_index(refresh=refresh_index)
            recipe_from, targets, origin, skipped = idx.from_version, idx.targets, idx.origin, idx.skipped
        except Exception:
            recipe_from, targets, origin, skipped = None, [], "unavailable", ""
        return GameStatus(
            installed=vc.installed,
            expected=vc.expected,
            game_dir=app.install_path if app else vc.game_dir,
            language=language,
            steam_public_build=public_build,
            steam_is_current=steam_current,
            steam_running=shortcuts.steam_is_running(),
            pending_pin=self._pending_pin_path().exists(),
            steam_updating=updating,
            recipe_from=recipe_from,
            recipe_targets=targets,
            recipe_origin=origin,
            recipe_skipped=skipped,
            skse_runtime=vc.skse.runtime,
            skse_runtimes=[str(v) for v in vc.skse.runtimes],
            skse_source=vc.skse.describe(),
            skse_case_duplicates=len(skse.case_duplicates(app.install_path if app else vc.game_dir)),
            pinned_by_modsync=self._pin_record_path().exists(),
            awaiting_vault_version=waiting,
            **self._backup_fields(app.install_path if app else vc.game_dir),
        )

    @staticmethod
    def _backup_fields(game_dir: Path | None) -> dict:
        if not engine.has_backup(game_dir):
            return {}
        assert game_dir is not None
        manifest = engine._read_manifest(engine.work_dir_for(game_dir))
        return {
            "backup_present": True,
            "backup_stale": engine.backup_is_stale(game_dir),
            "backup_from": str(manifest["from_version"]) if manifest.get("from_version") else None,
            "backup_bytes": engine.backup_size(game_dir),
        }

    def plan_downgrade(self, target: str, *, refresh_index: bool = True) -> engine.Plan:
        app, acf, _ = self._steam_app()
        if app is None:
            raise engine.DowngradeError(f"{SKYRIM_SE.name} is not installed through Steam on this machine")
        language = "english"
        if acf and acf.exists():
            try:
                language = AppManifest.load(acf).language
            except (OSError, ValueError):
                pass
        idx = recipe.load_index(refresh=refresh_index)
        return engine.make_plan(idx, app.install_path, target, language)

    def run_downgrade(self, target: str, progress: engine.ProgressFn | None = None) -> engine.Result:
        """Download the community patches and rewrite the game files in place.
        Steam's manifest is left alone: right after a Steam update it already
        claims the current build, so the game launches from Steam as-is."""
        app, _, _ = self._steam_app()
        plan = self.plan_downgrade(target)
        prefix = prefixes.compat_prefix(app.library, SKYRIM_SE.appid) if app else None
        cache = config.data_dir() / "downgrade" / "cache"
        log.info("downgrade %s -> %s (%s) in %s: %d archive(s)", plan.from_version, plan.target, plan.language,
                 plan.game_dir, len(plan.archives))
        try:
            result = engine.run(plan, cache_dir=cache, prefix_dir=prefix, progress=progress)
        except Exception:
            log.exception("downgrade to %s failed", target)
            raise
        log.info("downgrade finished: game reports %s, %d files patched, %d bytes downloaded",
                 result.installed_version, len(result.patched_files), result.downloaded_bytes)
        return result

    def install_skse(self, progress: engine.ProgressFn | None = None) -> skse.Installed:
        """Put the SKSE build for the *installed* game version into the game
        folder, replacing any other SKSE there. Blocks."""
        st = self.game_status(refresh_index=False)
        if st.installed is None or st.game_dir is None:
            raise RuntimeError("could not find the installed game")
        build = skse.build_for(st.installed)
        if build is None:
            raise RuntimeError(f"ModSync doesn't know an SKSE build for Skyrim {st.installed}; see {skse.SKSE_PAGE}")
        log.info("installing SKSE %s for %s into %s", build.version, build.runtime, st.game_dir)
        return skse.install(build, st.game_dir, config.data_dir() / "skse", progress)

    def restore_game_files(self, progress: engine.ProgressFn | None = None) -> engine.RestoreResult:
        """Undo a downgrade: move the backed-up originals back into the game
        folder and drop the backup. Steam's manifest is left alone; if it was
        pinned, the files it now describes really are the current build."""
        result = engine.restore(self._game_dir_for_backup(), progress)
        log.info("restored %d original file(s) into %s (%d mismatch(es))",
                 len(result.restored), result.game_dir, len(result.mismatches))
        return result

    def discard_downgrade_backup(self) -> int:
        """Delete a leftover backup without restoring it. Returns bytes freed."""
        freed = engine.discard_backup(self._game_dir_for_backup())
        log.info("discarded the downgrade backup (%d bytes freed)", freed)
        return freed

    def _game_dir_for_backup(self) -> Path:
        app, _, _ = self._steam_app()
        game_dir = app.install_path if app else gameversion.find_game_dir(self.state.instance_path)
        if game_dir is None:
            raise engine.DowngradeError(f"{SKYRIM_SE.name} was not found on this machine")
        return Path(game_dir)

    def pin_game_version(self, *, queue_if_steam_running: bool = True) -> PinOutcome:
        """Make Steam consider the installed files current so it launches the
        game without updating. Needs Steam closed; otherwise (optionally) queue
        it for the background service to apply the moment Steam exits."""
        app, acf, appinfo_path = self._steam_app()
        if not app or not acf or not acf.exists():
            raise RuntimeError(f"{SKYRIM_SE.name} is not installed through Steam on this machine")
        if not appinfo_path or not appinfo_path.exists():
            raise RuntimeError("Steam's product cache (appinfo.vdf) was not found")
        if shortcuts.steam_is_running():
            if not queue_if_steam_running:
                raise RuntimeError("Close Steam first. It rewrites the appmanifest while running.")
            self._queue_pin()
            log.info("Steam is running; pin queued for when it exits")
            return PinOutcome(
                applied=False,
                queued=True,
                changes=[],
                message=f"Steam is running, so the pin is queued. {steamos.steam_restart_hint()}",
            )
        info = appinfo.read_app(appinfo_path, SKYRIM_SE.appid)
        if info is None or info.public_buildid is None:
            raise RuntimeError("Steam's product cache has no current build for this game yet")
        manifest = AppManifest.load(acf)
        changes = manifest.pin_to(info)
        if changes:
            manifest.save()
            log.info("pinned %s to build %s: %s", acf.name, info.public_buildid,
                     ", ".join(f"{c.field} {c.old}->{c.new}" for c in changes))
            self._save_pin_record(changes)
        self._pending_pin_path().unlink(missing_ok=True)
        msg = (
            f"Pinned: Steam now treats the installed files as build {info.public_buildid}."
            if changes
            else "Already pinned. Steam considers this install up to date."
        )
        return PinOutcome(applied=bool(changes), queued=False, changes=changes, message=msg)

    def _save_pin_record(self, changes: list[PinChange]) -> None:
        p = self._pin_record_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(
                {
                    "appid": SKYRIM_SE.appid,
                    "pinned_at": datetime.now(timezone.utc).isoformat(),
                    "changes": [{"field": c.field, "old": c.old, "new": c.new} for c in changes],
                }
            ),
            encoding="utf-8",
        )

    def _load_pin_record(self) -> list[PinChange] | None:
        try:
            doc = json.loads(self._pin_record_path().read_text(encoding="utf-8"))
            return [PinChange(str(c["field"]), c.get("old"), str(c["new"])) for c in doc["changes"]]
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def unpin_game_version(self) -> PinOutcome:
        """Let Steam update the game again: put the manifest fields the pin
        changed back (or, without a record, flag the install as needing an
        update). Also drops any queued pin. Needs Steam closed."""
        app, acf, _ = self._steam_app()
        if not app or not acf or not acf.exists():
            raise RuntimeError(f"{SKYRIM_SE.name} is not installed through Steam on this machine")
        if shortcuts.steam_is_running():
            raise RuntimeError("Close Steam first. It rewrites the appmanifest while running.")
        record = self._load_pin_record()
        manifest = AppManifest.load(acf)
        changes = manifest.unpin(record)
        if changes:
            manifest.save()
            log.info("unpinned %s (%s record): %s", acf.name, "with" if record else "no",
                     ", ".join(f"{c.field} {c.old}->{c.new}" for c in changes))
        self._pending_pin_path().unlink(missing_ok=True)
        self._pin_record_path().unlink(missing_ok=True)
        if changes and record:
            msg = "Unpinned: Steam's manifest is back to what it said before the pin, so Steam will update the game again."
        elif changes:
            msg = (
                "Unpinned: Steam now sees this install as needing an update and will re-check it on its "
                "next launch. If it does not update, use \"Verify integrity of game files\" in Steam."
            )
        else:
            msg = "Nothing to unpin. Steam's manifest does not carry a ModSync pin."
        return PinOutcome(applied=bool(changes), queued=False, changes=changes, message=msg)

    def _queue_pin(self) -> None:
        p = self._pending_pin_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps({"appid": SKYRIM_SE.appid, "requested_at": datetime.now(timezone.utc).isoformat()}),
            encoding="utf-8",
        )

    def apply_pending_pin(self) -> PinOutcome | None:
        """Called periodically by the serve loop / dashboard: apply a queued
        pin once Steam has exited. Steam rewrites appmanifests on shutdown, so
        wait a moment after it disappears before touching the file."""
        if not self._pending_pin_path().exists() or shortcuts.steam_is_running():
            return None
        time.sleep(2.0)
        if shortcuts.steam_is_running():
            return None
        try:
            return self.pin_game_version(queue_if_steam_running=False)
        except Exception as exc:
            log.error("queued pin failed: %s", exc)
            return PinOutcome(False, True, [], f"pin failed: {exc}")

    def steam_change_queued(self) -> bool:
        """A pin or a launch-hook switch waits for Steam to exit. Only file
        checks: whether Steam runs is asked only when something waits."""
        from modsync import launchhook

        return self._pending_pin_path().exists() or bool(launchhook.Pending.load_all())

    # --- the background service ---
    _WAKE_EVENTS = ("PendingDevicesChanged", "PendingFoldersChanged", "DeviceConnected")
    _event_id = 0
    _events_from: str | None = None  # the startTime of the Syncthing _event_id counts in

    def watch_sync_events(self, timeout: float) -> bool | None:
        """Wait up to ``timeout`` seconds for a machine to ask to pair, offer a
        folder or connect: what the background service answers
        (``accept_pending``). Syncthing holds the request open, so nothing
        wakes in between. True when a pass should look now: such an event,
        or a Syncthing new to this watch (started, or restarted, which
        numbers events from 1 again), whose events of these types are kept
        only from now on, so what it had pending before must be looked at.
        False after ``timeout`` without one; None when Syncthing didn't
        answer."""
        try:
            with self.manager.client() as client:
                started = client.system_status().get("startTime")
                if started != self._events_from:
                    events = client.events(0, self._WAKE_EVENTS, 0)
                    self._event_id = max(_event_ids(events), default=0)
                    self._events_from = started
                    return True
                events = client.events(self._event_id, self._WAKE_EVENTS, timeout)
        except Exception as exc:
            log.debug("sync events unavailable: %s", exc)
            self._events_from = None
            return None
        ids = _event_ids(events)
        if ids:
            self._event_id = max(ids)
        return bool(ids)

    # Set in the background service while it keeps ModSync's folders paused for
    # a game. Anywhere else (a window) talking to Syncthing resumes them.
    holds_for_play = False

    def pause_for_play(self) -> list[str]:
        """Pause ModSync's folders in Syncthing while a game runs: no scans,
        hashing or transfers meanwhile. Only those not paused already. All of
        it under the state's lock, so a window resuming them can't come in
        between, and noted in the state before Syncthing pauses them, so a
        crash leaves nothing paused that nothing would resume. Returns the
        folder ids."""
        ids: list[str] = []

        def pause(st: State) -> None:
            with self.manager.client() as client:
                ids.extend(f["id"] for f in client.folders()
                           if str(f.get("id", "")).startswith(folders.FOLDER_PREFIX) and not f.get("paused"))
                if not ids:
                    return
                st.paused_for_play = sorted(set(st.paused_for_play) | set(ids))
                st.write_now()
                for fid in ids:
                    folder = client.get_folder(fid)
                    folder["paused"] = True
                    client.put_folder(folder)

        self.state = State.change(pause)
        self.holds_for_play = True
        if ids:
            log.info("a game is running: paused %s", ", ".join(ids))
        return ids

    def resume_after_play(self) -> list[str]:
        """Resume what ``pause_for_play`` paused, under the state's lock. The
        vault stays paused if the user paused it since; a folder no longer in
        Syncthing is dropped. One Syncthing didn't answer for stays noted, to
        try again, and this raises. Returns the folder ids resumed."""
        resumed: list[str] = []
        failed: list[str] = []

        def resume(st: State) -> None:
            # A restore under way keeps the vault paused until its profile is
            # whole; it stays noted here, to resume once that has finished.
            restoring = bool(st.instance_path and restore_points.pending(st.instance_path) is not None)
            held: list[str] = []
            with self.manager.client() as client:
                for fid in st.paused_for_play:
                    if fid == st.folder_id and st.sync_paused:
                        continue
                    if fid == st.folder_id and restoring:
                        held.append(fid)
                        continue
                    try:
                        folder = client.get_folder(fid)
                    except Exception as exc:
                        if not _not_found(exc):
                            failed.append(fid)
                        continue  # gone meanwhile: stopped, or the vault left
                    if folder.get("paused"):
                        folder["paused"] = False
                        client.put_folder(folder)
                        resumed.append(fid)
            st.paused_for_play = failed + held

        self.state = State.change(resume)
        self.holds_for_play = False
        if resumed:
            log.info("resumed %s", ", ".join(resumed))
        if failed:
            raise RuntimeError(f"Syncthing didn't answer for {', '.join(failed)}; trying again later")
        return resumed

    def upkeep(self) -> None:
        """What the games' folders need done here between syncs (see
        ``folders.tidy``), without reading their status."""
        if self.state.game_folders:
            folders.tidy()

    # --- status ---
    def status(self) -> SyncStatus:
        """Where syncing is. Only reports: ``advance_copy`` moves a copy on."""
        self.reload_state()
        self.ensure_running()
        with self.manager.client() as client:
            me = client.my_id()
            conns = client.connections().get("connections", {})
            devices: list[DeviceStatus] = []
            all_devices = client.devices()
            for d in all_devices:
                did = d["deviceID"]
                if did == me:
                    continue
                devices.append(
                    DeviceStatus(
                        id=did,
                        name=d.get("name", ""),
                        connected=bool(conns.get(did, {}).get("connected")),
                    )
                )
            folder_state = None
            completion = None
            need = 0
            copy = None
            paused = self.state.sync_paused
            if self.state.folder_id:
                try:
                    folder = client.folder_status(self.state.folder_id)
                    folder_state = "paused" if paused else folder.get("state")
                    need = int(folder.get("needTotalItems") or 0)
                    if not paused:  # Syncthing has no completion for a paused folder
                        completion = client.completion(self.state.folder_id).get("completion")
                except Exception:
                    pass
                if self.state.copying:
                    names = {d["deviceID"]: d.get("name", "") for d in all_devices}
                    copy = self._copy_step(client, conns, names, act=False, observe=False)
            return SyncStatus(
                device_id=me,
                folder_id=self.state.folder_id,
                configured=self.state.syncing,
                folder_state=folder_state,
                completion=completion,
                devices=devices,
                paused=paused,
                need_items=need,
                copy=copy,
                conflicts=self._conflict_count() if self.state.folder_id else 0,
                game_folders=folders.status(client) if self.state.game_folders or self.state.held_folders else [],
            )

    # --- internal ---
    def _remember(self, instance_path: Path, folder_id: str, label: str, **more) -> None:
        self.update_state(instance_path=str(instance_path), folder_id=folder_id, instance_label=label, **more)
