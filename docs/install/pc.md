# Installing the PC port

[Back to the README](../../README.md)

The PC port plays Heavenfall Beta on Windows (and Linux through Proton) with no emulator: the game runs on your computer itself. The Heavenfall Beta Installer sets it up. For an emulator, see [the Windows program](windows.md) instead.

## What you need

1. Your own decrypted copy of the **European or American** Monster Hunter 4 Ultimate (a `.3ds`, `.cci` or `.cxi` file) and of its **1.1 update** (a `.cia` file, or the update installed in the emulator), both of the same region. It is the game's only update; some programs show it as version 1.1.0 (European) or 1.3.0 (American). Monster Hunter 4G is not supported by the port.
2. Optionally, your own decrypted copy of Monster Hunter XX (Japanese): Layered Gear then has its looks too.
3. An internet connection: the installer downloads the port from https://github.com/popzol/Heavenfall-Ports-recomp/releases/latest.
4. Free space for the port and the code it makes at its first start, and for a copy of the game next to it, unless the port is on the same disk as your game files and you choose **Link** (the game then uses almost none).

## Installing

1. Open the Heavenfall Beta Installer (see [the Windows program](windows.md)) and, at the top, choose **PC port**.
2. On the Install page, choose the folder to install the port in: a new or empty folder (the installer downloads the port there), or the folder of a port you already have (the one with `MH4UHeavenfallPC.exe`).
3. The installer looks for the game and its update by itself; if it cannot find them, it asks you to pick each file. It says what is wrong with a file that does not fit, and refuses a game and an update of different regions. When it finds both the European and the American game with their updates, the **Game version** buttons let you choose which one the port plays: it starts on the region of the save you played last in your emulators, and keeps your choice.
4. Choose how they go into the port's folder: **Link** (no extra space; only when the port is on the same disk as your files) or **Copy** (separate files; the installer shows the space they take). Choosing the other one later and installing again changes them.
5. Choose the options the port has: Single Screen Mode and HUD size, Layered Gear, the Jukebox and the others. Options that belong to the emulator, such as Aspect Ratio, are not shown: the port has its own window.
6. Press **Install**. The installer downloads the port when the folder has none, puts the game in the `MH4U` folder inside it, makes the mod and shows the progress. Then start `MH4UHeavenfallPC.exe`.

## The HD pack and your save

- If you have an HD texture pack, the installer links it into the port (or copies it when it is on another disk) together with Heavenfall's own HD pictures, which the port itself keeps up to date each time it updates the mod. A pack for the game you chose comes first; without one, the other region's pack is used, and the installer says which one it takes.
- The installer can bring an emulator's save into the port. It lists every save with hunters your emulators have, of the American or the European game (the port takes either into the game it plays), the last played first, and you choose which one. It only reads the emulator's save and never changes it. The port itself also has Import, Export and Undo the import.
- The switch to copy your save is off every time the installer opens. If the port already has a save, the installer asks before replacing it (the port keeps the old one in its save_backups folder first). Close the port before installing: the installer will not change it while it runs.

## Updating

The port updates itself and the mod when it starts. The installer never updates a port that is already installed: press **Install** again only to change the options or to repair it.

## Good to know

- The game files in the port's folder are your own copy: keep them to yourself and never share them.
- The port keeps its saves apart from the emulator's.
