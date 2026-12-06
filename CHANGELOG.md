# Changelog

All notable changes to ModSync are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Restore points for Mod Organizer 2's profiles. ModSync keeps each
  profile's mod list, plugins, load order and settings, outside the
  instance, whenever they changed: before Play, before choosing a version of
  a profile changed on two machines, before copying another machine's
  setup, before a restore, and every five minutes from the background
  service. `modsync restore` lists them with the space they use,
  `modsync restore show` says what restoring a profile would change and
  which mods it enables that are gone, and `modsync restore apply` puts one
  profile back whole. A restore waits for MO2 and the games to close, keeps
  how things were as a restore point first, and pauses the vault until the
  profile is whole. One cut short is finished or undone the next time
  ModSync looks. Only profile text is kept: deleted mods, older game
  versions and saves made with other mods are out of reach. In the app,
  "Restore points…" on the Mod Organizer 2 sheet and on Sync lists them and
  shows what a restore would change before it does anything (#170).

### Changed

- Every game ModSync starts now checks syncing first, as Skyrim did: mods
  (and Daggerfall Unity's saves) still arriving from another machine, or
  files changed on two machines at once, ask before playing. The check
  covers only that game's folders. It runs for Play and Open Mod Organizer 2
  on the game's page, Steam's Play (after the countdown, or in place of
  playing right away) and `modsync games <key> play` and `open`, which stop
  unless given `--anyway`. The question gains Check again, which starts the
  game once nothing is on its way, and Review conflicts when files need a
  choice. Without a Syncthing running, only conflicts are checked, and the
  question and the CLI say so. Heroic's own Play button can't ask yet (#169).

## [2.1.0-beta2] - 2026-11-16

More games join Skyrim and Daggerfall Unity. ModSync runs Mod Organizer 2
for any game MO2-LINT knows, in Steam or the Heroic Games Launcher, starting
with Cyberpunk 2077 from GOG, and syncs each game's mods. A machine can keep
the games it doesn't run, Skyrim's mods included, so machines that are rarely
on at the same time still sync. Steam's Play counts down before starting
any game ModSync runs, Nexus Mods downloads reach each game's MO2, and the
background service is lighter, pauses while a game runs and shows a tray
icon.
Daggerfall Unity now plays on the Steam Frame. The Steam Deck and Frame
passes for the rest are still to come (#151).

### Added

- Daggerfall Unity's Home has a Skip startup screen row. On, DFU goes
  straight to Daggerfall's main menu instead of its own startup screen (mods
  and settings); turn it off to change those again. On the Steam Frame this
  avoids an occasional freeze after Play on that screen. `modsync dfu startup show | skip` does the same, and
  `modsync dfu status` shows which it is.
- Daggerfall Unity's Home has a Controller row. It opens the controller
  layout suggested in DFU's wiki, every button of it, drawn as your
  controller prints them (B casts, RT swings, LT with another button for
  the rest), and sets it up on DFU's Secondary bindings, leaving the
  keyboard and mouse as they are. Once set, the same sheet is a reference
  for which button does what. The layout also raises the right stick's
  look speed from DFU's sluggish 1 to 2.5, on every machine it reaches,
  unless you already chose your own (Pause, Controls, Joystick in game). The old bindings are kept in
  `KeyBinds.modsync-backup.txt`. `modsync dfu controller` does the same.
- Daggerfall Unity's key bindings now sync with its mods. Keyboard and
  controller bindings sit side by side, so one set works on every machine.
  ModSync copies them in and out of DFU's `KeyBinds.txt` only while DFU is
  closed, so DFU never writes old bindings back over new ones. When two
  machines change them before they sync, the Sync page (or `modsync sync
  conflicts`) lists which actions differ, and you keep one version or the
  other.
- A synced file's conflict copies now go with it when a game moves to
  another folder or takes over a kept copy.
- While the background service is on, a desktop session (Desktop Mode on
  the Deck) shows a ModSync icon in the system tray, so it isn't left
  running and forgotten. Its menu says what the service is doing ("Syncing
  Skyrim SE", "Paused while you play", "Nothing syncs here; it only watches
  Steam"), opens ModSync, and turns the service off. Clicking the icon opens
  ModSync. Turning the service on adds an autostart entry for the icon and
  shows it right away; turning it off, from the tray or Settings, removes
  both. A service installed before this gets the entry once when it starts,
  and one you remove stays removed. Gaming Mode has no tray.
- While you play, the background service pauses ModSync's folders in
  Syncthing, so nothing is scanned, hashed or transferred during the game,
  and it resumes them within 30 seconds of the game closing. A game is
  anything Steam launched (a non-Steam shortcut too), a game Heroic
  launched, Mod Organizer 2, or Daggerfall Unity. An open ModSync window
  keeps syncing, including the countdown before Steam's Play starts the
  game. Opening ModSync resumes folders left paused for a game. A folder you
  paused yourself stays paused.
- The games MO2-LINT can install Mod Organizer 2 for now work in ModSync
  the same way, from Steam and from Heroic (GOG and Epic): Baldur's Gate 3,
  Dragon Age: Origins and 2, Enderal, Fallout 3, 4, New Vegas and London,
  Morrowind, Oblivion, Skyrim Legendary Edition, Skyrim VR, Starfield,
  Subnautica, Valheim and The Witcher 3. One of them appears in the game
  switcher (X) once it has mods somewhere: an MO2 instance here, a copy kept
  here for another machine, or a paired machine that syncs them ("Modded on
  Steam Deck"). The rest are under "Add a game…", installed ones first.
  Cyberpunk 2077 is listed only once it has mods too. Its page installs MO2,
  plays through it or opens it, switches the store's own Play button, and
  turns mods sync on and off. `modsync games` lists the ones on this
  machine, and `modsync games <key> status | install | use | open | play |
  hook` does the same from a terminal. Saves stay with the store, which
  still launches the game. Skyrim Special Edition and Daggerfall keep their
  own paths. Only Cyberpunk 2077 from GOG has been played this way so far.
  "Other games" in docs/advanced.md says what was and wasn't tested.
- Steam's Play button on one of those games plays through MO2 without
  opening ModSync's window, once its launch hook is on. ModSync's own Play
  and Open Mod Organizer 2 go through Steam while the hook is on, so Steam
  Cloud syncs the saves.
- Play runs the first program MO2 lists from the game's folder, so a script
  extender starts when MO2 lists one ahead of the game, and reordering MO2's
  list changes what Play starts.
- Cyberpunk 2077 from Steam or Epic is found as well as from GOG. `modsync
  cyberpunk …` is now the same as `modsync games cyberpunk2077 …`.
- `modsync doctor` lists each of those games that Steam or Heroic has, with
  its prefix and MO2 instance.
- The game switcher scrolls when more than five games are on a machine.
- A game whose mods are kept here for another machine (#142) has its page,
  even if it isn't installed: which machines the copy is for, how much it
  takes, which game version the mods are set up for, a button that installs
  the game in Steam, and the sync row to stop keeping it. A game another
  machine mods can be kept here from its page. On the Sync page, a kept
  copy's row opens that page. `modsync games` lists kept copies too.
- Setting up a game whose mods are kept here uses the kept copy. When the
  game's folder has nothing of its own yet, such as a new MO2 instance, and
  the kept copy is up to date with a machine that's on and on the same disk,
  its files move in, and nothing downloads again from the other machines.
  Installing MO2 from a kept game's page does it right away. What the move
  replaces (a new MO2's empty profile) is set aside, not deleted.
- A machine can keep games that aren't installed on it, so machines that are
  never on at the same time still sync through it. "Keep games not
  installed here" on the Sync page (or `modsync sync hold all`) keeps a
  copy of every game's folder another machine offers; `modsync sync hold
  <folder>` keeps one. The copies are receive-only and nothing on that
  machine uses them. A home server with no games installed can do this
  too.
- Skyrim's MO2 vault can be kept the same way, on a machine without Skyrim's
  MO2: "Keep games not installed here" keeps it along with the games'
  folders, and `modsync sync hold skyrim` keeps it alone. Once MO2 is set up
  for Skyrim there, "Use the mods kept here" on the Sync page and in the
  setup's sync step (or `modsync sync join kept <instance-dir>`) joins the
  vault without a code. Joining with a pairing code uses the kept copy too.
  When the instance has no mods or downloads yet, the kept copy's files move
  in, under the same conditions as the games' folders, and don't download
  again. Leaving the vault stops keeping it until you join again or turn
  "Keep games not installed here" off and on.
- Nexus Mods downloads for Skyrim Special Edition reach its Mod Organizer 2,
  as Cyberpunk 2077's do. Turning Steam's launch hook on also makes ModSync
  the handler for `nxm://` links. While the hook is on and Steam is running,
  a closed MO2 opens with the link through Steam, without ModSync's window or
  the countdown, so Steam still tracks the session. MO2-LINT's handler played
  the game instead. Otherwise ModSync opens MO2 itself, and an open MO2 gets
  the link directly.
- Steam's Play button on Skyrim no longer waits in ModSync by default: once
  ModSync has checked the game, MO2 and sync and nothing needs a decision, it
  plays after a five-second countdown that any press stops. "When you press
  Play in Steam" under Settings (or `modsync launch mode`) picks the
  countdown, playing right away without the window, or waiting as before.
  Whichever is set, ModSync waits when something needs attention first.
- `MODSYNC_ORIGINAL_GAME=1 %command%` in Skyrim's launch options skips
  ModSync's launch hook, as it already did for Daggerfall.
- Cyberpunk 2077's Play and Open Mod Organizer 2 in ModSync (and `modsync
  cyberpunk play | open`) go through Heroic while Heroic's Play hook is on,
  so Heroic syncs GOG cloud saves and counts the playtime, as its own Play
  button does. They play or open MO2 whichever launch option is chosen in
  Heroic.
- Cyberpunk 2077 from GOG through the Heroic Games Launcher, with Mod
  Organizer 2. Choose it in the game switcher (X): Home installs MO2 for it,
  plays through it or opens it, switches Heroic's Play button, and turns
  mods sync on and off. The commands below do the same from a terminal.
- `modsync doctor` finds Cyberpunk 2077 in Heroic, native or Flatpak, and
  shows its folder, GOG build (and whether Heroic pins it), prefix and Proton.
- `modsync cyberpunk status | use <dir> | open | play` opens Cyberpunk's
  Mod Organizer 2, or plays through it, with Heroic's prefix and Proton
  (through umu-launcher, as Heroic runs the game). Play uses MO2's
  Cyberpunk executable, which deploys REDmod first and skips REDlauncher,
  and every launch sets `WINEDLLOVERRIDES="winmm,version=n,b"` so Cyber
  Engine Tweaks and RED4ext load. An instance MO2-LINT installed is found
  by itself; one chosen with `use` wins, and a launch says so when it's
  missing instead of starting another.
- `modsync cyberpunk install [<dir>]` installs MO2 for Cyberpunk 2077 from
  GOG: MO2-LINT installs MO2 and Heroic's "Launch Mod Organizer" option,
  then ModSync applies the prefix steps with the game's own runner
  (`umu-run winetricks`; MO2-LINT's GOG path would run a host Wine on the
  Proton prefix, or nothing on a Steam Deck), installs the VC++ runtime when
  the prefix needs it, and adds the RootBuilder plugin set up for Cyberpunk.
- `modsync cyberpunk hook enable | disable | status` makes Heroic's own Play
  button on Cyberpunk play through MO2, as a wrapper in the game's settings
  in Heroic: the game stays Heroic's launch, so Heroic tracks it and syncs
  GOG cloud saves. MO2-LINT's "Launch Mod Organizer" option opens MO2.
  Heroic's Flatpak gets access to an instance outside the folders it can see.
- Cyberpunk 2077's mods sync between machines: `modsync sync share
  cp2077-mo2`. Mods, profiles, downloads and overwrite sync, as in Skyrim's
  vault, but not what playing leaves in overwrite (REDmod's cache copies,
  vkd3d's cache, logs, CET mods' databases). Only an instance from
  `modsync cyberpunk install` or `use` syncs, and another machine's mods
  fill it by themselves only while it has none; otherwise `share` there
  merges them. A machine with another build of the game gets a warning in
  `modsync cyberpunk status`, `open` and `play`. Saves don't sync; the game
  does that itself.
- Nexus Mods downloads for Cyberpunk 2077 reach its Mod Organizer 2.
  ModSync becomes the desktop's handler for `nxm://` links when Heroic's
  Play hook is turned on (or with `modsync nxm enable`), and passes other
  games' links to the handler from before (MO2-LINT's). An open MO2 gets the
  link directly. A closed one opens with it through Heroic, so Heroic still
  tracks the session. MO2-LINT's handler played the game instead, and
  couldn't find an open MO2. `modsync nxm status` shows the handler and
  `modsync nxm disable` gives the links back. If an MO2-LINT install takes
  them, ModSync takes them back. Logs and diagnostics leave out a link's
  download key.
- Forget one paired machine: select it under Devices on the Sync page, or
  run `modsync sync forget <machine>`. If another machine passes it on
  again, ModSync removes it again. Entering its code or PIN pairs it again.
  `modsync sync status` shows each machine's device id.
- A machine that syncs only games' folders, such as one with Daggerfall
  Unity and no Mod Organizer 2, pairs from the Sync page (#117). Before, only
  the command line could pair it. "Pair with another machine" takes the
  other machine's PIN or code. Once a game's folder syncs here, "Pair over
  network" and "Show pairing code" offer this machine's own. The page lists
  each game's folder and how it stands, beside the vault too, and the paired
  machines. "Copy from another machine" pairs with a machine that has no
  vault, or takes its `MODSYNC2-` code, instead of refusing it. On the
  vault's page, "Pair with another machine" replaces "Add a machine by
  code…" and takes a PIN too. A game whose sync is on with no machine
  paired yet points to Sync.

### Changed

- Steam's Play counts down for Daggerfall Unity and the games from MO2-LINT's
  list too, as it does for Skyrim. It opens ModSync on the game's page, with
  Cancel launch under Play, and "When you press Play in Steam" (count down,
  play right away, or wait for me) now applies to every game the launch
  hook is on for. Before, those games started with no window whatever it
  was set to. The countdown waits while the page asks for something first,
  such as MO2 to finish setting up. Set to play right away, they start with
  no window as before. Heroic's Play is unchanged.
- The countdown before Steam's Play starts Skyrim is a sheet over the dimmed
  window. It shows the seconds left in large type, a bar filling up, and the
  two ways out: Stop (B, Esc, or any other button, key, click or tap) and
  Play now (A or Enter). Stopping closes it and leaves Home as it was, so B
  no longer goes on to ask about quitting. It used to be a line on the Play
  tile.
- The background service does much less while it runs, for the Steam Deck.
  It wakes every 30 seconds instead of every 5. It still wakes every 5 while
  a Steam pin or launch-hook switch waits for Steam to exit, or while a copy
  is under way. Syncthing wakes it at once when a machine asks to pair or
  offers a folder. It no longer reads the sync status or searches for
  conflicts on every pass, because nothing there shows them. It tidies the
  games' folders and syncs Daggerfall's saves once a minute, and it no longer
  writes a status line to the log every few seconds.

- Copies of ModSync on a machine share one setup. While the Flatpak is
  installed, a copy run from source or installed with pip uses the
  Flatpak's settings and data, unless it already has a setup of its own in
  `~/.config/modsync`. `MODSYNC_HOME` gives a separate setup for
  development, which a background service installed meanwhile keeps using.
  `modsync doctor` shows the folders in use and any other setup on the
  machine.
- Turning a Play hook on again keeps the copy of ModSync it starts, so a
  copy run from source doesn't take Steam's Play button from the Flatpak.
  The Flatpak takes it back, and `--this-copy` on `modsync launch enable` or
  `modsync dfu hook enable` makes it the copy you're running.
- The state file records its format version. A ModSync older than the one
  that wrote it leaves it alone instead of misreading it: the command line
  and the app say so, the background service stops, and a launch from
  Steam's Play button ends instead of going on without ModSync.
- `modsync doctor` lists the paired machines and when each last connected.
  It warns when Syncthing has two folders at one path, when a folder ModSync
  uses is missing from Syncthing, and when no other machine has synced the
  vault in 30 days.

- Machines pass on the machines they know one way per pair: the machine
  that entered the other's code or PIN learns from it. Before, both did, so a
  machine removed on one came back from the other, and Syncthing logged
  "only one should be introducer to the other" on every connection. Pairings
  made before keep one direction, chosen the same way on both machines.
- A machine passed on by another gets the games' folders once it has
  connected, not before. An identity that never connects, like a
  reinstalled machine's old one, isn't shared anything.

### Fixed

- A conflict in a game's folder, such as Daggerfall Unity's key bindings or
  load order changed on two machines, could only be settled from the command
  line. The Sync page showed it on the game's row, but choosing the row
  opened the game's Home. Now the row, and the "changed on two machines"
  tile, which counts these too, ask which version to keep, as they do for
  Mod Organizer 2's files.
- Forgetting Skyrim's Mod Organizer 2 instance kept the other games, but
  also cleared the machines forgotten here (so they could come back), the
  folders paused for a game (so they stayed paused), and the record that
  pairings had been settled to introduce one way (so it ran again).
- Leaving Skyrim's vault on a machine that keeps games for others, but
  syncs nothing else, no longer unpairs every machine.
- Installing Mod Organizer 2 for a Steam game, Skyrim included, works without
  Proton 11.0 installed. MO2-LINT asked for it and stopped. ModSync now gives
  MO2-LINT the Proton the game runs with in that case, under the name
  protontricks knows it by.
- Installing the Visual C++ runtime into Skyrim's prefix no longer reports
  a failure when the installer succeeds but asks for a reboot or finds a
  newer runtime already there. Wine passes its exit codes (3010, 1638) on
  as their low byte (194, 102), which ModSync didn't recognise.
- Daggerfall Unity runs on the Steam Frame (#110). Its x86-64 Linux build
  now goes through Steam's FEX and Steam Linux Runtime 4.0, the way Steam
  runs any x86 Linux game on ARM, from both Steam's Play button and the
  app. Before, Play did nothing there. ModSync also tells when DFU is
  running under FEX, so saves sync still waits for it to close.
- Paired machines show the names they give themselves. Pairing with a code
  named the other machine after the vault ("Skyrim SE"), and the machine that
  showed the LAN PIN named the one that joined after itself. A new pairing
  takes the other machine's own name, and machines paired before get theirs
  the next time they connect. A name you gave a machine in Syncthing stays.

- Moving Daggerfall to another Steam library, such as an SD card, no longer
  leaves Daggerfall Unity on its "set the path to your Daggerfall game files"
  screen. Play, in Steam or in the app, points it at Steam's new copy first,
  and `modsync dfu follow` does it by hand. A data path that still works is
  never changed.

- `modsync dfu hook enable` works when Steam already starts Daggerfall with
  Luxtorpeda or another launcher that isn't a Proton. Setup steps and the
  original game go to Steam's default Proton (Valve's, when the default is a
  launcher too), and turning the hook off gives
  Daggerfall back to that launcher. `modsync dfu status` names it while the
  hook is off.
- A new Daggerfall Unity install gets the saves synced from other machines
  before its first launch. Before, saves sync waited for DFU to make its
  Saves folder, so the first Play started without them.
- Syncing no longer fails to start the first time after a Syncthing release:
  Syncthing upgrades itself and exits, and ModSync now starts it again.

## [2.1.0-beta1] - 2026-11-04

Daggerfall Unity joins Skyrim. ModSync installs it from Steam's free
*The Elder Scrolls II: Daggerfall*, starts it from Steam's Play button, and
syncs its mods and saves between machines. Pairing now covers the whole
machine, and machines paired through a third one sync with each other.
Daggerfall Unity was tested on the desktop; the Steam Deck (#109) and Steam
Frame (#110) are still to be tested.

### Added

- Daggerfall Unity, set up from Steam's free *The Elder Scrolls II:
  Daggerfall* (#103). `modsync dfu install` downloads the official Linux
  build and points it at Steam's data. `modsync dfu hook enable` makes
  Steam's Play button on Daggerfall start it, through the same launch hook
  as Skyrim, and `modsync dfu status` shows the setup. Its startup screen,
  where mods are turned on and off, still opens. See "Daggerfall Unity" in
  `docs/advanced.md`.
- Machine-wide pairing (#104). Paired machines share every folder ModSync
  syncs, and games other than Skyrim get their own folders. A machine that
  starts syncing one offers it to the others, and each takes it up once the
  game is set up there. `modsync sync share`, `stop` and `code` manage them,
  and `modsync sync join` takes a machine code (`MODSYNC2-`). Skyrim's vault
  works as before.
- Daggerfall Unity's mods sync between machines (#105):
  `modsync sync share dfu-mods`. It covers the mods, the files users add
  under `StreamingAssets`, the load order and mod settings. Never the
  program, DFU's own files, `settings.ini`, key bindings or saves.
  `modsync sync conflicts` settles a load order changed on two machines, and
  `modsync dfu status` warns when the synced mods are for another DFU version.
- Daggerfall Unity's saves sync too (#106): `modsync sync share dfu-saves`.
  They go through a library where each save version is written once, so two
  machines' saves are never mixed, even when both used the same slot number
  or each made a QuickSave. The newest version of each save is used
  everywhere, and older ones are kept. Play in Steam syncs saves just before
  and just after DFU runs.
- Daggerfall Unity in the app (#107). A game switcher beside the ModSync
  name (or X) picks which game Home shows, Skyrim or Daggerfall Unity,
  installed or not, each with how it stands. Until Steam has Daggerfall,
  its Home opens Steam's install dialog for it. Then it installs Daggerfall
  Unity, sets what Steam's Play button starts, plays it, opens the mods
  folder, and turns mods and saves sync on and off. ModSync reopens on the
  game last shown, or on Skyrim while that game isn't installed; opened by
  Skyrim's Play button, it shows only Skyrim.
- A Daggerfall Unity you installed yourself can be used instead of
  installing one: "Use an existing installation…" on its Home, or
  `modsync dfu use <dir>`. If it keeps its data in `~/.config`, the data is
  copied into its folder first, and the originals stay. Daggerfall data it
  already uses, like a GOG copy, is kept.
- Machines paired through a third one sync with each other directly. When
  a Deck and a laptop have both paired with the desktop, the desktop
  introduces them, and they keep syncing with the desktop off. Machines
  paired before get this the next time ModSync runs and the shared machine
  is online.

## [2.0.0] - 2026-10-28

- Full app redesign!
  - SteamOS-inspired design with controller support
  - Easy checklist for getting up and running
  - New linking experience for syncing
- Steam Frame support (`aarch64` build)
  - Including custom-patched virtual file system for Mod Organizer 2 support on ARM64

### Since 1.0.0

Everything in [1.1.0-beta1](https://github.com/skjiisa/ModSync/releases/tag/v1.1.0-beta1), [1.1.0-beta2](https://github.com/skjiisa/ModSync/releases/tag/v1.1.0-beta2),
[2.0.0-rc1](https://github.com/skjiisa/ModSync/releases/tag/v2.0.0-rc1) and [2.0.0-rc2](https://github.com/skjiisa/ModSync/releases/tag/v2.0.0-rc2), plus the changes
below.

### Added

- A Steam Frame page in the docs (`docs/steam-frame.md`): which download to
  use, installing MO2, the ARM64 fix, playing, rebooting where other machines
  restart Steam, troubleshooting and known limits. The README links it.

## [2.0.0-rc2] - 2026-10-28

Two fixes from trying 2.0.0-rc1 on a Steam Frame and a Steam Deck. On the
Frame, starting Skyrim through SKSE ran it without mods: the ARM64 USVFS fix
is updated so the game SKSE starts gets them, and instances with the earlier
fix are offered the update. Picking ModSync's launch tool by hand in Steam
while a switch to it was queued now shows as On without restarting ModSync.
The Steam Deck pass (#74) is done. Still to do before 2.0.0: Steam Frame
documentation (#73).

### Fixed

- On ARM64 (the Steam Frame), SKSE now starts the game with your mods.
  Proton's ARM64 builds of Windows' system DLLs start a process without
  running the code MO2's virtual file system hooks, so when MO2 ran SKSE's
  loader, the game the loader started saw only the real Data folder. The
  ARM64 fix is now USVFS `v0.5.6.1-woa.2`, which also hooks `CreateProcessA`
  and `CreateProcessW`. Instances with the earlier fix, including MO2
  installed by MO2-LINT, show **Update ARM64 fix**. The update keeps
  existing backups of the original files and never saves the earlier fix as
  one.
- Picking "ModSync (Skyrim Special Edition)" yourself under Compatibility
  while a switch to it was queued now shows the Steam launch as On in the
  open window. Before, it stayed "Pending" until ModSync was restarted, and
  the queued switch could be applied again the next time Steam closed,
  undoing any choice made in between. "Check again" on Home also re-reads it.

## [2.0.0-rc1] - 2026-10-18

Joining a vault now copies the other machine exactly instead of merging both
ways. A machine that already has mods asks whether to copy or merge, and
nothing it has is deleted: what differs is set aside in the instance. Sync also finds files changed on two machines at once
and lets you choose which version to keep. The window is redesigned to feel
native on a Steam Deck. Steam updating a pinned game (a verify, a lost pin, a
library move) was checked on a real install and is handled. Still to do
before 2.0.0: a full Steam Deck pass (#74) and Steam Frame documentation
(#73).

### Changed

- "Copy from another machine" copies. Before, joining merged both machines:
  mods only on the joining machine spread to the one being copied, and where
  a file differed the newer one won on both. Now this machine only receives
  until it matches the vault; files that already match aren't downloaded
  again, and what is only here, or different here, moves to
  `.modsync-before-join` in the instance instead of being sent or deleted.
  The copy carries on across restarts and waits for the other machine to
  connect, and Play is blocked until it finishes. When this machine already
  has mods, joining asks whether to copy or merge (`modsync sync join --merge`).
- "Stop syncing" can pause instead of leaving the vault. Resuming carries over
  what changed meanwhile, removed mods included, which leaving and joining
  again can't.
- Redesigned the window to look at home on a Steam Deck: a flat matte
  charcoal theme with the app icon's blue as the only accent, in place of the
  painted night sky, glowing teal cards and boxed icons. The real app icon
  sits in the top bar and the section tabs are plain text. The focused row
  lights up white and shows the button that chooses it (A, the PlayStation
  cross, or Enter), and the hint bar's button glyphs match. Status reads as a
  colored dot and a word instead of a chip. Sync progress is a bar instead of
  a ring. While a repair is recommended it is the one blue action on Home and
  Play becomes a plain row. Labels and descriptions are shorter. Controller,
  Steam Input, keyboard, mouse and touch input work as before.
- Button hints no longer guess between a keyboard and a controller, which
  look the same when Steam turns the controller into keys. Wherever a
  controller may be in use, each hint shows the controller button and the
  keyboard key together, such as A / Enter. A machine with no controller
  shows only keys.

### Added

- Sync lists files changed on two machines before they synced, anywhere in the
  synced folders (mods and downloads included), describes what differs in a
  mod list, plugin list or INI file, and keeps the version you choose. The
  other moves to `.modsync-conflicts` in the instance. `modsync sync conflicts`
  does the same from the command line.
- `modsync sync status` shows the vault, its machines, a copy under way and
  any conflicts waiting.
- With a vault, Play and Open MO2 first check whether changes from another
  machine haven't arrived yet or conflicts are waiting, and ask before playing.
- When the game needs a version ModSync's list of downgrade patches can't
  reach, the Game version sheet says if that list may be out of date: the
  latest couldn't be downloaded or read, or is for a newer ModSync, so it used
  the one saved last time or the one it came with. `modsync game status` says the
  same.

### Fixed

- Installing SKSE over another build left the other build's scripts in
  `Data/Scripts` when their names differed only in capitals (2.0.20 has
  `ActiveMagicEffect.pex`, 2.2.6 `activemagiceffect.pex`). Wine could load
  either, and Steam refused to move the game to another library ("Content
  file locked"). Installing SKSE now replaces those in every spelling of the
  folder, never through a link out of the game folder, and the Game version
  sheet offers to reinstall SKSE when an older ModSync left them behind.
- A game newer than the downgrade patches (Steam updated past them) no longer
  says "Update Skyrim in Steam first". That advice is now kept for a game older
  than where the patches start.
- `modsync game downgrade` without a terminal to answer "Proceed?" stops with a
  message instead of a traceback. `--yes` still skips the question.
- The test suite no longer writes to the developer's own
  `~/.config/modsync/state.json`.
- The X and Y keys now do what the controller's X and Y do (for example
  "Check again"), as the keyboard hints already said.

## [1.1.0-beta2] - 2026-10-11

Install MO2 now works on the Steam Frame. It was tested end to end on a
Frame with the aarch64 Flatpak: Install MO2 with no 7-Zip or cabextract on
the system, a reboot, then Steam's Play button through ModSync to Skyrim's
title screen. The same MO2-LINT fix should let Install MO2 work on a stock
Steam Deck, which is still to be tested. Also brings the consolidated Home.

### Changed

- Consolidated navigation into Home, Sync and Settings. Home now offers MO2
  installation and selection, matching SKSE, relevant repairs and launch
  actions. Game and MO2 maintenance open in sheets with a fixed Close button.
  Home shows sync status only when sync is enabled, and includes Steam setup
  with the launch hook's current status. Missing SKSE is an optional suggestion
  that leaves Play primary and keeps controller focus on Play.
  The guided setup prepares MO2, then the game and SKSE, then optional sync.
  An early copy route pairs before checking the incoming setup's game version;
  version-dependent repairs wait for the source's version record to arrive,
  including after closing and reopening ModSync during the first sync.
  Home layouts are checked at the Steam Deck's 1280 × 800 resolution.
- Install MO2 uses MO2-LINT 7.0.3 (was 7.0.1) and works on ARM64 machines
  such as the Steam Frame. ModSync downloads MO2-LINT's aarch64 build there
  and its x86_64 build elsewhere, each checked against its own SHA-256. On
  ARM64, MO2-LINT installs an MO2 2.5.2 build whose USVFS files are the same
  backport "Apply ARM64 fix" installs, so ModSync shows the fix as installed
  right away. Apply is only needed for instances installed before. Other
  machines still need an mo2-lint built for them on `PATH`.
- On the Steam Frame, where Steam can't be closed, Install MO2 no longer asks
  to close Steam first, and `modsync mo2 install` no longer refuses while it
  runs. MO2-LINT leaves Steam running there, so a reboot afterwards lets
  Steam's Play button use the new instance.

### Fixed

- Install MO2 failed on stock SteamOS, which has no `cabextract`, and on the
  Steam Frame, which also has no 7-Zip. MO2-LINT 7.0.2 and newer download
  them when the system lacks them.
- ModSync didn't recognize Mod Organizer 2 behind Steam's Play button when
  MO2-LINT 7.0.2 or newer installed it. MO2-LINT renamed its compatibility
  tool to `mo2_<appid>_proton_redirector` so Steam Cloud syncs saves, and
  ModSync only knew the old `mo2_<appid>_redirector`. The Play button hook
  now hands off to either one, preferring the new name.

## [1.1.0-beta1] - 2026-10-04

A beta of the controller-first interface, for testing an end-to-end install of
the Flatpak on a Steam Deck before 1.1.0. Also brings Play through MO2 from
Steam's Play button as Steam's own launch, the optional ARM64 USVFS fix and
Visual C++ runtime install, and an aarch64 bundle.

### Added

- An ARM64 USVFS fix for the files shipped with MO2 2.5.2. "Apply ARM64 fix"
  appears under Mod Organizer, also while Steam waits on ModSync. It
  downloads a pinned build with the injection-stub stack-alignment fix,
  verifies the archive and each binary, and backs up the originals. The build comes from ModSync's mirror of
  ndabas's release, which also carries the source, with the original release
  as a fallback. "Restore original USVFS" reverses it.
  Unknown builds are left unchanged. The same actions are available through
  `modsync mo2 usvfs status|apply|restore`; `doctor` reports the fix's status.
  Changes are refused while MO2, or any game or tool it started, still has
  the files loaded. Tested on a Steam Frame: modded Skyrim through Steam's
  Play button and MO2, Apply and Restore from the launch hub, and offline
  reapplication from the cache.

- When an instance's USVFS is 0.5.7 or newer and the game's Proton prefix
  only has the old Visual C++ runtime (or Wine's stand-in), the app
  offers to install Microsoft's current runtime into the prefix. USVFS 0.5.7+
  uses the runtime of the programs MO2 starts, so without it nothing started
  from MO2 runs. The pinned, checked redistributable is installed silently
  through the game's Proton after backing up the DLLs it replaces; it never
  happens without a click. `modsync doctor` shows each instance's USVFS
  version and this check. Tested on a Steam Frame, from the Flatpak too.
- An aarch64 Flatpak bundle next to the x86_64 one, for ARM machines such as
  the Steam Frame. It bundles the arm64 Syncthing build. Not yet tested on an
  ARM device.

### Changed

- Steam's Play button now leads to the same Play Skyrim and Open Mod
  Organizer 2 as opening ModSync directly: the selected MO2 profile, SKSE
  when it is installed, and the same checks. Before, Continue only carried on
  to whatever Steam was about to start, which without MO2-LINT's redirector
  was the unmodded game. ModSync hands the MO2 command line back to the
  launch hook, which runs it as Steam's own launch, so Steam still tracks the
  game and syncs its cloud saves when it exits. Verified on the desktop: a
  save written while MO2 ran under Steam was uploaded right after it closed,
  with a matching SHA-1. Continue remains for a machine with no MO2 instance
  chosen. Existing hooks are updated when ModSync opens.

- A new interface, designed for a controller first. The dashboard and its
  dialogs are gone. The window now has five sections (Home, Game, Mod
  Organizer, Sync and System), switched with LB and RB, Q and E, or by moving
  up onto the tabs. Every action is a large tile that shows the description a
  tooltip used to hide. A single outline marks the focused tile, and a hint
  bar shows which button does what, with PlayStation symbols for a
  PlayStation controller. Questions, text entry, PIN entry and folder picking
  open in sheets inside the window instead of separate dialogs, and the hint
  bar names what A does on the focused control. Text entry has an on-screen
  keyboard with a symbols layer, shifted punctuation, cursor movement,
  selection and a Paste key, and the PIN pad works like a combination lock.
  Home recommends a repair when the game version or SKSE does not match, or
  Steam has an update waiting. Play stays available with the consequence
  explained. Home has a readiness checklist (game version, SKSE, Mod
  Organizer 2, sync) next to Play, or Continue when Steam's Play button
  opened ModSync. The setup wizard reuses the same parts. Its last step keeps
  Finish at the top, or "Finish anyway" with the repair focused when the game
  version still doesn't match. System and Game use shorter tile
  descriptions, and System's settings details and controls open in their own
  sheets. B on Home, or "Quit ModSync" under System, asks to quit, so ModSync
  can be closed without a mouse. A mouse or touch screen works on its own
  too: sections scroll with a finger, the hint bar becomes buttons for Back,
  Cancel and Quit, and the PIN sheet has digits to tap. ModSync always uses its dark theme now.
- Controllers work two ways. Outside games, Steam Input's desktop
  configuration turns buttons into keys, and ModSync reads them back as the
  buttons that sent them: Space is Y on a Steam Deck and B on a Steam
  Controller, Xbox or PlayStation pad, Page Up/Down are X/Y on the latter, and
  a tap of Ctrl or Alt is LB or RB. It tells which applies from the hardware
  in `/sys`. ModSync also reads controllers directly through SDL2, from the
  Flatpak runtime or SteamOS, which covers the virtual pad Steam provides in
  Gaming Mode. A press that arrives both ways counts once, and presses are
  ignored while another window is in front. The Flatpak gains
  `--device=input` for this. `MODSYNC_GAMEPAD=0` turns direct reading off.
  The controls are listed in docs/advanced.md.
- Steam's Play button opens the regular ModSync window instead of a separate
  launch hub. While Steam waits, Play turns into Continue, which hands the
  launch on to MO2-LINT or the game, and "Cancel launch" returns to Steam.
  Open MO2 is hidden then, so ModSync never starts a second Proton in the
  game's prefix next to Steam's. The Mod Organizer 2 card shows the selected
  profile and its enabled mod count. A warning above Continue says when the
  vault is still syncing. Esc no longer cancels the launch.
- Install MO2 uses MO2-LINT 7.0.1 (was 7.0.0-rc7). The download is checked
  against the release's SHA-256, and the cached copy is named by version so
  a new pin replaces the old binary instead of reusing it.
- On ARM64 machines such as the Steam Frame, the Play button hook finds
  Valve's ARM64 Proton builds and hands off to the one Steam would run.
- On machines other than x86_64, Install MO2 says up front that MO2-LINT
  only ships an x86_64 build. It no longer tries to run that build.
- When a game is left on "Default" in Steam, the Play button hook now hands
  off to the Proton Steam would pick: Valve's recommendation for the game on a
  Steam Deck or Steam Frame, then your global choice, then Proton stable. It
  used to prefer Proton Experimental.
- On the Steam Frame, where Steam can't be restarted, queued changes (the
  Play button switch, the update pin) tell you to reboot instead. The background
  service applies them before Steam starts. Tested on a Frame.

### Fixed

- Play refuses an MO2 instance that hasn't been told which game it manages,
  and says to finish setting it up in MO2. MO2 would otherwise stop at
  "Select the game managed by this instance".

- Steam Cloud stopped syncing Skyrim saves while the Play button switch was
  on. Steam maps a game's Windows save folders into its Proton prefix only
  for a compatibility tool whose internal name contains "proton", and the
  hook was named `modsync_489830_hub`. Steam couldn't resolve the save folder,
  so it skipped every save while still reporting the sync as complete. The
  hook is now `modsync_489830_proton`. When ModSync opens or the
  background service starts, an existing hook is moved to the new name and
  Steam is switched over to it, after a Steam restart if Steam is running.
  Saves made under the old name are still in the prefix, where Steam finds
  them again once the game launches through the new name.
- In the Flatpak, `modsync doctor` and `modsync diagnostics` pointed at a
  launch hook log inside the sandbox that is never written. Steam runs the
  hook on the host, so they now read the host's `~/.local/state/modsync/launch-hook.log`.
- When Steam couldn't be closed and you picked the Play button switch under
  Properties, then Compatibility yourself, ModSync kept saying it was waiting
  for Steam to close, and would have re-applied the switch the next time
  Steam closed, undoing any choice made since. A queued switch that is
  already in place is now dropped. Tested on a Steam Frame.
- With MO2-LINT's tool selected and the Play button switch off, the status
  now says Play opens Mod Organizer 2 (MO2-LINT), not the game directly.
- The Flatpak didn't recognise SteamOS: inside the sandbox `/etc/os-release`
  describes the Flatpak runtime. ModSync now reads the host's
  `/run/host/os-release`, so on a Steam Frame it says to reboot instead of
  restarting Steam, and Valve's Steam Deck/Frame Proton recommendations apply.
  Tested on a Frame.
- `modsync service install` failed in the Steam Frame's desktop terminal,
  because the nested Plasma session's `XDG_RUNTIME_DIR` has no systemd user
  bus. ModSync now falls back to the login session's. The Flatpak failed the
  same way, since `flatpak-spawn --host` runs `systemctl` in that nested
  session, and now passes the login session's directory to the host.
- On ARM64, ModSync no longer picks one of Valve's x86_64 Protons, which can't
  run there. When Skyrim is set to a Proton with no ARM64 build, the launch
  hook and Open MO2 use Steam's ARM64 default, as Steam does.
- MO2 2.5 crashed at start-up, writing hundreds of crash dumps, when Skyrim's
  Proton prefix had only the 2016 Visual C++ runtime that the game installs.
  When the prefix's runtime is missing, Wine's stand-in or older than 14.40,
  Open MO2 and Play now first copy a current runtime (14.44) next to
  `ModOrganizer.exe`, unpacked from Microsoft's redistributable. It is
  downloaded once and checked against a pinned SHA-256; the prefix is not
  changed. Prefixes set up by Install MO2 already have a current runtime, so
  nothing is downloaded there. Tested on a Steam Frame.
- On the Steam Frame's desktop, MO2 opened with Open MO2 or Play closed as soon
  as one of its dialogs closed. The desktop is nested inside gamescope, and
  Proton put MO2 on gamescope's display but the rest of Wine on the desktop's.
  ModSync now runs the whole launch on gamescope's display, with gamescope's
  Vulkan layer off, and says to use a mouse or the keyboard there: the VR
  pointer still makes MO2 close (Wine lacks a touch function Qt calls).
  Tested on a Frame.

## [1.0.0] - 2026-09-21

First stable release. Everything in the two release candidates, now tested end
to end on a Steam Deck and on a fresh Linux user account: the guided Mod
Organizer 2 install, game version detection with downgrade and Steam pin,
SKSE installation, the Steam Play button hook, and optional sync between
machines.

### Changed

- Rewrote the README and moved the technical detail into `docs/advanced.md`.
- Plainer wording throughout the app: shorter tooltips and dialogs, no
  decorative symbols, and the launch hook status no longer says "off" twice.

## [0.1.0-rc2] - 2026-09-20

Everything the first desktop and Steam Deck pass turned up: pairing through a
desktop firewall, a receiving machine that syncs before it checks the game
version, SKSE installed from the Game card, and MO2 installs from the Flatpak.

### Fixed

- Joining a vault no longer carries this machine's own game-version record
  into it. Choosing an instance records the local runtime in
  `modsync-vault.json`. On a machine about to copy its mods from another one,
  that file was newer than the vault's and won Syncthing's conflict
  resolution, so the two machines could disagree about the version the setup
  was built for.
- "Install MO2..." works from the Flatpak. It refused with "protontricks is not
  installed" because it looked inside the sandbox, and would then have run
  MO2-LINT inside the sandbox, where Steam and Proton are not visible. The
  check now asks the host for what MO2-LINT needs (`pgrep`, `xdg-mime`;
  protontricks is bundled in MO2-LINT) and the install runs on the host.
- Reinstalling MO2 into a folder MO2-LINT still lists (after "Reset setup" and
  deleting the instance) no longer fails with "An instance with the specified
  directory already exists". ModSync has MO2-LINT forget the stale entry
  first. A folder that holds a registered instance is refused with a pointer
  to "Use" instead, and a failed install no longer leaves an empty folder.
- Network pairing works behind a firewall. The PIN handshake now listens on a
  fixed port (TCP 21029, the same number as the UDP discovery port) instead
  of a random one, so a single firewall rule covers pairing. Announcements
  also go to each interface's own broadcast address, not only
  `255.255.255.255`.

### Changed

- The setup wizard asks about sync before the game version. A machine that
  copies its mods from another one finishes there, because it cannot know
  which version the mods need until they have arrived. The dashboard's Game
  card re-checks by itself when the vault's version record changes and when
  the folder first finishes syncing, so the downgrade and SKSE advice appears
  without a manual refresh.
- Network pairing is easier to follow. The machine with the mods shows the
  PIN large inside the Sync card, with the joiner's steps and its own address,
  instead of only in the status line. On the other machine, picking a listed
  machine opens a "Pair with ..." dialog that asks for that PIN. The first-run
  wizard numbers the same two steps.

### Added

- *On this machine* detects a running `ufw` or `firewalld` at launch and reads
  whether ModSync's ports are allowed (`firewall-cmd --query-port` or
  `/etc/ufw/user.rules`, falling back to the rules file's mtime where it is
  not readable). "Allow in firewall..." adds the rules through `pkexec`. Once
  they are in, the same button becomes "Remove firewall rules..." so the
  ports can be closed again after a sync or before uninstalling. The same is
  available as `modsync firewall status | allow | remove`.
- After LAN pairing, Syncthing is told the peer's address directly instead of
  relying on its own LAN discovery, so a firewalled machine only needs to
  dial out.
- The joiner can type the host's address when the scan finds nothing. The
  host shows its address next to the PIN, and the "No machines found" and
  "could not reach" messages say which ports to open. The README documents
  the ports.
- Pairing logs what it announces, receives and connects to, so a bug report
  can show where discovery broke.

## [0.1.0-rc1] - 2026-09-20

First public pre-release, shipped as a Flatpak bundle attached to the GitHub
release. Tested on a desktop Linux install with native and Flatpak Steam.

### Added

- Discovery (`modsync doctor`, standard library only): finds Steam libraries,
  the Skyrim SE install and its Proton prefix, and existing MO2 instances.
- Guided Mod Organizer 2 install as a portable instance wired into the game's
  Proton prefix, using MO2-LINT as the backend (`modsync mo2 ...`).
- Game version management: detects the installed Skyrim SE runtime and the
  SKSE runtime, downgrades the game natively with community xdelta patches
  from a bundled, auto-refreshed recipe index, and pins Steam so the
  downgraded install keeps launching (`modsync game status | downgrade | pin`).
- Optional sync between machines with a bundled Syncthing daemon: vault
  create and join, PIN-based LAN pairing, and a per-machine `ModOrganizer.ini`
  (`modsync sync create | join`).
- Background service (`modsync serve`, `modsync service install [--linger]`)
  that runs as a `systemd --user` unit and works without a vault.
- PySide6 UI: a first-run wizard (instance, game version, optional sync) and a
  dashboard with independent Game, Mod Organizer 2 and Sync cards.
- Steam integration: add ModSync as a non-Steam game for Gaming Mode
  (`modsync steam shortcut`) and a launch hook that opens ModSync when Skyrim
  is launched from Steam (`modsync launch enable | disable | status`).
- Flatpak packaging under `packaging/flatpak/` (manifest, desktop entry,
  AppStream metainfo, icon) with bundled Syncthing, xdelta3 and 7zz.
- App logo and window icon. GPL-3.0-or-later license.
- A scheduled workflow that keeps the downgrade recipe index in step with
  Mulderland's recipe.
- CI (unit tests, desktop and AppStream validation, flatpak-builder-lint),
  CHANGELOG, CONTRIBUTING guide and issue templates.
- `modsync --version`.
- Release workflow: pushing a `v*` tag builds the Flatpak bundle and the
  Python wheel and sdist and publishes them as a GitHub pre-release or
  release.

### Changed

- Add a Play Skyrim button that launches through the chosen MO2 instance and
  selected profile, preferring SKSE. Add a separate Open MO2 button.
- Use the updated inset Canva icon with deeper transparent rounded corners,
  keeping the supplied artwork in both the scalable SVG and the 512 pixel PNG.
- Shorten Skyrim version warnings and show the next action in plain language.
  Keep technical version details in a tooltip.
- Refresh the dashboard, setup wizard and launch hub with shared light and
  dark styling, readable secondary text, larger controls, visible keyboard
  focus and padded warnings. Replace all uses of Qt's border color for text.
- Wrap game actions and stack dashboard cards in narrower windows. Keep
  wizard navigation outside its scrolling content. Show sync progress before
  pairing.
- Say that the Steam shortcut button adds ModSync as a non-Steam shortcut.
- Open the installation step directly from "Install MO2...", add wizard step
  labels, and allow returning to the dashboard from any idle setup step.

### Fixed

- Install files that the downgrade archives ship whole, such as 1.5.97's
  binkw64.dll and Skyrim - Patch.bsa. Without them the downgraded game exited
  at startup. Restoring a downgrade removes them again.
- Show SKSE mismatch and pending Steam update warnings at normal text
  contrast, including before an MO2 instance is chosen.
- Keep the dashboard, setup wizard and launch hub open while a downgrade,
  restore or MO2 install is running. Restore now blocks competing game
  actions and launching the game until it finishes. Controls recover after
  failures.
- Stop dashboard polling and network pairing when opening the setup wizard.
- Clear old network pairing results when rescanning, so selecting a scanning
  or failure message cannot join a machine from the previous scan. The setup
  wizard disables Finish until a machine from the new results is selected.
