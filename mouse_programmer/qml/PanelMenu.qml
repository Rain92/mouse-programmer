import QtQuick
import QtQuick.Controls.Basic
import "."

Menu {
    id: menu
    padding: 5
    implicitWidth: 290
    background: Rectangle { radius: 12; color: Theme.card; border.color: Theme.line }
    delegate: MenuItem {
        id: entry
        implicitHeight: 38
        contentItem: Text {
            leftPadding: 6
            text: entry.text
            color: entry.enabled ? Theme.text : Theme.dim
            opacity: entry.enabled ? 1 : 0.6
            font.pixelSize: 14
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: 8
            color: entry.highlighted ? Theme.cardHover : "transparent"
        }
    }
}
