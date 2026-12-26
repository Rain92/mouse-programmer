import QtQuick

// A shortcut as a row of keys; wraps if there is not enough room
Flow {
    id: caps
    property var labels: []
    property int size: 14
    property real available: 1000

    readonly property real wanted: {
        let sum = 0
        for (let i = 0; i < repeater.count; ++i)
            sum += (repeater.itemAt(i)?.implicitWidth ?? 0) + (i ? spacing : 0)
        return sum
    }

    spacing: 4
    width: Math.min(wanted + 1, available)

    Repeater {
        id: repeater
        model: caps.labels
        KeyCap {
            required property string modelData
            text: modelData
            size: caps.size
        }
    }
}
