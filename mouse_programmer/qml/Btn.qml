import QtQuick
import QtQuick.Templates as T
import "."

// Push button. Without text it is a round-cornered icon button.
T.Button {
    id: control
    property bool primary: false
    property string glyph

    implicitWidth: text ? row.implicitWidth + 32 : 38
    implicitHeight: 38
    opacity: enabled ? 1 : 0.4
    font.pixelSize: 14
    font.weight: Font.DemiBold
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    contentItem: Item {
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Icon {
                visible: control.glyph !== ""
                anchors.verticalCenter: parent.verticalCenter
                name: control.glyph
                size: control.glyph === "record" ? 16 : 20
                color: label.color
            }
            Text {
                id: label
                visible: text !== ""
                text: control.text
                font: control.font
                color: control.primary ? Theme.inkText : Theme.text
            }
        }
    }
    background: Rectangle {
        radius: 10
        color: control.primary ? Theme.ink
             : control.hovered ? Theme.cardHover : control.text ? Theme.card : "transparent"
        opacity: control.down ? 0.75 : control.primary && control.hovered ? 0.88 : 1
        border { width: control.visualFocus ? 2 : control.primary || !control.text ? 0 : 1
                 color: control.visualFocus ? Theme.dim : Theme.line }
    }
}
