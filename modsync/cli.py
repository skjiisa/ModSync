"""Command-line surface. `doctor` is stdlib-only; `launch_gui` lazy-imports PySide6."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def doctor(args: list[str]) -> int:
    from modsync.report import build

    print("ModSync doctor\n")
    report = build()
    print(report.text)
    from modsync.logging_setup import launch_hook_log_path, log_path

    from modsync import config

    shared = not config.in_flatpak() and config.config_dir().is_relative_to(config.flatpak_home())
    print(f"Settings:        {config.config_dir()}")
    print(f"Data:            {config.data_dir()}" + ("   (the Flatpak's, shared with it)" if shared else ""))
    other = config.other_setup()
    if other is not None:
        print(f"Another setup:   {other}, which this copy doesn't use. Two setups pair as two machines; "
              "keep the one you use and move the other aside (see 'Running from source' in docs/advanced.md).")
    print(f"Log file:        {log_path()}")
    print(f"Launch hook log: {launch_hook_log_path()}")
    print("'modsync diagnostics' bundles this report with the recent logs for a bug report.")
    return 0 if report.steam_found else 1


def diagnostics(args: list[str]) -> int:
    """Everything for a bug report, secrets redacted. Stdlib-only like `doctor`."""
    from modsync.diagnostics import build

    print(build(), end="")
    return 0


def launch_gui(args: list[str]) -> int:
    try:
        from modsync.ui.app import run
    except ImportError as exc:
        print("The ModSync GUI requires PySide6, which isn't installed yet.")
        print(f"  ({exc})")
        print()
        print("For now you can run the stdlib-only discovery report:")
        print("  python3 -m modsync doctor")
        return 1
    return run(args)


def mo2(args: list[str]) -> int:
    """The Mod Organizer 2 instance this machine uses: show, choose, or install one."""
    sub = args[0] if args else ""
    rest = args[1:]
    if sub == "status":
        return _mo2_status()
    if sub == "use":
        return _mo2_use(rest)
    if sub == "install":
        return _mo2_install(rest)
    if sub == "usvfs":
        return _mo2_usvfs(rest)
    print(
        "usage:\n"
        "  modsync mo2 status                   the instance in use and whether it is synced\n"
        "  modsync mo2 use <instance-dir>       use an existing portable instance here\n"
        "  modsync mo2 install <dest-dir>       install a fresh instance with MO2-LINT\n"
        "  modsync mo2 usvfs status|apply|restore   inspect, apply, or undo the ARM64 fix"
    )
    return 2


def _mo2_usvfs(args: list[str]) -> int:
    from modsync.mo2 import usvfs
    from modsync.state import State

    if len(args) != 1 or args[0] not in ("status", "apply", "restore"):
        print("usage: modsync mo2 usvfs status|apply|restore")
        return 2
    instance = State.load().instance_path
    if not instance:
        print("Choose an MO2 instance first with 'modsync mo2 use <dir>'.")
        return 1
    try:
        if args[0] == "status":
            print(usvfs.status(instance).message)
        else:
            print(usvfs.apply(instance) if args[0] == "apply" else usvfs.restore(instance))
    except (OSError, RuntimeError) as exc:
        print(f"Cannot {args[0]} USVFS: {exc}")
        return 1
    return 0


def _mo2_status() -> int:
    from modsync.state import State

    state = State.load()
    if not state.has_instance:
        print("No Mod Organizer 2 instance chosen yet. 'modsync mo2 use <dir>' or 'modsync mo2 install <dest>'.")
        return 1
    print(f"Instance:  {state.instance_path}")
    print(f"Label:     {state.instance_label}")
    from pathlib import Path

    if not Path(state.instance_path).is_dir():
        print("           ! this directory no longer exists (unplugged drive? moved?) — "
              "'modsync mo2 use <dir>' to point at it again")
        return 1
    print(f"Sync:      {'vault ' + str(state.folder_id) if state.syncing else 'off'}")
    return 0


def _mo2_use(args: list[str]) -> int:
    from pathlib import Path

    from modsync.service import ModSyncService

    if len(args) != 1:
        print("usage: modsync mo2 use <instance-dir>")
        return 2
    path = Path(args[0]).expanduser()
    if not path.is_dir():
        print(f"Not a directory: {path}")
        return 1
    service = ModSyncService()
    try:
        service.choose_instance(path)
    except RuntimeError as exc:
        print(f"Cannot switch instance: {exc}")
        return 1
    print(f"Using {path}")
    vc = service.game_version_check()
    if vc.expected is not None:
        src = " (from the installed SKSE)" if vc.expected_from == "skse" else ""
        print(f"This setup is built for {vc.expected}{src}.")
    if vc.mismatch or vc.skse_suggests:
        print(f"  ! {vc.summary()}")
        print("    'modsync game status' shows the downgrade.")
    return 0


def _mo2_install(args: list[str]) -> int:
    import sys
    from pathlib import Path

    from modsync import steamos
    from modsync.games import SKYRIM_SE
    from modsync.mo2.installers import Mo2LintBackend
    from modsync.service import ModSyncService
    from modsync.steam import shortcuts

    if len(args) != 1:
        print("usage: modsync mo2 install <dest-dir>")
        return 2
    dest = Path(args[0]).expanduser()
    backend = Mo2LintBackend()
    ok, reason = backend.available()
    if not ok:
        print(f"Cannot install: {reason}")
        return 1
    # Steam can't be closed on the Steam Frame; MO2-LINT leaves it running there
    # and Steam picks up the new launcher at the next boot.
    frame = steamos.is_steam_frame()
    if shortcuts.steam_is_running() and not frame:
        print("Close Steam first — the installer configures the game's Proton prefix.")
        return 1
    print(f"Installing Mod Organizer 2 for {SKYRIM_SE.name} to {dest} … (this can take several minutes)")
    result = backend.install(SKYRIM_SE, dest, on_output=lambda line: print(f"  {line}", file=sys.stderr))
    if not result.success or not result.instance_path:
        print(f"Install failed: {result.message}")
        return 1
    ModSyncService().choose_instance(result.instance_path)
    print(f"Installed and now in use: {result.instance_path}")
    if frame:
        print("Reboot the Steam Frame so Steam's Play button uses Mod Organizer 2.")
    return 0


def vault(args: list[str]) -> int:
    """Headless vault management (no GUI). Keeps Syncthing running in the
    foreground so it actually syncs; Ctrl-C to stop."""
    sub = args[0] if args else ""
    rest = args[1:]
    if sub == "create":
        return _vault_create(rest)
    if sub == "join":
        return _vault_join(rest)
    if sub == "status":
        return _sync_status()
    if sub == "conflicts":
        return _sync_conflicts(rest)
    if sub in {"share", "stop"} and len(rest) == 1:
        return _sync_game_folder(sub, rest[0])
    if sub == "hold" and len(rest) == 1:
        return _sync_hold(rest[0])
    if sub == "code" and not rest:
        return _sync_code()
    if sub == "forget" and len(rest) == 1:
        return _sync_forget(rest[0])
    if sub == "serve":  # kept for units installed by older versions
        return serve(rest)
    print(
        "usage:\n"
        "  modsync sync create <instance-dir> [--label NAME]\n"
        "  modsync sync join <pairing-code> <instance-dir> [--merge]\n"
        "  modsync sync join <machine-code>    pair with a machine that syncs only games' folders\n"
        "  modsync sync join kept <instance-dir> [--merge]\n"
        "                                      join the Skyrim mods kept here for the other machines\n"
        "  modsync sync share | stop <folder>  start or stop syncing a game's folder (e.g. dfu-mods)\n"
        "  modsync sync hold <folder>          keep a copy of a game's folder for other machines, the game\n"
        "                                      not being set up here ('stop' stops keeping it)\n"
        "  modsync sync hold skyrim            the same for the Skyrim mods a paired machine offers\n"
        "  modsync sync hold all | off         keep a copy of every game's folder offered here, or stop\n"
        "                                      taking new ones up\n"
        "  modsync sync code                   this machine's pairing code\n"
        "  modsync sync forget <machine>       unpair one machine here (its name or device id)\n"
        "  modsync sync status\n"
        "  modsync sync conflicts [keep current|other <file>]\n"
        "  modsync serve                       keep syncing / watching in the foreground"
    )
    return 2


def _sync_game_folder(action: str, key: str) -> int:
    from modsync.service import ModSyncService
    from modsync.sync import folders

    spec = folders.spec_for(key)
    if spec is None:
        known = ", ".join(s.key for s in folders.specs()) or "none yet"
        print(f"ModSync has no folder called {key!r} (known: {known}).")
        return 2
    service = ModSyncService()
    try:
        if action == "share":
            kept = service.state.held_folders.get(key)
            root = service.share_game_folder(key)
            print(f"Syncing {spec.label} from {root} with every paired machine.")
            if kept:
                print(f"The copy kept for other machines in {kept} isn't synced any more. Delete it when")
                print("you no longer need it.")
            if not service.state.paired:
                print("No machine is paired yet: 'modsync sync code' prints the code to pair one.")
        else:
            if service.stop_game_folder(key):
                print(f"Stopped syncing {spec.label} here. Its files stay where they are.")
            else:
                print(f"Stopping {spec.label} here: Syncthing didn't answer, so it lets go of the folder")
                print("the next time ModSync runs. Its files stay where they are.")
    except RuntimeError as exc:
        print(exc)
        return 1
    finally:
        service.shutdown()
    return 0


def _sync_hold(what: str) -> int:
    from modsync.service import ModSyncService
    from modsync.sync import folders

    spec = None if what in {"all", "off", "skyrim"} else folders.spec_for(what)
    if spec is None and what not in {"all", "off", "skyrim"}:
        known = ", ".join(s.key for s in folders.specs()) or "none yet"
        print(f"ModSync has no folder called {what!r} (known: {known}, or 'skyrim' / 'all' / 'off').")
        return 2
    service = ModSyncService()
    try:
        if what == "off":
            service.hold_all_games(False)
            print("New games' folders offered here are no longer kept. The copies already kept stay;")
            print("'modsync sync stop <folder>' stops keeping one.")
        elif what == "all":
            taken = service.hold_all_games(True)
            print("Keeping a copy of every game's folder a paired machine offers, for games not set up here,")
            print("so the other machines sync through this one. 'modsync sync stop <folder>' leaves one out.")
            for key in taken:
                print(f"Keeping {key} in {service.state.held_folders.get(key)}.")
            if not service.state.paired:
                print("No machine is paired yet: 'modsync sync join <code>' pairs with one.")
        elif what == "skyrim":
            root = service.hold_skyrim_vault()
            print(f"Keeping a copy of Skyrim's mods in {root} for the other machines.")
        else:
            root = service.hold_game_folder(what)
            print(f"Keeping a copy of {spec.label} in {root} for the other machines.")
            if not service.state.paired:
                print("No machine is paired yet: 'modsync sync join <code>' pairs with one.")
    except RuntimeError as exc:
        print(exc)
        return 1
    finally:
        service.shutdown()
    return 0


def _sync_forget(machine: str) -> int:
    from modsync.service import ModSyncService

    service = ModSyncService()
    try:
        device_id = service.find_machine(machine)
        service.forget_machine(device_id)
    except RuntimeError as exc:
        print(exc)
        return 1
    finally:
        service.shutdown()
    print(f"Forgot {device_id}. It no longer syncs with this machine, and if another machine")
    print("passes it on again, ModSync removes it again. Forget it on the other machines too,")
    print("or they keep it. Entering its pairing code here pairs it again.")
    return 0


def _sync_code() -> int:
    from modsync.service import ModSyncService

    service = ModSyncService()
    try:
        code = service.my_pairing_code()
    finally:
        service.shutdown()
    if code is None:
        print("Nothing syncs on this machine yet: 'modsync sync create' or 'modsync sync share' first.")
        return 1
    print(code.encode())
    return 0


def _machine(d) -> str:
    return f"{d.name} ({d.id[:7]})" if d.name else d.id[:7]


def _sync_status() -> int:
    from modsync.service import ModSyncService

    service = ModSyncService()
    if not service.state.active:
        print("Sync: off. 'modsync sync create' shares this setup; 'modsync sync join' copies another.")
        return 0
    try:
        st = service.status()
    except Exception as exc:
        print(f"Syncthing didn't answer: {exc}")
        return 1
    finally:
        service.shutdown()
    for fs in st.game_folders:
        pct = int(round(fs.completion or 0))
        if fs.stopping:
            print(f"Folder:     {fs.spec.label}  ({fs.path}): stopping")
            continue
        kept = "copy kept for other machines, " if fs.held else ""
        print(f"Folder:     {fs.spec.label}  ({fs.path}): {kept}{fs.state or 'starting'}, {pct}% here"
              + (f", {fs.need_items} item(s) still to arrive" if fs.need_items else "")
              + (f", {fs.conflicts} conflict(s)" if fs.conflicts else ""))
    if not service.state.syncing:
        for d in st.devices:
            print(f"Machine:    {_machine(d)}  {'connected' if d.connected else 'offline'}")
        if not st.devices:
            print("Machines:   none paired yet")
        return 0
    print(f"Vault:      {st.folder_id}  ({service.state.instance_path})")
    if st.paused:
        print("State:      paused. Nothing syncs until you resume it under Sync in the app.")
    elif st.copy is not None:
        phase = {"waiting": f"waiting for {st.copy.source} to connect",
                 "indexing": f"receiving the list of files from {st.copy.source}",
                 "receiving": f"copying from {st.copy.source}, {st.copy.need_items} item(s) to go",
                 "setting-aside": "setting aside what the vault doesn't have"}.get(st.copy.phase, st.copy.phase)
        print(f"Copy:       {phase}")
    else:
        pct = int(round(st.completion or 0))
        print(f"State:      {st.folder_state or 'starting'}, {pct}% here"
              + (f", {st.need_items} item(s) still to arrive" if st.need_items else ""))
    for d in st.devices:
        print(f"Machine:    {_machine(d)}  {'connected' if d.connected else 'offline'}")
    if not st.devices:
        print("Machines:   none paired yet")
    n = len(service.conflicts())
    print(f"Conflicts:  {n}" + ("  ('modsync sync conflicts' lists them)" if n else ""))
    return 0


def _sync_conflicts(args: list[str]) -> int:
    from pathlib import Path

    from modsync.service import ModSyncService
    from modsync.sync import conflicts

    usage = "usage: modsync sync conflicts [keep current|other <file>]"
    if args and (len(args) != 3 or args[0] != "keep" or args[1] not in ("current", "other")):
        print(usage)
        return 2
    service = ModSyncService()
    if not service.state.syncs_anything:
        print("Sync is off on this machine, so there are no conflicts to look for.")
        return 0
    copying = service.state.copying
    instance = Path(service.state.instance_path or "")
    found = service.conflicts() if service.state.syncing and not copying else []
    games = service.game_conflicts()

    def game_name(spec, c) -> str:
        return f"{spec.key}:{c.relative(service.state.game_folders[spec.key])}"

    if not args:
        if copying:
            print("Mods are still being copied from another machine. Whatever differs is set aside when it "
                  "finishes, so there is nothing to choose for Mod Organizer 2 yet.\n")
        if not found and not games:
            print("No conflicts.")
            return 0
        print(f"{len(found) + len(games)} file(s) changed on two machines before they synced. "
              "The games use the version in use.\n")
        for c in found:
            changed = f"  (other version last changed {c.changed:%Y-%m-%d %H:%M})" if c.changed else ""
            print(c.relative(instance) + changed)
            for line in conflicts.differences(c):
                print(f"    {line}")
        for spec, c in games:
            changed = f"  (other version last changed {c.changed:%Y-%m-%d %H:%M})" if c.changed else ""
            print(game_name(spec, c) + changed)
        print("\nKeep one: modsync sync conflicts keep current|other <file>")
        return 0
    keep, target = args[1], args[2]
    wanted = Path(target).expanduser()
    game_matches = [(spec, c) for spec, c in games if wanted in (c.original, c.path) or target == game_name(spec, c)]
    if game_matches:
        if len(game_matches) > 1:
            print(f"{target} has {len(game_matches)} other versions. Name the one to settle:")
            for _spec, c in game_matches:
                print(f"    {c.path}")
            return 1
        spec, c = game_matches[0]
        try:
            archive = service.resolve_game_conflict(spec.key, c, keep)
        except (RuntimeError, OSError) as exc:
            print(exc)
            return 1
        which = "the version in use" if keep == "current" else "the other version"
        print(f"Kept {which} of {game_name(spec, c)}.")
        print(f"The other version is in {archive}.")
        return 0
    if copying:
        print("Mods are still being copied from another machine. Whatever differs is set aside when it "
              "finishes, so there is nothing to choose yet.")
        return 0
    matches = [c for c in found if wanted in (c.original, c.path)
               or target in (c.relative(instance), c.path.relative_to(instance).as_posix())]
    if not matches:
        print(f"No conflict for {target}. 'modsync sync conflicts' lists them.")
        return 1
    if len(matches) > 1:
        print(f"{target} has {len(matches)} other versions. Name the one to settle:")
        for c in matches:
            print(f"    {c.path.relative_to(instance).as_posix()}")
        return 1
    match = matches[0]
    group = conflicts.related(found, match)
    try:
        archive = service.resolve_conflicts(group, keep)
    except (RuntimeError, OSError) as exc:
        print(exc)
        return 1
    which = "the version in use" if keep == "current" else "the other version"
    for c in group:
        print(f"Kept {which} of {c.relative(instance)}.")
    print(f"The other version is in {archive}.")
    return 0


def restore(args: list[str]) -> int:
    """Restore points of the MO2 instance's profiles (modsync.restore_points)."""
    sub = args[0] if args else "list"
    rest = args[1:]
    if sub == "list" and not rest:
        return _restore_list()
    if sub == "show" and len(rest) in (1, 2):
        return _restore_show(rest[0], rest[1] if len(rest) == 2 else None)
    if sub == "apply" and len(rest) == 2:
        return _restore_apply(rest[0], rest[1])
    if sub == "save" and not rest:
        return _restore_save()
    print(
        "usage:\n"
        "  modsync restore [list]                   restore points of the MO2 profiles, and archives\n"
        "  modsync restore show <point> [<profile>] what restoring a profile would change\n"
        "  modsync restore apply <point> <profile>  put a profile back as the restore point has it\n"
        "  modsync restore save                     keep a restore point of the profiles now"
    )
    return 2


def _restore_service():
    from modsync.service import ModSyncService

    service = ModSyncService()
    path = service.state.instance_path
    if not path:
        print("No Mod Organizer 2 instance chosen yet. 'modsync mo2 use <dir>' or 'modsync mo2 install <dest>'.")
        return None
    if not Path(path).is_dir():
        print(f"{path} isn't there any more (unplugged drive? moved?).")
        return None
    return service


def _restore_list() -> int:
    from modsync import restore_points as rp

    service = _restore_service()
    if service is None:
        return 1
    done = service.finish_interrupted_restore()
    stuck = service.restore_stuck()
    if stuck:
        print(f"{rp.cut_short_words('left', stuck)}\n")
    elif done:
        print(f"{rp.cut_short_words(done)}\n")
    found = service.restore_points()
    usage = service.restore_usage()
    saved = [p for p in found if p.kind == "point"]
    archives = [p for p in found if p.kind != "point"]
    print(f"{usage.points} restore point{'' if usage.points == 1 else 's'} of {service.state.instance_path}, "
          f"{rp.size_words(usage.bytes)} in all. ModSync keeps the newest {rp.KEEP} in its data folder, "
          "which never syncs.\n")
    if not saved:
        print("  None yet. 'modsync restore save' keeps one now.")
    for p in saved:
        print(f"  {p.id:<24} {rp.when(p):<14} {p.described:<36} {', '.join(p.profiles)}")
    if archives:
        print("\nArchives in the instance:")
        for p in archives:
            if p.restorable:
                what = "; ".join(f"{name} ({', '.join(sorted(p.files[name]))})" for name in p.profiles)
            else:
                what = f"{p.other_files} file{'' if p.other_files == 1 else 's'} to open: {p.path}"
            print(f"  {p.id:<24} {rp.when(p):<14} {p.described}\n  {'':<24} {what}")
    print("\n'modsync restore show <point>' shows what restoring a profile would change.")
    print(rp.LIMITS)
    return 0


def _restore_show(point_id: str, profile: str | None) -> int:
    from modsync import restore_points as rp

    service = _restore_service()
    if service is None:
        return 1
    try:
        point = rp.find(service.state.instance_path, point_id)
    except rp.RestoreError as exc:
        print(exc)
        return 1
    if not point.restorable:
        print(f"{point.described}, {rp.when(point)}: nothing in it ModSync can restore. Open {point.path} and "
              "move back what you need, inside MO2's folders.")
        return 0
    if profile is not None and profile not in point.files:
        print(f"{point_id} has no profile {profile}. It has: {', '.join(point.profiles)}.")
        return 1
    print(f"{point.described}, {rp.when(point)}.\n")
    for name in [profile] if profile else point.profiles:
        print(f"{name}:")
        for line in rp.preview_lines(service.restore_preview(point_id, name)):
            print(f"  {line}")
        print()
    print(f"'modsync restore apply {point_id} <profile>' restores one. {rp.LIMITS}")
    return 0


def _restore_apply(point_id: str, profile: str) -> int:
    from modsync import restore_points as rp

    service = _restore_service()
    if service is None:
        return 1
    try:
        outcome = service.restore_profile(point_id, profile)
    except (RuntimeError, OSError) as exc:
        # With a profile half restored, the reason says what is and isn't.
        print(exc if service.restore_stuck() else f"Nothing was restored: {exc}")
        return 1
    for line in rp.preview_lines(outcome.preview):
        print(line)
    print(f"\nRestored profile {profile} from {point_id}. Restore point {outcome.before} has it as it was "
          f"just before, so 'modsync restore apply {outcome.before} {profile}' puts it back.")
    if outcome.synced:
        print("Sync is paused, so the restored files reach your other machines once you resume it."
              if outcome.paused else "The restored files reach your other machines through sync.")
    return 0


def _restore_save() -> int:
    from modsync import restore_points as rp

    service = _restore_service()
    if service is None:
        return 1
    point = service.save_restore_point()
    if point is None:
        print("There are no profiles to keep in this instance.")
        return 1
    print(f"Kept restore point {point.id} of {', '.join(point.profiles)}. {rp.LIMITS}")
    return 0


def _vault_create(args: list[str]) -> int:
    label = "Mod Organizer 2"
    positional: list[str] = []
    i = 0
    while i < len(args):
        if args[i] == "--label" and i + 1 < len(args):
            label, i = args[i + 1], i + 2
        else:
            positional.append(args[i])
            i += 1
    if len(positional) != 1:
        print("usage: modsync sync create <instance-dir> [--label NAME]")
        return 2

    from modsync.service import ModSyncService

    service = ModSyncService()
    print(f"Starting Syncthing and creating a vault for {positional[0]} …")
    code = service.create_vault(positional[0], label)
    vc = service.game_version_check()
    if vc.expected is not None:
        src = " (from the installed SKSE)" if vc.expected_from == "skse" else ""
        print(f"Recorded {vc.expected}{src} as the game version this vault is built for.")
        if vc.mismatch:
            print(f"  ! {vc.summary()}")
            print("    'modsync game status' shows the downgrade, or re-record with \"Use this")
            print("    machine's version\" under Game in the app if the SKSE here is stale.")
    print("\nShare this pairing code with your other machines:\n")
    print(f"  {code.encode()}\n")
    return _run_until_interrupt(service)


def _vault_join(args: list[str]) -> int:
    merge = "--merge" in args
    args = [a for a in args if a != "--merge"]
    if len(args) not in (1, 2):
        print("usage: modsync sync join <pairing-code> <instance-dir> [--merge]")
        print("       modsync sync join kept <instance-dir> [--merge]")
        return 2
    code_text, instance = args[0], (args[1] if len(args) == 2 else None)
    if code_text == "kept":
        return _vault_join_kept(instance, merge)

    from modsync.pairing_code import PairingCode
    from modsync.service import ModSyncService

    try:
        code = PairingCode.decode(code_text)
    except Exception:
        print("That doesn't look like a valid pairing code (expected MODSYNC1-… or MODSYNC2-…).")
        return 2
    if not code.has_vault:
        service = ModSyncService()
        print(f"Starting Syncthing and pairing with {code.device_id[:7]}… ")
        try:
            service.pair(code)
        except Exception as exc:
            print(f"Couldn't pair: {exc}")
            service.shutdown()
            return 1
        print("Paired. The other machine accepts this one while ModSync runs there. The games' folders")
        print("each machine syncs are then offered to the other, and taken up here once the game is set up.")
        return _run_until_interrupt(service)
    if instance is None:
        print("That code is for a Mod Organizer 2 vault: modsync sync join <pairing-code> <instance-dir>")
        return 2

    service = ModSyncService()
    print(f"Starting Syncthing and joining vault {code.folder_id} into {instance} …")
    mine = service.join_vault(code, instance, merge=merge)
    if merge:
        print("Merging: mods from both machines end up on both; where a file differs, the newer one wins.")
    else:
        print("Copying: this machine only receives until it matches the other one. Files here that the")
        print(f"vault doesn't have are set aside in {instance}/.modsync-before-join, not deleted.")
    print("\nThis machine's pairing code (add it on the other machine to sync back):\n")
    print(f"  {mine.encode()}\n")
    return _run_until_interrupt(service)


def _vault_join_kept(instance: str | None, merge: bool) -> int:
    from modsync.service import ModSyncService

    if instance is None:
        print("usage: modsync sync join kept <instance-dir> [--merge]")
        return 2
    service = ModSyncService()
    print(f"Starting Syncthing and joining the Skyrim mods kept here into {instance} …")
    try:
        service.join_kept_vault(instance, merge=merge)
    except RuntimeError as exc:
        print(exc)
        service.shutdown()
        return 1
    if merge:
        print("Merging: mods from both machines end up on both; where a file differs, the newer one wins.")
    else:
        print("Copying: this machine only receives until it matches the other machines. The kept copy's")
        print("files moved in if the instance had no mods or downloads yet; otherwise they arrive again,")
        print(f"and files here that the vault doesn't have are set aside in {instance}/.modsync-before-join.")
    return _run_until_interrupt(service)


def serve(args: list[str]) -> int:
    """Keep this machine's setup going in the foreground: sync the vault if
    there is one, apply a queued Steam pin, watch for Steam updates. This is
    what the background service runs."""
    from modsync.logging_setup import configure
    from modsync.service import ModSyncService

    configure("serve", ["serve", *args])
    return _run_until_interrupt(ModSyncService())


def _run_until_interrupt(service) -> int:
    from modsync.serve import Server

    def log(line: str) -> None:
        print(line, flush=True)

    return Server(service, log=log).run()


def service(args: list[str]) -> int:
    """Install/manage the optional systemd --user background service."""
    from modsync import background

    sub = args[0] if args else ""
    if sub == "install":
        print(background.install(enable_linger="--linger" in args))
        return 0
    if sub == "uninstall":
        background.uninstall()
        print("Removed the ModSync background service.")
        return 0
    if sub == "status":
        st = background.status()
        print(f"unit:      {st['unit_path']}")
        print(f"installed: {'yes' if st['installed'] else 'no'}")
        print(f"enabled:   {st['enabled']}")
        print(f"active:    {st['active']}")
        return 0
    print(
        "usage:\n"
        "  modsync service install [--linger]   run 'modsync serve' at login (systemd --user)\n"
        "  modsync service status\n"
        "  modsync service uninstall"
    )
    return 2


def firewall_cmd(args: list[str]) -> int:
    """Open or close ModSync's ports in this machine's firewall (ufw/firewalld)."""
    from modsync import firewall
    from modsync.state import State

    sub = args[0] if args else "status"
    state = State.load()
    chk = firewall.check(state.firewall_rules_stamp)
    if chk.firewall is None:
        print("firewall: none detected (ufw / firewalld not running) — nothing to do")
        return 0 if sub == "status" else 1
    ports = ", ".join(f"{p}/{pr}" for p, pr, _ in firewall.PORTS)
    if sub == "status":
        print(f"firewall: {chk.firewall.kind}")
        print(f"ports:    {ports}")
        print(f"allowed:  {'yes' if chk.allowed else 'no'}")
        return 0
    if sub == "allow":
        try:
            stamp = firewall.allow(chk.firewall)
        except firewall.FirewallError as exc:
            print(f"error: {exc}")
            print("by hand:\n" + firewall.manual_instructions(chk.firewall))
            return 1
        State.update(firewall_rules_stamp=stamp)
        print(f"Allowed {ports} in {chk.firewall.kind}.")
        return 0
    if sub == "remove":
        try:
            firewall.revoke(chk.firewall)
        except firewall.FirewallError as exc:
            print(f"error: {exc}")
            print("by hand:\n" + firewall.manual_instructions(chk.firewall, remove=True))
            return 1
        State.update(firewall_rules_stamp="")
        after = firewall.check("")
        print(f"Removed ModSync's rules from {chk.firewall.kind}.")
        if after.allowed:
            print("Note: the ports are still allowed by other rules (added by hand?).")
        return 0
    print(
        "usage:\n"
        "  modsync firewall status   is ufw/firewalld running, and are ModSync's ports allowed?\n"
        "  modsync firewall allow    open them (asks for your password via pkexec)\n"
        "  modsync firewall remove   close them again — e.g. before uninstalling"
    )
    return 2


def game(args: list[str]) -> int:
    """Game runtime management: show versions, downgrade, pin Steam — and undo both."""
    from modsync.service import ModSyncService

    sub = args[0] if args else ""
    rest = args[1:]
    if sub == "status":
        return _game_status(ModSyncService())
    if sub == "downgrade":
        return _game_downgrade(ModSyncService(), rest)
    if sub == "restore":
        return _game_restore(ModSyncService(), rest)
    if sub == "pin":
        return _game_pin(ModSyncService())
    if sub == "unpin":
        return _game_unpin(ModSyncService())
    if sub == "skse":
        return _game_skse(ModSyncService())
    print(
        "usage:\n"
        "  modsync game status                  installed vs this setup's version, Steam state, recipes\n"
        "  modsync game skse                    install the SKSE build for the installed game version\n"
        "  modsync game downgrade <version> [-y] apply the community patches to reach <version>\n"
        "  modsync game restore [--discard]     put the original files back (undo the downgrade);\n"
        "        (--discard deletes the backup instead, e.g. after Steam re-installed the game)\n"
        "  modsync game pin                     make Steam treat the installed files as current\n"
        "  modsync game unpin                   let Steam update the game again"
    )
    return 2


def _game_status(service) -> int:
    from modsync.games import SKYRIM_SE

    st = service.game_status()
    if st.installed is None and st.game_dir is None:
        print(f"{SKYRIM_SE.name} was not found through Steam on this machine. Install it in Steam first.")
        return 1
    print(f"Installed:      {st.installed or '(not detected)'}"
          + (f"   ({st.game_dir})" if st.game_dir else ""))
    print(f"Setup needs:    {st.expected or '(not recorded)'}")
    if st.skse_runtime:
        print(f"SKSE here:      built for {st.skse_runtime}   ({st.skse_source})")
    elif st.skse_runtimes:
        print(f"SKSE here:      DLLs for several versions: {', '.join(st.skse_runtimes)}")
    else:
        print("SKSE here:      (not found)")
    build = st.skse_build
    if build is not None and build.downloadable:
        print(f"SKSE fix:       'modsync game skse' installs SKSE {build.version} for {build.runtime}")
    elif build is not None:
        print(f"SKSE fix:       SKSE {build.version} for {build.runtime} is at {build.page}")
    print(f"Language:       {st.language}")
    if st.steam_updating:
        print("Steam:          updating the game right now — not ready; wait for Steam to finish before pinning or downgrading")
    elif st.steam_is_current is None:
        print("Steam:          (state unknown)")
    elif st.steam_is_current:
        print(f"Steam:          up to date as far as Steam knows (build {st.steam_public_build})")
    else:
        print(f"Steam:          wants to update to build {st.steam_public_build} — 'modsync game pin' keeps the installed files")
    if st.pending_pin:
        print("                a pin is queued and will apply when Steam is closed")
    elif st.can_unpin:
        print("                pinned by ModSync — 'modsync game unpin' lets Steam update again")
    if st.backup_present and st.game_dir:
        came_from = f" ({st.backup_from})" if st.backup_from else ""
        if st.backup_stale:
            print(f"Backup:         a leftover backup{came_from} in {st.game_dir}/.modsync-downgrade/backup, "
                  f"{st.backup_bytes / 1e9:.1f} GB")
            print("                the game folder already holds those files again; the next downgrade")
            print("                replaces it, or 'modsync game restore --discard' deletes it now")
        else:
            print(f"Backup:         originals{came_from} from before the downgrade are in {st.game_dir}/.modsync-downgrade/backup")
            print("                'modsync game restore' puts them back")
    if st.recipe_from:
        print(f"Recipes:        from {st.recipe_from} → {', '.join(st.recipe_targets)}   [{st.recipe_origin}]")
        if st.can_downgrade_to:
            print(f"Downgradable:   {', '.join(st.can_downgrade_to)}")
        elif st.installed:
            print(f"Downgradable:   none from {st.installed} (recipes start at {st.recipe_from})")
    else:
        print("Recipes:        unavailable")
    if st.recipe_note and st.recipe_origin != "unavailable":
        print(f"                {st.recipe_note}")
    if st.steam_updating:
        print(f"\n! Steam is still updating {SKYRIM_SE.name}; version checks wait until it finishes.")
    elif st.mismatch:
        print(f"\n! This machine runs {st.installed} but this setup was built for {st.expected}.")
    elif st.needs_downgrade:
        print(
            f"\n! This machine runs {st.installed} but the installed SKSE is built for {st.wanted}, "
            "so this setup was most likely made for that version."
        )
    if st.needs_downgrade and st.suggested_target:
        print(f"  Run: modsync game downgrade {st.suggested_target}")
    return 0


def _game_downgrade(service, args: list[str]) -> int:
    import sys

    yes = "-y" in args or "--yes" in args
    positional = [a for a in args if not a.startswith("-")]
    if len(positional) != 1:
        print("usage: modsync game downgrade <version> [-y]")
        return 2
    target = positional[0]
    from modsync.downgrade import engine

    try:
        plan = service.plan_downgrade(target)
        engine.preflight(plan)
    except engine.BackupPresentError as exc:
        print(f"Cannot downgrade: {exc}")
        print("  'modsync game restore' puts them back; 'modsync game restore --discard' drops the backup.")
        return 1
    except Exception as exc:
        print(f"Cannot downgrade: {exc}")
        return 1
    est = f"about {plan.estimated_bytes / 1e9:.1f} GB" if plan.estimated_bytes else "an unknown amount"
    print(f"Downgrade {plan.from_version} → {plan.target} ({plan.language}) in {plan.game_dir}")
    print(f"  {len(plan.archives)} patch archive(s), {est} to download (cached for next time).")
    print("  Game files are replaced in place; Steam keeps launching the game normally.")
    if not yes:
        try:
            ans = input("Proceed? [y/N] ").strip().lower()
        except EOFError:  # nothing to answer with: a script, or input closed
            print("\nAborted. Pass --yes to downgrade without asking.")
            return 1
        if ans not in {"y", "yes"}:
            print("Aborted.")
            return 1

    last = {"line": ""}

    def progress(p: engine.Progress) -> None:
        if p.stage == "download" and p.total:
            line = f"  [{p.stage}] {p.message}: {p.done / 1e6:,.0f}/{p.total / 1e6:,.0f} MB"
        elif p.total:
            line = f"  [{p.stage}] {p.message} ({p.done}/{p.total})"
        else:
            line = f"  [{p.stage}] {p.message}"
        if line != last["line"]:
            sys.stdout.write("\r" + line[:118].ljust(118))
            sys.stdout.flush()
            last["line"] = line

    try:
        result = service.run_downgrade(target, progress)
    except Exception as exc:
        print(f"\nDowngrade failed: {exc}")
        return 1
    print(f"\nDone: the game now reports {result.installed_version}; {len(result.patched_files)} files patched, "
          f"{result.downloaded_bytes / 1e6:,.0f} MB downloaded.")
    for note in result.notes:
        print(f"  • {note}")
    if result.backup_dir:
        print(f"  • The original files are kept in {result.backup_dir}; 'modsync game restore' puts them back.")
    st = service.game_status(refresh_index=False)
    if st.needs_pin:
        print("Steam wants to update this install — run 'modsync game pin' (with Steam closed) to keep it.")
    return 0


def _game_skse(service) -> int:
    import sys

    from modsync.downgrade import engine

    st = service.game_status(refresh_index=False)
    build = st.skse_build
    if st.installed is None:
        print("Could not read the installed game version.")
        return 1
    if st.skse_state == "ok":
        print(f"SKSE for Skyrim {st.installed} is already installed ({st.skse_source}).")
        return 0
    if st.skse_state == "":
        print("Fix the game version first ('modsync game status'); SKSE has to match it.")
        return 1
    if build is None:
        print(f"ModSync doesn't know an SKSE build for Skyrim {st.installed}. See https://skse.silverlock.org/")
        return 1
    if not build.downloadable:
        print(f"SKSE {build.version} for Skyrim {build.runtime} isn't available for direct download.")
        print(f"Get it from {build.page} and unpack it into {st.game_dir}.")
        return 1

    def progress(p: engine.Progress) -> None:
        if p.stage == "download" and p.total:
            line = f"  [{p.stage}] {p.message}: {p.done / 1e6:,.1f}/{p.total / 1e6:,.1f} MB"
        else:
            line = f"  [{p.stage}] {p.message}"
        sys.stdout.write("\r" + line[:118].ljust(118))
        sys.stdout.flush()

    print(f"Installing SKSE {build.version} for Skyrim {build.runtime} into {st.game_dir}")
    try:
        result = service.install_skse(progress)
    except Exception as exc:
        print(f"\nSKSE install failed: {exc}")
        return 1
    print(f"\nDone: {result.files} files copied in.")
    if result.removed:
        print(f"  • Removed the old {', '.join(result.removed)}.")
    if result.old_scripts:
        print(f"  • Removed {result.old_scripts} script(s) another SKSE build left under other capitalisation.")
    return 0


def _game_restore(service, args: list[str]) -> int:
    if "--discard" in args:
        try:
            freed = service.discard_downgrade_backup()
        except Exception as exc:
            print(f"Cannot discard the backup: {exc}")
            return 1
        print(f"Deleted the downgrade backup ({freed / 1e6:,.0f} MB freed). The game files were not touched.")
        return 0
    if args:
        print("usage: modsync game restore [--discard]")
        return 2
    try:
        result = service.restore_game_files()
    except Exception as exc:
        print(f"Cannot restore: {exc}")
        return 1
    came_from = f" (game version {result.from_version})" if result.from_version else ""
    print(f"Restored {len(result.restored)} original file(s){came_from} into {result.game_dir}:")
    for rel in result.restored:
        print(f"  ✓ {rel}")
    for rel in result.removed:
        print(f"  ✗ {rel} (added by the downgrade, removed)")
    for problem in result.mismatches:
        print(f"  ! {problem}")
    if result.mismatches:
        print("Some restored files differ from what was recorded; use \"Verify integrity of game files\" in Steam to be safe.")
    print("The downgrade backup has been removed.")
    return 0


def _game_pin(service) -> int:
    try:
        out = service.pin_game_version()
    except Exception as exc:
        print(f"Cannot pin: {exc}")
        return 1
    print(out.message)
    for c in out.changes:
        print(f"  {c.field}: {c.old} → {c.new}")
    return 0


def _game_unpin(service) -> int:
    try:
        out = service.unpin_game_version()
    except Exception as exc:
        print(f"Cannot unpin: {exc}")
        return 1
    print(out.message)
    for c in out.changes:
        print(f"  {c.field}: {c.old} → {c.new}")
    return 0


def steam(args: list[str]) -> int:
    """Steam integration helpers (currently: add/remove ModSync as a non-Steam game)."""
    from modsync.steam import shortcuts

    sub = args[0] if args else ""
    if sub in {"shortcut", "add-shortcut"}:
        if shortcuts.steam_is_running():
            print("Close Steam first — it rewrites shortcuts.vdf from memory on exit,")
            print("which would discard the change. Then run this again.")
            return 1
        if "--remove" in args:
            paths = shortcuts.remove_modsync_from_steam()
            if not paths:
                print("No 'ModSync' shortcut found in any Steam user's shortcuts.vdf; nothing to remove.")
                return 0
            for p in paths:
                print(f"  ✓ removed 'ModSync' from {p}")
            print("\nRestart Steam and it disappears from your library.")
            return 0
        native = "--native" in args
        paths = shortcuts.add_modsync_to_steam(
            flatpak_id=None if native else shortcuts.MODSYNC_FLATPAK_ID
        )
        if not paths:
            print(
                "No Steam users found — make sure Steam is installed and has been "
                "run at least once on this machine."
            )
            return 1
        for p in paths:
            print(f"  ✓ added/updated 'ModSync' in {p}")
        print("\nRestart Steam, then find ModSync in your library (it appears as a")
        print("non-Steam game). On the Deck you can then launch it from Gaming Mode.")
        return 0
    print(
        "usage:\n"
        "  modsync steam shortcut [--native]   add ModSync as a non-Steam game\n"
        "        (--native uses the local command instead of the Flatpak)\n"
        "  modsync steam shortcut --remove     take it out of the library again"
    )
    return 2


def dfu(args: list[str]) -> int:
    """Daggerfall Unity, set up from the Steam copy of Daggerfall."""
    sub = args[0] if args else ""
    rest = args[1:]
    if sub == "status":
        return _dfu_status()
    if sub == "install":
        return _dfu_install(rest)
    if sub == "use" and len(rest) == 1:
        return _dfu_use(rest[0])
    if sub == "hook":
        return _dfu_hook(rest)
    if sub == "controller" and not rest:
        return _dfu_controller()
    if sub == "startup" and rest in (["show"], ["skip"]):
        return _dfu_startup(rest[0] == "show")
    if sub == "saves" and set(rest) <= {"--quiet", "--playing"}:
        return _dfu_saves(quiet="--quiet" in rest, playing="--playing" in rest)
    if sub == "follow":
        launching = rest[rest.index("--from") + 1] if "--from" in rest[:-1] else None
        if ("--from" in rest and launching is None) or set(rest) - {"--quiet", "--from", launching}:
            print("usage: modsync dfu follow [--quiet] [--from <the Daggerfall folder Steam is starting>]")
            return 2
        return _dfu_follow(quiet="--quiet" in rest, launching=Path(launching) if launching else None)
    print(
        "usage:\n"
        "  modsync dfu status                   Steam's Daggerfall data and the Daggerfall Unity install\n"
        "  modsync dfu install [<dest-dir>]     install Daggerfall Unity using Steam's Daggerfall data\n"
        "        (run it again to repair an install)\n"
        "  modsync dfu use <dir>                use a Daggerfall Unity that's already installed\n"
        "  modsync dfu hook enable | disable    make Steam's Play button on Daggerfall start Daggerfall Unity\n"
        "  modsync dfu controller               set Daggerfall Unity's suggested controller bindings\n"
        "  modsync dfu startup show | skip      open DFU's startup screen before the game, or go straight\n"
        "        to Daggerfall's main menu\n"
        "  modsync dfu saves                    sync the saves now (Play in Steam does it before and after)\n"
        "  modsync dfu follow                   point it at Steam's Daggerfall data if its own is gone\n"
        "        (after Steam moved Daggerfall to another library; Play in Steam does it too)"
    )
    return 2


def _dfu_install_in_use():
    from modsync import dfu
    from modsync.state import State

    return dfu.current_install()


def _dfu_status() -> int:
    from pathlib import Path

    from modsync import dfu

    dagger = dfu.steam_daggerfall()
    problems = dfu.data_problems(dagger)
    print(f"Daggerfall (Steam):   {dagger or 'not installed'}")
    for problem in problems:
        print(f"  ! {problem}")
    inst = _dfu_install_in_use()
    if inst is None:
        print("Daggerfall Unity:     not installed ('modsync dfu install', or 'modsync dfu use <dir>')")
        return 1
    print(f"Daggerfall Unity:     {inst.path} ({inst.version or 'version unknown'})")
    configured = inst.daggerfall_path()
    usable = bool(configured) and not dfu.data_problems(Path(configured))
    if configured is None:
        print("  Data:               not set (DFU asks for it at startup)")
    elif dagger is not None and Path(configured) == dagger:
        print(f"  Data:               {configured}")
    elif usable:
        print(f"  Data:               {configured} (its own copy, not Steam's)")
    else:
        print(f"  Data:               {configured}")
        if dagger is not None:
            print("  ! That isn't where Steam has Daggerfall now. Play points it there first, "
                  "or run 'modsync dfu follow'.")
        else:
            print("  ! DFU can't use that; it asks for Daggerfall's data on its startup screen.")
    if not inst.portable:
        print("  ! Portable.txt is missing, so DFU keeps its data in ~/.config/unity3d.")
    emulation = dfu.emulation_problem(inst)
    if emulation:
        print(f"  ! {emulation}")
    elif dfu.needs_emulation(inst.executable):
        print("  Runs through:       Steam's FEX and Steam Linux Runtime (it's an x86-64 program)")
    mods = sorted(inst.mods_dir.rglob("*.dfmod")) if inst.mods_dir.is_dir() else []
    print(f"  Mods:               {len(mods)} in {inst.mods_dir}")
    controller = ("the suggested bindings (Secondary)" if dfu.has_controller_bindings(inst)
                  else "as Daggerfall Unity has them ('modsync dfu controller' sets the suggested ones)")
    print(f"  Controller:         {controller}")
    startup = ("opens before the game ('modsync dfu startup skip' goes straight to the main menu)"
               if dfu.shows_startup_screen(inst)
               else "skipped ('modsync dfu startup show' brings it back for mods and settings)")
    print(f"  Startup screen:     {startup}")
    print(f"Play in Steam:        {dfu.hook_status().summary()}")
    from modsync.state import State
    from modsync.sync import folders

    st = State.load()
    if folders.stopping(dfu.MODS_FOLDER.key, st):
        print("Mods sync:            stopping (once Syncthing answers)")
    elif dfu.MODS_FOLDER.key in st.game_folders:
        print("Mods sync:            on ('modsync sync status' shows how far along)")
    elif dfu.MODS_FOLDER.key in st.held_folders:
        print(f"Mods sync:            a copy is kept for other machines ('modsync sync share "
              f"{dfu.MODS_FOLDER.key}' syncs them here instead)")
    else:
        print(f"Mods sync:            off ('modsync sync share {dfu.MODS_FOLDER.key}' turns it on)")
    if folders.stopping(dfu.SAVES_FOLDER.key, st):
        print("Saves sync:           stopping (once Syncthing answers)")
    elif dfu.SAVES_FOLDER.key in st.game_folders:
        print(f"Saves sync:           on ({dfu.saves_dir(inst)})")
    elif dfu.SAVES_FOLDER.key in st.held_folders:
        print(f"Saves sync:           a copy is kept for other machines ('modsync sync share "
              f"{dfu.SAVES_FOLDER.key}' syncs them here instead)")
    else:
        print(f"Saves sync:           off ('modsync sync share {dfu.SAVES_FOLDER.key}' turns it on)")
    version = dfu.version_problem(inst)
    if version:
        print(f"  ! {version}")
    return 0 if usable and not emulation else 1


def _dfu_use(path: str) -> int:
    from modsync import dfu
    from modsync.service import ModSyncService

    try:
        found, followed = ModSyncService().use_dfu_install(path)
    except dfu.DfuError as exc:
        print(exc)
        return 1
    except RuntimeError as exc:  # chosen, but the Play hook couldn't follow it
        print(f"Using it, but Steam's Play button still starts the old copy: {exc}")
        return 1
    inst = found.install
    print(f"Using Daggerfall Unity {inst.version or '(version unknown)'} in {inst.path}")
    if found.data_from is not None:
        print(f"  Copied its settings and saves in from {found.data_from}; the originals stay there.")
    print(f"  Daggerfall data: {inst.daggerfall_path() or 'not set (DFU asks for it at startup)'}")
    if followed:
        print(f"  {followed}")
    return 0


def _dfu_install(args: list[str]) -> int:
    import platform
    from pathlib import Path

    from modsync import config, dfu
    from modsync.downgrade import engine
    from modsync.state import State

    if len(args) > 1:
        print("usage: modsync dfu install [<dest-dir>]")
        return 2
    dagger = dfu.steam_daggerfall()
    problems = dfu.data_problems(dagger)
    if problems:
        for problem in problems:
            print(problem)
        print("Install The Elder Scrolls II: Daggerfall in Steam, then run this again.")
        return 1
    dest = Path(args[0]) if args else None
    if platform.machine().lower() not in {"x86_64", "amd64"}:
        print(f"Note: Daggerfall Unity only has an x86_64 build; on {platform.machine()} it's untested.")

    last = {"line": ""}

    def progress(p: engine.Progress) -> None:
        if p.stage == "download" and p.total:
            line = f"  [{p.stage}] {p.message}: {p.done / 1e6:,.1f}/{p.total / 1e6:,.1f} MB"
        elif p.total:
            line = f"  [{p.stage}] {p.message} ({p.done}/{p.total})"
        else:
            line = f"  [{p.stage}] {p.message}"
        if line != last["line"]:
            sys.stdout.write("\r" + line[:118].ljust(118))
            sys.stdout.flush()
            last["line"] = line

    try:
        result, followed = dfu.setup(dest, progress=progress)
    except dfu.DfuError as exc:
        print(f"\n{exc}" if last["line"] else str(exc))
        return 1
    except RuntimeError as exc:  # installed, but the Play hook couldn't follow it
        print(f"\nSteam's Play button still starts the old copy: {exc}")
        return 1
    if last["line"]:
        print()
    if result.fresh:
        print(f"Installed Daggerfall Unity {dfu.DFU_VERSION} into {result.install.path}")
    else:
        print(f"Daggerfall Unity in {result.install.path} is already installed; pointed it at Steam's data again.")
    print(f"  Daggerfall data: {result.dagger}")
    if result.fresh:
        width = dfu.read_setting(result.install.settings_ini, "Video", "ResolutionWidth")
        height = dfu.read_setting(result.install.settings_ini, "Video", "ResolutionHeight")
        shown = f"{width}x{height}" if width and height else "DFU's default (1920x1080)"
        print(f"  Resolution:      {shown}; change it under Advanced on DFU's startup screen")
    print(f"  Mods go in:      {result.install.mods_dir}")
    if followed:
        print(followed)
    elif not dfu.hook_status().installed:
        print("Run 'modsync dfu hook enable' so Steam's Play button on Daggerfall starts it.")
    return 0


def _dfu_follow(*, quiet: bool, launching: Path | None = None) -> int:
    from modsync import dfu

    inst = dfu.current_install()
    if inst is None:
        print("Daggerfall Unity isn't installed yet; run 'modsync dfu install' first.")
        return 1
    try:
        moved = dfu.follow_steam_data(inst, launching)
    except Exception as exc:  # run by the Play hook: say so, never block the game
        print(f"Couldn't point Daggerfall Unity at Steam's data: {exc}")
        return 1
    if moved is not None:
        print(f"Daggerfall Unity's data had moved; pointed it at {moved}")
    elif not quiet:
        print(f"Daggerfall Unity uses {inst.daggerfall_path() or 'no Daggerfall data yet'}; nothing to change.")
    return 0


def _dfu_startup(show: bool) -> int:
    from modsync import dfu

    inst = _dfu_install_in_use()
    if inst is None:
        print("Daggerfall Unity isn't installed.")
        return 1
    try:
        print(dfu.set_startup_screen(inst, show))
    except dfu.DfuError as exc:
        print(exc)
        return 1
    return 0


def _dfu_controller() -> int:
    from modsync import dfu

    inst = _dfu_install_in_use()
    if inst is None:
        print("Daggerfall Unity isn't installed.")
        return 1
    try:
        print(dfu.set_controller_bindings(inst))
    except dfu.DfuError as exc:
        print(exc)
        return 1
    return 0


def _dfu_saves(*, quiet: bool, playing: bool = False) -> int:
    from modsync import dfu

    inst = dfu.current_install()
    if inst is not None:
        try:  # the key bindings too: the Play hook runs this just before and after DFU
            moved = dfu.sync_keybinds(inst, playing=playing)
            if moved:
                print(moved)
        except Exception as exc:  # run by the Play hook: say so, never block the game
            print(f"Key bindings didn't sync: {exc}")
    try:
        report = dfu.sync_saves(playing=playing)
    except Exception as exc:  # run by the Play hook: say so, never block the game
        print(f"Saves didn't sync: {exc}")
        return 1
    if not quiet or report.changed:
        print(report.summary())
    return 0


def _dfu_hook(args: list[str]) -> int:
    from modsync import dfu

    this_copy = args[1:] == ["--this-copy"] and args[:1] == ["enable"]
    sub = args[0] if len(args) == 1 or this_copy else ""
    if sub == "enable":
        inst = _dfu_install_in_use()
        if inst is None:
            print("Daggerfall Unity isn't installed yet; run 'modsync dfu install' first.")
            return 1
        action = lambda: dfu.enable_hook(inst, this_copy=this_copy)  # noqa: E731
    elif sub == "disable":
        action = dfu.disable_hook
    elif sub == "status" or not args:
        print(dfu.hook_status().summary())
        return 0
    else:
        print("usage: modsync dfu hook [status] | enable [--this-copy] | disable")
        return 2
    try:
        print(action())
    except RuntimeError as exc:
        print(f"Cannot change Steam's Play button for Daggerfall: {exc}")
        return 1
    return 0


def cyberpunk(args: list[str]) -> int:
    """Cyberpunk 2077, modded with MO2: 'modsync games cyberpunk2077' under its older name."""
    from modsync import cyberpunk as module

    return _managed_game(module.GAME, args)


def games(args: list[str]) -> int:
    """The games ModSync runs Mod Organizer 2 for (modsync.mo2games)."""
    from modsync import mo2games

    if not args or args == ["list"] or args == ["list", "--all"]:
        return _games_list(everything=args == ["list", "--all"])
    game = mo2games.get(args[0])
    if game is None:
        print(f"ModSync knows no game called {args[0]!r}. 'modsync games list --all' shows every key.")
        return 2
    return _managed_game(game, args[1:])


def _games_list(*, everything: bool) -> int:
    from modsync import mo2games
    from modsync.games import STORE_NAMES
    from modsync.state import State

    kept = State.load().held_folders
    here = {game.key for game in mo2games.here()} | {g.key for g in mo2games.all_games().values()
                                                     if g.folder.key in kept}
    shown = [game for game in mo2games.all_games().values() if everything or game.key in here]
    if not shown:
        print("None of the games ModSync knows are installed in Steam or Heroic here, or kept here.")
        print("'modsync games list --all' shows every game it knows.")
        return 1
    width = max(len(game.key) for game in shown)
    for game in shown:
        found = game.find_game() if game.key in here else None
        keeping = "; a copy of its mods is kept here for other machines" if game.folder.key in kept else ""
        if found is None:
            stores = ", ".join(STORE_NAMES[s] for s in game.game.stores)
            print(f"{game.key:<{width}}  {game.name}  (not installed; {stores}{keeping})")
            continue
        instance = game.find_instance()
        mo2 = str(instance) if instance is not None else "no MO2 instance"
        print(f"{game.key:<{width}}  {game.name}  ({STORE_NAMES[found.store]}; {mo2}{keeping})")
    if not everything:
        print("\n'modsync games <key> status' shows one; 'modsync games list --all' every game ModSync knows.")
    return 0


def _managed_game(game, args: list[str]) -> int:
    sub = args[0] if args else ""
    rest = args[1:]
    if sub == "status" and not rest:
        return _managed_status(game)
    if sub == "use" and len(rest) == 1:
        return _managed_use(game, rest[0])
    if sub == "install" and len(rest) <= 1:
        return _managed_install(game, rest[0] if rest else None)
    if sub in ("open", "play") and rest in ([], ["--anyway"]):
        return _managed_launch(game, play=sub == "play", anyway=bool(rest))
    if sub == "hook" and len(rest) == 1 and rest[0] in ("enable", "disable", "status"):
        return _managed_hook(game, rest[0])
    cmd = game.command
    pad = " " * max(0, 34 - len(cmd) - 2)
    print(
        "usage:\n"
        f"  {cmd} status          {pad}{game.name} in its store and its MO2 instance\n"
        f"  {cmd} install [<dir>] {pad}install MO2 for it (default {_tilde(game.default_instance_dir())})\n"
        f"  {cmd} use <dir>       {pad}use this MO2 instance for it\n"
        f"  {cmd} open [--anyway] {pad}open its Mod Organizer 2 in the game's own prefix\n"
        f"  {cmd} play [--anyway] {pad}play through MO2\n"
        f"  {' ' * len(cmd)}                 {pad}(--anyway: even with mods still arriving or files changed on two\n"
        f"  {' ' * len(cmd)}                 {pad}machines at once, which they ask about first)\n"
        f"  {cmd} hook enable | disable | status\n"
        f"  {' ' * len(cmd)}                 {pad}make the store's own Play button on the game play through MO2"
    )
    return 2


def _tilde(path: Path) -> str:
    try:
        return "~/" + str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)


def _managed_status(mg) -> int:
    from modsync.games import STORE_NAMES

    game = mg.find_game()
    if game is None:
        print(f"{mg.name}:".ljust(22) + f" not installed in {mg.where_to_get()}")
    else:
        launcher = "Steam" if game.store == "steam" else "Heroic"
        print(f"{mg.name} ({STORE_NAMES[game.store]}):".ljust(22) + f" {game.install_path}")
        if game.version:
            what = "Steam build:" if game.store == "steam" else f"{STORE_NAMES[game.store]} build:"
            print(f"  {what:<21}{game.version}{' (pinned in Heroic)' if game.pinned else ''}")
        print(f"  Prefix:              {game.prefix}"
              + ("" if game.drive_c else f"  (not created yet — launch it once from {launcher})"))
        wine = getattr(game, "wine", None)
        if wine is not None:
            print(f"  Runs with:           {wine.name or wine.bin} ({wine.type})")
    instance = mg.find_instance()
    if instance is None:
        print(f"MO2 instance:          none ('{mg.command} install' or '{mg.command} use <dir>')")
        return 1
    problem = mg.instance_problem(instance)
    chosen = f" (chosen with '{mg.command} use')" if instance == mg.chosen_instance() else ""
    print(f"MO2 instance:          {instance}{chosen}")
    if problem:
        print(f"  ! {problem}")
    elif not mg.setup_finished(instance):
        print(f"  ! {mg.setup_missing} '{mg.command} install {instance}' finishes its setup.")
    hook = mg.hook_status()
    if hook is not None:
        launcher = "Steam" if game.store == "steam" else "Heroic"
        print(f"Play in {launcher}:".ljust(22) + f" {hook.summary()}")
    from modsync.state import State
    from modsync.sync import folders

    st = State.load()
    key = mg.folder.key
    if folders.stopping(key, st):
        print("Mods sync:             stopping (once Syncthing answers)")
    elif key in st.game_folders:
        print("Mods sync:             on ('modsync sync status' shows how far along)")
    elif key in st.held_folders:
        print(f"Mods sync:             a copy is kept for other machines ('modsync sync share {key}' "
              "syncs them here instead)")
    elif mg.chosen_instance() is None:
        print(f"Mods sync:             off (only for an instance from '{mg.command} install' or 'use')")
    else:
        print(f"Mods sync:             off ('modsync sync share {key}' turns it on)")
    version = mg.version_problem(game)
    if version:
        print(f"  ! {version}")
    return 0 if game is not None and not problem else 1


def _managed_use(mg, path: str) -> int:
    from modsync.service import ModSyncService

    service = ModSyncService()
    try:
        for note in service.use_game_instance(mg, path):
            print(note)
    except RuntimeError as e:
        print(f"error: {e}")
        return 1
    finally:
        service.shutdown()
    return 0


def _managed_install(mg, dest: str | None) -> int:
    target = Path(dest).expanduser() if dest else mg.default_instance_dir()
    print(f"Installing Mod Organizer 2 for {mg.name} to {target} … (this can take several minutes)")
    try:
        instance = mg.install_mo2(target, lambda line: print(f"  {line}", file=sys.stderr))
    except (RuntimeError, OSError) as e:
        print(f"error: {e}")
        return 1
    print(f"Installed and now in use: {instance}")
    from modsync.state import State

    if mg.folder.key in State.load().held_folders:
        print(f"A copy of its mods is kept here for your other machines. 'modsync sync share {mg.folder.key}' "
              "moves it into this instance, so nothing downloads again.")
    print(f"Open MO2 with '{mg.command} open' to add mods, or play with '{mg.command} play'.")
    return 0


def _managed_hook(mg, action: str) -> int:
    game = mg.find_game()
    launcher = "Steam" if game is not None and game.store == "steam" else "Heroic"
    if action == "status":
        hook = mg.hook_status()
        missing = f"{mg.name} is not installed in {mg.where_to_get()}"
        print(f"Play in {launcher}: {hook.summary() if hook else missing}")
        script = getattr(hook, "script", None)
        if hook is not None and hook.enabled and script is not None:
            print(f"  script: {script}")
        return 0
    try:
        if action == "enable":
            for line in mg.enable_hook():
                print(line)
        else:
            print(mg.disable_hook())
    except (RuntimeError, OSError) as e:
        print(f"error: {e}")
        return 1
    return 0


def _managed_launch(mg, *, play: bool, anyway: bool = False) -> int:
    from modsync.mo2.launch import Launcher

    if not _launch_sync_ok(mg.name, mg.launch_folders, f"{mg.command} {'play' if play else 'open'}", anyway=anyway):
        return 1
    for note in mg.refresh_hook():
        print(note)
    version = mg.version_problem()
    if version:
        print(f"warning: {version}")
    try:
        print(mg.launch(Launcher(), play=play))
    except (RuntimeError, OSError) as e:
        print(f"error: {e}")
        return 1
    return 0


def _launch_sync_ok(name: str, keys, command: str, *, anyway: bool) -> bool:
    """What syncing says before a launch from here, as the window's Play asks
    it (``ModSyncService.game_launch_check``). Says what it found; whether to
    go on. Changes still arriving, or files changed on two machines at once,
    stop it unless ``anyway``."""
    from modsync.service import ModSyncService

    try:
        check = ModSyncService().game_launch_check(keys)
    except Exception as exc:  # noqa: BLE001 — as in the window: a check that fails never keeps the game from starting
        print(f"note: couldn't ask syncing about {name}: {exc}")
        return True
    if check.sync == "unavailable":
        print("note: Syncthing didn't answer (or isn't running here), so ModSync can't tell everything "
              "still on its way.")
    if check.blocked:
        print(f"error: {check.blocked}")
        return False
    if not check.warnings:
        return True
    for warning in check.warnings:
        print(f"{'warning' if anyway else 'wait'}: {warning}")
    if anyway:
        return True
    print(f"\nRun '{command} --anyway' to start it now"
          + (", or choose versions with 'modsync sync conflicts'." if check.conflicts else "."))
    return False


def nxm(args: list[str]) -> int:
    """Nexus Mods' download links: ModSync as their handler, and opening one."""
    from modsync import nxm as handler

    sub = args[0] if args else ""
    if len(args) == 1 and handler.game_of(sub) is not None:
        return _nxm_open(sub)
    try:
        if args == ["status"]:
            st = handler.status()
            print(f"Nexus downloads: {st.summary()}")
            if st.enabled:
                print(f"  entry: {handler.entry_path()}")
            return 0 if st.active else 1
        if args == ["enable"]:
            print(handler.enable())
            return 0
        if args == ["disable"]:
            print(handler.disable())
            return 0
    except (handler.NxmError, OSError) as e:
        print(f"error: {e}")
        return 1
    print(
        "usage:\n"
        "  modsync nxm status                whether Nexus Mods downloads (nxm:// links) come to ModSync\n"
        "  modsync nxm enable                send them to the MO2 of the games ModSync runs; others go on\n"
        "                                    to the program that opened them before (MO2-LINT's)\n"
        "  modsync nxm disable               give them back to that program\n"
        "  modsync nxm <nxm://…>             (run by the desktop) open one"
    )
    return 2


def _nxm_open(url: str) -> int:
    """What the desktop runs for a link. Nobody sees a terminal here, so a
    failure is also shown as a desktop notification."""
    from modsync import nxm as handler

    try:
        print(handler.handle(url))
        return 0
    except Exception as e:  # noqa: BLE001 — whatever it is, the user must hear of it
        import logging

        logging.getLogger(__name__).exception("couldn't open %s link", handler.game_of(url))
        print(f"error: {e}", file=sys.stderr)
        handler.notify(f"The Nexus Mods download didn't start: {e}")
        return 1


def launch(args: list[str]) -> int:
    """Open ModSync when the game is launched from Steam (the launch hook)."""
    from modsync import launchhook

    sub = args[0] if args else ""
    rest = args[1:]
    if sub == "status":
        st = launchhook.status()
        print(f"Launch hook:    {'on' if st.enabled else 'off'}")
        print(f"Steam runs {st.game.name} with: {st.current_mapping or '(Steam default)'}")
        if st.installed or st.underlying_name:
            print(f"Hands off to:   {st.hands_off_to}" + ("" if st.underlying_exists else "   (missing!)"))
        print(f"Steam running:  {'yes' if st.steam_running else 'no'}")
        print(f"\n{st.summary()}")
        return 0 if st.enabled else 1
    if sub == "enable":
        through = None
        this_copy = False
        i = 0
        while i < len(rest):
            if rest[i] == "--through" and i + 1 < len(rest):
                through, i = rest[i + 1], i + 2
            elif rest[i] == "--this-copy":
                this_copy, i = True, i + 1
            else:
                print("usage: modsync launch enable [--through <compat-tool-name>] [--this-copy]")
                return 2
        try:
            print(launchhook.enable(through=through, this_copy=this_copy))
        except RuntimeError as exc:
            print(f"Cannot enable the launch hook: {exc}")
            return 1
        from modsync import nxm

        note = nxm.claim_links()
        if note:
            print(note)
        return 0
    if sub == "disable":
        try:
            print(launchhook.disable())
        except RuntimeError as exc:
            print(f"Cannot disable the launch hook: {exc}")
            return 1
        return 0
    if sub == "hub":
        return _launch_hub(rest)
    if sub == "mode" and len(rest) <= 1:
        if rest:
            try:
                launchhook.set_play_mode(rest[0])
            except ValueError as exc:
                print(f"error: {exc}")
                return 2
        mode = launchhook.play_mode()
        print(f"Steam's Play: {mode}. {launchhook.describe_play_mode(mode)}")
        return 0
    print(
        "usage:\n"
        "  modsync launch status                show whether Play opens ModSync first\n"
        "  modsync launch enable [--through T] [--this-copy]\n"
        "                                       open ModSync when the game is launched from Steam\n"
        "  modsync launch disable               restore the previous launch behaviour\n"
        "  modsync launch mode [countdown|play|wait]\n"
        "                                       what Steam's Play does once ModSync opens: play after a\n"
        "                                       countdown (the default), play without a window unless\n"
        "                                       something needs attention, or wait for a choice\n"
        "  modsync launch hub --appid N         (run by Steam) open ModSync before the game"
    )
    return 2


def _launch_hub(args: list[str]) -> int:
    """What the hook runs. Exit 0 continues the launch, 10 cancels it; any
    other failure also continues, so ModSync can never keep a game from starting."""
    from modsync import launchhook

    appid: int | None = None
    through: str | None = None
    i = 0
    while i < len(args):
        if args[i] == "--appid" and i + 1 < len(args):
            try:
                appid = int(args[i + 1])
            except ValueError:
                pass
            i += 2
        elif args[i] == "--through" and i + 1 < len(args):
            through, i = args[i + 1], i + 2
        else:
            i += 1
    # stdout is how a launch is handed back to the hook (launchhook.HANDOFF_TAG);
    # anything else printed goes to stderr, which the hook logs.
    sys.stdout.flush()
    handoff = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    with handoff:
        from modsync import mo2games
        from modsync.games import DAGGERFALL

        # Steam's Play set to play right away goes on without the window; a
        # test that decides by itself needs the window to decide in.
        straight = launchhook.play_mode() == "play" and not os.environ.get("MODSYNC_HUB_AUTO_DECISION")
        managed = mo2games.for_steam(appid)
        if managed is not None:
            note = _managed_request(managed)
            if note is None and _has_instance(managed):
                # A plain Play in Steam. Play or Open MO2 pressed in ModSync
                # left a note, and asked syncing first: decided already.
                reason = _sync_attention(managed.name, managed.launch_folders, appid) if straight else ""
                if reason or not straight:
                    return _hub_window(appid, through, handoff, reason)
            return _managed_hub(managed, handoff, note)
        if appid == DAGGERFALL.appid:
            # The hook runs Daggerfall Unity itself once this says to continue.
            # Play pressed in ModSync left a note: decided already.
            if _request(DAGGERFALL) is not None:
                return launchhook.EXIT_CONTINUE
            if straight:
                from modsync import dfu

                reason = _sync_attention("Daggerfall Unity", dfu.LAUNCH_FOLDERS, appid)
                if not reason:
                    return launchhook.EXIT_CONTINUE
                return _hub_window(appid, through, handoff, reason)
            return _hub_window(appid, through, handoff, "")
        opened, reason = _open_for_download(appid, handoff)
        if opened:
            return launchhook.EXIT_CONTINUE
        if not reason and straight:
            played, reason = _play_without_window(handoff)
            if played:
                return launchhook.EXIT_CONTINUE
        return _hub_window(appid, through, handoff, reason)


def _sync_attention(name: str, keys, appid: int | None) -> str:
    """Steam's Play set to play right away, on a game other than Skyrim: why
    the window should open first, from what syncing says about the game's
    folders (as its Play in the window asks), or "". The game still starts
    when this can't tell."""
    import logging

    from modsync.logging_setup import configure
    from modsync.service import ModSyncService

    configure("hub", ["launch", "hub", f"--appid={appid}"])
    log = logging.getLogger(__name__)
    try:
        check = ModSyncService().game_launch_check(keys)
    except Exception:  # noqa: BLE001 — ModSync never keeps a game from starting
        log.exception("Steam launch: couldn't ask syncing about %s", name)
        return ""
    if check.sync == "unavailable":
        log.info("Steam launch: Syncthing isn't running; checked %s without what it knows", name)
    if check.attention:
        log.info("Steam launch: opening ModSync, since %s", check.attention)
    return check.attention


def _hub_window(appid: int | None, through: str | None, handoff, reason: str) -> int:
    """The window, with Steam's launch waiting on it."""
    from modsync import launchhook

    try:
        from modsync.ui.app import run_hub
    except ImportError as exc:
        print(f"ModSync window unavailable (PySide6 missing: {exc}); continuing the launch.")
        return launchhook.EXIT_CONTINUE
    return run_hub(appid=appid, through=through, handoff=handoff, reason=reason)


def _managed_request(mg) -> str | None:
    """What ModSync left for this launch of a game from the table (its own
    Play or Open MO2, or a Nexus download's link), taken once; None for a
    plain Play in Steam."""
    return _request(mg.game)


def _request(game) -> str | None:
    """What ModSync left for this Steam launch of ``game``, taken once."""
    import logging

    from modsync.mo2 import steam_downloads

    try:
        return steam_downloads.take_request(game)
    except Exception:  # noqa: BLE001 — a note it can't read is no reason to keep the game from starting
        logging.getLogger(__name__).exception("Steam launch: couldn't read the note ModSync left for %s", game.name)
        return None


def _has_instance(mg) -> bool:
    """Whether a plain Play has anything for the window to count down to:
    with no MO2 instance, the launch goes on as Steam had it."""
    try:
        return mg.steam_instance() is not None
    except Exception:  # noqa: BLE001 — without the window, as before: the game still starts
        return False


def _managed_hub(mg, handoff, note: str | None) -> int:
    """Steam's launch of a game from the table (modsync.mo2games): hand the
    hook MO2's launch, without a window. ``note``, what ModSync left, says
    which one (a Nexus download's link, or its own Play or Open MO2); a plain
    Play in Steam, set to play right away, plays through MO2. With no MO2
    instance for the game, or when MO2's launch can't be worked out, the
    launch goes on as Steam had it: ModSync never keeps a game from
    starting. The user hears why."""
    import logging

    from modsync import launchhook, nxm
    from modsync.logging_setup import configure
    from modsync.mo2 import downloads

    configure("hub", ["launch", "hub", f"--appid={mg.game.appid}"])
    log = logging.getLogger(__name__)
    try:
        if note is None and mg.steam_instance() is None:
            log.info("Steam launch: no MO2 instance for %s; continuing as Steam had it", mg.name)
            return launchhook.EXIT_CONTINUE
        if note is not None and note not in (downloads.PLAY, downloads.OPEN):
            plan = mg.steam_plan(download=note, prepare=True)
        else:
            plan = mg.steam_plan(play=note != downloads.OPEN, prepare=True)
        handoff.write(launchhook.encode_handoff(plan))
        handoff.flush()
    except Exception as exc:  # noqa: BLE001 — whatever it is, the game still starts
        log.exception("Steam launch: couldn't hand %s to Mod Organizer 2", mg.name)
        nxm.notify(f"{mg.name} is starting without Mod Organizer 2: {exc}")
        return launchhook.EXIT_CONTINUE
    log.info("Steam launch: %s through MO2 without the window: %s", plan.target, plan.command)
    return launchhook.EXIT_CONTINUE


def _open_for_download(appid: int | None, handoff) -> tuple[bool, str]:
    """A launch ModSync asked Steam for, to open MO2 with a Nexus download
    (modsync.mo2.steam_downloads): hand the hook Open MO2 with the link,
    without the window. (False, "") for any other launch; (False, why) when
    MO2 couldn't be readied, and the window opens and waits."""
    import logging

    from modsync import launchhook
    from modsync.games import GAMES
    from modsync.logging_setup import configure
    from modsync.mo2 import steam_downloads

    game = GAMES.get(appid) if appid is not None else None
    try:
        url = steam_downloads.take_link(game) if game is not None else None
    except Exception:  # noqa: BLE001 — a note it can't read is no reason to keep the game from starting
        logging.getLogger(__name__).exception("Steam launch: couldn't read the note for a Nexus download")
        return False, ""
    if url is None:
        return False, ""
    configure("hub", ["launch", "hub", "--download"])
    log = logging.getLogger(__name__)
    try:
        plan = steam_downloads.prepare(game, url)
        handoff.write(launchhook.encode_handoff(plan))
        handoff.flush()
    except Exception as exc:  # noqa: BLE001 — whatever it is, the window can show it
        log.exception("Steam launch: couldn't open MO2 for a Nexus download")
        return False, f"the Nexus download couldn't open Mod Organizer 2: {exc}"
    log.info("Steam launch: opening MO2 for a Nexus download, without the window")
    return True, ""


def _play_without_window(handoff) -> tuple[bool, str]:
    """Steam's Play set to play right away: with nothing that needs attention,
    hand the hook MO2's Play (or nothing, before an instance is chosen, so it
    goes on to what Steam was about to run) without opening the window.
    Otherwise (False, why), and the window opens and waits."""
    import logging

    from modsync import launchhook
    from modsync.logging_setup import configure
    from modsync.service import ModSyncService

    configure("hub", ["launch", "hub", "--play"])
    log = logging.getLogger(__name__)
    try:
        service = ModSyncService()
        # The background service's Syncthing, if it runs, knows what hasn't
        # arrived yet. None running: Play's own check goes on without it too.
        if service.state.syncing and not service.manager.attach():
            log.info("Steam launch: Syncthing isn't running; checking without what it knows")
        reason = service.play_attention()
        if reason:
            log.info("Steam launch: opening ModSync, since %s", reason)
            return False, reason
        if service.state.has_instance:
            plan, _note = service.prepare_mo2(play=True)
            handoff.write(launchhook.encode_handoff(plan))
            handoff.flush()
            log.info("Steam launch: %s through MO2 without the window: %s", plan.target, plan.command)
        else:
            log.info("Steam launch: no MO2 instance chosen; continuing without the window")
        return True, ""
    except Exception as exc:  # noqa: BLE001 — whatever it is, the window can show it
        log.exception("Steam launch: couldn't play without the window")
        return False, f"ModSync couldn't start the game by itself: {exc}"
