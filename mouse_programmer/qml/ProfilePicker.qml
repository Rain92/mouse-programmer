import QtQuick
import QtQuick.Templates as T
import "."

// Profile numbers, each with the light colour that identifies it on the mouse
Row {
    id: picker
    required property var backend
    spacing: 4

    Repeater {
        model: picker.backend.profileCount
        T.Button {
            id: profile
            required property int index
            readonly property bool on: index === picker.backend.profile
            readonly property bool active: index === picker.backend.activeProfile
            readonly property string tone: picker.backend.profileColors[index] ?? ""

            width: 42; height: 46
            Accessible.name: "Profile " + (index + 1) + (active ? ", in use" : "")
            Accessible.checkable: true
            Accessible.checked: on
            onClicked: picker.backend.selectProfile(index)
            HoverHandler { cursorShape: Qt.PointingHandCursor }

            contentItem: Item {
                Text {
                    anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 8 }
                    text: profile.index + 1
                    color: profile.on ? "#ffffff" : profile.hovered ? "#dfe3e5" : Theme.stageDim
                    font { pixelSize: 16; weight: Font.DemiBold }
                }
                Rectangle {
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom
                              bottomMargin: 8 }
                    width: profile.active ? 20 : 6; height: 4; radius: 2
                    color: profile.tone || "#98a1a7"
                }
            }
            background: Rectangle {
                radius: 11
                color: profile.on ? "#3a4146" : profile.hovered ? "#262b2f" : "transparent"
                border { width: profile.visualFocus ? 2 : 0; color: Theme.stageDim }
            }
        }
    }
}
