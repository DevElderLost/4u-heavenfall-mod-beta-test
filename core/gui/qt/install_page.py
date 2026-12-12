"""The Install page: pick the two game files, see where the mod goes and what is there, install / update / remove it.

Install is the mod without the randomizer (presets "install": the player's own options from the Options page, the new
monsters always). The pieces other pages reuse live here: `Discovery` and `Jobs` (the seams tests inject),
`resolve_request`, `confirm_request`, `InstallJob` (one run in a worker, reported on signals) and `ProgressPanel`.
"""

from __future__ import annotations

import dataclasses
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from core.app.edition import edition
from core.install import find_games
from core.install.targets import mods_folder_for
from core.gui.i18n import T
from core.gui.strings import REGIONS, describe_problem
from core.gui.qt import jobs
from core.gui.qt.page import Page
from core.gui.qt.state import AppState
from core.gui.qt.translate import translator
from core.gui.qt.option_widgets import tip_html
from core.gui.qt.widgets import PathField, Segments, StepCard, SwitchRow, muted, tooltip
from core.gui.qt.worker import ProgressDriver, Reporter, Task

TITLE = T("Instalar", "Install")

# ---- texts ----------------------------------------------------------------------------------------------------------

# The page's steps: a short line under each title, the rest in its tooltip
T_FILES = T("Juego", "Game")
T_FILES_HELP = T("Monster Hunter 4 Ultimate, europeo o americano, o 4G 1.2 (Rev 1), ya descifrado. Solo se lee.",
                 "Monster Hunter 4 Ultimate, European or American, or 4G 1.2 (Rev 1), already decrypted. Only read.")
T_FILES_MORE = T("Vale el .3ds, el .cia o los comprimidos de Azahar. El juego no se modifica, y el mod se instala para "
                 "su región.",
                 "A .3ds, a .cia or Azahar's compressed files will do. The game is never changed, and the mod is "
                 "installed for its region.")
T_MH4G = T("Monster Hunter 4G 1.2 (Rev 1)", "Monster Hunter 4G 1.2 (Rev 1)")
T_MH4G_LANGUAGE = T("Idioma del juego", "Game language")
T_MH4G_LANGUAGE_HELP = T("Monster Hunter 4G está en japonés. En inglés lleva la traducción de Klark231.",
                         "Monster Hunter 4G is in Japanese. In English it carries Klark231's translation.")
MH4G_LANGUAGES = {"eng": T("Inglés (traducción de Klark231)", "English (Klark231's translation)"),
                  "jpn": T("Japonés (日本語)", "Japanese (日本語)")}
T_XX_HELP = T("Hace falta con monstruos de otros juegos o con los modelos extra (página Opciones).",
              "Needed with the extra monsters or the extra models (Options page).")
T_XX_HELP_MORE = T("La versión japonesa de Monster Hunter XX, ya descifrada.",
                   "The Japanese version of Monster Hunter XX, already decrypted.")
T_XX_OPTIONAL = T("Opcional: añade al equipo superpuesto los aspectos de sus armas y armaduras.",
                  "Optional: adds the looks of its weapons and armor to Layered Gear.")
T_XX_OPTIONAL_MORE = T("Con él, el Wyporio canjea también los materiales raros nuevos que esos aspectos piden. Sin él, "
                       "solo los de Monster Hunter 4 Ultimate. La versión japonesa, ya descifrada.",
                       "With it, the Wyporium also trades the new rare materials those looks ask for. Without it, only "
                       "Monster Hunter 4 Ultimate's. The Japanese version, already decrypted.")
T_MH4U = T("Monster Hunter 4 Ultimate", "Monster Hunter 4 Ultimate")
T_MHXX = T("Monster Hunter XX (japonés)", "Monster Hunter XX (Japanese)")
T_CHOOSE = T("Elegir…", "Choose…")
T_NOT_CHOSEN = T("Sin elegir", "Not chosen")
T_CHECKING = T("Comprobando…", "Checking…")
T_OK = T("✓ Correcto", "✓ Valid")
T_BAD = T("✗ {problem}", "✗ {problem}")
T_OK_REGION = T("✓ Correcto · {region}", "✓ Valid · {region}")

# Where a game file was found (find_games.Candidate.source) and the other files found
T_SEARCHING = T("Buscando tus juegos…", "Looking for your games…")
T_FOUND = {
    find_games.EMULATOR_FOLDER: T("Encontrado en la lista de juegos de {place}.", "Found in {place}'s game list."),
    find_games.EMULATOR_INSTALLED: T("Encontrado entre los juegos instalados de {place}.",
                                     "Found among the games installed in {place}."),
    find_games.USER_FOLDER: T("Encontrado en tu carpeta {place}.", "Found in your {place} folder."),
}
T_OTHERS = T("Otros archivos encontrados", "Other files found")

# Why Install is disabled (one sentence per cause, shown beside the button)
T_WHY_NO_MH4U = T("Falta el archivo de Monster Hunter 4 Ultimate.", "The Monster Hunter 4 Ultimate file is missing.")
T_WHY_BAD_MH4U = T("El archivo de Monster Hunter 4 Ultimate no sirve (mira el motivo arriba).",
                   "The Monster Hunter 4 Ultimate file cannot be used (see the reason above).")
T_WHY_NO_MHXX = T("Falta el archivo de Monster Hunter XX (tus opciones lo necesitan).",
                  "The Monster Hunter XX file is missing (your options need it).")
T_WHY_BAD_MHXX = T("El archivo de Monster Hunter XX no sirve (mira el motivo arriba).",
                   "The Monster Hunter XX file cannot be used (see the reason above).")
T_WHY_CHECKING = T("Comprobando los archivos del juego…", "Checking the game files…")
T_WHY_NO_EMU = T("No hay un emulador donde instalar: elige su carpeta.",
                 "There is no emulator to install into: choose its folder.")
T_WHY_NO_SD = T("Elige primero la tarjeta SD de la 3DS.", "Choose the 3DS SD card first.")

T_DEST = T("Destino", "Destination")
T_EMU_FOLDER = T("Elegir carpeta…", "Choose folder…")
T_NO_EMU = T("No se encontró ningún emulador (Azahar, Citra, Lime3DS). Elige su carpeta.",
             "No emulator found (Azahar, Citra, Lime3DS). Choose its folder.")
T_SD = T("Tarjeta SD de la 3DS", "3DS SD card")
T_SD_PLACEHOLDER = T("— elige una tarjeta —", "— choose a card —")
T_SD_HELP = T("Se copia a la carpeta luma de la tarjeta (Luma3DS).", "Copied to the card's luma folder (Luma3DS).")
T_FTP = T("Exportar para FTP…", "Export for FTP…")
T_FTP_TITLE = T("Sin sacar la tarjeta (FTP)", "Without removing the card (FTP)")
T_FTP_HELP = T(
    "1. Exporta y copia mh4u_luma.pack a la raíz de la tarjeta.\n"
    "2. Copia 3ds/mh4u_installer.3dsx a la carpeta /3ds/.\n"
    "3. Ejecuta el instalador desde el Homebrew Launcher.\n"
    "En Luma activa «Enable game patching» (mantén SELECT al encender).",
    "1. Export, then copy mh4u_luma.pack to the card's root.\n"
    "2. Copy 3ds/mh4u_installer.3dsx to the /3ds/ folder.\n"
    "3. Run the installer from the Homebrew Launcher.\n"
    "In Luma enable \"Enable game patching\" (hold SELECT when powering on).")

T_INSTALL = T("Instalar", "Install")
T_UPDATE = T("Actualizar", "Update")
T_UNINSTALL = T("Desinstalar", "Uninstall")
T_LOG = T("Registro", "Log")

T_ASK_RANDOM = T(
    "Ahí hay un juego randomizado (semilla {seed}). Si sigues, se sustituye por la instalación normal. ¿Continuar?",
    "A randomized game is installed there (seed {seed}). Continuing replaces it with the normal install. Continue?")
T_ASK_UNKNOWN = T("Esa carpeta tiene archivos de otro mod. ¿Borrarlos e instalar?",
                  "That folder holds another mod's files. Delete them and install?")
T_ASK_UNKNOWN_MORE = T("No son de este instalador. Si sigues, se borra todo lo que hay en ella, sin copia.",
                       "They are not from this installer. Continuing deletes everything in it, with no backup.")
T_ASK_UNINSTALL = T(f"Se quitará {edition().name} de esa carpeta. ¿Continuar?",
                    f"{edition().name} will be removed from that folder. Continue?")
T_REMOVE_FOR_NOW = T(f"Quitar {edition().name} por ahora", f"Remove {edition().name} for now")
T_ASK_REMOVE = T(f"¿Quitar {edition().name} por ahora para jugar a MH4U sin el mod con tus mismos cazadores?",
                 f"Remove {edition().name} for now, to play MH4U without the mod with the same hunters?")
T_ASK_REMOVE_MORE = T(
    f"Lo que solo tiene {edition().name} (equipo superpuesto comprado, materiales nuevos, ajustes, gramola) se guarda "
    "en una carpeta. Al instalarlo otra vez, vuelve solo.",
    f"What only {edition().name} has (Layered Gear bought, new materials, settings, the Jukebox) is kept in a folder. "
    "Installing it again brings it back.")
T_ASK_TITLE = T("Confirmar", "Confirm")

T_DONE_EMU = T("Listo. Reinicia la emulación para jugar.", "Done. Restart the emulation to play.")
T_DONE_SD = T(
    "Listo. Pon la tarjeta en la 3DS y activa «Enable game patching» en Luma (mantén SELECT al encender).",
    "Done. Put the card in the 3DS and enable \"Enable game patching\" in Luma (hold SELECT when powering on).")
T_DONE_EXPORT = T("Exportado en {folder}. Sigue los 3 pasos de arriba.",
                  "Exported to {folder}. Follow the 3 steps above.")
T_DONE_REMOVED = T("Desinstalado.", "Uninstalled.")
T_DONE_KEPT = T(
    f"Quitado. Los datos de {edition().name} están guardados en {{folder}}; al instalarlo otra vez vuelven solos. Ya "
    "puedes jugar a MH4U sin el mod: reinicia la emulación.",
    f"Removed. {edition().name}'s data is kept in {{folder}}; installing it again brings it back. You can play MH4U "
    "without the mod now: restart the emulation.")
T_DONE_KEPT_NOTHING = T(
    f"Quitado. Esa partida no tenía datos de {edition().name} que guardar. Reinicia la emulación.",
    f"Removed. That save held no {edition().name} data to keep. Restart the emulation.")
T_FAILED = T("No se pudo completar: {reason}", "Could not finish: {reason}")
T_NO_TARGET = T("Elige primero dónde instalar.", "Choose where to install first.")
T_FILES_FIRST = T("Elige primero los archivos del juego en la página Instalar.",
                  "Choose the game files on the Install page first.")

T_STATE_EMPTY = T("Vacío: no hay nada instalado.", "Empty: nothing is installed.")
T_STATE_OURS = T(f"{edition().name} instalado ({{kind}}{{seed}}).",
                 f"{edition().name} installed ({{kind}}{{seed}}).")
T_KIND_INSTALL = T("instalación normal", "normal install")
T_KIND_RANDOMIZER = T("randomizer", "randomizer")
T_STATE_UNKNOWN = T("Hay archivos de otro mod. Se pedirá confirmación antes de reemplazarlos.",
                    "There are files from another mod. You will be asked before they are replaced.")

# The PC port target (install/pc_port.py). The texts that name the game say its region, the one
# chosen (InstallPage._pc_region): `by_region` makes one T for each, with the adjective in Spanish's two genders
# ({m} juego, {f} actualización) and English's ({en}).
_REGION_WORDS = {"eur": ("europeo", "europea", "European"), "usa": ("americano", "americana", "American")}


def by_region(es: str, en: str) -> dict[str, T]:
    return {region: T(es.format(m=m, f=f), en.format(en=name)) for region, (m, f, name) in _REGION_WORDS.items()}


T_PC_STEP = T("Port de PC", "PC port")
T_PC_HELP = T("Una carpeta nueva o vacía (ahí se descarga el port) o la del port que ya tienes.",
              "A new or empty folder (the port is downloaded there) or the one of the port you have.")
T_PC_HELP_MORE = by_region(
    "Ahí se pone tu Monster Hunter 4 Ultimate {m} con su actualización 1.1, el programa del port hace el mod y, si "
    "quieres, se usan tu pack HD y tu partida. Después el port se actualiza solo al abrirlo.",
    "Your {en} Monster Hunter 4 Ultimate and its 1.1 update are put there, the port's program makes the mod and, if "
    "you want, your HD pack and your save are used. After that the port updates itself when it opens.")
T_PC_REGION = T("Versión del juego", "Game version")
T_PC_REGION_NAMES = {region: T(m.capitalize(), name) for region, (m, _, name) in _REGION_WORDS.items()}
T_PC_NEW = T("✓ El port de PC se descargará e instalará en esta carpeta.",
             "✓ The PC port will be downloaded and installed in this folder.")
T_PC_FOLDER = T("Carpeta del port", "Port folder")
T_PC_GAME = by_region("Monster Hunter 4 Ultimate {m}", "{en} Monster Hunter 4 Ultimate")
T_PC_UPDATE = by_region("Actualización 1.1 {f}", "{en} 1.1 update")
T_PC_UPDATE_MORE = {
    "usa": T("Algunos programas la llaman 1.3.0.", "Some programs call it 1.3.0."),
    "eur": T("Algunos programas la llaman 1.1.0.", "Some programs call it 1.1.0.")}
T_PC_FILES_HELP = by_region(
    "El port juega con el juego {m} y su actualización 1.1, los dos descifrados. Solo se leen.",
    "The port plays the {en} game and its 1.1 update, both decrypted. They are only read.")
T_PC_FILES_MORE = T("Valen .3ds, .cci, .cxi o .cia, o los juegos instalados en Azahar y Citra.",
                    "A .3ds, .cci, .cxi or .cia will do, or the games installed in Azahar and Citra.")
T_PC_EXTRAS = T("Extras", "Extras")
T_PC_EXTRAS_HELP = T("Las opciones de la página Opciones (las que tiene el port) se escriben al instalar.",
                     "The Options page's options (the ones the port has) are written when you install.")
T_PC_HD = T("Usar mi pack de texturas HD", "Use my HD texture pack")
T_PC_HD_NONE = T("No hay uno del juego europeo ni del americano en tus emuladores.",
                 "There is none of the European or the American game in your emulators.")
T_PC_FILES = T("Archivos del juego en el port", "Game files in the port")
T_PC_LINK = T("Enlazar", "Link")
T_PC_LINK_DETAIL = T("No ocupan espacio de más. Solo se puede con el port en el mismo disco que tus archivos.",
                     "No extra space. Only possible with the port on the same disk as your files.")
T_PC_LINK_NEVER = T("Enlazar no se puede: el port está en otro disco que tus archivos.",
                    "Linking is not possible: the port is on another disk than your files.")
T_PC_COPY = T("Copiar ({size})", "Copy ({size})")
T_PC_COPY_DETAIL = T("Ocupan {size} más: son archivos aparte de los tuyos.",
                     "They take {size} more: files apart from yours.")
T_GB = T("unos {n} GB", "about {n} GB")
T_MB = T("unos {n} MB", "about {n} MB")
T_PC_SAVE = T("Copiar mi partida al port", "Copy my save into the port")
T_PC_SAVE_NOTE = T("La del emulador no se toca. Si el port ya tiene una, se pregunta antes.",
                   "The emulator's is not touched. If the port has one already, you are asked first.")
T_PC_SAVE_ITEM = T("{place}, {game} — jugada el {date}", "{place}, {game} — played on {date}")
T_PC_SAVE_ITEM_SD = T("{place} (carpeta {folder}), {game} — jugada el {date}",
                      "{place} (folder {folder}), {game} — played on {date}")
T_PC_SAVE_USA = T("juego americano", "American game")
T_PC_SAVE_EUR = T("juego europeo", "European game")
T_PC_ASK_SAVE = T("El port ya tiene una partida. ¿Sustituirla por la de {place}?",
                  "The port already has a save. Replace it with {place}'s?")
T_PC_ASK_SAVE_MORE = T(
    "Antes, el programa del port guarda la suya en su carpeta de copias (save_backups, en {folder}). Si respondes que "
    "no, se instala sin tocar la partida del port.",
    "Before that, the port's program keeps its own in its backups folder (save_backups, in {folder}). If you answer "
    "no, the install goes ahead without touching the port's save.")
T_PC_SAVE_NONE = T("No hay una partida con cazadores en tus emuladores.",
                   "There is no save with hunters in your emulators.")
T_PC_INSTALLED = T("El port ya tiene el mod: instalar de nuevo solo cambia sus opciones. El mod se actualiza solo.",
                   "The port has the mod already: installing again only changes its options. The mod updates itself.")
T_WHY_NO_PORT = T("Elige la carpeta del port de PC.", "Choose the PC port's folder.")
T_WHY_BAD_PORT = T("La carpeta del port no sirve (mira el motivo arriba).",
                   "The port's folder cannot be used (see the reason above).")
T_WHY_NO_PC_GAME = by_region("Falta el Monster Hunter 4 Ultimate {m}.",
                              "The {en} Monster Hunter 4 Ultimate is missing.")
T_WHY_BAD_PC_GAME = by_region("El juego {m} no sirve (mira el motivo arriba).",
                              "The {en} game cannot be used (see the reason above).")
T_WHY_NO_PC_UPDATE = by_region("Falta la actualización 1.1 {f}.", "The {en} 1.1 update is missing.")
T_WHY_BAD_PC_UPDATE = T("La actualización no sirve (mira el motivo arriba).",
                        "The update cannot be used (see the reason above).")
T_WHY_PC_MIXED = T("El juego y la actualización son de regiones distintas (mira el motivo arriba).",
                   "The game and the update are of different regions (see the reason above).")
T_DONE_PC = T("Listo. Abre MH4UHeavenfallPC.exe en la carpeta del port.",
              "Done. Open MH4UHeavenfallPC.exe in the port's folder.")
PC_STAGE_NAMES = {
    "start": T("Comprobando…", "Checking…"),
    "download": T("Descargando el port de PC…", "Downloading the PC port…"),
    "rom": T("Preparando los archivos del juego…", "Preparing the game files…"),
    "quests": T("Haciendo el mod…", "Making the mod…"),
    "write": T("Texturas HD…", "HD textures…"),
    "install": T("Copiando tu partida…", "Copying your save…"),
}

STAGE_NAMES = {
    "start": T("Preparando…", "Preparing…"),
    "rom": T("Leyendo el juego…", "Reading the game…"),
    "quests": T("Preparando misiones…", "Preparing quests…"),
    "write": T("Escribiendo archivos…", "Writing files…"),
    "equipment": T("Equipo…", "Equipment…"),
    "install": T("Copiando…", "Copying…"),
    "done": T("Listo", "Done"),
}

# ---- seams ----------------------------------------------------------------------------------------------------------


@dataclass
class Discovery:
    """What is found on this machine; tests pass their own."""

    emulator_targets: Callable[[], list] | None = None
    sd_cards: Callable[[], list] | None = None
    game_finder: Callable[[], find_games.Found] | None = None
    pc_game_finder: Callable[[], find_games.Found] | None = None     # the same with the 1.1 updates

    def emulators(self) -> list:
        if self.emulator_targets is not None:
            return list(self.emulator_targets())
        from core.install.targets import emulator_targets
        return emulator_targets()

    def cards(self) -> list:
        if self.sd_cards is not None:
            return list(self.sd_cards())
        from core.install.targets import sd_cards
        return sd_cards()

    def games(self, stop: threading.Event | None = None) -> find_games.Found:
        """The game files found in the emulators and the player's folders (a worker's job: it reads disks)."""
        if self.game_finder is not None:
            return self.game_finder()
        if self.emulator_targets is None:
            from core.install.targets import forget_portable
            forget_portable()               # a new search looks for portable emulators again, off the window's thread
        return find_games.find(emulators=self.emulators(), stop=stop)

    def pc_games(self, stop: threading.Event | None = None) -> find_games.Found:
        """`games`, with the European and American updates too (the PC port target)."""
        if self.pc_game_finder is not None:
            return self.pc_game_finder()
        if self.emulator_targets is None:
            from core.install.targets import forget_portable
            forget_portable()
        return find_games.find(emulators=self.emulators(), stop=stop, updates=True)

    def pc_scan(self) -> PcScan:
        """The emulators' HD packs of either game (their pictures not counted yet) and every save of either game in
        every emulator, the last played first: quick, a few folders read."""
        from core.install import pc_port
        packs, saves = [], []
        for target in self.emulators():
            packs += [PcPack(target.name, title, found) for title in pc_port.PACK_TITLES
                      if (found := pc_port.emulator_pack(target.base, title))]
            saves += [(target.name, found) for found in pc_port.emulator_saves(target.base)]
        times = {found: pc_port.save_time(found) for _, found in saves}
        saves.sort(key=lambda save: times[save[1]], reverse=True)
        return PcScan(packs, saves, pc_port.default_region(found for _, found in saves[:1]), times)

    @staticmethod
    def pc_count(scan: PcScan, stop: threading.Event | None = None) -> PcScan:
        """`scan` with its packs' pictures counted: slow for a whole pack (tens of thousands of files), a worker's job
        (B516); `stop` ends it when the window closes (B605)."""
        from core.install import pc_port
        return replace(scan, packs=[replace(pack, pictures=pc_port.pack_pictures(pack.folder, stop))
                                    for pack in scan.packs])

    @staticmethod
    def pc_choice(scan: PcScan, region: str | None = None) -> tuple[tuple[str, Path] | None, list[tuple[str, Path]]]:
        """(emulator's name, folder) of the HD pack the port takes: the game of `region`'s (None: the region of the save
        played last, else the American), else the other region's game's; of that game's, the one with the most pictures
        (while they are not counted, the first), and of equal ones the newest emulator's (None: none; `emulators()`
        lists them newest first), and the saves (the player chooses which one is copied)."""
        from core.install import pc_port
        titles_in_order = pc_port.pack_titles(region or scan.last_region or "")
        packs = [((rank, -(pack.pictures or 0)), pack.emulator, pack.folder)
                 for pack in scan.packs for rank, title in enumerate(titles_in_order) if pack.title == title]
        pack = min(packs, key=lambda found: found[0], default=None)           # min keeps the first of equal ones
        return (pack[1], pack[2]) if pack else None, scan.saves

    def pc_sources(self, region: str | None = None) -> tuple[tuple[str, Path] | None, list[tuple[str, Path]]]:
        """`pc_choice` of a whole look at the emulators, pictures counted (all at once: not for the window's thread)."""
        return self.pc_choice(self.pc_count(self.pc_scan()), region)


@dataclass(frozen=True)
class PcPack:
    """An emulator's HD pack of one game: `pictures` None until counted (`Discovery.pc_count`)."""
    emulator: str
    title: str
    folder: Path
    pictures: int | None = None


@dataclass(frozen=True)
class PcScan:
    """What `Discovery.pc_scan` read: the packs (emulators newest first), the saves (last played first) and the
    region of the save played last (None: no save)."""
    packs: list[PcPack]
    saves: list[tuple[str, Path]]
    last_region: str | None = None
    times: dict[Path, float] = dataclasses.field(default_factory=dict)     # when each save was last written


@dataclass
class Failure:
    problems: list[str]


@dataclass
class ExportOutcome:
    pack: Path
    app: Path | None
    folder: Path


class Jobs:
    """The work run in workers (heavy imports inside); tests subclass it to record or replace calls."""

    def check(self, rom: Path | None, xx: Path | None = None, need_xx: bool = False) -> list[str]:
        from core.install.build import check_inputs
        return check_inputs(rom, xx_rom=xx, need_xx=need_xx)

    def install(self, request: jobs.InstallRequest, report: Reporter):
        return jobs.run_install(request, report)

    def pc_region(self, path: Path) -> str | None:
        """The region ("eur" or "usa") of the file chosen as the port's game or update, None when it is neither."""
        from core.install import pc_port
        return pc_port.file_region(path)

    def pc_check(self, which: str, path: Path) -> list[str]:
        """What is wrong with the file chosen as the port's game ("pc_game") or update ("pc_update"), of either
        region."""
        from core.install import pc_port
        return pc_port.game_problems(path) if which == "pc_game" else pc_port.update_problems(path)

    def install_pc(self, request, report: Reporter):
        from core.install import pc_port
        return pc_port.install(request, report)

    def uninstall(self, request: jobs.InstallRequest, report: Reporter):
        return jobs.run_uninstall(request, report)

    def remove_for_now(self, request: jobs.InstallRequest, report: Reporter):
        return jobs.run_remove_for_now(request, report)

    def export(self, request: jobs.InstallRequest, dest: Path, report: Reporter) -> ExportOutcome:
        from core.install.build import build
        from core.install.console import export_ftp
        result = build(request.rom, request.settings, console=True, kind=request.kind,
                       progress=report.progress, stage=report.stage, xx_rom=request.xx_rom)
        code = result.checksum.code if result.checksum else ""
        report.stage("install")
        pack, app = export_ftp(result.output_dir, dest, request.kind, result.seed, code,
                               request.settings.for_console().to_dict())
        jobs.discard_build(request, result.output_dir)
        report.stage("done")
        return ExportOutcome(pack, app, Path(dest))


# ---- file and message boxes (module functions so tests can answer them) ----------------------------------------------

def _file_filter() -> str:
    from core.game.executable.containers import EXTENSIONS
    return "3DS (" + " ".join("*" + suffix for suffix in EXTENSIONS) + ");;*"


FILE_FILTER = _file_filter()


def choose_file(parent: QWidget, title: str) -> str:
    path, _ = QFileDialog.getOpenFileName(parent, title, "", FILE_FILTER)
    return path


def choose_folder(parent: QWidget, title: str) -> str:
    return QFileDialog.getExistingDirectory(parent, title)


def ask(parent: QWidget, text: str, more: str = "") -> bool:
    """A yes / no question: `text` short, `more` (its explanation) under it in the box's smaller text."""
    box = QMessageBox(QMessageBox.Icon.Question, translator.text(T_ASK_TITLE), text,
                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, parent)
    box.setDefaultButton(QMessageBox.StandardButton.No)
    if more:
        box.setInformativeText(more)
    return box.exec() == QMessageBox.StandardButton.Yes


# ---- requests -------------------------------------------------------------------------------------------------------

def rom_title(state: AppState) -> str:
    """The mod folder's title for the MH4U file chosen (European when it cannot be read yet)."""
    from core.game.executable import titles
    found = titles.mod_title_of_file(state.rom_path) if state.rom_path else None
    return found or titles.mod_title(titles.EUR)


def resolve_target(state: AppState, discovery: Discovery) -> Path | None:
    """Where the mod goes now: the SD card chosen (3DS), or the emulator's mod folder of the game's region ("auto":
    the newest emulator found)."""
    try:
        return jobs.request_from_state(state, None, "install", emulators=discovery.emulators).target
    except jobs.NoTarget:
        return None


def resolve_request(state: AppState, discovery: Discovery, kind: str = "install") -> jobs.InstallRequest:
    """The request for the player's current choices (raises jobs.NoTarget)."""
    from core.app.presets import install_settings
    return jobs.request_from_state(state, state.run_settings(install_settings(state.personal, state.debug)), kind,
                                   emulators=discovery.emulators)


def confirm_request(parent: QWidget, request: jobs.InstallRequest) -> jobs.InstallRequest | None:
    """Ask before replacing what is not a plain install of this program; None when the player declines."""
    from core.install.deploy import State
    state = jobs.target_state(request)
    if state is State.UNKNOWN:
        if not ask(parent, translator.text(T_ASK_UNKNOWN), translator.text(T_ASK_UNKNOWN_MORE)):
            return None
        return dataclasses.replace(request, replace_unknown=True)
    if state is State.OURS:
        marker = jobs.installed_marker(request) or {}
        if marker.get("kind") == "randomizer":
            if not ask(parent, T_ASK_RANDOM.format(translator.language, seed=marker.get("seed", ""))):
                return None
    return request


def describe_target(request: jobs.InstallRequest, language: str) -> str:
    """What is in the install folder, as a sentence."""
    from core.install.deploy import State
    state = jobs.target_state(request)
    if state is State.EMPTY:
        return T_STATE_EMPTY(language)
    if state is State.UNKNOWN:
        return T_STATE_UNKNOWN(language)
    marker = jobs.installed_marker(request) or {}
    kind = (T_KIND_RANDOMIZER if marker.get("kind") == "randomizer" else T_KIND_INSTALL)(language)
    seed = f", {marker['seed']}" if marker.get("seed") else ""
    code = f" {marker['checksum']}" if marker.get("checksum") else ""
    return T_STATE_OURS.format(language, kind=kind, seed=seed + code)


def same_path(a: str | Path, b: str | Path) -> bool:
    """`a` and `b` name the same file (as the file system compares them: case on Windows, ..)."""
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def file_region(path: str) -> T | None:
    """The region (Europe / America) of a game file the mod knows, for the label beside its picker."""
    from core.game.executable import titles
    kind = titles.file_kind(path)
    if kind == (titles.MH4U, titles.JPN):
        return T_MH4G
    return REGIONS[kind[1]] if kind else None


def describe_failure(failure: Failure | str, language: str) -> str:
    if isinstance(failure, Failure):
        return "; ".join(describe_problem(problem, language) for problem in failure.problems)
    return describe_problem(failure, language)


# ---- one run ---------------------------------------------------------------------------------------------------------

class InstallJob(QObject):
    """Install, update, uninstall or export, one at a time (the AppState's busy claim). `finished(ok, payload)`:
    the outcome, or a `Failure` / the error's last line."""

    stage = Signal(str)
    progress = Signal(int, int)
    finished = Signal(bool, object)

    def __init__(self, state: AppState, runner: Jobs | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self.state = state
        self.runner = runner or Jobs()
        self._task: Task | None = None
        self.log: list[str] = []

    def start(self, action: str, request: jobs.InstallRequest, dest: Path | None = None) -> bool:
        if not self.state.claim():
            return False
        self.log = []
        runner = self.runner

        def work(report: Reporter):
            from core.game.executable.rebase import RebaseError
            from core.game.executable.versions import UnsupportedVersion
            from core.install.build import InputsError
            from core.install.deploy import ForeignContent, UnsafeTarget
            from core.install.pc_port import PcPortError
            try:
                if action == "pc_install":
                    return runner.install_pc(request, report)
                if action == "uninstall":
                    return runner.uninstall(request, report)
                if action == "remove":
                    return runner.remove_for_now(request, report)
                if action == "export":
                    return runner.export(request, dest, report)
                return runner.install(request, report)
            except InputsError as error:
                return Failure(error.problems)
            except (ForeignContent, UnsafeTarget, UnsupportedVersion, RebaseError, jobs.SavesNotMoved,
                    jobs.StillRunning, jobs.SaveNotFound, PcPortError) as error:
                return Failure([str(error)])    # an unknown game version: INSTALL_ERRORS says it in his language

        self._task = Task(work, self)
        self._task.stage.connect(self._on_stage)
        self._task.progress.connect(self.progress)
        self._task.done.connect(self._on_done)
        self._task.failed.connect(self._on_failed)
        self._task.start()
        return True

    def wait(self, msecs: int = 10_000) -> bool:
        return self._task.wait(msecs) if self._task else True

    def _on_stage(self, name: str) -> None:
        self.log.append(name)
        self.stage.emit(name)

    def _on_done(self, outcome) -> None:
        self.state.release()
        self.finished.emit(not isinstance(outcome, Failure), outcome)

    def _on_failed(self, text: str) -> None:
        self.state.release()
        self.log.append(text)
        lines = [line for line in text.strip().splitlines() if line.strip()]
        self.finished.emit(False, lines[-1] if lines else text)


# ---- widgets ---------------------------------------------------------------------------------------------------------

def card(title: T | None = None) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 14, 18, 14)
    layout.setSpacing(8)
    if title is not None:
        heading = QLabel()
        heading.setProperty("role", "subtitle")
        translator.bind(heading, heading.setText, title)
        layout.addWidget(heading)
    return frame, layout


def label(text: T | Callable[[str], str], role: str | None = None) -> QLabel:
    widget = QLabel()
    widget.setWordWrap(True)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if role:
        widget.setProperty("role", role)
    translator.bind(widget, widget.setText, text)
    return widget


def fitting(combo: QComboBox) -> QComboBox:
    """`combo` as wide as its row lets it, however long its items (a folder's path): its longest item set its least
    width and widened the whole page past the window (B513). Its open list still shows every item whole. (The size
    policy, not the combo's own size adjustment, which builds each list's view up front: the window's start counts
    its widgets.)"""
    combo.setSizePolicy(QSizePolicy.Policy.Ignored, combo.sizePolicy().verticalPolicy())
    combo.setMinimumWidth(160)
    return combo


def button(text: T, role: str | None = None) -> QPushButton:
    widget = QPushButton()
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if role:
        widget.setProperty("role", role)
    translator.bind(widget, widget.setText, text)
    return widget


class ProgressPanel(QWidget):
    """A progress bar, the stage text and (optionally) a collapsible log; driven by an `InstallJob`'s signals."""

    def __init__(self, with_log: bool = True, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        layout.addWidget(self.bar)
        self.driver = ProgressDriver(self.bar, parent=self)
        self.stage_name = ""
        self.stage_labels: dict[str, T] = {}        # a run's own words for its stages (the PC port's), over STAGE_NAMES
        self.stage_label = QLabel()
        self.stage_label.setProperty("role", "muted")
        layout.addWidget(self.stage_label)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.message)
        self._message_text: Callable[[str], str] = lambda _lang: ""
        self.log_toggle = button(T_LOG)
        self.log_toggle.setCheckable(True)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(140)
        self.log_view.setVisible(False)
        self.log_toggle.toggled.connect(self.log_view.setVisible)
        self.with_log = with_log
        if with_log:
            layout.addWidget(self.log_toggle, 0, Qt.AlignmentFlag.AlignLeft)
            layout.addWidget(self.log_view)
        else:
            self.log_toggle.hide()
        self.reset()
        self.bar.hide()                     # nothing has run yet: no empty bar, no empty log (shown by `begin`)
        self.log_toggle.hide()
        translator.bind(self, lambda _s: self._show_stage(), lambda lang: lang)

    def reset(self) -> None:
        self.bar.setValue(0)
        self.stage_name = ""
        self._message_text = lambda _lang: ""
        self.log_view.clear()
        self._show_stage()
        self.message.setText("")

    def begin(self) -> None:
        self.reset()
        self.bar.show()
        self.log_toggle.setVisible(self.with_log)
        self.driver.start()

    def on_stage(self, name: str) -> None:
        self.stage_name = name
        self.driver.push_stage(name)
        self.log_view.appendPlainText(name)
        self._show_stage()

    def on_progress(self, done: int, total: int) -> None:
        self.driver.set_fraction(done, total)

    def show_message(self, text: Callable[[str], str], error: bool = False) -> None:
        self._message_text = text
        self.message.setProperty("role", "error" if error else "muted")
        self.message.setStyleSheet("color: #d9534f;" if error else "")
        self.message.setText(text(translator.language))

    def stop(self) -> None:
        self.driver.timer.stop()
        self.bar.setValue(0)

    def _show_stage(self) -> None:
        name = self.stage_labels.get(self.stage_name) or STAGE_NAMES.get(self.stage_name)
        self.stage_label.setText(name(translator.language) if name else self.stage_name)
        self.message.setText(self._message_text(translator.language))


class InstallPage(Page):
    title = TITLE

    def __init__(self, state: AppState, finder: Discovery | None = None, runner: Jobs | None = None):
        super().__init__()
        self.state = state
        self.finder = finder or Discovery()
        self.runner = runner or Jobs()
        self.job = InstallJob(state, self.runner, self)
        self._tasks: list[Task] = []
        self._check_serial = 0
        self._problems: dict[str, list[str] | None] = {"rom": None, "xx": [], "pc_game": None, "pc_update": None}
        #                                                                      (None: not checked yet)
        self._pc_checked: dict[str, tuple[str, int]] = {}   # the PC port's files: (path, serial) of the last check
        self._pc_file_regions: dict[str, tuple[str, str | None]] = {}   # their regions, as the last check read them
        self._pc_all: dict[str, list[find_games.Candidate]] = {"pc_game": [], "pc_update": []}   # every region's
        self._pc_searched = False
        self._pc_pack: tuple[str, Path] | None = None       # the emulator's HD pack the port can take
        self._pc_saves: list[tuple[str, Path]] = []         # the emulators' saves it can take, the last played first
        self._pc_scan: PcScan | None = None                 # the emulators' packs and saves, read once (B516)
        self._pc_save_chosen: Path | None = None            # the one the player picked (None: the first)
        self._status_updaters: list[Callable[[], None]] = []
        self._targets: list = []
        self._action, self._request, self._dest = "install", None, None
        self._found: dict[str, list[find_games.Candidate]] = {"rom": [], "xx": [], "pc_game": [], "pc_update": []}
        self._rows: dict[str, QWidget] = {}         # each picker's widgets (the XX one shows only when needed)
        self._row_titles: dict[str, QLabel] = {}
        self._found_labels: dict[str, QLabel] = {}
        self._found_combos: dict[str, QComboBox] = {}
        self._searching = False
        self._stop_search = threading.Event()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        root.addWidget(scroll)
        body = QWidget()
        body.setObjectName("page")
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(14)
        heading = label(TITLE, "title")
        layout.addWidget(heading)

        self._build_files(layout)
        self._build_destination(layout)
        self._build_run(layout)
        layout.addStretch(1)

        self.job.stage.connect(self.progress.on_stage)
        self.job.progress.connect(self.progress.on_progress)
        self.job.finished.connect(self._finished)
        state.changed.connect(self._state_changed)
        self.refresh()
        self._validate()
        self._find_games()

    # -- construction: one card per step: 1 the game, 2 where it goes (the emulator,
    # the SD card or the PC port's folder), 3 the PC port's extras
    def _build_files(self, layout: QVBoxLayout) -> None:
        self.files_card = StepCard(1, T_FILES)
        box = self.files_card.box
        self.files_help = self.files_card.help
        self.pc_region_row = QWidget()              # "Game version: European | American", only with both games found
        region = QVBoxLayout(self.pc_region_row)
        region.setContentsMargins(0, 0, 0, 0)
        region.setSpacing(6)
        self.pc_region_label = label(T_PC_REGION)
        self.pc_region_choice = Segments()
        self.pc_region_choice.picked.connect(self._pc_region_picked)
        region.addWidget(self.pc_region_label)
        region.addWidget(self.pc_region_choice)
        box.addWidget(self.pc_region_row)
        self.rom_edit, self.rom_status = self._file_row(box, T_MH4U, "rom")
        self.pc_game_edit, self.pc_game_status = self._file_row(
            box, lambda language: T_PC_GAME[self._pc_region()](language), "pc_game")
        self.pc_update_edit, self.pc_update_status = self._file_row(
            box, lambda language: T_PC_UPDATE[self._pc_region()](language), "pc_update")
        self.pc_game_title, self.pc_update_title = self._row_titles["pc_game"], self._row_titles["pc_update"]
        tooltip(self.pc_update_title, lambda language: T_PC_UPDATE_MORE[self._pc_region()](language))
        for which in ("pc_game", "pc_update"):          # the PC port's: shown by set_target
            self._rows[which].hide()
        self.pc_region_row.hide()
        self._build_mh4g_language(box)
        self.xx_edit, self.xx_status = self._file_row(box, T_MHXX, "xx")
        xx_optional = edition().xx_optional
        self.xx_help = muted(T_XX_OPTIONAL if xx_optional else T_XX_HELP)
        tooltip(self.xx_help, T_XX_OPTIONAL_MORE if xx_optional else T_XX_HELP_MORE)
        self._rows["xx"].layout().insertWidget(1, self.xx_help)        # under MH XX's title
        self._status_updaters.append(self._show_files_help)
        layout.addWidget(self.files_card)

    def _files_help_text(self, language: str) -> str:
        """The Game card's line: the port's (naming the region of its game) or the emulator's."""
        return (T_PC_FILES_HELP[self._pc_region()] if self.platform == "pc_port" else T_FILES_HELP)(language)

    def _show_files_help(self) -> None:
        language = translator.language
        more = (T_PC_FILES_MORE if self.platform == "pc_port" else T_FILES_MORE)(language)
        self.files_card.set_help(self._files_help_text(language), more)

    def _file_row(self, box: QVBoxLayout, title: T | Callable[[str], str], which: str) -> tuple[PathField, QLabel]:
        """A game file's row: its title, the file (its name, then its folder) and Choose, one line with its state and
        where the search found it, and the list of the other files found when there are some."""
        holder = QWidget()                            # the picker's widgets together, to show or hide them
        inner = QVBoxLayout(holder)
        inner.setContentsMargins(0, 4, 0, 0)
        inner.setSpacing(6)
        heading = label(title)
        inner.addWidget(heading)
        self._row_titles[which] = heading
        row = QHBoxLayout()
        row.setSpacing(8)
        edit = PathField(T_NOT_CHOSEN)
        pick = button(T_CHOOSE)
        pick.clicked.connect(lambda: self._pick_file(which, title))
        row.addWidget(edit, 1)
        row.addWidget(pick, 0, Qt.AlignmentFlag.AlignVCenter)
        inner.addLayout(row)
        line = QHBoxLayout()                          # "✓ Valid · Europe" and where it was found, on one line
        line.setSpacing(10)
        status = label(lambda _lang: "")
        found = label(lambda _lang: "", "muted")
        line.addWidget(status, 0, Qt.AlignmentFlag.AlignTop)
        line.addWidget(found, 1, Qt.AlignmentFlag.AlignTop)
        inner.addLayout(line)
        others = fitting(QComboBox())                 # the other files it found, when there are some
        translator.bind(others, others.setPlaceholderText, T_OTHERS)
        others.activated.connect(lambda index: self._other_picked(which, index))
        others.hide()
        inner.addWidget(others)
        box.addWidget(holder)
        self._rows[which] = holder
        self._found_labels[which], self._found_combos[which] = found, others
        self._status_updaters.append(lambda: self._show_file_status(which, status))
        self._status_updaters.append(lambda: self._show_found(which))
        return edit, status

    def _build_mh4g_language(self, box: QVBoxLayout) -> None:
        """MH4G's language (Settings.mh4g_language): shown only while the chosen game is Monster Hunter 4G."""
        holder = QWidget()
        inner = QVBoxLayout(holder)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(6)
        inner.addWidget(label(T_MH4G_LANGUAGE))
        self.mh4g_language_combo = QComboBox()
        for _ in MH4G_LANGUAGES:
            self.mh4g_language_combo.addItem("")
        self.mh4g_language_combo.activated.connect(self._mh4g_language_picked)
        inner.addWidget(self.mh4g_language_combo)
        inner.addWidget(label(T_MH4G_LANGUAGE_HELP, "muted"))
        box.addWidget(holder)
        self._mh4g_row = holder
        self._show_mh4g_language()

    def _show_mh4g_language(self) -> None:
        combo = self.mh4g_language_combo
        for index, text in enumerate(MH4G_LANGUAGES.values()):
            combo.setItemText(index, text(translator.language))
        combo.setCurrentIndex(list(MH4G_LANGUAGES).index(self.state.mh4g_language))
        self._mh4g_row.setVisible(self.state.is_mh4g and self.platform != "pc_port")

    def _mh4g_language_picked(self, index: int) -> None:
        self.state.mh4g_language = list(MH4G_LANGUAGES)[index]

    @property
    def wants_xx(self) -> bool:
        """The player's options need MH XX (a ported monster, the models pack): its file is asked for and checked."""
        return self.state.needs_xx

    @property
    def shows_xx(self) -> bool:
        """MH XX's picker is shown: needed, or offered for what it adds (`State.offers_xx`)."""
        return self.wants_xx or self.state.offers_xx

    @property
    def uses_xx(self) -> bool:
        """MH XX's file is checked and used: needed, or offered and chosen."""
        return self.wants_xx or (self.state.offers_xx and bool(self.state.xx_rom_path))

    def _build_destination(self, layout: QVBoxLayout) -> None:
        self.dest_card = StepCard(2, T_DEST)
        box = self.dest_card.box
        self.dest_stack = QStackedWidget()
        # emulator
        emulator = QWidget()
        e_box = QVBoxLayout(emulator)
        e_box.setContentsMargins(0, 0, 0, 0)
        e_box.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.emulator_combo = fitting(QComboBox())
        self.emulator_combo.activated.connect(self._emulator_picked)
        self.emulator_pick = button(T_EMU_FOLDER)
        self.emulator_pick.clicked.connect(self._pick_emulator_folder)
        row.addWidget(self.emulator_combo, 1)
        row.addWidget(self.emulator_pick)
        e_box.addLayout(row)
        self.emulator_note = label(lambda _lang: "", "muted")
        e_box.addWidget(self.emulator_note)
        self.dest_stack.addWidget(emulator)
        # 3DS
        console = QWidget()
        c_box = QVBoxLayout(console)
        c_box.setContentsMargins(0, 0, 0, 0)
        c_box.setSpacing(6)
        c_box.addWidget(label(T_SD))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.sd_combo = fitting(QComboBox())
        self.sd_combo.activated.connect(self._sd_picked)
        self.sd_pick = button(T_CHOOSE)
        self.sd_pick.clicked.connect(self._pick_sd_folder)
        row.addWidget(self.sd_combo, 1)
        row.addWidget(self.sd_pick)
        c_box.addLayout(row)
        c_box.addWidget(label(T_SD_HELP, "muted"))
        c_box.addSpacing(8)
        c_box.addWidget(label(T_FTP_TITLE))
        c_box.addWidget(label(T_FTP_HELP, "muted"))
        self.export_button = button(T_FTP)
        self.export_button.clicked.connect(self.export_ftp)
        c_box.addWidget(self.export_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.dest_stack.addWidget(console)
        self.dest_stack.addWidget(self._build_pc())
        box.addWidget(self.dest_stack)
        self.contents = label(lambda _lang: "")
        box.addWidget(self.contents)
        layout.addWidget(self.dest_card)
        self._build_extras(layout)

    def _build_pc(self) -> QWidget:
        """The PC port's step 2: its folder, and the game and update linked or copied into it."""
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        self.pc_help = label(T_PC_HELP, "muted")
        tooltip(self.pc_help, lambda language: T_PC_HELP_MORE[self._pc_region()](language))
        box.addWidget(self.pc_help)
        box.addWidget(label(T_PC_FOLDER))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.pc_folder_edit = PathField(T_NOT_CHOSEN)
        self.pc_folder_pick = button(T_CHOOSE)
        self.pc_folder_pick.clicked.connect(self._pick_pc_folder)
        row.addWidget(self.pc_folder_edit, 1)
        row.addWidget(self.pc_folder_pick, 0, Qt.AlignmentFlag.AlignVCenter)
        box.addLayout(row)
        self.pc_folder_status = label(lambda _lang: "")
        box.addWidget(self.pc_folder_status)
        self._status_updaters.append(self._show_pc_folder)
        box.addSpacing(6)
        box.addWidget(label(T_PC_FILES))
        self.pc_files_choice = Segments()
        self.pc_files_choice.set_choices([("link", ""), ("copy", "")])
        self.pc_files_choice.picked.connect(self._pc_files_picked)
        self.pc_link_button = self.pc_files_choice.buttons["link"]
        self.pc_copy_button = self.pc_files_choice.buttons["copy"]
        box.addWidget(self.pc_files_choice)
        self._status_updaters.append(self._show_pc_files)
        self._status_updaters.append(self._show_pc_region)
        return holder

    def _build_extras(self, layout: QVBoxLayout) -> None:
        """The PC port's step 3: the HD pack and the save, a switch each."""
        self.extras_card = StepCard(3, T_PC_EXTRAS, T_PC_EXTRAS_HELP)
        box = self.extras_card.box
        self.pc_hd_check = SwitchRow()
        self.pc_hd_check.toggled.connect(lambda on: setattr(self.state, "pc_port_hd", on))
        box.addWidget(self.pc_hd_check)
        self.pc_save_check = SwitchRow()
        self.pc_save_check.toggled.connect(self._pc_save_switched)
        box.addWidget(self.pc_save_check)
        self.pc_save_combo = fitting(QComboBox())
        self.pc_save_combo.activated.connect(self._pc_save_picked)
        indented = QHBoxLayout()
        indented.setContentsMargins(56, 0, 0, 0)    # under the switch's title
        indented.addWidget(self.pc_save_combo)
        box.addLayout(indented)
        self._status_updaters.append(self._show_pc_sources)
        self.extras_card.hide()
        layout.addWidget(self.extras_card)

    def _build_run(self, layout: QVBoxLayout) -> None:
        row = QHBoxLayout()
        self.run_button = button(T_INSTALL, "primary")
        self.run_button.setMinimumHeight(44)
        self.run_button.clicked.connect(self.run)
        self.uninstall_button = button(T_UNINSTALL)
        self.uninstall_button.setMinimumHeight(44)
        self.uninstall_button.clicked.connect(self.uninstall)
        # Remove Heavenfall for now: an edition on MH4U's own save (Heavenfall Beta), on an emulator
        self.remove_button = button(T_REMOVE_FOR_NOW)
        self.remove_button.setMinimumHeight(44)
        self.remove_button.clicked.connect(self.remove_for_now)
        row.addWidget(self.run_button, 1)
        row.addWidget(self.remove_button)
        row.addWidget(self.uninstall_button)
        layout.addLayout(row)
        self.run_hint = label(lambda _lang: "", "muted")   # why Install is disabled
        self.run_hint.hide()
        layout.addWidget(self.run_hint)
        self.progress = ProgressPanel()
        layout.addWidget(self.progress)

    # -- Page hooks
    def on_shown(self) -> None:
        self._reload()

    def set_platform(self, console: bool) -> None:
        super().set_platform(console)
        self._show_destination(1 if console else 0)
        self._reload()

    def _show_destination(self, index: int) -> None:
        """The destination's page `index` (emulator, SD card, PC port), the card as tall as that page alone."""
        self.dest_stack.setCurrentIndex(index)
        for number in range(self.dest_stack.count()):
            policy = QSizePolicy.Policy.Preferred if number == index else QSizePolicy.Policy.Ignored
            self.dest_stack.widget(number).setSizePolicy(policy, policy)
        self.dest_stack.adjustSize()

    def set_target(self, platform: str) -> None:
        super().set_target(platform)
        port = platform == "pc_port"
        if port:
            self._show_destination(2)
        self._show_files_help()                                                  # (B500)
        self._rows["rom"].setVisible(not port)
        self._rows["pc_game"].setVisible(port)
        self._rows["pc_update"].setVisible(port)
        self.extras_card.setVisible(port)
        self.dest_card.set_title(T_PC_STEP if port else T_DEST)
        self._show_mh4g_language()
        if port and not self._pc_searched:
            self._find_pc_games()
        if port:
            self._validate_pc()
        self._reload()

    def retranslate(self) -> None:
        self._fill_cards()                  # (the SD list's first line is a text)
        self._update_texts()
        self._show_mh4g_language()

    # -- finding the games (a worker: the window never waits for the disks)
    def _path(self, which: str) -> str:
        return {"rom": self.state.rom_path, "xx": self.state.xx_rom_path, "pc_game": self.state.pc_port_game,
                "pc_update": self.state.pc_port_update}[which]

    def _set_path(self, which: str, path: str) -> None:
        if which == "rom":
            self.state.rom_path = path
        elif which == "pc_game":
            self.state.pc_port_game = path
        elif which == "pc_update":
            self.state.pc_port_update = path
        else:
            self.state.xx_rom_path = path

    def _find_games(self) -> None:
        """Fill the pickers that are empty, or whose saved file is gone, with the games found in the emulators and the
        player's folders (install/find_games.py): the best one of each, the others in the picker's list. A picker the
        player fills meanwhile is left alone."""
        started = {"rom": self.state.rom_path, "xx": self.state.xx_rom_path}
        finder, stop = self.finder, self._stop_search

        def work(report):
            gone = [which for which, path in started.items() if not path or not Path(path).is_file()]
            return gone, (finder.games(stop) if gone else None)

        self._searching = not all(started.values())
        task = Task(work, self)
        self._tasks.append(task)
        task.done.connect(lambda result: self._games_found(result, started, task))
        task.failed.connect(lambda _text: self._games_found(([], None), started, task))
        task.start()
        self._update_texts()

    def _games_found(self, result, started: dict[str, str], task: Task) -> None:
        if task in self._tasks:
            self._tasks.remove(task)
        self._searching = False
        gone, found = result
        for which in gone if found is not None else []:
            candidates = list(found.mh4u if which == "rom" else found.xx)
            self._found[which] = candidates
            if candidates and self._path(which) == started[which]:
                self._set_path(which, str(candidates[0].path))
        self._update_texts()
        self._update_buttons()

    def _find_pc_games(self) -> None:
        """Search the emulators and the player's folders for the European and American games and updates (the list of
        games), and fill the port's game and update when empty or gone with those of the region chosen (`_pc_region`),
        in a format the port reads."""
        self._pc_searched = True
        started = {"pc_game": self.state.pc_port_game, "pc_update": self.state.pc_port_update}
        finder, stop = self.finder, self._stop_search

        def work(report):
            # the search runs even when both files are kept from another run: the list of games needs what it finds
            # (the European game beside a kept American one, B510); only the files gone are replaced
            gone = [which for which, path in started.items() if not path or not Path(path).is_file()]
            return gone, finder.pc_games(stop)

        self._searching = not all(started.values())
        task = Task(work, self)
        self._tasks.append(task)
        task.done.connect(lambda result: self._pc_games_found(result, started, task))
        task.failed.connect(lambda _text: self._pc_games_found(([], None), started, task))
        task.start()
        self._update_texts()

    def _pc_games_found(self, result, started: dict[str, str], task: Task) -> None:
        from core.game.executable import titles
        if task in self._tasks:
            self._tasks.remove(task)
        self._searching = False
        gone, found = result
        shown = self._pc_region()
        if found is not None:
            regions = (titles.EUR, titles.USA)           # (MH4G, the Japanese game, is not one the port plays)
            self._pc_all = {"pc_game": [c for c in found.mh4u if c.region in regions],
                            "pc_update": [c for c in found.updates if c.region in regions]}
            # a file kept from another run decides the region (a pair of two regions cannot play); else the player's
            # choice, else the save played last
            kept = [which for which in ("pc_game", "pc_update") if which not in gone]
            region = next((r for which in kept if (r := self._pc_file_region(which))), None) or \
                self._pc_default_region()
            for which in gone:
                candidates = self._pc_candidates(which, region)
                if candidates and self._path(which) == started[which]:
                    self._set_path(which, str(candidates[0].path))
            self._pc_filter_found()
            if self._pc_region() != shown:          # the files found say the other game: its HD pack first
                self._pc_reload_pack()
        self._update_texts()
        self._update_buttons()

    # -- the region of the port's game: the European and the American game each with its own
    # update; one list of the games found when both are
    def _pc_candidates(self, which: str, region: str) -> list[find_games.Candidate]:
        """The game or update files found for `region`: the ones the port reads first (.cia, .3ds...), an installed
        one (a bare NCCH) after."""
        from core.install.pc_port import LINKABLE
        return sorted((c for c in self._pc_all[which] if c.region == region),
                      key=lambda c: c.path.suffix.lower() not in LINKABLE)

    def _pc_filter_found(self) -> None:
        """The pickers' lists of the other files found: those of the region in use."""
        region = self._pc_region()
        for which in ("pc_game", "pc_update"):
            self._found[which] = self._pc_candidates(which, region)

    def _pc_available(self) -> list[str]:
        """The regions whose game and update were both found, the European first (as the search ranks them)."""
        from core.game.executable import titles
        games = {c.region for c in self._pc_all["pc_game"]}
        updates = {c.region for c in self._pc_all["pc_update"]}
        return [region for region in (titles.EUR, titles.USA) if region in games and region in updates]

    def _pc_file_region(self, which: str) -> str | None:
        """The region of the file in picker `which`: the search's, else what its last check read; None when not known
        (no file, or not checked yet)."""
        path = self._path(which)
        if not path:
            return None
        for candidate in self._pc_all[which]:
            if same_path(candidate.path, path):
                return candidate.region
        kept = self._pc_file_regions.get(which)
        return kept[1] if kept and kept[0] == path else None

    def _pc_default_region(self) -> str:
        """The region when no file decides it: the player's choice, else the one of the save played last in their
        emulators, either only when its game and update were found; else the first found (American when none is)."""
        from core.game.executable import titles
        available = self._pc_available() or [titles.USA, titles.EUR]
        saved = self._pc_scan.last_region if self._pc_scan is not None else None
        return next((region for region in (self.state.pc_port_region, saved) if region in available), available[0])

    def _pc_region(self) -> str:
        """The region the page works for ("eur" or "usa"): that of the game chosen (the update's when there is none),
        else `_pc_default_region`. It names the game in the texts and orders the HD packs."""
        return self._pc_file_region("pc_game") or self._pc_file_region("pc_update") or self._pc_default_region()

    def _pc_region_picked(self, region: str) -> None:
        """The player chose a game version: its game and update fill the pickers, the choice is kept."""
        if region not in self._pc_available():
            return
        self.state.pc_port_region = region
        for which in ("pc_game", "pc_update"):
            if candidates := self._pc_candidates(which, region):
                self._set_path(which, str(candidates[0].path))
        self._pc_reload_pack()
        self._update_texts()
        self._update_buttons()

    def _pc_reload_pack(self) -> None:
        """The HD pack again, the region's game's first (the region changed): chosen among the packs already read."""
        if self._pc_scan is not None:
            self._pick_pc_sources()

    def _pick_pc_sources(self) -> None:
        self._pc_pack, self._pc_saves = self.finder.pc_choice(self._pc_scan, self._pc_region())

    def _count_pc_pictures(self, scan: PcScan) -> None:
        """The packs' pictures counted in a worker; then the fullest pack of the game is taken (B516)."""
        if all(pack.pictures is not None for pack in scan.packs):
            return
        task = Task(lambda report: self.finder.pc_count(scan, self._stop_search), self)
        self._tasks.append(task)

        def counted(result) -> None:
            if task in self._tasks:
                self._tasks.remove(task)
            if self._pc_scan is scan:               # (not read again meanwhile)
                self._pc_scan = result
                self._pick_pc_sources()
                self._update_texts()
                self._update_buttons()

        task.done.connect(counted)
        task.failed.connect(lambda _text: self._tasks.remove(task) if task in self._tasks else None)
        task.start()

    def _show_pc_region(self) -> None:
        """The list of games (only when both regions' games and updates were found) and the texts that name the game's
        region."""
        language, region, available = translator.language, self._pc_region(), self._pc_available()
        self.pc_region_row.setVisible(self.platform == "pc_port" and len(available) > 1)
        choice = self.pc_region_choice
        choice.set_choices([(found, T_PC_REGION_NAMES[found](language)) for found in available])
        choice.set_value(region if region in available else None)
        choice.setEnabled(not self.state.busy)
        self.pc_help.setToolTip(tip_html(T_PC_HELP_MORE[region](language)))
        self.pc_game_title.setText(T_PC_GAME[region](language))
        self.pc_update_title.setText(T_PC_UPDATE[region](language))
        self.pc_update_title.setToolTip(tip_html(T_PC_UPDATE_MORE[region](language)))
        self._show_files_help()

    def _pc_mixed(self) -> str | None:
        """The message for a game and an update of different regions (both files good, their regions known), else
        None."""
        from core.install import pc_port
        if self._problems["pc_game"] != [] or self._problems["pc_update"] != []:
            return None
        game_region, update_region = self._pc_file_region("pc_game"), self._pc_file_region("pc_update")
        if game_region and update_region and game_region != update_region:
            return pc_port.mixed_problem(Path(self.state.pc_port_game).name, game_region,
                                         Path(self.state.pc_port_update).name, update_region)
        return None

    def _show_found(self, which: str) -> None:
        """Beside a picker: where its file was found, and the list of the other files found."""
        language, path = translator.language, self._path(which)
        candidates = self._found[which]
        chosen = next((i for i, c in enumerate(candidates) if path and same_path(c.path, path)), -1)
        if chosen >= 0:
            text = T_FOUND[candidates[chosen].source].format(language, place=candidates[chosen].place)
        else:
            text = T_SEARCHING(language) if self._searching and not path else ""
        note, combo = self._found_labels[which], self._found_combos[which]
        note.setText(text)
        note.setVisible(bool(text))
        combo.blockSignals(True)
        combo.clear()
        for candidate in candidates:
            combo.addItem(f"{candidate.path.name} — {REGIONS[candidate.region](language)} · {candidate.place}",
                          str(candidate.path))
        combo.setCurrentIndex(chosen)
        combo.blockSignals(False)
        combo.setVisible(len(candidates) > 1)

    def _other_picked(self, which: str, index: int) -> None:
        path = self._found_combos[which].itemData(index)
        if path:
            self._set_path(which, str(path))

    def on_close(self) -> None:
        """The window is closing: end the search and wait for the workers (Qt aborts if a thread outlives its
        object)."""
        self._stop_search.set()
        for task in list(self._tasks):
            task.wait(3000)

    # -- why Install is disabled
    def _blockers(self, has_target: bool) -> list[T]:
        """The causes, in order, that keep Install from being offered now (none while a task runs: the progress
        panel says what is going on)."""
        if self.state.busy:
            return []
        if self.state.pc_port:
            return self._pc_blockers()
        reasons = []
        for which, missing, bad in (("rom", T_WHY_NO_MH4U, T_WHY_BAD_MH4U), ("xx", T_WHY_NO_MHXX, T_WHY_BAD_MHXX)):
            if which == "xx" and not self.uses_xx:
                continue
            reasons += [reason for reason in self._file_blockers(which, missing, bad) if reason not in reasons]
        if not has_target:
            reasons.append(T_WHY_NO_SD if self.state.console else T_WHY_NO_EMU)
        return reasons

    def _file_blockers(self, which: str, missing: T, bad: T) -> list[T]:
        """Why the file of picker `which` cannot be used yet: missing, still being checked, or refused."""
        problems = self._problems[which]
        if not self._path(which):
            return [missing]
        if problems is None:
            return [T_WHY_CHECKING]
        return [bad] if problems else []

    def _update_hint(self, has_target: bool | None = None) -> None:
        if has_target is None:
            has_target = self.state.pc_port or resolve_target(self.state, self.finder) is not None
        text = "\n".join(reason(translator.language) for reason in self._blockers(has_target))   # one a line
        self.run_hint.setText(text)
        self.run_hint.setVisible(bool(text))

    # -- state
    def _state_changed(self, key: str) -> None:
        if key in ("rom_path", "mh4g_language"):
            self._show_mh4g_language()
        if key in ("rom_path", "xx_rom_path", "personal"):
            self._validate()
            self._update_buttons()
        elif key == "busy":
            self._update_buttons()
        elif key in ("target", "sd_root", "console"):
            self._reload()
        elif key == "pc_port":
            self._validate_pc()
            self._update_texts()
            self._update_buttons()

    def refresh(self) -> None:
        """Re-read what is found: the emulators, the cards, the PC port's packs and saves, and what is in the install
        folder."""
        self._pc_scan = None
        self._reload()

    def _reload(self) -> None:
        """What the page shows, again: the emulators and the cards (quick) and the install folder's state. The PC
        port's packs and saves are read once and kept (`refresh` reads them again), their pictures counted in a worker:
        a whole pack froze the window for seconds each time the page was shown or the game version changed (B516)."""
        self._targets = self.finder.emulators()
        if self.state.pc_port:
            if self._pc_scan is None:
                self._pc_scan = self.finder.pc_scan()
                self._count_pc_pictures(self._pc_scan)
            self._pick_pc_sources()
        self._fill_emulators()
        self._fill_cards()
        self._update_texts()
        self._update_buttons()

    def _fill_emulators(self) -> None:
        combo = self.emulator_combo
        combo.blockSignals(True)
        combo.clear()
        title = rom_title(self.state)
        for target in self._targets:
            combo.addItem(f"{target.name} — {target.mods_dir(title)}", str(target.mods_dir(title)))
        chosen = self.state.target
        if chosen and chosen != "auto":
            chosen = str(mods_folder_for(chosen, title))   # an earlier choice may be the other region's folder
            index = combo.findData(chosen)
            if index < 0:
                combo.addItem(str(chosen), chosen)
                index = combo.count() - 1
            combo.setCurrentIndex(index)
        elif combo.count():
            combo.setCurrentIndex(0)
        combo.blockSignals(False)

    def _fill_cards(self) -> None:
        combo = self.sd_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(translator.text(T_SD_PLACEHOLDER), "")
        for card_path in self.finder.cards():
            combo.addItem(str(card_path), str(card_path))
        if self.state.sd_root:
            index = combo.findData(self.state.sd_root)
            if index < 0:
                combo.addItem(self.state.sd_root, self.state.sd_root)
                index = combo.count() - 1
            combo.setCurrentIndex(index)
        combo.blockSignals(False)

    def _emulator_picked(self, index: int) -> None:
        data = self.emulator_combo.itemData(index)
        self.state.target = "auto" if index == 0 and self._targets else str(data)
        self._reload()

    def _sd_picked(self, index: int) -> None:
        self.state.sd_root = str(self.sd_combo.itemData(index) or "")
        self._reload()

    def _pick_emulator_folder(self) -> None:
        folder = choose_folder(self, translator.text(T_EMU_FOLDER))
        if folder:
            self.state.target = str(mods_folder_for(folder, rom_title(self.state)))
            self._reload()

    def _pick_sd_folder(self) -> None:
        folder = choose_folder(self, translator.text(T_SD))
        if folder:
            self.state.sd_root = folder
            self._reload()

    def _pick_file(self, which: str, title: T) -> None:
        path = choose_file(self, translator.text(title))
        if path:
            self._set_path(which, path)

    # -- validation of the game files (a worker: opening a .3ds takes a moment)
    def _validate(self) -> None:
        rom, xx = self.state.rom_path, self.state.xx_rom_path
        need_xx = self.uses_xx
        self.rom_edit.setText(rom)
        self.xx_edit.setText(xx)
        self._rows["xx"].setVisible(self.shows_xx)
        self._check_serial += 1
        serial = self._check_serial
        if not rom and not (xx and need_xx):
            self._problems.update({"rom": None, "xx": [] if not need_xx else None})
            self._update_texts()
            return
        self._problems.update({"rom": None if rom else [], "xx": None if xx and need_xx else []})
        task = Task(lambda report: self.runner.check(Path(rom) if rom else None, Path(xx) if xx else None, need_xx),
                    self)
        self._tasks.append(task)
        task.done.connect(lambda problems: self._checked(serial, problems, task))
        task.failed.connect(lambda text: self._checked(serial, [text.strip().splitlines()[-1]], task))
        task.start()
        self._update_texts()

    def _checked(self, serial: int, problems: list[str], task: Task) -> None:
        if task in self._tasks:
            self._tasks.remove(task)
        if serial != self._check_serial:
            return
        rom = bool(self.state.rom_path)
        xx = bool(self.state.xx_rom_path) and self.uses_xx
        mine = [p for p in problems if p.startswith("Monster Hunter 4 Ultimate")]
        theirs = [p for p in problems if p.startswith("Monster Hunter XX")]
        self._problems.update({"rom": mine if rom else [], "xx": theirs if xx else []})
        self._update_texts()
        self._update_buttons()

    def _validate_pc(self) -> None:
        """Show the port's two files in their boxes (B501) and check (a worker: a header read) those whose path changed
        since their last check."""
        self.pc_game_edit.setText(self.state.pc_port_game)
        self.pc_update_edit.setText(self.state.pc_port_update)
        for which in ("pc_game", "pc_update"):
            path = self._path(which)
            before = self._pc_checked.get(which, ("", 0))
            if path == before[0] and self._problems[which] is not None:
                continue
            serial = before[1] + 1
            self._pc_checked[which] = (path, serial)
            self._problems[which] = None
            if not path:
                continue
            task = Task(lambda report, w=which, p=path: self._pc_check_file(w, p), self)
            self._tasks.append(task)
            task.done.connect(lambda result, w=which, s=serial, t=task: self._pc_file_checked(w, s, result, t))
            task.failed.connect(lambda text, w=which, s=serial, t=task:
                                self._pc_file_checked(w, s, ([text.strip().splitlines()[-1]], None), t))
            task.start()
        self._update_texts()

    def _pc_check_file(self, which: str, path: str) -> tuple[list[str], str | None]:
        """(a worker) What is wrong with the file, and its region."""
        return self.runner.pc_check(which, Path(path)), self.runner.pc_region(Path(path))

    def _pc_file_checked(self, which: str, serial: int, result: tuple[list[str], str | None], task: Task) -> None:
        """The check of a file came back: its problems and its region (a file browsed for is not one the search
        knows, so this is how the page learns which game it is of)."""
        if task in self._tasks:
            self._tasks.remove(task)
        if self._pc_checked.get(which, ("", 0))[1] == serial:
            problems, found = result
            before = self._pc_region()
            self._problems[which] = problems
            self._pc_file_regions[which] = (self._pc_checked[which][0], found)
            if self._pc_region() != before:
                self._pc_reload_pack()
            self._update_texts()
            self._update_buttons()

    def _show_pc_folder(self) -> None:
        from core.install import pc_port
        folder = self.state.pc_port_folder
        self.pc_folder_edit.setText(folder)
        problems = pc_port.port_problems(folder) if folder else []
        language = translator.language
        if not folder:
            text = ""                       # (the field says "Not chosen")
        elif problems:
            text = T_BAD.format(language, problem=describe_failure(Failure(problems), language))
        else:
            text = (T_OK if pc_port.has_program(folder) else T_PC_NEW)(language)
        self.pc_folder_status.setText(text)
        self.pc_folder_status.setVisible(bool(text))

    def _show_pc_sources(self) -> None:
        """The HD pack and the saves the emulators have: a switch each, its line saying which pack or that there is
        none, and under the save's switch, while it is on, the list of the saves to choose which one is copied."""
        from core.game.executable import titles
        language, idle = translator.language, not self.state.busy
        save = self._pc_save()
        pack = self._pc_pack
        hd_detail = T_PC_HD_NONE(language)
        if pack is not None:            # which game's pack it is: the European game's is taken when it is the only one
            game = T_PC_SAVE_EUR if pack[1].name.lower() == titles.MH4U_EUR else T_PC_SAVE_USA
            hd_detail = f"{pack[0]}, {game(language)}"
        self.pc_hd_check.setText(T_PC_HD(language))
        self.pc_hd_check.set_detail(hd_detail)
        self.pc_save_check.setText(T_PC_SAVE(language))
        self.pc_save_check.set_detail((T_PC_SAVE_NOTE if save is not None else T_PC_SAVE_NONE)(language))
        for row, state_value, source in ((self.pc_hd_check, self.state.pc_port_hd, pack),
                                         (self.pc_save_check, self.state.pc_port_save, save)):
            row.set_quietly(source is not None and bool(state_value))
            row.setEnabled(source is not None and idle)
        from core.install.pc_port import save_time, save_title
        combo = self.pc_save_combo
        combo.blockSignals(True)
        combo.clear()
        kinds = [(name, save_title(folder)) for name, folder in self._pc_saves]
        for name, folder in self._pc_saves:
            played = self._pc_scan.times.get(folder) if self._pc_scan is not None else None
            when = datetime.fromtimestamp(save_time(folder) if played is None else played).strftime(
                "%d/%m/%Y %H:%M" if language == "es" else "%Y-%m-%d %H:%M")
            title = save_title(folder)
            game = (T_PC_SAVE_EUR if title == titles.MH4U_EUR else T_PC_SAVE_USA)(language)
            # two SD folders of one emulator: the one each save is in tells them apart
            if kinds.count((name, title)) > 1:
                text = T_PC_SAVE_ITEM_SD.format(language, place=name, folder=folder.parents[5].name[:8], game=game,
                                                date=when)
            else:
                text = T_PC_SAVE_ITEM.format(language, place=name, game=game, date=when)
            combo.addItem(text, str(folder))
        combo.setCurrentIndex(self._pc_saves.index(save) if save is not None else -1)
        combo.setVisible(bool(self._pc_saves) and self.pc_save_check.isChecked())
        combo.setEnabled(idle)
        combo.blockSignals(False)

    def _pc_save_switched(self, on: bool) -> None:
        self.state.pc_port_save = on
        self._show_pc_sources()

    def _pc_save(self) -> tuple[str, Path] | None:
        """(emulator's name, folder) of the save to copy: the one the player picked while the emulators still have it,
        else the last played."""
        return next((save for save in self._pc_saves if save[1] == self._pc_save_chosen),
                    self._pc_saves[0] if self._pc_saves else None)

    def _pc_save_picked(self, index: int) -> None:
        if 0 <= index < len(self._pc_saves):
            self._pc_save_chosen = self._pc_saves[index][1]
            self._show_pc_sources()

    def _pc_files(self) -> str:
        """How the game and the update go into the port: the player's choice, or a copy where a link cannot be made
        (the port on another disk than the files)."""
        from core.install import pc_port
        folder = self.state.pc_port_folder
        sources = [path for path in (self.state.pc_port_game, self.state.pc_port_update) if path]
        if self.state.pc_port_files == pc_port.COPY or (folder and sources and not pc_port.can_link(sources, folder)):
            return pc_port.COPY
        return pc_port.LINK

    def _pc_files_picked(self, mode: str) -> None:
        self.state.pc_port_files = mode                 # the player's choice
        self._show_pc_files()

    def _show_pc_files(self) -> None:
        """Link or Copy: the choice in force pressed, its line under the buttons, Link off where it cannot be made,
        Copy saying the room it takes."""
        from core.install import pc_port
        language, idle = translator.language, not self.state.busy
        folder = self.state.pc_port_folder
        sources = [path for path in (self.state.pc_port_game, self.state.pc_port_update) if path]
        linkable = not folder or not sources or pc_port.can_link(sources, folder)
        size = pc_port.files_size(sources)
        gb = size / (1 << 30)
        amount = (T_GB.format(language, n=f"{gb:.1f}".replace(".", "," if language == "es" else "."))
                  if gb >= 1 else T_MB.format(language, n=max(1, size >> 20)))
        choice = self.pc_files_choice
        choice.set_choices([(pc_port.LINK, T_PC_LINK(language)),
                            (pc_port.COPY, T_PC_COPY.format(language, size=amount))])
        choice.set_choice_enabled(pc_port.LINK, linkable and idle)
        choice.set_choice_enabled(pc_port.COPY, idle)
        mode = self._pc_files()
        choice.set_value(mode)
        if mode == pc_port.COPY:
            detail = T_PC_COPY_DETAIL.format(language, size=amount)
            if not linkable:
                detail = f"{T_PC_LINK_NEVER(language)} {detail}"
        else:
            detail = T_PC_LINK_DETAIL(language)
        choice.set_detail(detail)

    @property
    def pc_ready(self) -> bool:
        """The PC port can be made: its folder, its two files and, when it is used, MH XX."""
        return not self._pc_blockers()

    def _pc_blockers(self) -> list[T]:
        from core.install import pc_port
        reasons = []
        folder = self.state.pc_port_folder
        if not folder:
            reasons.append(T_WHY_NO_PORT)
        elif pc_port.port_problems(folder):
            reasons.append(T_WHY_BAD_PORT)
        region = self._pc_region()
        reasons += self._file_blockers("pc_game", T_WHY_NO_PC_GAME[region], T_WHY_BAD_PC_GAME[region])
        reasons += self._file_blockers("pc_update", T_WHY_NO_PC_UPDATE[region], T_WHY_BAD_PC_UPDATE)
        if self._pc_mixed():
            reasons.append(T_WHY_PC_MIXED)
        if self.uses_xx:
            reasons += self._file_blockers("xx", T_WHY_NO_MHXX, T_WHY_BAD_MHXX)
        return reasons

    @property
    def files_ok(self) -> bool:
        needed = ("rom", "xx") if self.uses_xx else ("rom",)
        return all(self._problems[k] == [] for k in needed) and all(self._path(k) for k in needed)

    def _show_file_status(self, which: str, widget: QLabel) -> None:
        language = translator.language
        path = self._path(which)
        problems = self._problems[which]
        if not path:
            text = ""                       # (the field says "Not chosen")
        elif problems is None:
            text = T_CHECKING(language)
        elif problems:
            text = T_BAD.format(language, problem=describe_failure(Failure(problems), language))
        elif which == "pc_update" and (mixed := self._pc_mixed()):
            text = T_BAD.format(language, problem=describe_failure(Failure([mixed]), language))
        else:
            text = T_OK(language)
            region = file_region(path)
            if region:
                text = T_OK_REGION.format(language, region=region(language))
        widget.setText(text)
        widget.setWordWrap(text.startswith("✗"))      # a short state stays on one line beside where it was found

    def _update_texts(self) -> None:
        if self.state.pc_port:
            self._pc_filter_found()
        for update in self._status_updaters:
            update()
        language = translator.language
        if not self._targets and not self.console and self.state.target == "auto":
            self.emulator_note.setText(T_NO_EMU(language))
        else:
            self.emulator_note.setText("")
        self.emulator_note.setVisible(bool(self.emulator_note.text()))
        if self.state.pc_port:
            self.contents.setText(T_PC_INSTALLED(language) if self.is_installed else "")
        else:
            try:
                request = resolve_request(self.state, self.finder)
            except jobs.NoTarget:
                self.contents.setText("")
            else:
                self.contents.setText(describe_target(request, language))
        self.contents.setVisible(bool(self.contents.text()))
        self.run_button.setText((T_UPDATE if self.is_installed else T_INSTALL)(language))
        self._update_hint()

    # -- actions
    @property
    def is_installed(self) -> bool:
        """The mod is installed at the current destination."""
        if self.state.pc_port:
            from core.install.pc_port import is_installed
            return is_installed(self.state.pc_port_folder)
        try:
            request = resolve_request(self.state, self.finder)
        except jobs.NoTarget:
            return False
        return jobs.installed_marker(request) is not None

    def _update_buttons(self) -> None:
        idle = not self.state.busy
        installed = self.is_installed
        port = self.state.pc_port
        has_target = port or resolve_target(self.state, self.finder) is not None
        self.run_button.setText(translator.text(T_UPDATE if installed else T_INSTALL))
        self.run_button.setEnabled(idle and (self.pc_ready if port else self.files_ok and has_target))
        self.uninstall_button.setVisible(installed and not port)     # the port is a folder: the player deletes it
        self.uninstall_button.setEnabled(idle)
        self.remove_button.setVisible(installed and self.can_remove_for_now and not port)
        self.remove_button.setEnabled(idle)
        self.export_button.setEnabled(idle and self.files_ok)
        for widget in (self.emulator_pick, self.sd_pick, self.emulator_combo, self.sd_combo, self.pc_folder_pick):
            widget.setEnabled(idle)
        self._show_pc_sources()
        self._update_hint(has_target)

    def run(self) -> None:
        """Install or update."""
        if self.state.pc_port:
            self._run_pc()
            return
        try:
            request = resolve_request(self.state, self.finder)
        except jobs.NoTarget:
            self.progress.show_message(T_NO_TARGET, error=True)
            return
        request = confirm_request(self, request)
        if request is not None:
            self._start("install", request)

    def _run_pc(self) -> None:
        """Make the PC port: the request from the player's choices, run in a worker."""
        from core.app.presets import install_settings
        from core.install import pc_port
        settings = install_settings(self.state.personal, self.state.debug)
        xx = self.state.xx_rom_for(settings)
        port = Path(self.state.pc_port_folder)
        chosen = self._pc_save() if self.state.pc_port_save else None
        save = chosen[1] if chosen else None
        if save is not None and (own := pc_port.port_save(port)) is not None:
            if not ask(self, T_PC_ASK_SAVE.format(translator.language, place=chosen[0]),
                       T_PC_ASK_SAVE_MORE.format(translator.language, folder=own)):
                save = None                         # No: the port's save stays as it is, the rest is installed
        request = pc_port.PortRequest(
            port, Path(self.state.pc_port_game), Path(self.state.pc_port_update),
            pc_port.options_from(settings), xx=Path(xx) if xx else None,
            pack=self._pc_pack[1] if self.state.pc_port_hd and self._pc_pack else None, save=save,
            language=translator.language, files=self._pc_files())
        self._start("pc_install", request)

    def _pick_pc_folder(self) -> None:
        folder = choose_folder(self, translator.text(T_PC_FOLDER))
        if folder:
            self.state.pc_port_folder = folder
            self._reload()

    def uninstall(self) -> None:
        try:
            request = resolve_request(self.state, self.finder)
        except jobs.NoTarget:
            self.progress.show_message(T_NO_TARGET, error=True)
            return
        if ask(self, translator.text(T_ASK_UNINSTALL)):
            self._start("uninstall", request)

    @property
    def can_remove_for_now(self) -> bool:
        """Remove Heavenfall for now is offered: an edition whose game plays on MH4U's own save, on an emulator."""
        return not edition().own_save and not self.state.console

    def remove_for_now(self) -> None:
        try:
            request = resolve_request(self.state, self.finder)
        except jobs.NoTarget:
            self.progress.show_message(T_NO_TARGET, error=True)
            return
        if ask(self, translator.text(T_ASK_REMOVE), translator.text(T_ASK_REMOVE_MORE)):
            self._start("remove", request)

    def export_ftp(self) -> None:
        folder = choose_folder(self, translator.text(T_FTP))
        if not folder:
            return
        try:
            request = dataclasses.replace(resolve_request(self.state, self.finder), console=True)
        except jobs.NoTarget:
            from core.app.presets import install_settings
            settings = self.state.run_settings(install_settings(self.state.personal, self.state.debug))
            xx = self.state.xx_rom_for(settings)
            request = jobs.InstallRequest(Path(self.state.rom_path), settings, "install", True, Path(folder),
                                          rom_title(self.state), xx_rom=Path(xx) if xx else None)
        self._start("export", request, Path(folder))

    def _start(self, action: str, request: jobs.InstallRequest, dest: Path | None = None) -> None:
        self._action = action
        self._request = request
        self._dest = dest
        self.progress.stage_labels = PC_STAGE_NAMES if action == "pc_install" else {}
        self.progress.begin()
        if not self.job.start(action, request, dest):
            self.progress.stop()
            return
        self._update_buttons()

    def _finished(self, ok: bool, payload) -> None:
        self._update_buttons()
        self._update_texts()
        if not ok:
            self.progress.stop()
            self.progress.show_message(
                lambda lang: T_FAILED.format(lang, reason=describe_failure(payload, lang)), error=True)
            return
        self.progress.on_stage("done")
        if self._action == "pc_install":
            self.progress.show_message(T_DONE_PC)
            if self._request.save is not None:
                self.state.pc_port_save = False         # imported once: the next Update does not import it again
                self._show_pc_sources()
        elif self._action == "uninstall":
            self.progress.show_message(T_DONE_REMOVED)
        elif self._action == "remove":
            kept = getattr(payload, "kept", None)
            self.progress.show_message(T_DONE_KEPT_NOTHING if kept is None
                                       else (lambda lang: T_DONE_KEPT.format(lang, folder=kept)))
        elif self._action == "export":
            self.progress.show_message(lambda lang: T_DONE_EXPORT.format(lang, folder=self._dest))
        else:
            done = T_DONE_SD if self._request.console else T_DONE_EMU
            notices = getattr(payload, "notices", ())      # what the install itself has to tell (the saves' backup...)
            if notices:
                self.progress.show_message(lambda lang: "\n".join(
                    [done(lang), *(notice(lang) if callable(notice) else notice for notice in notices)]))
            else:
                self.progress.show_message(done)
