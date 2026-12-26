import QtQuick
import QtQuick.Templates as T
import "."

// Slider. Give it a `track` gradient to turn it into a colour slider.
T.Slider {
    id: slider
    property Gradient track
    property color knob: Theme.ink

    implicitWidth: 200
    implicitHeight: 28
    opacity: enabled ? 1 : 0.4
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    background: Rectangle {
        y: (slider.height - height) / 2
        width: slider.width
        height: slider.track ? 14 : 4
        radius: height / 2
        color: Theme.line
        gradient: slider.track
        Rectangle {
            visible: !slider.track
            width: slider.handle.x + slider.handle.width / 2
            height: parent.height; radius: 2
            color: Theme.ink
        }
    }
    handle: Rectangle {
        x: slider.visualPosition * (slider.width - width)
        y: (slider.height - height) / 2
        width: 22; height: 22; radius: 11
        color: slider.knob
        border { width: 3; color: slider.track ? "#ffffff" : Theme.panel }
        Rectangle {  // keeps the knob visible on any background
            anchors { fill: parent; margins: -1 }
            radius: width / 2
            color: "transparent"
            border { width: slider.visualFocus ? 2 : 1
                     color: slider.visualFocus ? Theme.text : "#66000000" }
        }
    }
}
