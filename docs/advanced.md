# ModSync in depth

Details that the README leaves out: running from source, controls, every
command, and how the downgrade, Steam pin, launch hook, sync and background
service work. The Steam Frame has [its own page](steam-frame.md).

## Running from source

You need Python 3.11 or newer. With [uv](https://docs.astral.sh/uv/):

```sh
git clone https://github.com/skjiisa/ModSync.git
cd ModSync
uv run modsync            # GUI
uv run modsync doctor     # command line
```

Or with pip into a virtual environment:

```sh
python3 -m venv .venv && .venv/bin/pip install .
.venv/bin/modsync
```

Copies of ModSync on one machine share one setup: the same pairing, folders
and Play hooks. While the Flatpak is installed, a copy run from source or
installed with pip uses the Flatpak's folders,
`~/.var/app/io.github.skjiisa.ModSync/config/modsync` and `.../data/modsync`.
Without the Flatpak it uses `~/.config/modsync` and `~/.local/share/modsync`.
A copy that already has a setup of its own in `~/.config/modsync` keeps it,
though: switching would leave its pairing behind. For a separate setup while
developing, set `MODSYNC_HOME`, which gets a `config` and a `data` folder (a
background service installed meanwhile keeps using it):

```sh
MODSYNC_HOME=~/modsync-dev uv run modsync
```

`modsync doctor` shows which folders are in use, and any other copy's setup
on the machine. Two setups pair as two machines. To keep one, close every
ModSync and move the other's `modsync` folders aside. To keep the one in
`~/.config/modsync` with the Flatpak, move it into the Flatpak's folders
instead, then fix the paths that point at the old data folder (`state.json`
and the Syncthing `config.xml`) and, if Daggerfall Unity's saves sync, the
`.modsync-saves-*` files in its `Saves` folder.

A copy that shares the Flatpak's never takes Steam's Play button from it by
turning a hook on again (see "How the launch hook works").

Outside the Flatpak, ModSync downloads a Syncthing binary and the MO2-LINT
installer into its data directory on first use. A downgrade needs `xdelta3`
and a 7z extractor (`7z`, `7zz` or `bsdtar`, which SteamOS ships) on the
`PATH`. MO2-LINT needs `pgrep` and `xdg-mime`. It bundles protontricks and
downloads `cabextract` and 7-Zip itself when the system lacks them.

The discovery layer uses only the Python standard library, so
`python3 -m modsync doctor` works without any dependencies installed. It
reports the Steam libraries, whether Skyrim SE is installed, its Proton
prefix, and any MO2 instances on the machine.

To build the Flatpak yourself, see
[packaging/flatpak/README.md](../packaging/flatpak/README.md). To set up a
development environment and run the tests, see
[CONTRIBUTING.md](../CONTRIBUTING.md).

## Controls

Every screen works with a controller alone, in desktop mode or Gaming Mode. A
keyboard, a mouse and the Deck's touch screen work too.

| Controller | Keyboard | Does |
| --- | --- | --- |
| D-pad or left stick | Arrow keys | Move between tiles |
| A | Enter | Choose |
| B | Escape | Back: close a sheet, go back a wizard step, or return to Home. On Home it asks to quit |
| LB / RB | Q / E, Ctrl+Tab, or a tap of Ctrl / Alt | Previous / next section |
| X | X | Switch game. In sheets, what the hint bar says |
| Y | Y | Shortcuts named in the hint bar, such as "Check again" |
| LT / RT, right stick | Page Up / Page Down | Scroll |
| Start | Home | Home |

On a keyboard, Space also chooses, Backspace goes back and Ctrl+Q quits.
"Quit ModSync" under Settings quits too. When Steam's Play button opened
ModSync, quitting returns to Steam without starting the game.

The hint bar along the bottom shows what each button does. ModSync can't tell
a keyboard from a controller that Steam turns into keys, so wherever a
controller may be in use (a Steam Deck, or any controller Steam or ModSync can
see) each hint shows the controller button and the keyboard key together, with
PlayStation symbols for a PlayStation controller. On a machine with no
controller it shows only keys, and if the bar runs short of room it keeps the
controller buttons. A focused row shows the button that chooses it. Moving up from the top of a
section reaches the section tabs. Moving left and right along them switches
sections, and moving down goes back into the section.

There are two ways a controller reaches ModSync:

- **As keys.** Outside games, Steam Input applies a desktop configuration
  that turns buttons into keys, and the defaults differ by controller:

  | Button | Steam Deck | Steam Controller, Xbox, PlayStation |
  | --- | --- | --- |
  | A | Return | Enter |
  | B | Escape | Space |
  | X | on-screen keyboard | Page Up |
  | Y | Space | Page Down |
  | LB / RB | Ctrl / Alt | Ctrl / Alt |
  | View / Start | Tab / Escape | Tab / Escape |

  ModSync reads these keys back as the buttons that sent them, so A, B, X,
  Y and the bumpers do the same as on a controller it reads directly. It
  checks `/sys` for the hardware: a Steam Deck uses the Deck column, and any
  other Valve controller or a connected game controller uses the other one.
  On such a machine Space is that controller's button, so a keyboard's Space
  goes back (B) or runs the Y shortcut rather than choosing. Enter still
  chooses. Ctrl and Alt only switch sections when tapped on their own.
- **Directly.** ModSync reads controllers through SDL2, which ships in the
  Flatpak's runtime and on SteamOS. In Gaming Mode this is the virtual pad
  Steam gives the app it launched. SDL's HIDAPI drivers stay off, so ModSync
  never opens the Deck's own controls or turns off the trackpad mouse. When
  Steam turns a press into a key while SDL reads the same press, ModSync acts
  on it once. Presses are ignored while another window, such as MO2 or the
  game, is in front. Set `MODSYNC_GAMEPAD=0` to read only the keys.
  Reading a controller needs read access to its `/dev/input/event*` device.
  SteamOS and Steam's udev rules grant that for controllers. If a system
  doesn't, ModSync falls back to the keys Steam sends.

A mouse or a touch screen works on its own too, which is how first setup on a
Steam Frame (its pointer arrives as touch) or a Deck held like a tablet tends
to go. Every action is a tile to tap, and sections scroll with a finger. The
hint bar becomes buttons for what has no tile, such as Back, Cancel, Quit and
Leave setup. The PIN sheet adds a row of digits to tap. Focus styling stays
hidden until a controller or keyboard is used again, so nothing looks
selected that wasn't tapped. A press that moves is a scroll, not a choice.

Text entry (a pairing code, an address, an install folder) opens an on-screen
keyboard with a symbols layer, Paste and Clear. LB and RB move the cursor.
The PIN pad works like a combination lock: up and down turn a digit, and
left and right move between digits. Folders are picked
with a built-in browser rather than a file dialog. Typing on a real keyboard
works in all of them.

The keyboard's Shift key also produces punctuation, and "#+=" opens the full
symbols layer. LB / RB move the text cursor; the arrow buttons do the same.
Turn on Select before moving the cursor to select text, or choose Select all
to replace the whole entry. Start and End move to either end of the text.
The insertion point stays visible while a keyboard button has focus.

Home offers MO2 installation and selection, matching SKSE, and the next
repair when the game version, SKSE or MO2 needs attention. The MO2 and Game
version rows open maintenance sheets; restore, unpin and installation details
remain available there. Home, Sync and Settings are the three tabs. The game
switcher beside the ModSync name (X) picks which game Home shows: Skyrim,
Daggerfall Unity, or another game with mods somewhere (see "Other games").
Play or
Continue remains available and says what may fail if you launch now. Missing
SKSE is an optional suggestion: it leaves Play primary and never takes default
controller focus, including when Steam's Play button opened ModSync. The Steam
launch entry shows On, Off, Pending or Needs attention and opens the shared
Steam controls. Under Settings, "How these settings work" explains the background service,
Steam launch settings and firewall ports; Controls shows the input shortcuts.

## Command line

Everything the app does is also a command. `modsync --help` and
`modsync <group> --help` list the arguments.

```sh
modsync doctor                      # Steam libraries, game, MO2 instances, current setup
modsync diagnostics                 # doctor plus recent logs, secrets redacted: paste into a bug report
modsync mo2 status | use <dir> | install <dest>
modsync mo2 usvfs status | apply | restore   # MO2 2.5.2's ARM64 workaround, see usvfs-arm64.md
modsync game status | downgrade <version> | restore | pin | unpin | skse
modsync restore [list] | show <point> [<profile>] | apply <point> <profile> | save   # see "Restore points"
modsync sync create <instance-dir> | join <code> <instance-dir> [--merge]
modsync sync join kept <instance-dir> [--merge]   # join the Skyrim vault kept here, see below
modsync sync hold <folder> | skyrim | all | off   # keep games not installed here, see below
modsync serve                       # foreground loop; what the background service runs
modsync service install [--linger] | status | uninstall
modsync firewall status | allow | remove   # ModSync's ports in ufw or firewalld
modsync steam shortcut [--remove]   # add ModSync as a non-Steam game, or remove it
modsync launch status | enable [--through <tool>] | disable
modsync launch mode [countdown | play | wait]   # what Steam's Play does once ModSync opens, see below
modsync dfu status | install [<dest>] | use <dir> | hook enable | disable | controller | startup show | skip   # Daggerfall Unity, see below
modsync games [list [--all]]        # the other games ModSync runs MO2 for, see "Other games"
modsync games <key> status | install [<dir>] | use <dir> | open | play | hook enable | disable | status
modsync nxm status | enable | disable   # Nexus downloads for the games ModSync runs, see "Nexus downloads"
```

## Game version records

SKSE and every native DLL mod are compiled against one exact Skyrim runtime
(1.5.97, 1.6.1170, 1.7.104 and so on), and Steam updates the game silently.
When an instance is chosen, or a vault is created from it, ModSync records the
runtime it is built for in `modsync-vault.json` inside the instance. That is
the one ModSync-owned file that syncs, so every machine sharing the setup
compares against the same record. Each machine reads its own `SkyrimSE.exe`
version, and the app, `modsync doctor` and `modsync serve` warn when it
differs. After an intentional upgrade or downgrade, "Use this machine's
version" in the Game version sheet on Home re-records it.

The installed SKSE is a second clue. Its runtime DLL is named after the exact
game version it was built for, such as `skse64_1_6_1170.dll`. ModSync looks
for it in the game folder and in the instance's `mods/` folder, at the top
level or under `Root/`.

When copying another machine's setup, choose "Copy setup from another machine…"
on Home or before selecting MO2 in guided setup. This pairs before game
preparation. Joining removes the locally recorded version, then waits for the
source's `modsync-vault.json`. While waiting, Home shows Waiting and the game
sheet holds version-dependent repairs, SKSE installation and adoption of the
local version. This waiting state survives reopening ModSync. The source's
valid record enables the appropriate actions when it arrives; local SKSE does
not define the target during this wait. Keep the source machine online.

- When an existing MO2 setup is chosen, ModSync records the SKSE runtime
  rather than whatever Steam has patched the game to since. An old mod list
  is offered the right downgrade immediately.
- When there is no record for a local setup, the app and `modsync game status` suggest
  the SKSE runtime as the downgrade target.
- Otherwise the record wins, and SKSE built for a different version is
  called out as needing a reinstall.

DLLs for several versions make SKSE ambiguous, and ModSync ignores it.

### Installing SKSE

Once the game is on the right version, Home offers "Install SKSE
x.y.z" whenever the SKSE in the game folder is missing, built for another
version, or present in several versions. ModSync downloads the build for the
installed game version from skse.silverlock.org, checks it against a known
SHA-256, removes the old `skse64_*` files from the game folder and copies in
the loader, the runtime DLL and `Data/Scripts`. These are the same files a
hand install puts there. The archive is kept for next time. Builds that SKSE
publishes only on Nexus (currently 2.3.1 for 1.7.104) need a login, so for
those the tile opens the download page instead. `modsync game skse` does
the same from a terminal.

## How the downgrade works

Recipes come from [Mulderland's open-source downgrader](https://www.mulderland.com/en/games/the-elder-scrolls-5-skyrim-special-edition):
xdelta3 patches on a public CDN, described by an NSIS script on GitHub that
Mulderland updates within hours of each Bethesda patch. A scheduled GitHub
Action converts that script into `modsync/downgrade/recipes/skyrim-se.json`.
ModSync fetches the JSON at runtime, so new recipes reach users without a
ModSync release, and keeps the last copy it fetched. Offline, with GitHub
down, or with the file moved, it uses that copy, then the one bundled with
ModSync. A list for a newer ModSync, or one it can't read, is skipped the
same way, and so is a saved copy it can't read. If the game then
needs a version the list can't reach, the Game version sheet says which copy
it used and why, since a newer list may cover it. `modsync game status` says
the same. Opened from Steam's Play, ModSync doesn't fetch the list at all, so
the game starts sooner.

Applying a recipe is native. ModSync downloads the archive and checks its
SHA1, unpacks the 7z, runs `xdelta3 -d` on every file into a staging
directory on the same drive, then installs the results with backups. If a
replacement fails it rolls back. Files the target recipe excludes are backed
up and removed too. xdelta3 verifies the source checksum, so a wrong source
version fails cleanly. Interrupted downloads resume from temporary files, and
only completed downloads enter the cache (about 1.1 GB for 1.7.104 to
1.6.1170), so a repeat is offline.

The originals stay in `.modsync-downgrade/backup`. `modsync game restore`,
or "Restore original files" in the Game version sheet on Home, puts them back.
`modsync game restore --discard` drops a stale backup once Steam has
re-installed the current version.

Downgrading to 1.6.x on a Steam Deck brings back the on-screen keyboard crash
that 1.7.99 fixed. The "Steam Deck Keyboard Fix for Skyrim" SKSE plugin works
around it.

### Why Steam keeps launching a downgraded game

Steam decides whether to update from `appmanifest_489830.acf` (state flags,
build id, depot manifest ids). It never hashes files. Right after a Steam
update the manifest already claims the current build, so a downgraded install
launches from Steam as-is. When the next Bethesda patch flips the flag, "Keep
this version" or `modsync game pin` rewrites the manifest to the current
public build, read from Steam's own `appinfo.vdf`. That needs Steam closed.
The background service applies a queued pin the moment Steam exits (on the
Deck: Power, then Restart Steam). Steam can't be quit on the Steam Frame, so
reboot it instead: the service starts before Steam and applies the pin first.
No vault is needed. `modsync game unpin`
lets Steam update the game again.

### When Steam updates the game anyway

A pin only stops automatic updates. Steam still replaces a downgraded game
when you choose Update, when "Verify integrity of game files" finds the
patched files, or when the next Bethesda patch arrives and nothing pins it.
ModSync reads the installed version from the game itself, so Home shows
"Needs 1.6.1170" again and offers the downgrade. The Game version sheet says
the backup from the last downgrade is no longer needed, because Steam has put
those files back. The next downgrade replaces that backup, and "Delete leftover
backup" removes it sooner. When Steam only wants to update, Home offers "Keep
this version" first.

Moving the game to another Steam library also undoes the pin. Steam marks the
moved game "Update Required, Files Missing", which leaves it free to check the
files and put the current version back. ModSync finds the game in its new
library, with the downgrade backup inside it, and Home offers "Keep this
version". Pinning clears both flags, so pin again after every move, before
playing.

These were checked on a real install on 2026-10-18. A verify restored 1.7.104
(5.2 GB downloaded), Home offered the downgrade, and the downgrade replaced the
leftover backup. With the pin undone, Home offered "Keep this version". With
Steam open the pin was queued, and the open app applied it within seconds of
Steam closing. After a move to a second library, Home offered "Keep this
version", and once pinned, Steam left the game alone.

If Steam's move stops with "Content file locked", the game folder or its
Proton prefix holds two files whose names differ only in capitals. Steam,
like Windows, takes them for one file. Its `content_log.txt` names the file.
SKSE scripts left by an older ModSync are one cause: Home offers to reinstall
SKSE, which removes them. Proton Experimental 11 is another: Wine keeps its
drivers in the prefix's `system32/driverstore/filerepository`, and Proton
adds `system32/DriverStore/FileRepository/igd_faux.inf_1` beside it at every
launch ([Proton#10270](https://github.com/ValveSoftware/Proton/issues/10270)).
Moving anything from `DriverStore` that `driverstore` lacks into
`driverstore`, then deleting `DriverStore`, lets the move finish. Keep the
lowercase folder: the proposed Proton fix deletes `DriverStore` outright.

## Restore points

ModSync keeps a history of the Mod Organizer 2 instance's profiles, so a
mod list you broke by accident, or one that arrived broken from another
machine, can be put back. A restore point holds every profile's
`modlist.txt`, `plugins.txt`, `loadorder.txt`, `archives.txt` and
`lockedorder.txt`, and the INI files in the profile's folder (MO2's
`settings.ini`, and the game's own INIs for a profile with local settings).
It holds nothing else. It can't bring back a mod folder deleted since, an
older game version, or a save made with other mods. When a restored mod
list enables mods that aren't in `mods/` any more, the preview names them,
and MO2 shows them as missing until you install them again.

ModSync takes a restore point when the profiles changed since the last one:

- before Play and Open MO2, including Play started by Steam's launch hook;
- before you choose a version of a profile's lists under "Files changed on
  two machines";
- before copying another machine's setup;
- before every restore;
- every five minutes from the background service, while MO2 and the games
  are closed. Without the background service, only the moments above count.

Restore points live in ModSync's data folder
(`~/.local/share/modsync/restore-points/`, or the Flatpak's under
`~/.var/app`), one folder per instance. They never sync, so each machine
keeps its own. ModSync keeps the newest 40 per instance, up to 64 MB in all.
It removes the oldest whole, never part of one, and always keeps the newest.
`modsync restore` shows how many there are and their size.

Restoring puts back one profile whole. Its mod list, plugins, load order and
settings all come from the same moment, and the profile files the restore
point didn't have are removed. Other profiles stay as they are. The profile
ModSync selects in MO2 isn't touched, since `ModOrganizer.ini` is this
machine's own. A restore waits until MO2, anything started from it and the
games are closed, and until a copy from another machine has finished. Just
before it changes anything, ModSync takes a restore point of how things are,
so restoring that one undoes it.

With a vault, ModSync pauses it in Syncthing while it writes the profile and
resumes it afterwards, so no other machine gets half a profile. If Syncthing
doesn't confirm the pause, nothing is restored. A vault paused for a game
stays paused until the restore has finished, and resuming the vault yourself
meanwhile waits for it too. Once resumed,
the restored files reach the other machines like any other change. A vault
you paused yourself stays paused, and the restored files reach the others
when you resume it.

Only one restore runs at a time, whether from the app, a command or the
background service. A restore point that can't read or copy every profile
file isn't kept, so a restore never takes a missing file for one to remove.
Nor is one whose files changed while ModSync copied them, which would mix two
versions of a profile; ModSync tries again, and otherwise keeps none.
ModSync writes down what a restore is about to do before it starts. If the
restore is cut short (a crash, a battery running out), the next time ModSync
looks it pauses the vault again and finishes the restore, or, when the
restore point it came from has gone, puts the profile back as it was. One cut
short before the vault was paused hadn't changed anything, and is called off.
Once the files are done, only resuming the vault is left, so changes made
after that stay. ModSync resumes the vault once Syncthing runs again.

When a restore can be neither finished nor put back (a full disk, say), the
profile may be half restored. The vault then stays paused, and can't be
resumed, until the profile is whole: ModSync tries again each time it looks,
and restoring that profile from any restore point repairs it. The Restore
points sheet and `modsync restore` say which profile it is. Restoring another
profile waits until then.

The versions you didn't keep when settling conflicts (`.modsync-conflicts/`
in the instance) are listed too. A profile's lists in one can be restored
like a restore point, except that only the files in the archive change. The
files a copy from another machine set aside (`.modsync-before-join/`) are
listed with where they are, to move back by hand.

In the app, "Restore points…" on the Mod Organizer 2 sheet and on Sync lists
them, newest first, with how many there are and the space they take. Choosing
one (and a profile, when it holds several) shows what restoring it would
change before anything is touched. Y saves one now.

```sh
modsync restore                          # restore points and archives, and the space they use
modsync restore show <point> [<profile>] # what restoring each profile, or one, would change
modsync restore apply <point> <profile>  # restore one profile
modsync restore save                     # take a restore point now, changed or not
```

## How sync works

A portable MO2 instance is almost entirely portable content: `mods/`,
`profiles/`, `downloads/` and `overwrite/`. The only machine-specific data,
the absolute paths to the game, the Proton prefix and tool executables, lives
in `ModOrganizer.ini`.

So the Syncthing shared folder is the MO2 instance folder, and `.stignore`
excludes `ModOrganizer.ini` along with logs and cache. Each machine keeps its
own `ModOrganizer.ini`, written once by the installer, and everything else
syncs. The files that differ between operating systems are exactly the ones
that never sync, so a Steam Deck and a Windows machine can share an instance
too. Steam Cloud already handles saves.

### Pairing and the games' folders

Pairing is between machines, not between folders. Machines that have paired,
by joining the MO2 vault, with the LAN PIN or with a code, share every folder
ModSync syncs on either one. A vault created later is shared with them too.

A machine also learns about the machines another one shares folders with
(Syncthing calls the one passing them on an introducer). This goes one way
per pair: the machine that enters another's code or PIN learns from it. When
a Steam Deck and a laptop have both paired with the desktop, the desktop tells
each about the other the next time they connect to it. After that, the Deck
and the laptop sync with each other directly, even with the desktop off. The
desktop passes them on through a folder it syncs with both. Once a machine
passed on this way has connected, it gets every game's folder too, including
one the desktop doesn't sync. If the desktop will never be online again, "Pair
with another machine" on one of the others, with the other's PIN or code,
pairs them directly.

Pairings made before ModSync passed machines on one way went both ways. The
first time this version runs, it keeps one direction for each such pair:
the machine whose device id sorts first passes on, and the other learns from
it. Both machines apply the same rule, so they agree without talking. A
machine still on 2.1.0-beta1 makes every machine it's paired with pass on to
it again each time it starts, so its pairs go both ways until it's updated.

To unpair one machine, select it under Devices on the Sync page, or run
`modsync sync forget <name or device id>`. It leaves every folder here, and
if another machine passes it on again, ModSync removes it again. Forget it on
each of your machines that lists it, since a machine that learns from another
gets it back until that one forgets it too. No files are deleted. Entering
its code or PIN on this machine pairs it again. This is how to get rid of an
identity that will never come back, such as a machine's old one after a
reinstall. `modsync doctor` marks it "never connected" or shows when it was
last seen.

Forgetting isn't a lock-out. Until every machine has forgotten it, a machine
that learns from another can be handed it again, and Syncthing adds it back
to the folders they share. ModSync removes it within seconds, whenever it
next talks to Syncthing, but a machine that is online and connects in that
moment can sync briefly. For a lost or stolen device, forget it on every
machine.

Each machine appears under the name it gives itself, usually its hostname.
Paired with a code, a machine shows as the start of its device id until it
first connects, when Syncthing takes its name from it. Older versions named a
machine after the vault (such as "Skyrim SE"); this version clears those
names once, and the machines get their own the next time they connect. A
name you gave a machine in Syncthing stays. `modsync
doctor` lists the paired machines and when each last connected. It also warns
about two Syncthing folders at one path, a folder ModSync uses that is
missing from Syncthing, and a vault no other machine has synced in 30 days.

Games other than Skyrim sync through their own folders, each with a fixed
Syncthing id (`modsync-<name>`). When a paired machine starts syncing one,
the others are offered it. Each takes it up as soon as that game is set up
there, at its own location, so no second code is needed.

```sh
modsync sync share <folder>    # start syncing one of a game's folders here
modsync sync stop <folder>     # stop; the files stay, and offers of it are left alone
modsync sync code              # this machine's code
modsync sync join <code>       # pair with a machine that syncs only games' folders
modsync sync forget <machine>  # unpair one machine here, by name or device id
```

A machine that syncs only games' folders gives out a code starting with
`MODSYNC2-`. A machine with the vault gives the vault's `MODSYNC1-` code, which
joins the vault as before. Versions from before machine-wide pairing reject a
`MODSYNC2-` code rather than misreading it.

The Sync page pairs these machines too. Without a vault, it lists each game's
folder and how it stands, and the paired machines. "Pair with another
machine" takes the other machine's PIN or code and only pairs, even with a
machine that has the vault: there's no Mod Organizer 2 here to copy it into.
Once a game's folder syncs here, "Pair over network" and "Show pairing code"
offer this machine's own PIN and `MODSYNC2-` code. Until then they're hidden,
because a machine accepts a machine that enters its code only while something
syncs there. On a machine with Mod Organizer 2 that isn't shared yet, this is
one row under the vault's two choices until something pairs or syncs.
"Copy from another machine" pairs with a machine that has no vault rather
than refusing it, and so does its `MODSYNC2-` code. On the vault's page,
"Pair with another machine" takes another machine's PIN or code and pairs
the two, so every Sync page can enter a PIN or code that only pairs.

If Syncthing isn't answering when a folder is stopped, the folder shows as
stopping and is let go the next time ModSync reaches Syncthing. Leaving the
vault keeps the paired machines while a game's folder still syncs with them. If a game moves to another place on one machine, its folder there is
removed from Syncthing and added again at the new place, with its settings. This way, files missing
at the new place arrive from the others instead of being deleted on every machine.

### Keeping games not installed here

Two machines only sync while both are on. A third machine that is on most of
the time, such as a desktop or a home server, can pass changes between them.
It keeps a copy of a game's folder even when that game isn't set up there.
With "Keep games not installed here" on the Sync page (or `modsync sync hold
all`), a Steam Deck and a laptop that are never on together still get each
other's changes, because each syncs with the machine that is left on.

With it on, a machine keeps a copy of every game's folder a paired machine
offers whose game isn't set up there, now and later. A game that is set up
there syncs where the game is, as before. To keep one folder only, run
`modsync sync hold <folder>`, for example `modsync sync hold dfu-mods`.

The copies go in `held/` under ModSync's data folder, one per folder, named
after its Syncthing id. They are receive-only: whatever changes in them on
this machine is never sent anywhere. Nothing on this machine uses them, so
the game's own steps don't run on them. A copy doesn't write the version
record, doesn't move saves into a game, and doesn't ask about conflicts. The
machines that play the game settle conflicts. A copy takes as much space as
the folder does on the other machines, `downloads/` included.

A kept copy of a game's mods (any game under "Other games") also puts that
game in the game switcher, with a page that says whom the copy is for and
how much it takes.

To stop keeping one game, choose it under Games on the Sync page (for a
game under "Other games", that opens its page, where the sync row stops it),
or run `modsync sync stop <folder>`. Its files stay, and it isn't taken up again.
Turning "Keep games not installed here" off and on again (`modsync sync hold
off`, then `all`) takes up again the copies stopped this way. `modsync sync
hold off` keeps the copies already here, but takes up no new games.

If the game is set up on that machine later, turning its sync on (on the
game's page, or `modsync sync share <folder>`) syncs the folder where the
game is from then on. The kept copy's files move there first, so nothing
downloads again, when all of these hold:

- the game's folder has nothing of its own yet, such as a new MO2 instance
  with no mods;
- the kept copy is up to date: Syncthing has nothing left to receive for it,
  and a machine it's shared with is connected. A copy that missed a deletion
  on another machine would bring the deleted files back;
- the kept copy and the game's folder are on the same disk, so each move is
  a rename that happens whole or not at all.

What the game's folder had at those paths (a new MO2's empty profile) goes
to `.modsync-replaced/` inside the kept copy's folder. An emptied kept copy
is removed, unless Syncthing archived old versions in it (`.stversions`).
Otherwise the kept copy's files stay in `held/` until you delete them, and
the files arrive again from the other machines (merging with the game
folder's own, when it has any).

For a game under "Other games", installing MO2 from its page while a copy is
kept moves the copy in right away. `modsync games <key> install` says to run
`modsync sync share <key>-mo2` for the same.

Skyrim's MO2 vault is kept the same way on a machine where Skyrim's MO2
isn't set up. "Keep games not installed here" keeps it with the rest, and
`modsync sync hold skyrim` keeps it alone. On a machine where Skyrim's MO2
is set up but doesn't sync, an offer of the vault waits for you to join it,
as before.

Once Skyrim's MO2 is set up on a machine that keeps the vault, "Use the mods
kept here" on the Sync page (and in the setup's sync step) joins it without
a code, since the machines that share it are paired already. So does
`modsync sync join kept <instance-dir> [--merge]`. Joining with another
machine's pairing code uses the kept copy too. Either way, the kept copy's
files move into the instance under the conditions above. For Skyrim, the
instance has nothing of its own while it has no mods and no downloads.
Joining then copies the vault as usual (see "Copying from another machine"
below), and the moved files already match, so nothing downloads again.

Leaving the vault on that machine stops keeping it, like stopping a game's
folder: joining again, or turning "Keep games not installed here" off and
on, takes it back. The machine stays paired while it keeps games for others.

A machine with nothing installed pairs by entering another machine's code
with `modsync sync join <code>`, then runs `modsync sync hold all` and
`modsync service install --linger`. Linger starts the background service at
boot, before anyone logs in.

### Copying from another machine

"Copy from another machine" makes this machine match the vault without
changing the machines already in the vault. The folder starts out
receive-only, so nothing here is sent anywhere. Files that already match are
kept as they are, so a machine that synced before downloads only what changed.

ModSync then waits for the other machine's whole list of files. Syncthing
reports a machine as ready as soon as it shares the folder, before any of its
list has arrived, and until then the folder looks complete. So the pairing
code and the network pairing carry how far the other machine's list went at
the time, and the copy waits until the list here has reached that and stopped
growing for a few seconds. (A code from an older ModSync doesn't say; then the
list only has to stop growing, or, if none arrives at all, five minutes pass.
A machine with nothing in its vault says so, and the copy doesn't wait.) Once
everything on it has arrived, ModSync sets
aside what is left over here: files the vault doesn't have, and this machine's
copy of any file that differs. They move to `.modsync-before-join/<date>/` in
the instance, which never syncs. Then the folder syncs both ways. With more
than two machines in the vault, this machine copies all of them together, not
only the one whose code it used.

The copy is saved as it goes, so it carries on after ModSync or the machine
restarts, wherever ModSync runs next (the app or the background service, which
picks up a copy started in the app even if it was running before). One of them
moves it on at a time.
Until it finishes, Play and Open MO2 are blocked, since anything MO2 changes
meanwhile would be set aside too. Anything written here after the first set of
files was set aside (MO2 left open, say) goes to a `during-copy-<n>/` folder
inside the same archive, so it never replaces a file from before the join.
Afterwards, Sync lists the set-aside files until you delete them or dismiss
the list. Leaving the vault during a copy waits for the step under way to
finish, so the copy can't bring the folder back.

When this machine already has mods, joining asks first. **Merge** joins both
ways at once instead: mods from both machines end up on both, and where a file
differs, the newer one wins everywhere. `modsync sync join --merge` does the
same from the command line.

### Conflicts

When two machines change the same file before they sync (a mod enabled on the
desktop while the Steam Deck was off, then another on the Deck), Syncthing
keeps the newer file and saves the other next to it as
`<name>.sync-conflict-<date>-<time>-<device>.<ext>`. MO2 ignores those, so
changes from one machine silently drop out of the mod list.

ModSync looks for them in every folder that syncs (`mods/`, `profiles/`,
`downloads/`, `overwrite/`) and at the instance root. Sync and Home show how
many there are, and the check before playing mentions them. For each one, Sync
describes what differs (mods only in one version, mods enabled in only one, a
different order; for INI files and download `.meta` files, the settings added,
removed or set differently) and lets you keep the version in use or the other
one. Neither version is labelled with a machine: the device in a conflict
copy's name is the machine that found the conflict, not the one that made the
change, so ModSync shows when the other version was last changed instead. A
profile's mod list, plugins and load order are decided together, so the
profile stays as one machine had it. The version you don't keep moves to a new
folder under `.modsync-conflicts/` in the instance. ModSync doesn't merge the
two versions: without the version both machines started from, it can't tell a
lost change from an intentional one.

`modsync sync conflicts` lists them from the command line with the same
descriptions, and `modsync sync conflicts keep current|other <file>` settles
one (with the rest of its profile, for a mod list, plugins or load order).
When a file has more than one other version, name the conflict copy itself.
Either way, a choice waits until MO2, and anything started from it, is closed,
including an MO2 that Steam or another ModSync started. While a copy from
another machine is under way there is nothing to choose: whatever differs is
set aside when the copy finishes. `modsync sync status` shows the vault, the machines, any copy under way and
the number of conflicts.

Looking through `mods/` reads every file name in it. On a large instance the
background check spaces its searches out by how long the last one took, so the
count on Home can lag by up to ten minutes. Opening the review on Sync, the
check before playing and `modsync sync conflicts` always search afresh.

### Before playing

With a vault, Play and Open MO2 first ask Syncthing whether this machine is
behind: changes another machine has announced but this one hasn't received,
or unresolved conflicts. Either is worth a "Play anyway?". Changes another
machine made while it was offline can't be known until it connects again.

Every other game ModSync starts asks the same about its own synced folders:
a game from the table about its mods, Daggerfall Unity about its mods and
its saves. Another game's folder never holds it up, and a game whose folders
don't sync here asks nothing. The question offers Play anyway, Check again
(which starts the game once nothing is on its way), Review conflicts or Go to
Sync, and Not now. It comes from the game's page, from Steam's Play (after
the countdown, or instead of playing right away), and from
`modsync games <key> play` and `open`, which stop and say what they found
unless given `--anyway`. Without a Syncthing running here (the background
service's or the app's), only the conflicts on disk are looked at: the
question says so, and none is started just to ask. Heroic's own Play button
can't ask, because its hook can't reach ModSync (see Heroic's Play button
below); ModSync's Play for a Heroic game asks before it hands over to Heroic.

### Pausing and leaving

"Stop syncing" offers two things. **Pause** keeps the vault and Syncthing's
record of what was in sync, so on resuming, what changed on each machine
meanwhile carries over, removed mods included. **Leave the vault** forgets it
and the paired devices. Joining again later compares the machines from scratch,
so a mod removed on one of them while apart comes back from the other. Either
way the instance stays in use here, and nothing is deleted.

### Firewalls and "No machines found"

"Pair over network" finds the other machine with a UDP broadcast, then runs
the PIN handshake over TCP. Syncthing then needs its own ports. The Steam Deck
ships without a firewall, but a desktop running `ufw` or `firewalld` drops
all of this silently. When ModSync sees one running, "On this machine" gets a
firewall row. "Allow in firewall..." adds the rules and asks for your
password. Once they are in, "Remove firewall rules..." takes exactly those
rules out again. ModSync re-reads the rules every launch, so rules you add or
remove by hand show up too.

By hand, allow these on the machine that has the mods:

| Port | Used for |
| --- | --- |
| 21029 TCP and UDP | ModSync pairing (discovery and PIN handshake) |
| 22000 TCP | Syncthing transfers |
| 21027 UDP | Syncthing local discovery |

```sh
sudo ufw allow 21029 && sudo ufw allow 22000/tcp && sudo ufw allow 21027/udp
```

After LAN pairing each machine dials the other's address directly, so when
only one side has a firewall, port 21029 is the only one that must be open.
The Syncthing ports matter when both sides have one.

If the scan still finds nothing (some mesh Wi-Fi systems and "client
isolation" settings do not forward broadcasts), type the IP address that
"Pair over network" shows on the other machine into the address field and
join with the PIN. Only the discovery step needs broadcast. Pasting a pairing
code works regardless.

## How the launch hook works

Steam runs whatever compatibility tool is selected for a game, and the hook
is one more such tool: `compatibilitytools.d/modsync_489830_proton`. MO2-LINT
introduced the approach in
[PR #1096](https://github.com/Furglitch/modorganizer2-linux-installer/pull/1096)
for its own `mo2_489830_redirector`. The hook's `proton` script opens ModSync
and then carries on with the same launch, inside the Steam Linux Runtime
container its Proton asks for.

Play Skyrim and Open Mod Organizer 2 prepare the same launch as when ModSync
was opened directly: the same Proton, MO2 profile and SKSE, and the same
checks. ModSync doesn't start it, though. It writes the Proton, the instance
folder and the `ModOrganizer.exe` command line to the hook on stdout and
closes. The hook runs that command in place of the game's own program, with
Steam's verb (`waitforexitandrun`) and environment. MO2 and the game are
therefore Steam's launch: Steam shows the game as running until the whole
Wine session exits, counts playtime, and uploads saves to Steam Cloud only
after that. A Play started from ModSync when Steam didn't open it isn't
Steam's launch, but Skyrim connects to the running Steam client by itself:
Steam still shows it as running, counts playtime and uploads its saves to
Steam Cloud when it exits. What Steam does only before a launch of its own,
such as fetching newer cloud saves first, may not happen then.

Before an MO2 instance is chosen, the button is Continue instead, which runs
what Steam was about to start: MO2-LINT's redirector when it is installed
("Continue to Mod Organizer"), otherwise the game with the previously
selected Proton ("Continue to Skyrim Special Edition"). If ModSync fails or
hands back nothing usable, the hook launches that too. The hook declares no
runtime requirement of its own, so Steam runs it on the host, where a window
can be shown. Steam Tinker Launch works the same way.

The hook survives updates on both sides. Nothing of MO2-LINT's is copied. The
chain refers to its tool directory and re-reads its `toolmanifest.vdf` on
every launch, so a reinstalled or upgraded redirector is picked up as-is.
ModSync starts through a stable command, `flatpak run io.github.skjiisa.ModSync`
or the installed `modsync`, never a versioned path. Steam's own choice is
recorded before it is changed and written back when the hook is turned off.
If ModSync
cannot start at all, the launch goes ahead anyway.

The "proton" in the name matters. Steam Cloud maps a game's Windows save
folders, such as Documents, into the Proton prefix only for a tool whose
internal name contains "proton". Under any other name Steam can't resolve the
save folder: `logs/cloud_log.txt` shows `Unable to resolve path with root
WinMyDocuments`, saves are neither downloaded nor uploaded, and Steam still
reports the sync as complete. The hook used to be called `modsync_489830_hub`,
which broke cloud saves in exactly this way. ModSync renames an existing hook
when ModSync opens or the background service starts. Steam Tinker Launch
found the same rule
([#185](https://github.com/sonic2kk/steamtinkerlaunch/issues/185)).

Steam reads `config.vdf` and `compatibilitytools.d` only on startup and
rewrites the former on exit, so turning the hook on or off ends with a Steam
restart. With Steam running, the switch is queued and applied by the open app
or the background service the moment Steam closes. You can also pick "ModSync
(Skyrim Special Edition)" yourself under Properties, then Compatibility.

Steam's Play button opens the regular ModSync window, with the launch waiting
on it. Home offers the same Play Skyrim and Open Mod Organizer 2 tiles as
always, with "Cancel launch" below them. Play has focus, so A or Enter plays.
What happens next is up to "When you press Play in Steam" under Settings (or
`modsync launch mode`):

The setting is for every game the hook is on for: Skyrim, Daggerfall Unity
(see "Daggerfall Unity") and the games from MO2-LINT's list (see "Other
games"). For Skyrim:

- **Count down** (the default): once Home has checked the game, MO2 and
  sync and nothing needs a decision, a countdown opens over Home and Skyrim
  starts after five seconds. Pressing anything else first (a button,
  a key, a click or a tap) stops it and leaves the window waiting on Home;
  A or Enter (or Play now) starts at once. Changes still arriving from
  another machine hold the countdown until they're in.
- **Play right away**: no window. The hook's `modsync launch hub` makes the
  same checks without one and, when nothing needs attention, hands back
  Play's launch straight away (before an MO2 instance is chosen, it goes on
  to what Steam was about to run). Otherwise the window opens, says why, and
  waits.
- **Wait for me**: the window waits for a choice, as before.

Whichever is set, the window opens and waits when Home would put something
ahead of Play: a repair MO2 needs, a game version or SKSE that doesn't
match, a Steam update waiting, mods still copying, changes still arriving or
files changed on two machines. `MODSYNC_ORIGINAL_GAME=1 %command%` in the
game's launch options skips ModSync and goes on to the tool Steam used
before, as Daggerfall's hook does.
When the game version or SKSE needs a repair, a repair tile such as "Fix game
version" sits above Play and takes focus instead, and Play says what may
fail. That only happens before anything is pressed, so a press made while the
check runs still lands on Play. If a launch can't be prepared, for example
because MO2 hasn't been told which game it manages yet, ModSync says why and
Steam keeps waiting. "Cancel launch" or closing the window ends the launch,
and Steam goes back to the library. Play, Open MO2 and Cancel stay disabled
while game or USVFS files are being rewritten. Setting
`MODSYNC_HUB_AUTO_DECISION=continue %command%` (Play, or Continue before an
instance is chosen) or `=cancel` in the game's launch options makes ModSync
decide by itself after a few seconds. That is useful for testing the chain
without a controller in hand.

`modsync launch enable --through <tool>` chains to a named compatibility tool
instead of the detected one.

Turning a hook on again keeps the copy of ModSync it starts, while that copy
is still installed, so a copy run from source can't take the Play button from
the Flatpak by accident. The Flatpak takes it back whenever it turns the hook
on. To have Play start the copy you're running, add `--this-copy`:
`modsync launch enable --this-copy` or `modsync dfu hook enable --this-copy`.

## Daggerfall Unity

ModSync can set up [Daggerfall Unity](https://www.dfworkshop.net/) (DFU)
from the free Steam copy of *The Elder Scrolls II: Daggerfall*. This is
separate from the Skyrim setup and uses none of the MO2 tools. In the app,
choose Daggerfall Unity in the game switcher beside the ModSync name (or
press X), and Home shows all of it: installing, Steam's Play button, Play,
and mods and saves sync. Until Steam has Daggerfall, its blue action
opens Steam's install dialog for it. The commands below do the same from a
terminal.

1. Install *The Elder Scrolls II: Daggerfall* in Steam.
2. `modsync dfu install` downloads the official DFU 1.1.1 Linux build,
   checks it against a pinned checksum, and unpacks it unmodified into
   `~/Games/Daggerfall Unity`. To use another folder, pass it as an argument;
   the folder must be new or empty.
3. `modsync dfu hook enable` makes Steam's own Play button on Daggerfall
   start Daggerfall Unity, also in Gaming Mode. It uses the same launch hook
   as Skyrim (see "How the launch hook works"). ModSync's window opens first
   only to count down or wait, as "When you press Play in Steam" is set; set
   to play right away, DFU starts with no window. When Steam is running, the
   switch waits until Steam closes.

ModSync adds two things to the install:

- `Portable.txt`, so DFU keeps its settings, saves and mod load order in
  `PortableAppdata/` inside the install instead of `~/.config/unity3d`.
- Two settings in `PortableAppdata/settings.ini`. `MyDaggerfallPath` points
  at Steam's `DF/DAGGER` folder. The resolution is set to the primary
  display's, as reported by `xrandr`. DFU fills in everything else.
  - DFU's own first run asks for a resolution, but only while it still needs
    the data path, so it skips that step here. Without this, it falls back to
    1920×1080, which looks stretched on a screen of another shape.
  - To change the resolution later, use Advanced on DFU's startup screen.
  - Moving Daggerfall to another Steam library (an SD card, say) empties the
    folder `MyDaggerfallPath` points at. Play, in Steam or in the app, then
    points it at Steam's new copy before DFU starts, as does `modsync dfu
    follow` or `modsync dfu install`. A data path that still works, Steam's
    or not, is never changed, nor is a broken one while Steam's copy is
    missing too (the SD card is out).

DFU's Linux build is for x86-64 only. On the Steam Frame and other ARM
machines it runs the way Steam runs any x86 Linux game there: through
Steam's FEX and Steam Linux Runtime 4.0. Both the Play hook and Play in
ModSync do this. If either tool is missing, `modsync dfu status` and the app
say so, and Play in Steam starts the original game. Install them from the
Tools section of Steam's library.

DFU's startup screen still opens. That's where the mod list and DFU's own
settings are edited. To go straight to Daggerfall's main menu instead, turn
on **Skip startup screen** on Daggerfall Unity's Home, or run `modsync dfu
startup skip`. This sets `ShowOptionsAtStart` in `settings.ini`, the same as
unchecking "Always show this window" on the startup screen, so it applies to
this machine only. To change mods or settings later, turn the row off again,
or run `modsync dfu startup show`. DFU is meant to open the startup screen
when a key is held as it starts, but holding Shift didn't on the Steam
Frame.
Mods go in
`DaggerfallUnity_Data/StreamingAssets/Mods`. Use the Linux build of a mod
where one is offered.

To play the original Daggerfall in DOSBox, put
`MODSYNC_ORIGINAL_GAME=1 %command%` in its launch options under Properties,
or run `modsync dfu hook disable`. If Daggerfall Unity's folder is gone, Play
starts the original too.

If Daggerfall moves to another Steam library, run `modsync dfu install`
again. It only rewrites `MyDaggerfallPath`, and leaves mods, saves and
other settings alone. An install into another folder moves the Play
button with it. `modsync dfu status` shows where everything is, whether DFU
still points at Steam's copy, and what Play does.

### A Daggerfall Unity you installed yourself

To keep using a Daggerfall Unity you already have, choose "Use an existing
installation…" on its Home ("Use another installation…" once one is in
use), and pick the folder with `DaggerfallUnity.x86_64` in it. From a
terminal: `modsync dfu use <dir>`. It must be the Linux build, in a folder
you can write to.

- **Its data moves into its folder.** ModSync syncs saves and the load
  order from inside the install, so a DFU without `Portable.txt` gets one.
  Its settings, saves and mods' settings are copied first from
  `~/.config/unity3d/Daggerfall Workshop/Daggerfall Unity` into
  `PortableAppdata/`, and it uses the copies from then on. The originals
  stay where they are, and nothing already in `PortableAppdata/` is
  replaced. Each save is copied whole: one whose slot is taken by another
  save goes into a free slot. The app asks before doing this.
- **Its Daggerfall data is kept** if DFU accepts it, for example a GOG copy.
  Otherwise it's pointed at Steam's. With neither, DFU asks for the data on
  its startup screen.
- **Its version** comes from the build itself. The check under "Syncing
  Daggerfall Unity's mods" uses it.
- **It replaces the one in use, if any.** That one stays on disk as it is.
  Steam's Play button follows the new one, and so do mods and saves sync,
  straight away unless DFU is running: what the other machines have
  arrives, and nothing is deleted. Saves from
  both installs end up in the library, each kept apart.

### Syncing Daggerfall Unity's mods

`modsync sync share dfu-mods` syncs DFU's mods with every paired machine (see
"Pairing and the games' folders"). Each machine takes up the folder once DFU
is installed there, so mods dropped into one machine show up on the others.
The Syncthing folder is the DFU install. Its `.stignore` allows only these
paths:

- `DaggerfallUnity_Data/StreamingAssets/Mods` and the other `StreamingAssets`
  folders DFU ships with nothing but a readme: `Textures`, `Sound`, `Books`,
  `Movies`, `Presets`, `QuestPacks`, `SoundFonts` and `WorldData`.
- `PortableAppdata/Mods`, which holds the load order and on/off switches
  (`GameData/Mods.json`) and each mod's settings.
- `modsync-dfu-keybinds.txt`, a copy of the key bindings. DFU keeps two
  sets, Primary and Secondary, and both work at once, so keyboard and mouse
  on one and a controller on the other serve every machine (see "Controller
  bindings" below).
- `modsync-dfu-vault.json`, which records the DFU version the mods are for.
  `modsync dfu status` warns when this machine runs a different version.

The program, the files DFU ships itself (`Quests`, `Text`, `Tables` and the
like), `settings.ini` (resolution and other settings for the machine) and
saves stay on each machine.

If two machines change the load order, a mod's settings or the key bindings
before they sync,
Syncthing keeps the newer file and sets the other aside. The Sync page
counts them on the Daggerfall Unity mods row and the "changed on two
machines" tile; choosing either asks about each in turn, saying what
differs, and you keep the version in use or the other one. Close DFU before
using the other one. `modsync sync conflicts` lists the same files under
names like `dfu-mods:PortableAppdata/Mods/GameData/Mods.json`, and
`modsync sync conflicts keep current|other <name>` settles one. The version
not kept goes to `.modsync-conflicts` in the install.

A mod file itself (`.dfmod`) changed on two machines is settled
automatically. DFU loads every `.dfmod` it finds, so the other version could
load in place of the one in use. ModSync keeps the newer one, Syncthing's
choice, and moves the other to `.modsync-conflicts/set-aside` in the install.

If DFU moves to another folder, the synced files are copied from the old
install to the new one first, so mods that hadn't reached another machine
come along. Nothing already in the new folder is replaced, and the old
install is left alone.

Mods published per system work across Linux machines. A Windows build also
worked on Linux in testing: the Linux and Windows builds of Handpainted
Models differ only in their shaders, and both include the OpenGL shaders
DFU uses on Linux.

### Syncing Daggerfall Unity's saves

`modsync sync share dfu-saves` syncs saves, separately from mods, so a
machine can sync one without the other.

DFU numbers its saves per machine (`SAVE0`, `SAVE1`, and so on), each time
taking the first free number. Two machines that each made a save before
syncing can therefore both have a `SAVE7` holding different saves, or each
a QuickSave of the same character. Syncthing works one file at a time, so
syncing DFU's `Saves` folder directly would build one save out of two.

So the folder that syncs is a library ModSync keeps beside DFU's, at
`~/.local/share/modsync/dfu-saves`, or the Flatpak's data folder:

- Each version of each save is a folder of its own. Its name holds the
  save's time, the machine that made it, and that machine's count of
  changes, so no two are ever named alike. It's written once and never
  changed, so Syncthing never has two versions of one file to choose
  between. Its manifest lists its files, so a version still arriving is
  never used, and it's checked again as it goes into a slot.
- Beside each version is a small `.id` file holding its version vector (for
  each machine, how many changes to the save it takes in) and a digest of
  its files. These are kept for good, and which version wins is decided
  from them alone, so removing old versions' files never changes it. A
  version made after another takes in everything the other does, so a save
  you continued always replaces the one it came from, even when the clocks
  disagree. DFU's times are local time, so a different time zone or the end
  of summer time would otherwise let older progress win. Only saves made
  separately on two machines (each played on before they met) are decided by
  DFU's clock. The other one stays in the library, and once a machine has
  taken or kept the winner, what it saves next beats the other one too.
- Whenever DFU is closed, ModSync copies new and changed saves into the
  library. A local save whose files match a known version, even one whose
  files have since been removed, counts as that version, so nothing is
  published twice. ModSync then puts each save's winning version into a slot
  here. It replaces an older copy, in one step where the filesystem allows,
  or takes a free number for a save new here. The new files are copied and
  checked beside the slot first. What the slot is about to hold is written
  down before it changes, and its old contents are kept until that's done.
  So the next sync finishes or undoes one that was cut short, even if you
  played in between. A slot is never moved back to a version it already takes in,
  and until the winner's files have arrived its save stays as it is.
- The files of every version that could still win, and of the three newest
  others of each save, are kept.
- A save deleted in DFU is deleted on the other machines too, once no slot
  here still holds it (with two copies in two slots, once both are gone), unless one of them made it again separately, later by
  DFU's clock. Deletions are kept in the library for good, a few bytes each.
- One ModSync syncs a given Saves folder. If the Flatpak and a natively
  installed ModSync both have saves sync on for one install, the second
  says so and leaves the saves alone. Stopping saves sync in the first lets
  the second take over.

Play in Steam brings in the newest saves just before DFU starts, and stores
the new ones right after it exits. Each change another sync makes to DFU's
saves holds a lock the Play hook takes before starting DFU, so the hook
waits for the one change under way, which takes a moment. Only if a sync has
been stuck for ten minutes does the hook start DFU without it.
ModSync also syncs saves whenever it checks sync status. Saves made while
ModSync and its background service were both off travel the next time either
runs.

DFU warns by itself when a save needs mods this machine is missing. The
version check under "Syncing Daggerfall Unity's mods" covers DFU itself.

DFU only has an x86_64 build. On the Steam Frame it runs under FEX, as
described above, and plays well there, synced saves and mods included
(#110). DFU's developers don't support builds or setups from third parties,
so report problems with a ModSync-installed DFU to ModSync.

### Controller bindings

The Controller row on Daggerfall Unity's Home opens the controller layout
suggested in DFU's wiki
([Setting Up Controls](https://github.com/Interkarma/daggerfall-unity/wiki/Setting-Up-Controls)),
every button of it, grouped and printed as your controller prints them:
B casts a spell, RT swings the weapon, Start pauses, and holding LT reaches
more (LT + A recasts, LT + Y opens the inventory, and so on). The wiki's L2
and R2 are the bumpers. "Use this layout" sets it up (`modsync dfu
controller` from a terminal). Once it's set, the row reads Suggested and the
same sheet is a reference card, with "Set it up again" to put back buttons
changed in DFU. Controller buttons you bound yourself show as Your own, and
the sheet says the layout replaces them.

The layout also turns up the right stick's look speed
(`JoystickLookSensitivity` in `settings.ini`) from DFU's 1, about 120° a
second at full tilt, to 2.5. Only a speed still at DFU's default changes; to
tune it in the game, open Pause, Controls, Joystick. `settings.ini` never
syncs, so each machine raises its own once the layout reaches it.

They go on DFU's Secondary bindings, as the wiki suggests, so the keyboard
and mouse keep the Primary ones. Controller buttons bound anywhere before
are unbound, as DFU's own Controls screen does when you rebind one. The file
as it was is kept as `PortableAppdata/KeyBinds.modsync-backup.txt`. Close DFU
first: it would write its own bindings back.

With mods sync on, the bindings sync too, so every paired machine gets the
controller bindings and keeps the keyboard ones beside them. DFU reads
`PortableAppdata/KeyBinds.txt` when it starts and writes it back when it
quits, so a change arriving while it ran would be undone. That file
therefore never syncs as it is. Its copy, `modsync-dfu-keybinds.txt` at the
top of the install, does, and ModSync carries changes between the two only
while DFU is closed: when it checks sync status, before Play in ModSync,
and around Play in Steam. Bindings are compared by what they bind, so DFU
rewriting the file changes nothing. If they changed on two machines before
syncing, the synced copy stays in use and this machine's version waits
beside it as a conflict, described by the actions that differ and settled
like the load order's (above). The version kept reaches `KeyBinds.txt` at
once. The backup
stays on this machine. The names are those of an Xbox-layout controller, as
Steam Input presents any controller to a game it starts, the Deck's own
controls included. If Steam gives Daggerfall a keyboard-and-mouse layout,
pick a gamepad one in its controller settings. DFU's wiki also suggests the
Click weapon swing mode for controllers, on its startup screen.

## Other games

Skyrim Special Edition and Daggerfall each have their own path in ModSync.
Every other game goes through one path that is the same for all of them, in
Steam and in Heroic (GOG and Epic). ModSync finds the game in its store,
installs Mod Organizer 2 for it with MO2-LINT, opens MO2 or plays through it
in the game's own prefix, makes the store's Play button play through MO2,
sends the game's Nexus downloads to that MO2, and syncs its mods with paired
machines. Saves stay with the store. The game is still the store's launch, so
Steam Cloud, GOG and Epic sync them as they do without mods.

The games are the ones MO2-LINT can install MO2 for. `modsync games list
--all` prints them with their keys: Baldur's Gate 3, Cyberpunk 2077, Dragon
Age: Origins and 2, Enderal, Fallout 3, 4, New Vegas and London, Morrowind,
Oblivion, Skyrim Legendary Edition, Skyrim VR, Starfield, Subnautica, Valheim
and The Witcher 3 among them. ModSync's maintainers don't own most of them,
so a game other than Cyberpunk 2077 has only been tested as far as the notes
under "What has and hasn't been tested" say.

In the app, the game switcher (X) lists a game from this list when it has
mods somewhere:

- an MO2 instance here, installed by ModSync or MO2-LINT, or chosen with
  `use`;
- a copy of its mods kept here for your other machines (see "Keeping games
  not installed here");
- or a paired machine that syncs its mods, which the switcher names
  ("Modded on Steam Deck").

Every other game is under "Add a game…" at the bottom of the switcher. The
ones Steam or Heroic has installed come first, then the rest, each with
the stores that sell it. Choosing one shows its page, and it stays in the
switcher while the window is open, and the next time if Home was left on it.

The game's page has the same rows and actions for every game. For a game
that isn't installed here, it offers to install it in Steam (Heroic-only
games say to install them in Heroic). If a paired machine syncs the game's
mods, the sync row can keep a copy here for it. If a copy is kept, the page
says which machines it's for, how much it takes and which game version the
mods are set up for, and the sync row stops keeping it. Once the game and
MO2 are installed, the kept copy moves into the new instance when it's up
to date, so nothing downloads again (see "Keeping games not installed
here" for when it can). Installing MO2 from the page does that by itself.

```sh
modsync games                       # the games on this machine, and their MO2 instances
modsync games list --all            # every game ModSync knows, with its key
modsync games <key> status
modsync games <key> install [<dir>] # default ~/ModOrganizer2-<key>
modsync games <key> use <dir>       # an MO2 instance set up some other way
modsync games <key> open | play [--anyway]
modsync games <key> hook enable | disable | status
modsync sync share <key>-mo2        # sync its mods with every paired machine
```

1. Install the game in Steam or Heroic and launch it once, so the store makes
   its prefix.
2. `modsync games <key> install` installs MO2. For a Steam game, close Steam
   first, as for Skyrim, because MO2-LINT changes the game's settings in
   Steam and prepares the prefix with its bundled protontricks. MO2-LINT
   wants Proton 11.0 installed in Steam for that. Without it, ModSync gives
   MO2-LINT the Proton the game runs with instead. MO2-LINT remembers that
   Proton by Steam's name for it, which its own `mo2-lint update` may not
   find again (for Proton Experimental, whose folder is named differently).
   The update then keeps the Steam tool it made at install, which still
   works unless that Proton has moved to another library. For a Heroic game,
   ModSync applies MO2-LINT's prefix steps itself, as described under
   Cyberpunk 2077 below. An instance MO2-LINT installed earlier is found by
   itself.
3. `open` opens MO2 and `play` plays through it. With the mods syncing, both
   stop first while changes are still arriving or files were changed on two
   machines (see "Before playing"); `--anyway` starts it regardless.
4. `hook enable` makes the store's own Play button play through MO2.

### Which program Play runs

MO2 keeps a list of programs for each game (the drop-down beside its Run
button). Play runs the first one in that list that is in the game's folder
and still exists. MO2's game plugins list a script extender ahead of the
game, and the game ahead of its launcher, so Play starts the script extender
when one is installed. To make Play start something else, move it up in
MO2's list (Tools, then Executables). Before MO2 has saved a list, Play runs
the program MO2-LINT names for the game, through MO2.

### Steam's Play button

`hook enable` installs the same launch hook Skyrim uses, under the game's own
name in Steam's compatibility tools (`modsync_<appid>_proton`). Pressing Play
in Steam opens ModSync on the game's page, with "Cancel launch" under Play and
Open Mod Organizer 2, and counts down or waits as "When you press Play in
Steam" is set, the same as for Skyrim. The countdown waits while the page
asks for something first: Mod Organizer 2 to finish setting up or to look at,
or a game version the mods weren't made for. Changes still arriving, or files
changed on two machines, are asked about once it ends (see "Before
playing"). Set to play right away, `modsync launch hub` hands MO2's Play
straight back with no window, unless syncing has something to ask: then the
window opens and says why. Either
way Steam runs MO2's launch as the game's own, so Steam tracks the session
and syncs Steam Cloud saves when it ends. Before MO2 is installed for the
game, Play starts the game as Steam had it, with no window. Steam only reads the
setting while it starts, so with Steam running the change waits until Steam
closes, as it does for Skyrim.

While the hook is on and Steam is running, ModSync's own Play and Open Mod
Organizer 2 go through Steam too. ModSync leaves a note
(`modsync:play` or `modsync:open`) and asks Steam to launch the game, and the
hub takes the note. With the hook off, ModSync starts MO2 itself with the
game's Proton and prefix, and Steam Cloud does not sync around that session.

If MO2's launch can't be worked out (the prefix is gone, say), the game starts
as Steam had it and a notification says why. With no MO2 instance for the
game, the hook does nothing. `MODSYNC_ORIGINAL_GAME=1 %command%` in the game's
launch options skips the hook.

MO2-LINT's install adds a tool of its own to Steam ("MO2 <game>"), which
opens MO2 from Steam's Play once it's chosen under Properties, then
Compatibility. With ModSync's hook on there's no need to choose it. If it is
chosen, the app shows Steam's Play button as "Opens MO2".

### Heroic's Play button

The hook is the wrapper described under Cyberpunk 2077 below, for any GOG or
Epic game. Close Heroic before turning it on or off. The wrapper can't ask
ModSync anything, so Play pressed in Heroic doesn't check for changes still
arriving. Play in ModSync does, before it hands the launch to Heroic.

### Syncing a game's mods

Each game has one synced folder, `<key>-mo2` (Cyberpunk's is `cp2077-mo2`,
from before). It follows the same rules as Skyrim's vault: `mods`,
`profiles`, `downloads`, `overwrite` and `categories.dat` sync, and the MO2
program, `ModOrganizer.ini` and `nexusApiKey` never do. Logs stay out. Only
an instance handed to ModSync with `install` or `use` syncs. A paired machine
takes the folder up once it has an instance for the game with no mods in it.

The machine that starts syncing records the game's version
(`modsync-game-version.json`) when MO2-LINT names the game's own program. For
a game where it names a launcher, ModSync records nothing, since a launcher's
version says nothing about the game. A machine with another version gets a
note in `status`, `open` and `play`, and nothing else happens.

### What a game can need beyond the list

Two kinds of special case exist, and Cyberpunk 2077 uses both.

A fact about the game goes in `QUIRKS` in `modsync/games.py`. `dll_overrides`
names DLLs that Wine must load from the game's folder ahead of its own, for
mod loaders that arrive as a proxy DLL (BepInEx's `winhttp.dll`, Cyber Engine
Tweaks' `version.dll`). Every launch sets them in `WINEDLLOVERRIDES`, also
through Steam's and Heroic's hooks. `play_exes` and `play_argument` pick
which of MO2's programs Play runs when MO2's order isn't enough.

Something to do goes in a subclass of `ManagedGame`
(`modsync/mo2games/__init__.py`), named in `_special()`. Cyberpunk's adds the
RootBuilder plugin after the install, and keeps extra files out of the sync.

### What has and hasn't been tested

Cyberpunk 2077 from GOG runs on this path on a desktop, as it did before the
path was shared. Starfield from Steam was installed this way on a desktop
(CachyOS, native Steam, Proton Experimental, no Proton 11.0). MO2 opened in
Starfield's prefix and recognised the game, and with the hook on, ModSync's
Open Mod Organizer 2 went through Steam's own launch and ended with it.
Nobody has yet played a game other than Skyrim and Cyberpunk through this
path, installed for an Epic game, or tried it on a Steam Deck or Steam Frame. The ARM64
fix for MO2 (`modsync mo2 usvfs`) only knows Skyrim's instance so far.

One known gap is Epic's login arguments. Heroic passes an Epic game its login
tokens as arguments to the game's program, and Heroic's Play hook runs MO2 in
place of that program, so they don't reach the game. A game that checks them
may refuse to start through the hook. MO2-LINT's "Launch Mod Organizer"
option in Heroic saves those arguments into MO2 first, so opening MO2 that
way and playing from it is the way around.

## Cyberpunk 2077

Cyberpunk 2077 is one of the games above, with a few things of its own. Its
commands are also `modsync cyberpunk …`, the same as `modsync games
cyberpunk2077 …`. The rest of this section describes it from GOG through
Heroic, which is how it has been tested.

ModSync sets up Cyberpunk 2077 from GOG, installed with the
[Heroic Games Launcher](https://heroicgameslauncher.com/), with Mod
Organizer 2. In the app, choose Cyberpunk 2077 in the game switcher beside
the ModSync name (or press X; before it has mods, it's under "Add a game…"),
and Home shows all of it: installing MO2,
Play and Open Mod Organizer 2, Heroic's Play button, and mods sync. The
commands below do the same from a terminal. ModSync reads Heroic's own
settings (native or the Flatpak) for the game's folder, prefix and Proton,
and runs Mod Organizer 2 the way Heroic runs the game: `umu-run` with
Heroic's prefix and Proton.

1. Install Cyberpunk 2077 in Heroic and launch it once, so Heroic creates
   its prefix.
2. `modsync cyberpunk install` installs MO2 into
   `~/ModOrganizer2-cyberpunk2077` (or the folder given). MO2-LINT installs
   MO2 and adds "Launch Mod Organizer" to the game's launch options in
   Heroic. ModSync then applies MO2-LINT's prefix steps itself through
   `umu-run winetricks`, installs Microsoft's VC++ runtime into the prefix
   when it's missing or old, and adds the
   [RootBuilder](https://github.com/Kezyma/ModOrganizer-Plugins) plugin.
   If a step after MO2-LINT's fails, run the same command again: it finishes
   setting up the MO2 that's already there, which also repairs an instance.
   An instance installed with MO2-LINT earlier is found by itself;
   `modsync cyberpunk use <dir>` picks another.
3. `modsync cyberpunk open` opens MO2, and `modsync cyberpunk play` plays
   through it. Play uses MO2's Cyberpunk executable, which deploys REDmod
   and skips REDlauncher.
4. `modsync cyberpunk hook enable` makes Heroic's own Play button on the
   game play through MO2, also from a Heroic shortcut in Steam. Close Heroic
   first. `modsync cyberpunk hook disable` takes it out again.

While the hook is on, Play and Open Mod Organizer 2, in the app or as
`modsync cyberpunk play` and `open`, go through Heroic too. ModSync leaves a
note beside the hook's script (`modsync:play` or `modsync:open`) and asks
Heroic to launch the game, as its Play button would. The hook takes the
note and plays or opens MO2, whichever of the game's launch options Heroic
runs. The session is then Heroic's, so Heroic syncs GOG cloud saves before
and after it and counts the playtime. With the hook off, ModSync starts MO2
itself with Heroic's prefix and Proton, and Heroic does neither. While MO2
is already open, or still starting for an earlier launch, Play says so
rather than asking Heroic again, since Heroic ignores a second launch of a
running game.

Heroic has no compatibility tools to stand in for, as the Steam launch hook
does, but each game's settings take *wrappers*: programs Heroic runs ahead
of the game's command line. The hook is one, put first in the game's
wrapper list (`GamesConfig/1423049311.json` in Heroic's config folder). It
keeps the command Heroic uses to run the game (`umu-run` with its Proton and
prefix, and any wrappers after it) and runs MO2 in place of the game's
program, so the game stays Heroic's launch: Heroic tracks it and syncs GOG
cloud saves when it exits. MO2-LINT's "Launch Mod Organizer" option in
Heroic opens MO2 instead of playing. Setting `MODSYNC_ORIGINAL_GAME=1` under
the game's environment variables in Heroic starts the game as before.
Heroic's Play never opens ModSync's window, so it doesn't count down
whatever "When you press Play in Steam" is set to: the hook can't reach
ModSync from inside Heroic's Flatpak (see below).

The game's program is the first `.exe` inside the game's folder in the
command line; a launch without one runs as it was. MO2's executable for the
game is read from MO2's settings on every launch (the one with `-modded`,
which deploys REDmod), so renaming it in MO2 needs nothing from ModSync.

Heroic's Flatpak, the usual one on a Steam Deck, can't read the home folder
or start programs outside its sandbox. So the hook's script lives in Heroic's
config folder with the MO2 instance and the game's folder written in, and
ModSync rewrites it when they change, and when the app or the background
service starts. When the instance is outside the folders Heroic's Flatpak
can see (`~/Games/Heroic`, `/run/media`, `/mnt` and a few more), turning the
hook on, or choosing another instance, gives Heroic access to that one
folder with `flatpak override --user --filesystem=<instance>
com.heroicgameslauncher.hgl`; restart Heroic after that. Turning the hook
off leaves that access in place.

5. `modsync sync share cp2077-mo2` syncs the instance's mods with every
   paired machine. A paired machine takes it up once it has an instance of
   its own from `modsync cyberpunk install` or `use` with no mods installed
   yet. One that has mods of its own waits: running `modsync sync share
   cp2077-mo2` there too merges the two, which leaves both machines' mods
   and a conflict copy of each profile both changed. An MO2 instance ModSync
   only found (one MO2-LINT installed) is played but never synced.

### Syncing Cyberpunk's mods

The `cp2077-mo2` folder follows the same rules as Skyrim's vault: `mods`,
`profiles`, `downloads`, `overwrite` and `categories.dat` sync, and the MO2
program, `ModOrganizer.ini` (it holds this machine's paths) and
`nexusApiKey` never do. What playing leaves in `overwrite` stays out too:
the game caches REDmod's deploy copies there (`r6/cache`), vkd3d's shader
cache, the crash reporter's files, every `.log`, and the databases CET mods
keep while the game runs (`*.sqlite3`). RootBuilder lives in
MO2's `plugins` folder, which each machine's install sets up.

Saves don't sync: the game syncs its saves across GOG and Steam itself.

The machine that starts syncing records the game version the mods are for
(`modsync-cp2077-vault.json`), as the patch and the exact build:
`Cyberpunk2077.exe` calls itself 2.5 in its ProductVersion, but its build is
3.0.88.46235. Two machines that each started syncing before they met keep
both records. When the game here is another build than any of them, `modsync cyberpunk
status`, `open` and `play` say so. Nothing else happens: whether to install
another GOG build (in Heroic, under the game's settings) is up to you.

Cyber Engine Tweaks and RED4ext load through `version.dll` and `winmm.dll`
in the game's `bin/x64` folder, which Wine ignores unless told otherwise, so
every launch sets `WINEDLLOVERRIDES="winmm,version=n,b"` (MO2-LINT's
Cyberpunk guide asks for the same). Install them in MO2 as usual: MO2's
Cyberpunk plugin puts their DLLs in a `root` folder, and RootBuilder copies
those into the game folder when the game starts and takes them out again
when it exits. If the game is killed rather than closed, they stay until
the next Play.

Why ModSync does the prefix steps instead of MO2-LINT: on GOG, MO2-LINT
7.0.3 runs winetricks with whatever `wine` is on the PATH, which on a
desktop is a system Wine that upgrades the Proton prefix (and stops at a
Wine Mono dialog), and on a Steam Deck is nothing. ModSync gives MO2-LINT
stand-ins that make those steps fail at once and leave the prefix alone.

## Nexus downloads

Nexus Mods' "Mod Manager Download" buttons open `nxm://` links, and each link
names its game (`nxm://skyrimspecialedition/mods/…`, `nxm://cyberpunk2077/mods/…`).
MO2-LINT registers its own handler for them, which doesn't work with
ModSync's Play hooks. With MO2 closed, it starts MO2 by launching the game
from Steam or Heroic, and the hook turns that launch into playing. For
Cyberpunk it also looks for a running MO2 under a `Z:` path, but umu maps the
home folder to `X:`, so it never finds one. Turning either hook on therefore
also makes ModSync the handler (`modsync nxm enable` does only that).
ModSync takes Skyrim Special Edition's links once it has an MO2 instance for
it, and Cyberpunk 2077's once the game is in Heroic with an instance. Links
for other games go on to the handler from before, unchanged.

A link reaches MO2 in one of three ways:

- When MO2 is open, or running the game, ModSync runs a second
  `ModOrganizer.exe` with the link in the same prefix. It passes the link to
  the first MO2 and exits. Proton's `runinprefix` verb runs it, because the
  default verb would wait for MO2 to exit.
- When MO2 is closed and the game's Play hook is on, ModSync leaves the link
  where the hook finds it and has the store launch the game, as Play does.
  The hook opens MO2 with the link instead of playing, so the store still
  tracks the session. Skyrim goes through Steam (`steam://rungameid/489830`)
  when Steam is running: ModSync's window doesn't open and nothing counts
  down, unless MO2 can't be opened, and then the window says why. Cyberpunk
  goes through Heroic. The hook only takes a link left in the last three
  minutes. Another link clicked while MO2 is still starting for a download
  (or, for Cyberpunk, for ModSync's Play) waits for it and then goes to it
  directly. So does a Skyrim link clicked while Steam is already launching
  the game for something else, such as Play with ModSync's window waiting
  on a choice: Steam would ignore another launch. A notification says it's
  waiting, for up to five minutes, for MO2 to open.
- Otherwise MO2 opens with the link the way Open Mod Organizer 2 opens it.
  For Skyrim that includes Steam being closed: the game starts Steam itself
  if you then play from MO2.

While mods are still being copied from another machine, a download doesn't
open MO2, just as Open Mod Organizer 2 doesn't.

If a link fails, ModSync shows a desktop notification, because no terminal is
open to show the error. `modsync nxm status` shows the handler; `modsync nxm disable`
gives the links back to the one from before. Installing or updating MO2-LINT
makes its handler the default again, and ModSync takes the links back the
next time the app or the background service starts. A handler you chose
yourself since is left alone. The handler is a desktop entry,
`modsync-nxm-handler.desktop` in `$XDG_DATA_HOME/applications` (usually
`~/.local/share/applications`).

## Background service

By default ModSync only acts while the app or `modsync serve` is running.
"Run in background" installs a `systemd --user` service that starts at login.
Without the app window it applies a queued Steam pin or launch-hook switch the
moment Steam exits, notices when Steam updates the game, keeps a vault
syncing if one exists, and takes a restore point of the MO2 profiles every
five minutes when they changed and MO2 and the games are closed (see
"Restore points"). If the service initially shares the app's process, it
starts a replacement on its next poll after the app closes, and transfers
resume. To stay light on a Steam Deck, it wakes every 30 seconds, or every
5 while a Steam change waits or a copy is under way. In between, Syncthing
wakes it only when a machine asks to pair or offers a folder. Syncthing does
the syncing itself, at low priority. Both machines still need to be awake
and connected, unless a third
one keeps the games for them (see "Keeping games not installed here").

While a game runs and no ModSync window is open, the service pauses
ModSync's folders in Syncthing and does nothing else until the game has
closed. It checks every 30 seconds, with one `ps` on the host. A game is:

- anything Steam launched, native or Proton, including a non-Steam shortcut;
- a Windows program that Heroic's launch of a game started (an installer or
  another Wine program on its own doesn't count, nor Wine services left
  behind after a game);
- Mod Organizer 2 under Wine, however it started;
- Daggerfall Unity started on its own.

An open window, including the countdown before Steam's Play starts the
game, keeps syncing so changes can arrive before you play. Each window holds
a shared lock on `window.lock` in ModSync's data folder, which the service
checks. The paused folders are listed in `state.json` (`paused_for_play`), so
opening ModSync, or the service starting again, resumes them if the service
stopped mid-game. A folder you paused yourself stays paused. Nothing pauses
during a copy from another machine. This changes `state.json` to version 4, so
an older ModSync sharing the setup stops instead of dropping that list.

While the service is on, a desktop session shows a ModSync icon in the system
tray (`modsync tray`), so it isn't forgotten. Its tooltip and menu say what
the service is doing, and the menu opens ModSync or turns the service off.
"Run in background" adds an autostart entry for it
(`~/.config/autostart/io.github.skjiisa.ModSync.Tray.desktop`) and shows it
straight away; turning the service off removes the entry, and a running icon
quits. A service installed before the icon existed adds the entry once when it
starts; delete the file to do without the icon, and it stays deleted. The icon
reads `state.json` only when it changes and never talks to Syncthing. Gaming
Mode has no tray, so it doesn't appear there.

Under Settings, "Run in background" shows whether the service is running,
inactive, failed or off. Open the ModSync Steam shortcut to check it in
Gaming Mode. Choosing it again while it is on stops and removes the service
without deleting mods. An open app can keep syncing.

## Logs and bug reports

Every way ModSync runs (GUI, CLI, `serve`, a Steam launch) logs to
`~/.local/state/modsync/modsync.log`. Set `MODSYNC_LOG_LEVEL=DEBUG` for more.
The launch hook logs to `~/.local/state/modsync/launch-hook.log`.

For a bug report, `modsync diagnostics` or "Copy diagnostics" under Settings
bundles the doctor report with the last 200 lines of both logs, with
pairing codes, API keys, Nexus download keys and device ids redacted.
