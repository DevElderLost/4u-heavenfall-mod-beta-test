# Installing on Android

[Back to the README](../../README.md)

There are two ways to play on Android:

- **The Heavenfall app**: the game runs on the phone itself, with no emulator. European or American game.
- **Azahar**: you make the mod in your browser with the web installer and play it in the emulator. European or American game, or Monster Hunter 4G 1.2 (Rev 1) (Japanese).

## The Heavenfall app

Heavenfall for Android sets the mod up, keeps it up to date and starts the game. Nothing of the game is in the app: it makes the mod from your own copy of the game and builds the game's code on your phone. It is a modified version of [4u-native](https://github.com/khorne-hub/4u-native) by khorne-hub.

### What you need

1. A 64-bit phone with Android 9 or later.
2. Your own decrypted copy of the **European or American** Monster Hunter 4 Ultimate (a `.3ds`, `.cci` or `.cxi` file) and of its **1.1 update** (a `.cia` file), both of the same region, on the phone. It is the game's only update; some programs show it as version 1.1.0 (European) or 1.3.0 (American).
3. Optionally, your own decrypted copy of Monster Hunter XX (Japanese): Layered Gear then has its looks too.

### Installing

1. Download `Heavenfall-android.apk` from https://github.com/popzol/Heavenfall-Ports-recomp/releases/latest and install it.
2. Open the app and follow its guide: let it read files, and choose the folder that holds your game files. The app checks each file and says what is wrong with it.
3. Press **Install**. The app downloads the mod's files, makes the mod and builds the game's code. Building is the long part: about 40 minutes on a mid-range phone, longer on a modest one. Keep the phone plugged in. You can use other apps meanwhile, but don't close Heavenfall from the recent apps: some phones stop it then. A notification shows the progress. A later update with new code rebuilds only what changed, in a few minutes.
4. Press **Play**.

If the phone stops the build, it goes on by itself the next time you open the app; if you cancel, **Resume** goes on from where it stopped. Before it starts, the app says so if the phone has too little free space or memory.

### Updating

When a new version is out, the button says **Update to** it. One press updates the app, the mod and, only when the mod's code changed, the part of the game's code that changed. Before it starts, Home says what the update costs (its download, how long its build takes); **Skip this update** keeps what you have until a newer one comes out.

### Good to know

- **Options** (on Home, or the gear in the game) has a **Heavenfall** page with the installer's choices: Single Screen Mode, HUD size (100 to 50 %), Layered Gear with Unlock by rank and the Rare Materials Exchange, Other and quality of life with the Jukebox, MH XX's songs and Skip the prologue, and the Cheats. A choice that depends on one turned off is greyed. All but Single Screen Mode and the HUD size change at the game's next start; those two need another version of the mod, which Home sets up with **Apply your Heavenfall options** (a few minutes). Its **Mod Settings** page has the rows of the game's own Mod Settings (START menu, third page), such as the Radial Menu, Better Camera, the camera distance and the damage numbers: they show the last character played, and a change is for every character, the one in play at once and the others when they load; only the rows changed there change. The Radial Menu's Edit Slots stays in the game.
- The app's own settings that Heavenfall also has (HUD size, damage numbers, field of view and others) are greyed and say where Heavenfall sets them; the frame rate, bloom and 3D are the app's. **Options > Controls > Camera** picks who turns the camera: **Port's** (the default: a finger dragged on the screen, the right stick and the gyro turn it at once; the right stick still aims the Radial Menu while you hold L, and moves in menus) or **Game's** (they are the game's C-stick, so Better Camera and the camera speed work, whatever the game's Circle Pad Pro option says). Lock-On with L + Up works with Single Screen Mode off too.
- A controller (Bluetooth too) works: Options > Controls > Controller pairs and maps it, and the touch controls hide while it is connected.
- The game's code built on your phone and the mod's folder hold the game: keep them to yourself and never share them.
- The app is its own install, with its own save: it shares nothing with Azahar.
- Choosing a game folder of the other region (European instead of American, or the reverse) makes the mod again and brings your save to that game, after keeping a copy of both. If both games already have hunters, nothing is moved and the app says so: Import save brings one into the other.
- Everything else (controls, graphics, bringing a save in or out) is in the app's settings, as in 4u-native.

## Azahar and the web installer

### What you need

1. Azahar for Android.
2. Your own decrypted copy of Monster Hunter 4 Ultimate (European or American), or Monster Hunter 4G 1.2 (Rev 1) (Japanese), played in English with Klark231's translation, which the mod brings by itself, or in Japanese, on your device, and optionally Monster Hunter XX (Japanese).
3. A recent version of Chrome or Firefox.

### The web installer

**https://popzol.github.io/4u-heavenfall-mod-beta/** makes the same mod as the program, in your browser, with nothing to install. Your game is never uploaded: everything happens on your device.

1. Open the page and choose your game file. With Monster Hunter 4G, pick its language in the row that appears. Optionally, also choose your copy of Monster Hunter XX: Layered Gear then has its looks too, and the mod takes longer to make.
2. Change the options if you want, press **Make the mod** and keep the page open until it finishes.
3. Download the zip and extract it. Inside is a folder named `0004000000126100` (European game), `0004000000126300` (American game) or `000400000011D700` (Monster Hunter 4G).
4. Move that folder into `load/mods/` inside Azahar's user folder. It must end up as `load/mods/<that folder>/romfs`, for example `load/mods/0004000000126100/romfs`. The page shows the steps for your device.
5. Choose the **Single Screen** layout in Azahar and open the game.

## A game that is still encrypted

If your game file is not decrypted, choose your key file in the page's **Choose keys** button: `aes_keys.txt` (the one Azahar uses) or `3dskeys.txt`, and `seeddb.bin` as well if the game needs it (you can pick several files at once). The page reads them on your device, never uploads them, and decrypts the game as it reads it; the file itself is not modified. The keys are not part of this project and are never included. If the key file lacks a key the game needs, the page names it.

This works for `.3ds`, `.cci`, `.cxi`, `.app`, `.cia` and Azahar's `.z3ds` forms. Decrypting happens in the browser's Python, at about 1 MB/s, so making the mod takes longer than with a decrypted game.

## Updating or removing the mod

- **To uninstall:** delete the mod's folder from `load/mods/`. To play Monster Hunter 4 Ultimate without the mod this is all it takes: your hunters are already in MH4U's save, and what only Heavenfall Beta has comes back when you make the mod again ([details](../back_to_mh4u.md)).
- **To update or change your options:** delete that folder too, then make the mod again and move in the new folder: old files left behind would still be loaded.

With an HD texture pack, the game's own pictures keep their HD look; the mod's own marks (the weapon tree's marks, the item wheel, the item stars, the target hint, the damage numbers) show at normal resolution, since the web installer cannot add HD pictures for them. If your pack was made for the game's update, the page's optional **HD texture pack** step makes the mod's letters from your pack's picture of them; put the file it gives you where it says. In the Heavenfall app such a pack needs nothing, and the app gives the mod's own marks their HD pictures by itself.

Problems? See [questions and problems](../faq.md).
