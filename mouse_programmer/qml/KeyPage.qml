import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// Everything about the selected side button
ColumnLayout {
    id: page
    required property var backend
    readonly property var info: backend.buttons[backend.button] ?? ({})
    property int group: 0

    spacing: 10

    Text {
        text: Theme.sentence(page.info.name ?? "")
        color: Theme.text
        font { pixelSize: 22; weight: Font.DemiBold }
    }

    // current assignment, or what is being pressed while recording
    Rectangle {
        id: display
        Layout.fillWidth: true
        implicitHeight: content.implicitHeight + 40
        radius: 14
        color: Theme.card
        border { width: page.backend.recording ? 2 : 1
                 color: page.backend.recording ? Theme.ink : Theme.line }

        Column {
            id: content
            anchors.centerIn: parent
            spacing: 14
            Item {
                anchors.horizontalCenter: parent.horizontalCenter
                width: display.width - 32
                height: Math.max(36, caps.visible ? caps.implicitHeight : 0)
                Caps {
                    id: caps
                    anchors.centerIn: parent
                    visible: labels.length > 0
                    labels: page.backend.recording ? page.backend.heldCaps : page.info.caps ?? []
                    size: 18
                    available: parent.width
                }
                Row {
                    anchors.centerIn: parent
                    visible: !caps.visible
                    spacing: 10
                    Icon {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: name !== "" && !page.backend.recording
                        name: page.info.icon ?? ""
                        color: Theme.text
                    }
                    Text {
                        text: page.backend.recording ? "Press the shortcut now" : page.info.label ?? ""
                        color: Theme.text
                        font { pixelSize: 18; weight: Font.Medium }
                    }
                }
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: text !== "" && !page.backend.recording
                text: page.backend.otherLayouts
                color: Theme.dim
                font.pixelSize: 13
                horizontalAlignment: Text.AlignHCenter
            }
            Btn {
                anchors.horizontalCenter: parent.horizontalCenter
                primary: !page.backend.recording
                glyph: page.backend.recording ? "" : "record"
                text: page.backend.recording ? "Cancel" : "Record shortcut"
                focusPolicy: Qt.TabFocus
                onClicked: {
                    if (page.backend.recording) {
                        page.backend.stopRecording()
                    } else {
                        page.backend.startRecording()
                        keys.forceActiveFocus()
                    }
                }
            }
        }
    }

    Item {
        id: keys
        Keys.priority: Keys.BeforeItem
        Keys.onShortcutOverride: event => event.accepted = page.backend.recording
        Keys.onPressed: event => {
            if (!page.backend.recording) return
            event.accepted = true
            if (!event.isAutoRepeat) page.backend.keyPressed(event.nativeScanCode)
        }
        Keys.onReleased: event => {
            if (!page.backend.recording) return
            event.accepted = true
            if (!event.isAutoRepeat) page.backend.keyReleased(event.nativeScanCode)
        }
        onActiveFocusChanged: if (!activeFocus) page.backend.stopRecording()
    }

    Heading { text: "Or put it together"; Layout.topMargin: 0 }
    Flow {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: page.backend.modifiers
            Tile {
                required property var modelData
                text: modelData.label
                on: (page.backend.draftModifiers & modelData.bit) !== 0
                onClicked: page.backend.toggleModifier(modelData.bit)
            }
        }
        Tile {
            id: keyButton
            text: page.backend.keyLabel || "Choose key…"
            on: page.backend.keyLabel !== ""
            onClicked: picker.open()
            KeyPicker {
                id: picker
                // stay inside the panel, wherever the button ends up
                x: Math.min(0, page.width - keyButton.x - width)
                y: keyButton.height + 6
                choices: page.backend.keyChoices
                onChosen: usage => page.backend.chooseKey(usage)
            }
        }
    }
    Text {
        Layout.fillWidth: true
        text: "For shortcuts your desktop reacts to itself, like Alt + Tab."
        color: Theme.dim
        font.pixelSize: 12
        wrapMode: Text.Wrap
    }

    Segments {
        Layout.fillWidth: true
        Layout.topMargin: 12
        implicitHeight: 38
        labels: ["Common shortcuts", "Mouse and media"]
        current: page.group
        onChosen: index => page.group = index
    }
    GridLayout {
        Layout.fillWidth: true
        columns: 3
        columnSpacing: 8
        rowSpacing: 8
        uniformCellWidths: true
        Repeater {
            model: page.group === 0 ? page.backend.presets : page.backend.functions
            Tile {
                required property var modelData
                required property int index
                Layout.fillWidth: true
                glyph: modelData.icon
                text: modelData.label
                hint: modelData.hint ?? ""
                on: page.group === 0 ? page.backend.currentPreset === index
                                     : page.info.icon === modelData.icon
                onClicked: page.group === 0 ? page.backend.choosePreset(index)
                                            : page.backend.chooseFunction(modelData.icon)
            }
        }
    }
}
