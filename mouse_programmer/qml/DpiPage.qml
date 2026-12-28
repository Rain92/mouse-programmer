import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// Pointer speeds that the DPI buttons switch between
ColumnLayout {
    id: page
    required property var backend

    spacing: 10

    Text {
        text: "Pointer speed"
        color: Theme.text
        font { pixelSize: 22; weight: Font.DemiBold }
    }
    Text {
        Layout.fillWidth: true
        Layout.bottomMargin: 8
        text: "The DPI buttons on the mouse step through the stages that are switched on."
        color: Theme.dim
        font.pixelSize: 13
        wrapMode: Text.Wrap
    }

    Repeater {
        model: page.backend.dpiStages.length
        Rectangle {
            id: row
            required property int index
            readonly property var stage: page.backend.dpiStages[index]
                                         ?? ({dpi: 0, enabled: false, active: false})
            readonly property var range: page.backend.dpiRange

            Layout.fillWidth: true
            implicitHeight: 92
            radius: 14
            color: Theme.card
            border { width: stage.active ? 2 : 1; color: stage.active ? Theme.ink : Theme.line }

            GridLayout {
                anchors { fill: parent; leftMargin: 14; rightMargin: 14; topMargin: 8; bottomMargin: 6 }
                columns: 3
                rowSpacing: 0
                columnSpacing: 10

                TextField {
                    id: field
                    implicitWidth: 78
                    implicitHeight: 36
                    padding: 0
                    enabled: row.stage.enabled
                    opacity: enabled ? 1 : 0.4
                    text: row.stage.dpi
                    color: Theme.text
                    font { pixelSize: 19; weight: Font.DemiBold }
                    // digits only: a thousands separator would be taken for a decimal point
                    validator: RegularExpressionValidator { regularExpression: /[0-9]{1,5}/ }
                    Accessible.name: "DPI of stage " + (row.index + 1)
                    background: Rectangle {
                        anchors { bottom: parent.bottom; bottomMargin: 2 }
                        width: parent.width - 14; height: 2
                        color: Theme.ink
                        opacity: field.activeFocus ? 1 : field.hovered ? 0.3 : 0
                    }
                    onEditingFinished: {
                        const [low, high, step] = row.range
                        const wanted = Math.round(Number(text) / step) * step
                        const value = Math.min(high, Math.max(low, wanted))
                        if (Number(text) !== row.stage.dpi) page.backend.setDpi(row.index, value)
                        text = Qt.binding(() => row.stage.dpi)
                    }
                    onActiveFocusChanged: if (!activeFocus && text === "")
                        text = Qt.binding(() => row.stage.dpi)
                }
                Item {
                    Layout.fillWidth: true
                    implicitHeight: 34
                    Text {
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        visible: row.stage.active
                        text: "In use"
                        color: Theme.text
                        font { pixelSize: 13; weight: Font.DemiBold }
                    }
                    Tile {
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        visible: row.stage.enabled && !row.stage.active
                        implicitHeight: 28
                        text: "Use"
                        Accessible.name: "Use stage " + (row.index + 1)
                        onClicked: page.backend.activateDpi(row.index)
                    }
                }
                Switch {
                    id: toggle
                    padding: 0
                    implicitWidth: 42
                    implicitHeight: 34
                    checked: row.stage.enabled
                    enabled: !row.stage.active
                    opacity: enabled ? 1 : 0.35
                    Accessible.name: "Stage " + (row.index + 1) + " on"
                    onToggled: {
                        page.backend.enableDpi(row.index, checked)
                        checked = Qt.binding(() => row.stage.enabled)
                    }
                    indicator: Rectangle {
                        y: (toggle.height - height) / 2
                        width: 42; height: 24; radius: 12
                        color: toggle.checked ? Theme.ink : Theme.line
                        border { width: toggle.visualFocus ? 2 : 0; color: Theme.dim }
                        Rectangle {
                            x: toggle.checked ? 21 : 3; y: 3
                            width: 18; height: 18; radius: 9
                            color: toggle.checked ? Theme.inkText : Theme.card
                            Behavior on x { NumberAnimation { duration: 90 } }
                        }
                    }
                }
                Slide {
                    Layout.columnSpan: 3
                    Layout.fillWidth: true
                    enabled: row.stage.enabled
                    // slow speeds need finer control, so the scale is logarithmic
                    from: Math.log2(row.range[0])
                    to: Math.log2(row.range[1])
                    value: Math.log2(Math.max(row.stage.dpi, row.range[0]))
                    onMoved: page.backend.setDpi(row.index,
                                 Math.round(Math.pow(2, value) / row.range[2]) * row.range[2])
                    Accessible.name: "DPI of stage " + (row.index + 1)
                }
            }
        }
    }
}
