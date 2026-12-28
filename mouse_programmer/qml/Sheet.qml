import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// Dialog in the middle of the window: a title, a sentence and whatever is put inside
Popup {
    id: sheet
    property alias title: heading.text
    property alias text: explanation.text
    default property alias content: holder.data

    anchors.centerIn: Overlay.overlay
    width: 380
    padding: 22
    modal: true
    focus: true
    background: Rectangle { radius: 16; color: Theme.panel; border.color: Theme.line }
    contentItem: ColumnLayout {
        id: holder
        spacing: 8
        Text {
            id: heading
            color: Theme.text
            font { pixelSize: 20; weight: Font.DemiBold }
        }
        Text {
            id: explanation
            Layout.fillWidth: true
            Layout.bottomMargin: 6
            color: Theme.dim
            font.pixelSize: 13
            wrapMode: Text.Wrap
        }
    }
}
