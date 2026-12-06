"""The Restore points sheet: reached from the MO2 sheet and Sync, lists
restore points and archives, previews a restore before touching anything,
waits for MO2 and the games, and restores one profile whole."""

import os
from unittest.mock import patch

from modsync import playing, restore_points as rp
from modsync.mo2 import usvfs
from modsync.state import State
from modsync.ui.input import Action
from modsync.ui.overlays import ConfirmSheet, PageSheet
from tests.ui_support import UiTestCase


class RestoreSheetTests(UiTestCase):
    def setUp(self):
        super().setUp()
        os.environ["XDG_DATA_HOME"] = str(self.tmp / "data")
        self.addCleanup(os.environ.pop, "XDG_DATA_HOME", None)
        self.inst = self.tmp / "MO2"
        for mod in ("Alpha", "Beta"):
            (self.inst / "mods" / mod).mkdir(parents=True)
        (self.inst / "ModOrganizer.ini").write_text("[General]\ngameName=Skyrim Special Edition\n")
        self.write("Default", "+Alpha\n+Beta\n")
        self.running = False
        for p in (patch.object(usvfs, "in_use", side_effect=lambda _inst: self.running),
                  patch.object(playing, "game_running", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def write(self, profile, modlist):
        folder = self.inst / "profiles" / profile
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "modlist.txt").write_text(modlist)
        (folder / "plugins.txt").write_text("*Alpha.esp\n")

    def modlist(self, profile="Default"):
        return (self.inst / "profiles" / profile / "modlist.txt").read_text()

    def open_sheet(self, state=None):
        (state or State(instance_path=str(self.inst))).save()
        window = self.window()
        window.go("mods")
        self.settle()
        mods = window.top_overlay
        window.pages["mods"].restore_tile.click()
        self.settle()
        sheet = window.top_overlay
        self.assertIsInstance(sheet, PageSheet)
        self.assertIsNot(sheet, mods)
        return window, window.pages["restore"]

    def test_the_mo2_sheet_opens_it_and_save_now_adds_a_point(self):
        window, page = self.open_sheet()
        self.assertEqual(page.rows, [])
        self.assertIn("None yet", page.status.text())
        self.assertIs(page.preferred_focus(), page.save_tile)
        self.assertIn(([Action.ALT], "Save now"), page.hints())
        page.save_tile.click()
        self.settle(4)
        self.assertEqual(len(page.rows), 1)
        self.assertIn("Saved by you. Profile Default.", page.rows[0].description)
        self.assertEqual(page.usage.text().split(",")[0], "1 restore point")
        self.assertIn("Saved a restore point of Default.", window.last_message)

    def test_preview_first_cancel_changes_nothing_restore_puts_it_back(self):
        point = rp.capture(self.inst, "play")
        self.write("Default", "+Alpha\n+Gamma\n")
        window, page = self.open_sheet()
        self.assertEqual(len(page.rows), 1)
        self.assertIs(window.focusWidget(), page.rows[0])  # not Save, which had it until the rows came
        page.rows[0].click()
        self.settle()
        confirm = window.top_overlay
        self.assertIsInstance(confirm, ConfirmSheet)
        self.assertEqual(confirm.title.text(), "Restore Default")
        text = confirm.text.text()
        self.assertIn("Only in the restore point: Beta.", text)
        self.assertIn("Only in the profile now: Gamma.", text)
        self.assertIn("so you can undo this", text)
        self.assertIs(window.focusWidget(), confirm.tiles["cancel"])
        confirm.choose("cancel")
        self.settle()
        self.assertEqual(self.modlist(), "+Alpha\n+Gamma\n")
        page.rows[0].click()
        self.settle()
        window.top_overlay.choose("restore")
        self.settle(4)
        self.assertEqual(self.modlist(), "+Alpha\n+Beta\n")
        self.assertIn("Restored Default.", " ".join(window.messages))
        ids = [row_point.id for row_point in page.points]
        self.assertEqual(len(ids), 2)  # how it was just before, then the one restored
        self.assertEqual(ids[1], point.id)
        self.assertEqual(page.points[0].reason, "restore")

    def test_waits_for_mo2_and_says_why(self):
        rp.capture(self.inst)
        self.write("Default", "+Alpha\n")
        window, page = self.open_sheet()
        self.running = True
        page.rows[0].click()
        self.settle()
        confirm = window.top_overlay
        self.assertEqual(list(confirm.tiles), ["close"])
        self.assertIn("Close Mod Organizer 2 and the game first.", confirm.text.text())
        self.assertEqual(self.modlist(), "+Alpha\n")

    def test_missing_mods_and_sync_are_named(self):
        rp.capture(self.inst)
        (self.inst / "mods" / "Beta").rmdir()
        self.write("Default", "+Alpha\n")
        window, page = self.open_sheet(State(instance_path=str(self.inst), folder_id="modsync-1", sync_paused=True))
        page.rows[0].click()
        self.settle()
        text = window.top_overlay.text.text()
        self.assertIn("1 mod it enables isn't in the instance any more: Beta.", text)
        self.assertIn("Sync is paused, so the restored files reach your other machines once you resume it.", text)

    def test_a_point_with_several_profiles_asks_which(self):
        self.write("Survival", "+Alpha\n")
        rp.capture(self.inst)
        self.write("Survival", "+Beta\n")
        window, page = self.open_sheet()
        self.assertIn("Profiles Default, Survival.", page.rows[0].description)
        page.rows[0].click()
        self.settle()
        picker = window.top_overlay
        self.assertEqual(list(picker.tiles), ["profile:Default", "profile:Survival", "cancel"])
        picker.choose("profile:Default")
        self.settle()
        self.assertIn("Profile Default is the same now. Restoring it changes nothing.", window.top_overlay.text.text())
        self.assertEqual(list(window.top_overlay.tiles), ["close"])

    def test_a_copys_set_aside_files_are_offered_to_open(self):
        old = self.inst / ".modsync-before-join" / "20261001-090000" / "mods" / "Old"
        old.mkdir(parents=True)
        (old / "old.esp").write_text("x")
        window, page = self.open_sheet()
        self.assertIn("1 file to open and move back by hand.", page.rows[0].description)
        with patch("modsync.ui.pages.restore.QDesktopServices.openUrl") as opened:
            page.rows[0].click()
            self.settle()
            window.top_overlay.choose("open")
        self.assertTrue(opened.call_args.args[0].toLocalFile().endswith("20261001-090000"))

    def test_a_point_from_before_any_profile_has_nothing_to_restore(self):
        for path in (self.inst / "profiles" / "Default").iterdir():
            path.unlink()
        (self.inst / "profiles" / "Default").rmdir()
        rp.capture(self.inst, empty=True)
        window, page = self.open_sheet()
        self.assertIn("No profiles", page.rows[0].description)
        page.rows[0].click()
        self.settle()
        self.assertEqual(list(window.top_overlay.tiles), ["close"])

    def test_a_restore_cut_short_is_finished_with_the_window_busy(self):
        point = rp.capture(self.inst)
        self.write("Default", "+Alpha\n")
        rp.begin(self.inst, point, "Default", before=point.id, phase="apply")
        State(instance_path=str(self.inst)).save()
        window = self.window()
        seen = []
        real = window.service.finish_interrupted_restore

        def finish():
            seen.append(window.busy)
            return real()

        with patch.object(window.service, "finish_interrupted_restore", finish):
            window.go("restore")
            self.settle(6)
        self.assertEqual(seen, [True])
        self.assertFalse(window.busy)
        self.assertEqual(self.modlist(), "+Alpha\n+Beta\n")
        self.assertIn("A restore cut short earlier has been finished.", window.messages)

    def test_a_half_restored_profile_is_named_and_restoring_it_repairs_it(self):
        self.write("Survival", "+Alpha\n")
        rp.capture(self.inst)
        self.write("Survival", "+Beta\n")
        gone = rp.Point("20000101-000000", "point", self.tmp / "gone", None)
        rp.begin(self.inst, gone, "Default", before="20000101-000001", phase="apply", stuck=True)
        window, page = self.open_sheet()
        self.assertIn("profile Default may be half restored and sync stays paused", page.status.text())
        page.rows[0].click()
        self.settle()
        window.top_overlay.choose("profile:Survival")
        self.settle()
        self.assertIn("Profile Default is half restored", window.top_overlay.text.text())
        self.assertEqual(list(window.top_overlay.tiles), ["close"])
        window.top_overlay.choose("close")
        page.rows[0].click()
        self.settle()
        window.top_overlay.choose("profile:Default")
        self.settle()
        confirm = window.top_overlay
        self.assertIn("Profile Default is the same now", confirm.text.text())  # but offered, to repair it
        self.assertIn("restore", confirm.tiles)
        confirm.choose("restore")
        self.settle(4)
        self.assertIsNone(rp.pending(self.inst))
        self.assertNotIn("half restored", page.status.text())

    def test_an_unchanged_profile_still_names_its_missing_mods(self):
        rp.capture(self.inst)
        (self.inst / "mods" / "Beta").rmdir()
        window, page = self.open_sheet()
        page.rows[0].click()
        self.settle()
        text = window.top_overlay.text.text()
        self.assertIn("Restoring it changes nothing.", text)
        self.assertIn("1 mod it enables isn't in the instance any more: Beta.", text)
        self.assertEqual(list(window.top_overlay.tiles), ["close"])

    def test_a_preview_arriving_after_the_sheet_closed_is_dropped_and_asked_once(self):
        rp.capture(self.inst)
        self.write("Default", "+Alpha\n")
        window, page = self.open_sheet()
        page.rows[0].click()
        page.rows[0].click()  # twice before the first answer
        self.settle()
        self.assertIsInstance(window.top_overlay, ConfirmSheet)
        self.assertEqual(sum(isinstance(o, ConfirmSheet) for o in window.overlays), 1)
        window.top_overlay.choose("cancel")
        page.rows[0].click()
        window.top_overlay.cancel()  # the Restore points sheet, then the MO2 one
        window.top_overlay.cancel()
        self.settle()
        self.assertIsNone(window.top_overlay)
        page.rows[0].click()  # and from a closed sheet, nothing comes
        self.settle()
        self.assertIsNone(window.top_overlay)

    def test_long_previews_and_many_profiles_scroll_with_their_buttons_in_view(self):
        for n in range(30):
            self.write(f"Profile {n:02}", "+Alpha\n")
        for n in range(40):
            (self.inst / "profiles" / "Default" / f"extra{n:02}.ini").write_text(f"[A]\nb={n}\n")
        rp.capture(self.inst)
        for n in range(40):
            (self.inst / "profiles" / "Default" / f"extra{n:02}.ini").write_text(f"[A]\nb=x{n}\n")
        window, page = self.open_sheet()
        page.rows[0].click()
        self.settle()
        picker = window.top_overlay
        self.assertGreaterEqual(min(t.height() for t in picker.tiles.values()), 40)
        bottom = picker.tiles["cancel"].mapTo(window, picker.tiles["cancel"].rect().bottomLeft()).y()
        self.assertLess(bottom, window.height() - window.hintbar.height())
        picker.tiles["profile:Default"].setFocus()
        picker.choose("profile:Default")
        self.settle()
        confirm = window.top_overlay
        self.assertIn(([Action.SCROLL_DOWN], "Scroll"), confirm.hints())
        self.assertGreater(confirm.text_area.verticalScrollBar().maximum(), 0)
        for key in ("restore", "cancel"):
            tile = confirm.tiles[key]
            self.assertLess(tile.mapTo(window, tile.rect().bottomLeft()).y(), window.height() - window.hintbar.height())

    def test_without_an_instance_it_says_what_comes_first(self):
        window = self.window()
        page = window.pages["restore"]
        self.assertIsNone(page.save_tile)
        self.assertEqual(page.hints(), [])

    def test_sync_offers_it_too(self):
        State(instance_path=str(self.inst), folder_id="modsync-1").save()
        window = self.window()
        window.go("sync")
        window.pages["sync"].restore_tile.click()
        self.settle()
        self.assertIs(window.top_overlay.page, window.pages["restore"])
