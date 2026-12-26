import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Templates as T
import "."

// An option with an icon above its name; filled when chosen. Without an icon it is a small chip.
T.Button {
    id: control
    property bool on: false
    property string glyph
    property string hint

    implicitWidth: glyph ? 108 : label.implicitWidth + 24
    implicitHeight: glyph ? 62 : 34
    font.pixelSize: glyph ? 12 : 13
    Accessible.checkable: true
    Accessible.checked: on
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    ToolTip.visible: hint !== "" && hovered
    ToolTip.delay: 500
    ToolTip.text: hint

    contentItem: Item {
        Icon {
            visible: control.glyph !== ""
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 10 }
            name: control.glyph
            color: label.color
        }
        Text {
            id: label
            anchors { horizontalCenter: parent.horizontalCenter
                      bottom: control.glyph ? parent.bottom : undefined; bottomMargin: 8
                      verticalCenter: control.glyph ? undefined : parent.verticalCenter }
            text: control.text
            font: control.font
            color: control.on ? Theme.inkText : Theme.text
        }
    }
    background: Rectangle {
        radius: 10
        color: control.on ? Theme.ink : control.hovered ? Theme.cardHover : Theme.card
        border { width: control.visualFocus ? 2 : control.on ? 0 : 1
                 color: control.visualFocus ? Theme.dim : Theme.line }
        opacity: control.down ? 0.75 : 1
        Behavior on color { ColorAnimation { duration: 90 } }
    }
}
