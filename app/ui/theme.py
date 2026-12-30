"""Merkezi renk ve bileşen stilleri."""
from PyQt5.QtWidgets import QLabel, QFrame, QVBoxLayout
from PyQt5.QtCore import Qt

from .forms import designer_style

STYLE = designer_style()


def title(text, subtitle=None):
    from PyQt5.QtWidgets import QVBoxLayout, QWidget
    w = QWidget()
    l = QVBoxLayout(w)
    l.setContentsMargins(0,0,0,0)
    l.setSpacing(5)
    h = QLabel(text)
    h.setStyleSheet('font-size: 27px; font-weight: 800; color: #17243b;')
    l.addWidget(h)
    if subtitle:
        s=QLabel(subtitle)
        s.setStyleSheet('color: #74839b; font-size: 13px;')
        l.addWidget(s)
    return w


def card(heading, value, accent='#2563eb'):
    frame=QFrame()
    frame.setObjectName('card')
    l=QVBoxLayout(frame)
    l.setContentsMargins(19,18,19,18)
    l.setSpacing(13)
    label=QLabel(heading)
    label.setStyleSheet('color: #7a899e; font-weight: 650;')
    amount=QLabel(value)
    amount.setStyleSheet(f'color: {accent}; font-size: 25px; font-weight: 800;')
    l.addWidget(label)
    l.addWidget(amount)
    return frame,amount


def set_table(table, labels=None):
    from PyQt5.QtWidgets import QAbstractItemView, QHeaderView
    if labels is not None:
        table.setColumnCount(len(labels))
        table.setHorizontalHeaderLabels(labels)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSortingEnabled(False)
    table.verticalHeader().hide()
    table.setShowGrid(False)
    table.horizontalHeader().setStretchLastSection(True)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.setMinimumHeight(250)


def item(text, center=False):
    from PyQt5.QtWidgets import QTableWidgetItem
    t=QTableWidgetItem(str(text))
    if center:
        t.setTextAlignment(Qt.AlignCenter)
    return t


def category_combo(categories, all_label='Tüm kategoriler'):
    from PyQt5.QtWidgets import QComboBox
    c=QComboBox()
    if all_label:
        c.addItem(all_label, None)
    for obj in categories:
        c.addItem(obj['ad'],obj['id'])
    return c


def find_data(combo, value):
    """Qt'nin Python nesne kimliği yerine ObjectId değerini karşılaştırır."""
    return next((index for index in range(combo.count()) if combo.itemData(index)==value),-1)
