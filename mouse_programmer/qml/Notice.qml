import QtQuick
import QtQuick.Layouts
import "."

// Shown instead of the pages while there is nothing to edit
ColumnLayout {
    id: notice
    property string title
    property string text
    property string action
    property string detail
    signal triggered

    spacing: 14

    Text {
        Layout.fillWidth: true
        text: notice.title
        color: Theme.text
        font { pixelSize: 26; weight: Font.DemiBold }
        wrapMode: Text.Wrap
    }
    Text {
        Layout.fillWidth: true
        visible: text !== ""
        text: notice.text
        color: Theme.dim
        font.pixelSize: 15
        lineHeight: 1.25
        wrapMode: Text.Wrap
    }
    Btn {
        Layout.topMargin: 6
        visible: notice.action !== ""
        primary: true
        text: notice.action
        onClicked: notice.triggered()
    }
    Text {
        Layout.fillWidth: true
        visible: text !== ""
        text: notice.detail
        color: Theme.dim
        font.pixelSize: 12
        wrapMode: Text.WrapAtWordBoundaryOrAnywhere
    }
}
