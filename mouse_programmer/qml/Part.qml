import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Templates as T
import "."

// A button on the drawn mouse other than the side buttons. What it looks like is up to the user of
// this type; it only knows whether it is pointed at or selected.
T.Button {
    id: part
    required property var stage
    required property string name
    property point dot: Qt.point(width - 11, 3)  // where to mark an unsaved change

    readonly property int index: stage.buttons.findIndex(button => button.part === name)
    readonly property var info: stage.buttons[index] ?? ({})
    readonly property bool selected: index >= 0 && index === stage.selected
    readonly property string summary: info.caps?.length ? info.caps.join(" + ") : info.label ?? ""
    readonly property color face: selected ? "#ffffff" : hovered || visualFocus ? "#4b545a" : "transparent"
    readonly property color mark: selected ? "#171a1c" : hovered || visualFocus ? "#ffffff" : "#98a1a7"

    objectName: name
    enabled: stage.usable && index >= 0
    hoverEnabled: true
    Accessible.name: (info.name ?? "") + ": " + summary
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    ToolTip.visible: hovered && index >= 0
    ToolTip.delay: 250
    ToolTip.text: Theme.sentence(info.name ?? "") + ": " + summary
    onClicked: stage.keyChosen(index)

    Rectangle {
        visible: part.info.changed ?? false
        x: part.dot.x; y: part.dot.y; z: 1
        width: 8; height: 8; radius: 4
        color: Theme.changed
        border { width: 1; color: "#171a1c" }
    }
}
