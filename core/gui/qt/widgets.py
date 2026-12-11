"""Shared pieces of the installer's pages: a step's card, a switch with its title and
a detail line, segmented buttons with a line about the chosen one, and a file's field that shows the file's name before
its folder. They use the theme's own shapes (theme.py): no new art.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from core.gui.i18n import T
from core.gui.qt import theme
from core.gui.qt.option_widgets import ToggleSwitch, _ClickLabel, tip_html
from core.gui.qt.translate import translator

Text = T | Callable[[str], str]


def muted(text: Text | None = None) -> QLabel:
    """A grey line that wraps (a detail under a title, a card's one line of help)."""
    widget = QLabel()
    widget.setWordWrap(True)
    widget.setProperty("role", "muted")
    if text is not None:
        translator.bind(widget, widget.setText, text)
    return widget


def tooltip(widget: QWidget, text: Text) -> None:
    """`text` as `widget`'s tooltip in the player's language (wrapped)."""
    translator.bind(widget, lambda value: widget.setToolTip(tip_html(value)), text)


class StepCard(QFrame):
    """A card for one step of a page: "1 · Game" (the number in gold), one muted line of help at most (its longer
    explanation in that line's tooltip), then the step's rows."""

    def __init__(self, number: int | None, title: Text, help_text: Text | None = None, more: Text | None = None):
        super().__init__()
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(18, 14, 18, 16)
        self.box.setSpacing(10)
        self.heading = QLabel()
        self.heading.setProperty("role", "subtitle")
        self.heading.setTextFormat(Qt.TextFormat.RichText)
        self.number = number
        self._title = title
        translator.bind(self.heading, self.heading.setText, self._heading)
        self.box.addWidget(self.heading)
        self.help = muted(help_text)
        self.help.setVisible(help_text is not None)
        if more is not None:
            tooltip(self.help, more)
        self.box.addWidget(self.help)

    def _heading(self, language: str) -> str:
        name = self._title(language)
        return name if self.number is None else f'<span style="color:{theme.GOLD}">{self.number}</span> · {name}'

    def set_title(self, title: Text) -> None:
        self._title = title
        self.heading.setText(self._heading(translator.language))

    def set_help(self, text: str, more: str = "") -> None:
        self.help.setText(text)
        self.help.setVisible(bool(text))
        self.help.setToolTip(tip_html(more) if more else "")


class ButtonRow(QWidget):
    """Buttons side by side, left-aligned, or one under another when the row is narrower than they are together: their
    long texts never make the page wider than its window (B513). Segmented buttons (`spacing` 0, `even`) touch side by
    side and take one width in a column."""

    def __init__(self, *buttons: QPushButton, spacing: int = 8, column_spacing: int = 8, even: bool = False):
        super().__init__()
        self.spacing, self.column_spacing, self.even = spacing, column_spacing, even
        self.buttons: list[QPushButton] = []
        # placed by hand (`_place`), not by a layout: a parent layout asks a child's own layout for its height for a
        # width, never the child's heightForWidth
        self.set_buttons(list(buttons))
        # (a Fixed height would keep it one row tall: its height is the one for its width)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def set_buttons(self, buttons: list[QPushButton]) -> None:
        self.buttons = list(buttons)
        for button in self.buttons:
            button.setParent(self)
            button.show()           # (a new parent hides a widget that was shown)
        self.updateGeometry()
        self._place()

    @staticmethod
    def _hint(button: QPushButton) -> QSize:
        """A button's size: its hint, never under its own least width (a segment's 96 pixels)."""
        hint = button.sizeHint()
        return QSize(max(hint.width(), button.minimumWidth()), hint.height())

    def _shown(self) -> list[QPushButton]:
        return [button for button in self.buttons if not button.isHidden()]

    def _wide(self) -> int:
        shown = self._shown()
        return sum(self._hint(button).width() for button in shown) + self.spacing * max(0, len(shown) - 1)

    def _tall(self, side_by_side: bool) -> int:
        heights = [self._hint(button).height() for button in self._shown()] or [0]
        return max(heights) if side_by_side else sum(heights) + self.column_spacing * (len(heights) - 1)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._wide(), self._tall(True))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(max((self._hint(button).width() for button in self._shown()), default=0), self._tall(True))

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._tall(width >= self._wide())

    def _place(self) -> None:
        shown = self._shown()
        side_by_side = self.width() >= self._wide()
        column = max((self._hint(button).width() for button in shown), default=0)
        x = y = 0
        for button in shown:
            hint = self._hint(button)
            wide = hint.width() if side_by_side or not self.even else column
            button.setGeometry(x, y, min(wide, max(self.width(), 1)), hint.height())
            if side_by_side:
                x += hint.width() + self.spacing
            else:
                y += hint.height() + self.column_spacing

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.LayoutRequest:      # a button's text or visibility changed
            self.updateGeometry()
            self._place()
        return super().event(event)


class SwitchRow(QWidget):
    """A switch (the Options page's) with its title beside it, a click on the title toggling it too, and a muted detail
    line under the title. `setText` / `text` are the title's."""

    toggled = Signal(bool)

    def __init__(self):
        super().__init__()
        self.switch = ToggleSwitch()
        self.title = _ClickLabel(self.switch)
        self.detail = muted()
        self.detail.hide()
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(12)
        line.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setContentsMargins(0, 2, 0, 0)
        texts.setSpacing(2)
        texts.addWidget(self.title)
        texts.addWidget(self.detail)
        line.addLayout(texts, 1)
        self.switch.toggled.connect(self.toggled)

    def setText(self, text: str) -> None:  # noqa: N802
        self.title.setText(text)

    def text(self) -> str:
        return self.title.text()

    def set_detail(self, text: str) -> None:
        self.detail.setText(text)
        self.detail.setVisible(bool(text))

    def isChecked(self) -> bool:  # noqa: N802
        return self.switch.isChecked()

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        self.switch.setChecked(checked)

    def set_quietly(self, checked: bool) -> None:
        """The switch's position without telling anyone (the page showing what is in force)."""
        self.switch.blockSignals(True)
        self.switch.setChecked(checked)
        self.switch.blockSignals(False)


class Segments(QWidget):
    """Segmented buttons (the Options page's) for one choice among a few, and a muted line under them about the one
    chosen. `picked` is sent with the value the player clicked."""

    picked = Signal(object)

    def __init__(self):
        super().__init__()
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[object, QPushButton] = {}
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        self.row = ButtonRow(spacing=0, column_spacing=4, even=True)
        box.addWidget(self.row)
        self.detail = muted()
        self.detail.hide()
        box.addWidget(self.detail)

    def set_choices(self, choices: list[tuple[object, str]]) -> None:
        """The buttons, in order: (value, text). Buttons are kept while the values stay the same."""
        if list(self.buttons) != [value for value, _ in choices]:
            for button in self.buttons.values():
                self.group.removeButton(button)
                button.deleteLater()
            self.buttons = {}
            for index, (value, _) in enumerate(choices):
                button = QPushButton()
                button.setCheckable(True)
                button.setProperty("role", "segment")
                button.setProperty("pos", "only" if len(choices) == 1 else "first" if index == 0
                                   else "last" if index == len(choices) - 1 else "mid")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setMinimumWidth(96)
                button.clicked.connect(lambda _=False, v=value: self._clicked(v))
                self.group.addButton(button)
                self.buttons[value] = button
            self.row.set_buttons(list(self.buttons.values()))
        for value, text in choices:
            self.buttons[value].setText(text)

    def _clicked(self, value) -> None:
        self.picked.emit(value)

    def value(self):
        return next((value for value, button in self.buttons.items() if button.isChecked()), None)

    def set_value(self, value) -> None:
        """Check `value`'s button without sending `picked` (None: none checked)."""
        self.group.setExclusive(value is not None)
        for key, button in self.buttons.items():
            button.setChecked(key == value)
        self.group.setExclusive(True)

    def texts(self) -> list[str]:
        return [button.text() for button in self.buttons.values()]

    def set_choice_enabled(self, value, enabled: bool) -> None:
        if value in self.buttons:
            self.buttons[value].setEnabled(enabled)

    def click(self, value) -> None:
        """A click on `value`'s button, as the player's."""
        self.buttons[value].click()

    def set_detail(self, text: str) -> None:
        self.detail.setText(text)
        self.detail.setVisible(bool(text))


class PathField(QFrame):
    """A chosen file or folder shown for reading: its name first, its folder under it in grey and cut in the middle
    when long, the whole path in the tooltip. `setText` / `text` are the whole path; an empty one shows the
    placeholder."""

    def __init__(self, placeholder: Text):
        super().__init__()
        self.setObjectName("field")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(160)
        self._path = ""
        self._placeholder = placeholder
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 5, 10, 5)
        box.setSpacing(0)
        self.name = QLabel()
        self.name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.folder = QLabel()
        self.folder.setProperty("role", "muted")
        box.addWidget(self.name)
        box.addWidget(self.folder)
        translator.bind(self, lambda _text: self._show(), lambda _language: "")

    def setText(self, path: str) -> None:  # noqa: N802
        self._path = path or ""
        self._show()

    def text(self) -> str:
        return self._path

    def _show(self) -> None:
        from pathlib import Path
        if not self._path:
            self.name.setText(self._placeholder(translator.language))
            self.name.setProperty("role", "muted")
            self.folder.hide()
            self.setToolTip("")
        else:
            path = Path(self._path)
            self.name.setText(path.name or self._path)
            self.name.setProperty("role", None)
            self.folder.setVisible(bool(path.name))
            self.setToolTip(self._path)
        self.name.style().unpolish(self.name)
        self.name.style().polish(self.name)
        self._elide()

    def _elide(self) -> None:
        from pathlib import Path
        if not self._path:
            return
        margins = self.layout().contentsMargins()
        width = max(40, self.contentsRect().width() - margins.left() - margins.right() - 2)
        metrics = QFontMetrics(self.name.font())
        self.name.setText(metrics.elidedText(Path(self._path).name or self._path, Qt.TextElideMode.ElideRight, width))
        self.folder.setText(QFontMetrics(self.folder.font()).elidedText(
            str(Path(self._path).parent), Qt.TextElideMode.ElideMiddle, width))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._elide()
