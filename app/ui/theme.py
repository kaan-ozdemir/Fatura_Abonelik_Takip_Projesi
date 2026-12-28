"""Merkezi renk ve bileşen stilleri."""
from PyQt5.QtWidgets import QLabel, QFrame, QVBoxLayout
from PyQt5.QtCore import Qt

STYLE = '''
QMainWindow, QWidget {font-family: "Segoe UI", Arial; font-size: 13px; color: #17243b;}
QFrame#sidebar {background: #11213b; border: none;}
QFrame#contentFrame {background: #f4f7fc; border: none;}
QLabel#brand {color: #ffffff; font-size: 27px; font-weight: 900;}
QLabel#brandCaption {color: #9db0cf; font-size: 12px;}
QLabel#sidebarHint {color: #aabed7; font-size: 12px; line-height: 1.5;}
QLabel#sidebarFooter {color: #657d9e; font-size: 11px;}
QLabel#topEyebrow {color: #7d8ca6; font-size: 11px; font-weight: 800; letter-spacing: 1px;}
QFrame#sidebar QPushButton {background: transparent; border: none; color: #b6c7dd;
  text-align: left; padding: 15px 13px; border-radius: 11px; font-size: 13px; font-weight: 600;}
QFrame#sidebar QPushButton:hover {background: #1b3355; color: white;}
QFrame#sidebar QPushButton[active="true"] {background: #2563eb; color: white;}
QFrame#card {background: white; border: 1px solid #e2e9f3; border-radius: 13px;}
QFrame#section {background: white; border: 1px solid #e4eaf3; border-radius: 13px;}
QPushButton {background: #e9eef6; border: none; border-radius: 8px;
  padding: 10px 13px; font-weight: 600; color: #263b5a;}
QPushButton:hover {background: #dce7f6;}
QPushButton#primary {background: #2563eb; color: white;}
QPushButton#primary:hover {background: #1d4ed8;}
QPushButton#danger {background: #fff0f1; color: #b42334;}
QPushButton#danger:hover {background: #ffe0e4;}
QPushButton#success {background: #d9f7ee; color: #096f56;}
QPushButton#success:hover {background: #b4eedd;}
QPushButton#quickFilter {background: white; border: 1px solid #d7dfeb; color: #526580; padding: 7px 11px;}
QPushButton#quickFilter:hover {background: #edf3ff; border-color: #9ab7f5;}
QPushButton#quickFilter:checked {background: #e3edff; border-color: #2563eb; color: #1d4ed8;}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit {
  border: 1px solid #d7dfeb; border-radius: 8px; background: white;
  padding: 8px 10px; min-height: 19px; selection-background-color: #2563eb;}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QTextEdit:focus {
  border: 1px solid #2563eb;}
QHeaderView::section {background: #edf2f8; padding: 12px 9px;
  border: none; color: #5a6981; font-weight: 700;}
QTableWidget {background: white; border: 1px solid #e0e7f1; border-radius: 10px;
  gridline-color: #eaf0f7; alternate-background-color: #f7f9fc; outline: none;}
QTableWidget::item {padding: 8px;}
QTableWidget::item:selected {background: #dfebff; color: #12325c;}
QCheckBox {spacing: 7px;}
QScrollBar:vertical {width: 10px; background: #edf2f7;}
QScrollBar::handle:vertical {background: #b8c9dc; border-radius: 5px;}
'''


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


def set_table(table, labels):
    from PyQt5.QtWidgets import QAbstractItemView, QHeaderView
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
