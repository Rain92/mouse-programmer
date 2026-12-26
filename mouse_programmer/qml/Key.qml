import QtQuick
import QtQuick.Templates as T
import "."

// One of the twelve side buttons, lit from below
T.Button {
    id: key
    property var info: ({})
    property bool selected: false
    property color glow
    property real light: 0

    readonly property var caps: info.caps ?? []
    readonly property string main: caps.length ? caps[caps.length - 1] : ""

    Accessible.name: info.name + ": " + (caps.length ? caps.join(" + ") : info.label)
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    component Glyph: Text {  // readable without light, coloured with it
        id: glyph
        property color plain: "#98a1a7"
        color: plain
        Text {
            text: glyph.text
            font: glyph.font
            color: Qt.tint(key.glow, "#40ffffff")
            opacity: key.light
        }
    }

    background: Item {
        Rectangle {
            anchors { fill: parent; margins: -7 }
            radius: 18; color: key.glow; opacity: key.light * 0.16
        }
        Rectangle {
            anchors { fill: parent; margins: -3 }
            radius: 14; color: key.glow; opacity: key.light * 0.5
        }
        Rectangle {
            anchors { fill: parent; topMargin: key.down ? 2 : 0; bottomMargin: key.down ? -2 : 0 }
            radius: 11
            gradient: Gradient {
                GradientStop { position: 0; color: key.selected ? "#596168" : key.hovered ? "#444b51" : "#363c41" }
                GradientStop { position: 1; color: key.selected ? "#363c41" : key.hovered ? "#2c3236" : "#21262a" }
            }
            border { width: key.selected || key.visualFocus ? 2 : 1
                     color: key.selected ? "#f1f3f4" : key.visualFocus ? "#98a1a7" : "#0b0d0e" }
            Rectangle {  // light catching the upper edge
                visible: !key.selected
                x: 10; y: 1; width: parent.width - 20; height: 1
                color: "#2effffff"
            }
        }
    }
    contentItem: Item {
        Glyph {
            x: 12; y: 8
            text: key.info.part ?? ""
            font { pixelSize: 14; weight: Font.Bold }
        }
        Rectangle {
            visible: key.info.changed ?? false
            x: parent.width - 20; y: 12
            width: 8; height: 8; radius: 4
            color: Theme.changed
        }
        Column {
            anchors { centerIn: parent; verticalCenterOffset: 9 }
            width: parent.width - 16
            spacing: 1
            visible: key.info.kind === "keys"
            Text {
                width: parent.width
                visible: text !== ""
                text: key.caps.slice(0, -1).join(" + ")
                color: "#b4bcc1"
                font.pixelSize: 12
                fontSizeMode: Text.HorizontalFit
                minimumPixelSize: 9
                horizontalAlignment: Text.AlignHCenter
            }
            Text {
                width: parent.width
                text: key.main
                color: "#ffffff"
                font { pixelSize: key.main.length > 6 ? 16 : key.main.length > 2 ? 19 : 25
                       weight: Font.DemiBold }
                fontSizeMode: Text.HorizontalFit
                minimumPixelSize: 11
                horizontalAlignment: Text.AlignHCenter
            }
        }
        Column {
            anchors { centerIn: parent; verticalCenterOffset: 9 }
            width: parent.width - 12
            spacing: 5
            visible: key.info.kind !== undefined && key.info.kind !== "keys"
            opacity: key.info.kind === "off" ? 0.6 : 1
            Icon {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: name !== ""
                name: key.info.icon ?? ""
                size: 26
                color: "#ffffff"
            }
            Text {
                width: parent.width
                text: key.info.label ?? ""
                color: "#dfe3e5"
                font.pixelSize: 12
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
            }
        }
    }
}
