import QtQuick
import "."

// One key, drawn like a key on a keyboard
Rectangle {
    id: cap
    property string text
    property int size: 14

    implicitWidth: Math.max(label.implicitWidth + size, implicitHeight)
    implicitHeight: Math.round(size * 1.9)
    radius: 6
    color: Theme.dark ? "#101314" : "#c3c9cc"

    Rectangle {
        anchors { fill: parent; leftMargin: 1; rightMargin: 1; topMargin: 1; bottomMargin: 3 }
        radius: 5
        color: Theme.dark ? "#3a4147" : "#ffffff"
        border.color: Theme.dark ? "#4b545a" : "#e6e9ea"

        Text {
            id: label
            anchors.centerIn: parent
            text: cap.text
            color: Theme.text
            font { pixelSize: cap.size; weight: Font.Medium }
        }
    }
}
