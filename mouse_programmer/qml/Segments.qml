import QtQuick
import QtQuick.Templates as T
import "."

// Alternatives side by side, one of which is chosen; shares the width evenly
Rectangle {
    id: control
    property var labels: []
    property var glyphs: []
    property int current: 0
    signal chosen(int index)

    implicitWidth: 320
    implicitHeight: 42
    radius: 12
    color: Theme.dark ? "#121517" : "#e4e7e8"

    Rectangle {
        x: 3 + control.current * width
        y: 3
        visible: control.current >= 0
        width: (parent.width - 6) / Math.max(1, control.labels.length)
        height: parent.height - 6
        radius: 9
        color: Theme.card
        Behavior on x { NumberAnimation { duration: 110; easing.type: Easing.OutCubic } }
    }
    Row {
        anchors { fill: parent; margins: 3 }
        Repeater {
            model: control.labels
            T.Button {
                id: segment
                required property string modelData
                required property int index
                readonly property bool on: index === control.current

                width: parent.width / control.labels.length
                height: parent.height
                text: modelData
                Accessible.checkable: true
                Accessible.checked: on
                onClicked: control.chosen(index)
                HoverHandler { cursorShape: Qt.PointingHandCursor }

                contentItem: Item {
                    Row {
                        anchors.centerIn: parent
                        spacing: 7
                        Icon {
                            visible: name !== ""
                            anchors.verticalCenter: parent.verticalCenter
                            name: control.glyphs[segment.index] ?? ""
                            size: 18
                            color: title.color
                        }
                        Text {
                            id: title
                            text: segment.modelData
                            color: segment.on || segment.hovered ? Theme.text : Theme.dim
                            font { pixelSize: 14; weight: Font.DemiBold }
                        }
                    }
                }
                background: Rectangle {
                    radius: 9
                    color: "transparent"
                    border { width: segment.visualFocus ? 2 : 0; color: Theme.dim }
                }
            }
        }
    }
}
