import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// Choose a key from a searchable list, for keys the keyboard lacks or the desktop intercepts
Popup {
    id: picker
    property var choices: []
    signal chosen(int usage)

    readonly property var matches: {
        const wanted = search.text.trim().toLowerCase()
        const starts = choices.filter(c => c.label.toLowerCase().startsWith(wanted))
        return wanted === "" ? choices
             : starts.concat(choices.filter(c => !starts.includes(c)
                                                 && c.label.toLowerCase().includes(wanted)))
    }

    width: 360
    height: 360
    padding: 12
    focus: true
    onOpened: { search.clear(); search.forceActiveFocus() }

    background: Rectangle { radius: 14; color: Theme.panel; border.color: Theme.line }

    contentItem: ColumnLayout {
        spacing: 10
        TextField {
            id: search
            Layout.fillWidth: true
            implicitHeight: 38
            leftPadding: 12
            placeholderText: "Search keys, e.g. F13 or Page Up"
            placeholderTextColor: Theme.dim
            color: Theme.text
            font.pixelSize: 14
            background: Rectangle {
                radius: 10; color: Theme.card
                border { width: search.activeFocus ? 2 : 1
                         color: search.activeFocus ? Theme.dim : Theme.line }
            }
            onAccepted: if (picker.matches.length) picker.pick(picker.matches[0].usage)
        }
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            Flow {
                width: scroll.availableWidth - 8
                spacing: 6
                Repeater {
                    model: picker.matches
                    Tile {
                        required property var modelData
                        text: modelData.label
                        onClicked: picker.pick(modelData.usage)
                    }
                }
            }
        }
        Text {
            visible: picker.matches.length === 0
            text: "No key with that name."
            color: Theme.dim
            font.pixelSize: 14
        }
    }

    function pick(usage) {
        close()
        chosen(usage)
    }
}
